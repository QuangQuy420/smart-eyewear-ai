# System guide

How each part of Smart Eyewear behaves, in detail. Start with the root
[`README.md`](../../README.md) for the overview and with
[`architecture.md`](architecture.md) for the component map and decisions (ADRs).

- [API Gateway](#api-gateway)
- [Service-to-service communication](#service-to-service-communication)
- [Main features in detail](#main-features-in-detail)
- [Known limitations](#known-limitations)
- [Code structure](#code-structure)
- [Machine learning (offline)](#machine-learning-offline)

## API Gateway

All public routes are `/api/...` (plus `/health`). The gateway forwards each one to the owning
service and passes downstream errors through unchanged; a downstream timeout becomes **504**,
an unreachable service **503**.

| Public path | Goes to | Access |
|---|---|---|
| `/api/auth/*` (register, login, forgot-password, reset-password) | user-service | public |
| `/api/users/me*`, `/api/users/change-password` | user-service | logged in |
| `/api/users`, `/api/users/:id/roles` | user-service | `user:manage-roles` |
| `/api/roles`, `/api/permissions` | user-service | `role:manage` |
| `GET /api/products*`, `/api/categories`, `/api/brands`, product reviews (read) | product-service | public (only `PUBLISHED` products; `product:manage` also sees drafts) |
| product / variant / image writes, `/api/admin/reviews` | product-service | `product:manage` |
| category / brand writes | product-service | `catalog:manage` |
| `/api/wishlist*`, own review (create / edit / delete) | product-service | logged in |
| `/api/cart*`, `/api/orders*` | order-service | logged in |
| `/api/admin/orders*`, `/api/admin/saga-logs*` | order-service | `order:manage` |
| `/api/admin/saga-settings` | order-service | `saga-settings:manage` |
| `/api/face-analysis/*` (analyze, history) | face-processing-service | logged in |
| `POST /api/recommendations` | recommendation-service | public (personalized when logged in) |
| `GET /api/recommendations/for-you` | recommendation-service | logged in |
| `POST /api/chat` (AI chat) | recommendation-service | public |
| `/api/admin/ai/*`, `/api/admin/analytics/*` | face-processing-service / recommendation-service | `order:manage` |
| `POST /api/events` | RabbitMQ `behavior-events` | public (events of anonymous users are dropped) |

- **Auth** — `user-service` issues an HS256 JWT (claims: username, `userId`, `email` — no roles
  inside). The gateway verifies it with the shared `JWT_SECRET` and forwards the caller as
  `X-User-Id` (or in the URL path for `order-service`). The backend services trust the gateway;
  internal-only endpoints (`/internal/*`, `/admin/*` of the Python services) require
  `X-Internal-Key`. Id path params must be UUIDs, a product slug and the saga-log date must
  match a fixed pattern (else 400); params are URL-encoded before they are forwarded. Uploads are capped at 10 MB (face photo) and 5 MB (product image) → 413.
- **Token revocation** — a password change or reset makes every older token invalid, and a
  user that is not `ACTIVE` is rejected. user-service checks this on its own routes; the gateway
  checks it on every JWT route from the cached user state (below), so it applies within 60 s
  (at once for the user's own password change). The web then logs the user out. If the
  gateway cannot get the user state (user-service down or slower than 1.5 s, or a wrong
  `INTERNAL_API_KEY`), the JWT check fails open (signature + expiry only, logged) and
  permission-guarded routes fail closed.
- **Permissions** — not stored in the token. For admin routes the gateway reads the caller's
  current permissions (plus `status` / `tokensValidAfter`) from `user-service`
  (`/internal/v1/users/{id}/permissions`) and caches them in Redis (`perm:{userId}`, 60 s). The cache is cleared when roles change or the user changes
  their password through the gateway. Seeded roles: `ADMIN` (all six permissions above) and `CUSTOMER` (none).
- **Rate limit** — in-memory (`@nestjs/throttler`), per user (valid JWT) or per IP, per route,
  in a 60 s window: 5 for register / login / forgot / reset password, 10 for
  `POST /api/face-analysis/analyze`, 60 for `POST /api/events`, 10 for `POST /api/chat`, 100 for
  the rest. Over it →
  **429** `TOO_MANY_REQUESTS`. `/health` is never limited. All
  limits are configurable in `api-gateway/.env`.
- **Request id** — every request gets an `X-Request-Id` (a valid one sent by the client is
  kept). It is returned on the response, sent on every downstream call, and printed in the logs
  of the gateway, `recommendation-service` and `face-processing-service`.

## Service-to-service communication

**Internal REST (sync)**

- api-gateway → user-service — the caller's permissions.
- order-service → product-service — live product / variant data for the cart and checkout.
- product-service → order-service — "has this user bought this product?" (required to review).
- recommendation-service → product-service (catalog) and → face-processing-service (the
  user's face analysis).

**RabbitMQ (async)** — three topic exchanges. Each consumer owns a durable quorum queue with a
dead-letter queue, so a broken message does not block the queue.

| Exchange | Producer → consumer | Purpose | Contract |
|---|---|---|---|
| `order-saga-events` | order-service ⇄ product-service, payment-service | checkout saga | `infra/contracts/order-checkout-saga.md` |
| `product-events` | product-service → order-service, recommendation-service | `product.updated` / `product.deleted`: order-service refreshes the item snapshots in Redis carts; recommendation-service deletes its catalog cache | `infra/contracts/product-events.md` |
| `behavior-events` | api-gateway, product-service, order-service → recommendation-service | user behavior for personalized ranking | `infra/contracts/behavior-events.md` |

## Main features in detail

### 1. Face analysis (`face-processing-service`)

`POST /api/face-analysis/analyze` (multipart `file`; jpeg / png / webp; over 10 MB → 413 at
the gateway, over `FACE_MAX_PIXELS` = 25 million pixels → 400):

1. **Landmarks** — MediaPipe `FaceLandmarker` returns 478 landmarks and a head-pose matrix.
2. **Quality gates** (each fails with 400 and a message for the user): exactly one face; head
   yaw at most 25°; cheekbone width at least 80 px.
3. **Features** — 7 measurements shown to the user (face length, forehead / cheekbone / jaw
   width and 3 ratios) and 20 normalized geometric features for the model.
4. **Classification** into one of 6 shapes — `ROUND`, `SQUARE`, `OVAL`, `HEART`, `DIAMOND`,
   `OBLONG` — with a probability per shape. Default classifier: a calibrated **SVM (RBF)**
   (`FACE_SHAPE_CLASSIFIER=ml`, model `v2-full-real-20261005-svm`). `FACE_SHAPE_CLASSIFIER=rule`
   switches to the older threshold rules.
5. **Storage** — only the result (shape, measurements, probabilities, model version) goes to
   the `face_analyses` table. The photo is processed in memory and never stored.

The user can list and delete their past analyses (`/api/face-analysis/history`).

> Model quality (from the model card, test split of 701 images): accuracy **0.54**,
> macro-F1 **0.49**. `SQUARE` and `OBLONG` are recognized well (F1 ≈ 0.77–0.79); `DIAMOND` is
> weak (F1 ≈ 0.12, very few samples). The web shows a hint when confidence is under 70%.

### 2. Recommendations (`recommendation-service`)

```
finalScore = α · preferenceScore + β · faceFitScore      (defaults α = 0.6, β = 0.4)
```

- **`preferenceScore`** — an **XGBoost ranker** (`rank:ndcg`, 63 features about the user, the
  product and their match), rank-normalized to [0, 1] over the candidate list. A user with no
  behavior yet (cold start), or a service started without a model, gets time-decayed product
  **popularity** instead.
- **`faceFitScore`** — the user's face-shape probabilities multiplied by a fixed
  face-shape → frame-shape suitability table (`app/core/face_shape_mapping.py`). `β = 0` when
  the user has no face analysis.
- **Two endpoints** — `POST /api/recommendations` ranks the catalog for a given face shape
  (guests allowed). `GET /api/recommendations/for-you` is the personal list: it uses the user's
  latest analysis, leaves out products already purchased, allows at most 3 items per frame
  shape and per brand in the top 10, and logs one impression row per call.
- Each item carries up to two **reasons** in the language of the request, for example that the
  frame suits the face shape or is close to frames the user often views.
- **Catalog cache** — the whole catalog is cached in Redis (`rec:catalog:v1`, 300 s) and
  deleted on `product.updated` / `product.deleted`. A newly created product has no event and
  shows up after the TTL at the latest.

**Behavior events** feed the ranker (stored once each in `interactions`, de-duplicated by
`eventId`):

| Event | Sent by | When | Weight |
|---|---|---|---|
| `VIEW` | web → gateway | logged-in user stays ≥ 2 s on a product page | 1 |
| `TRY_ON` | web → gateway | ≥ 3 s of live try-on with one frame, or a photo try-on | 2 |
| `LIKE` / `UNLIKE` | product-service | wishlist add / remove | 3 / cancels the like |
| `ADD_TO_CART` | order-service | item added to the cart | 4 |
| `PURCHASE` | order-service (outbox) | order confirmed, one event per item | 5 |

> The served ranker (`v1-sim-20261110-xgbrank`) is trained on **simulated** behavior data
> (test NDCG@10 **0.24**, HitRate@10 **0.45**), because the project has no real traffic.

### 3. Virtual try-on (`web`)

Runs fully in the browser — no image or video is sent to the server.

- MediaPipe `FaceLandmarker` (`@mediapipe/tasks-vision`, GPU with CPU fallback) tracks the face
  in the camera stream; the frame image is drawn on a **Canvas 2D** overlay.
- Pose: position from the nose bridge, width from the outer eye corners (scaled by the frame's
  real width in mm when known), roll from the eye line, yaw from the head-pose matrix.
- A **One Euro filter** smooths position, size and rotation; a short hold + fade hides
  flicker when the face is lost for a moment.
- Each product needs one transparent PNG (image kind `TRY_ON`); the seed gives one to every
  product.
- `?debug=1` on a try-on page shows FPS / latency and can record a benchmark of the filters.
- The MediaPipe WASM + model load from a CDN by default (the browser needs internet). To
  self-host, run `web/scripts/fetch-mediapipe-assets.sh` and set `NEXT_PUBLIC_MEDIAPIPE_BASE`.

### 4. Cart and checkout saga (`order-service`, `product-service`, `payment-service`)

**Cart** — stored in Redis (`cart:{userId}`, TTL `CART_EXPIRATION_DAYS`, default 7 days). Each
item keeps a snapshot of the product (name, price, image, stock) that is refreshed when the
product changes. An item that is no longer available stays in the cart with a label but is not
counted in the total or the cart badge. Concurrent writes to one cart are serialized by a short
Redis lock.

**Checkout** — `POST /api/orders/checkout` checks the selected cart items against live prices
and stock (any difference → **409** and the cart is refreshed), creates the order as `PENDING`
and returns **201** right away. The saga then runs in the background:

```
checkout → order PENDING
  └─ stock.reserve.requested ─▶ product-service reserves stock (all items or none)
       ├─ stock.reserve.rejected ─▶ order CANCELLED
       └─ stock.reserved ─▶ order AWAITING_PAYMENT
            └─ payment.create.requested ─▶ payment-service
                 ├─ payment.completed ─▶ order CONFIRMED + PAID; product-service commits the
                 │                       stock; PURCHASE events; ordered items leave the cart
                 └─ payment.failed ─▶ order CANCELLED + stock.release.requested (compensation)

cancel a CONFIRMED (paid) order → order CANCELLED
  ├─ payment.refund.requested ─▶ payment-service (mock refund) ─ payment.refunded ─▶ paymentStatus REFUNDED
  └─ stock.restock.requested ─▶ product-service puts the committed stock back
```

- **Transactional outbox** (`order-service`) — every saga command is written to
  `outbox_events` in the same DB transaction as the order change, then a relay publishes it
  (every ~1 s, with publisher confirms and retry with backoff). Checkout therefore still
  succeeds while RabbitMQ is down; the saga continues when the broker is back.
- **Idempotent checkout** — the web sends an `Idempotency-Key` header. The same key + the same
  body within 24 h returns the first response (`Idempotent-Replayed: true`) instead of creating
  a second order; the same key + a different body → 409.
- **Idempotent consumers** — every consumer checks the order's / reservation's current state
  before acting, so a duplicated or late message is a safe no-op.
- **Refund** — cancelling a `CONFIRMED` order (by the customer or an admin) refunds the mock
  payment and restocks the items, as above. A `payment.completed` that arrives after the order
  was cancelled triggers the same refund + restock. Refund / restock commands stay in the
  outbox until they are sent (never given up). Cancelling a `PENDING` / `AWAITING_PAYMENT` order
  releases the reserved stock.
- **Concurrent updates** — orders use optimistic locking: a write that loses a race fails with
  **409** (HTTP) or is retried (saga messages, reconciliation).
- **Reconciliation job** — resends the command for orders stuck in `PENDING` /
  `AWAITING_PAYMENT`, and cancels them (releasing stock) after the configured number of
  attempts. Interval, threshold and attempts are editable at `/admin/settings`.
- **Saga logs** — every step is recorded per order and shown at `/admin/saga-logs`.
- **Payment** — two methods. `SEPAY` is a real bank transfer: the order page shows a QR and the
  order is confirmed when SePay's webhook reports the money (see `payment-service/README.md`);
  unpaid orders are cancelled after `PAYMENT_TRANSFER_TIMEOUT_MINUTES` (default 15, plus 2 minutes
  of grace). `CARD` is a mock: it succeeds when the order total is at least `PAYMENT_MIN_CARD_AMOUNT` (default 1,000,000) and
  fails below it, which makes both saga branches easy to demo.

**Order statuses** — `PENDING → AWAITING_PAYMENT → CONFIRMED → PROCESSING → SHIPPING →
DELIVERED → COMPLETED`, or `CANCELLED`. The saga drives the first three; an admin can only move
the order on one step at a time from `CONFIRMED` (`CONFIRMED → PROCESSING → SHIPPING →
DELIVERED → COMPLETED`). The customer or an admin can cancel while the order is `PENDING`,
`AWAITING_PAYMENT` or `CONFIRMED` (a paid order is refunded); from `PROCESSING` on it cannot be
cancelled.

### 5. Catalog, wishlist and reviews (`product-service`)

- Product list with filters (category, brands, frame shape, face shape, gender, material,
  color, price range, name search), sorting (newest, price, rating) and pagination.
- **Draft visibility** — the storefront only sees `PUBLISHED` products: a `DRAFT` / `ARCHIVED`
  product is left out of the list and its detail and reviews return 404. Admins with
  `product:manage` see every status (`includeAllStatuses=true`, forwarded by the gateway only
  for them).
- **Variant stock** — the stock an admin enters is the new *available* stock (reserved units are
  added on top), and changing a variant's color, size or price does not touch its stock.
- A product has variants (color + size, each with its own stock) and images (`GALLERY` or the
  single `TRY_ON` PNG) stored in MinIO.
- **Reviews** — one per user per product, only for users who bought it (checked with
  `order-service`). A review is published at once; an admin can hide it.

### 6. Admin (`web` `/admin`)

Dashboard, products / brands / categories, review moderation, orders (status updates), saga
logs and saga settings, users and roles, AI models (`/admin/ai-models`: the versions of both
models, a detail page per version with its metrics and report images, and a button to switch
the served version), AI usage (`/admin/ai-usage`: cost, calls, tokens and time of the AI chat per day)
and behavior analytics (`/admin/analytics`: events per day, funnel, top products, face-shape distribution).
The gateway enforces the permissions; the web only hides what the user cannot open.

## Known limitations

- **No email.** The password-reset token is only written to the `user-service` log, at DEBUG
  level (not shown by default; set `LOG_LEVEL=DEBUG` in
  `user-service/.env` to read it locally).
- **Rate limit is per gateway instance** (in memory), and inside Docker all guests share one
  IP bucket per route (so guests together get 10 AI chat messages per minute; change it with
  `RATE_LIMIT_CHAT`).
- **Money as JS numbers in payment-service.** The mock payment compares amounts as
  JavaScript floats (fine for VND totals, not exact decimal arithmetic).
- **Models** — the face-shape model is weak on some classes and the ranker is trained on
  simulated data (see the notes above).
- **Webcam** (`getUserMedia`) only works on `localhost` / HTTPS.

## Code structure

Every backend service follows the same layered flow with **dependency injection**.
Dependencies point **inward** — outer layers depend on inner ones, never the reverse.

```
HTTP request / RabbitMQ message
   │
   ▼
 route / controller layer   parse & validate input (DTOs), map HTTP ↔ domain — no business logic
   ▼
 service layer              use-cases, orchestration, rules — depends on repository interfaces
   ▼
 repository layer           data access and every other outside adapter
   ▼                        (DB, RabbitMQ publishers / consumers, S3, HTTP clients)
 db layer                   entities / models, migrations
```

How each stack maps onto it:

- **NestJS** (`api-gateway`, `product-service`, `payment-service`) — flat folders under `src/`:
  `routes/` (controllers + `routes/dto/` class-validator DTOs) → `services/` →
  `repositories/` (interfaces bound through DI tokens) → `db/` (TypeORM entities, enums,
  migrations), plus `common/` (response envelope, exception filter) and `config/`. The gateway
  has no database: its `services/` are proxies to the downstream services, with `auth/` for the
  guards.
- **FastAPI** (`user-service`, `order-service`, `face-processing-service`,
  `recommendation-service`) — `app/routers` →
  `app/services` → `app/repositories` → `app/db`, with `app/schemas` (Pydantic DTOs),
  `app/core` (config, request id, language, internal auth) and Alembic migrations. The two AI
  services add **`app/ml`** (the feature and scoring code shared with the offline training in `ml/`)
  and keep model files in `models/`. Dependencies are wired with FastAPI `Depends` providers.
- **Next.js** (`web`) — `src/app` (routes: `(shop)` and `(admin)` groups), `src/components`,
  `src/hooks` (data fetching with plain `fetch`, no state library), `src/lib/api` (the client
  layer; talks only to the gateway), `src/lib/vto` (try-on math), `src/lib/tracking`
  (behavior events).

**Principles applied**

- **SRP** — each layer has one reason to change; controllers don't query the DB.
- **DIP** — services depend on repository *interfaces*; implementations are injected (swap
  DB / mock freely).
- **Shared contracts** — HTTP and event contracts live in `infra/contracts`.

## Machine learning (offline)

`ml/` holds the training pipelines. Nothing in it runs in Docker Compose.

- **`ml/face-shape/`** — builds the dataset (download → de-duplicate → group by person →
  MediaPipe landmarks → features → person-aware train / val / test split), trains and compares
  SVM / Random Forest / XGBoost, calibrates and evaluates the best one.
- **`ml/recommendation/`** — a behavior **simulator** (personas, 90 days of events), the
  ranking dataset, training (Logistic Regression / Random Forest / XGBoost / XGBoost ranker)
  and the experiment that studies α / β for the hybrid score.

`make export` writes a model, its `model_card.json` and a `report/` folder (metrics + figures)
straight into the service's `models/` folder; the image is built with it. The served version is
chosen on `/admin/ai-models` ("Use this version", no restart, saved in the service's
`model_settings` table); until a version is chosen there, `FACE_SHAPE_MODEL_VERSION` /
`PREFERENCE_MODEL_VERSION` in the service `.env` decide. Training and serving import the
**same feature code** (`app/ml` of each service), and a service refuses to start when the
model's feature schema does not match. See `ml/README.md`.
