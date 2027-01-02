# Smart Eyewear

An e-commerce platform for eyeglasses that **reads the customer's face shape from a photo**,
**ranks frames by face fit and personal behavior**, and lets them **try frames on live in the
browser**. Built as eight services around an API gateway, RabbitMQ and one database per service.

![Next.js](https://img.shields.io/badge/Next.js-16-black)
![NestJS](https://img.shields.io/badge/NestJS-11-E0234E)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.11-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3-FF6600)

> Runs locally with Docker Compose. The product speaks **English** (default) and **Vietnamese**.

| Virtual try-on | Frames ranked for a face shape |
|---|---|
| ![Live try-on in the browser](infra/docs/images/try-on.png) | ![Recommended frames](infra/docs/images/recommendations.png) |

<sub>The face in the screenshot is synthetic.</sub>

## What it does

- **Face analysis** — MediaPipe landmarks → 20 geometric features → a calibrated classifier over
  6 face shapes. The photo is processed in memory and never stored.
- **Personalized ranking** — an XGBoost ranker on user behavior, blended with a face-fit score.
- **Virtual try-on** — runs fully in the browser (MediaPipe + Canvas 2D), smoothed with a One Euro
  filter. No video leaves the device.
- **AI consultant** — an LLM chat (Gemini) grounded in the live product catalog; product ids the
  model makes up are dropped before they reach the user.
- **Shop** — catalog, cart, wishlist, reviews, checkout with a mock card or a real bank-transfer QR
  (SePay), and an admin area with model versions and behavior analytics.

## Architecture

```mermaid
flowchart LR
  web["web<br/>Next.js"] --> gw["api-gateway<br/>NestJS"]
  gw --> user["user-service<br/>FastAPI"]
  gw --> product["product-service<br/>NestJS"]
  gw --> order["order-service<br/>FastAPI"]
  gw --> pay["payment-service<br/>NestJS"]
  gw --> face["face-processing-service<br/>FastAPI + MediaPipe"]
  gw --> reco["recommendation-service<br/>FastAPI + XGBoost"]
  reco --> product
  reco --> face
  order --> product
  gw & product & order & pay & reco <--> mq{{RabbitMQ}}
  ml["ml/<br/>offline training"] -. model files .-> face & reco
```

Each service owns its database (PostgreSQL behind PgBouncer). Redis holds carts and two caches,
MinIO holds product images. More in [`architecture.md`](infra/docs/architecture.md) and the
[decision records](infra/docs/adr).

## Engineering highlights

- **Checkout saga** across three services with a transactional outbox, idempotent checkout and
  consumers, compensation, and a reconciliation job. Checkout keeps working while RabbitMQ is down:
  in the failure test the order was confirmed 20.5 s after the broker came back.
- **A load test that found a real bug.** At 25 virtual users the personal recommendations endpoint
  deadlocked on its own connection pool (43% errors, p95 about 30 s). After the fix: 0% errors, p95
  about 1.1 s. Still above the 500 ms target. Numbers and analysis:
  [`test-report.md`](infra/docs/test-report.md).
- **Same feature code for training and serving.** `ml/` imports the feature module of each service,
  and a service refuses to start when the model's feature schema does not match.
- **Model versions switch at runtime** from the admin page, each with its model card and report.
- **Two languages end to end**: UI, API messages, chat answers, and even order notes written by
  background jobs, which are stored as keys and translated when read
  ([ADR 0007](infra/docs/adr/0007-english-and-vietnamese.md)).

## Machine learning results

| Model | Data | Test result |
|---|---|---|
| Face shape — calibrated SVM, 6 classes | 4,923 real images, split by person | accuracy **0.54**, macro-F1 **0.49** (701 images) |
| Preference — XGBoost ranker | simulated behavior, 2,000 users | NDCG@10 **0.235**, vs **0.205** for a popularity baseline |

Read these with their limits in mind. Face shape is strong on `SQUARE` and `OBLONG` (F1 ≈ 0.77–0.79)
and weak on `DIAMOND` (F1 ≈ 0.12, only 19 test images); adding synthetic training images raised
`DIAMOND` but not the overall score. The ranker has only seen simulated users, because the project
has no real traffic. Full reports: [face shape](ml/face-shape/reports/README.md),
[ranking](ml/recommendation/reports/preference_results.md).

## Quick start

You need Docker with Compose, and `openssl`.

```bash
infra/scripts/setup-env.sh                               # create the .env files with fresh secrets
cd infra
docker compose up -d --build --wait                      # the first build takes several minutes
docker compose exec product-service node dist/seed.js    # load 60 products
```

Open <http://localhost:3000>. The admin area is at `/admin` (`admin` / `Admin@123`, a local demo
account). The AI chat is off until you set `GEMINI_API_KEY` and `GEMINI_MODEL` in
`recommendation-service/.env`. Hot reload, logs, reset and port conflicts:
[`infra/README.md`](infra/README.md).

## Tests

Every service has unit tests, run in [CI](.github/workflows/ci.yml) together with lint (Node
services), build and a Docker image build. Two suites run against the full stack:
[end-to-end tests](e2e/README.md) with Playwright, including one with RabbitMQ stopped, and
[load tests](infra/loadtest/README.md) with k6.

## Repository

| Folder | What is in it |
|---|---|
| `web` | Storefront, try-on and admin UI |
| `api-gateway` | Routing, JWT, permissions, rate limits, request ids |
| `user-service`, `product-service`, `order-service`, `payment-service` | Shop domain services |
| `face-processing-service`, `recommendation-service` | Model serving, AI chat, behavior events |
| `ml` | Training pipelines for both models (offline) |
| `infra` | Docker Compose, contracts, seed data, docs, load tests |
| `e2e` | Playwright tests |

The [system guide](infra/docs/system-guide.md) explains each feature, the layering used in every
service and the known limitations. HTTP and event contracts are in
[`infra/contracts`](infra/contracts).

## Next steps

- Turn the chat into an agent that calls the shop's own services as tools (search, cart, orders).
- Add retrieval to the chat, so that only matching products go into the prompt. The catalog table is most
  of the input today. The evaluation set and the cost tracking are ready to measure it.
- Compare the geometric classifier with a fine-tuned vision model.

## Credits

Smart Eyewear started as a two-person
[graduation project](https://github.com/QuangQuy420/smart-eyewear-graduation-project) by
[Quy Phan Quang](https://github.com/QuangQuy420) and
[Mạnh Đạt](https://github.com/manhdat0110sn). This repository continues it and keeps the full
commit history of both authors.
