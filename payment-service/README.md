# payment-service

**Payment Service.** The payment step of the checkout saga: listens for
`payment.create.requested` on RabbitMQ, persists the payment and replies over the same event bus
so `order-service` can finish the order. `CARD` is a mock (decided at once); `SEPAY` is a real
bank transfer confirmed by SePay's webhook.

## Design

Checkout reaches this service through RabbitMQ, not HTTP, so a slow or stopped payment-service
never blocks an order request:

- Consumes `payment.create.requested` off the `order-saga-events` topic exchange (see
  `infra/contracts/order-checkout-saga.md`).
- `"CARD"` (mock): succeeds if
  `amount` is at or above `PAYMENT_MIN_CARD_AMOUNT` (default 1,000,000 VND), otherwise fails
  with a reason naming the minimum. `"SEPAY"` waits as `PENDING` (see below). Any other
  `paymentMethod` value fails immediately as unsupported.
- Persists every processed payment (order id, user id, order code, amount, method, outcome,
  transaction code or failure reason) in its own `payment_db`.
- Publishes `payment.completed` (with `paymentId`/`transactionCode`) or `payment.failed`
  (with an English `reason` plus `reasonCode` / `reasonParams`) back onto `order-saga-events`.
- Is idempotent: a redelivered `payment.create.requested` for an order id that already has a
  stored payment does not re-decide the outcome or write a second row — it just re-publishes
  the already-stored reply.
- Mock refund: consumes `payment.refund.requested` (order-service, when a paid order is
  cancelled), moves the payment PAID → REFUNDED and publishes `payment.refunded` (with
  `paymentId`). A second request for a REFUNDED payment only re-publishes; a FAILED or missing
  payment is logged and acked (nothing to refund).
- Replies go out on a confirm channel as persistent messages; a reply the broker does not
  confirm makes the request nack-with-requeue instead of being acked.

## SePay bank transfer

1. `payment.create.requested` with `SEPAY` stores a `PENDING` payment with a code (`DH` + 8 digits).
2. The web shows the QR from `transfer-info`; the customer transfers with the code as content.
3. SePay calls `POST /api/payments/sepay/webhook` on the gateway. The HMAC signature and its
   timestamp (5 minutes) are checked over the raw body, then the transfer is stored in
   `sepay_transactions` (SePay's id is the primary key, so a repeated webhook counts once).
4. When the transfers received cover the amount: `PAID` + `payment.completed`. Less than that: the
   payment keeps waiting and the QR asks for the rest.
5. SePay cannot send money back. A refund becomes `REFUND_PENDING` until an admin confirms on the
   order page that the money was sent back, then `REFUNDED` + `payment.refunded`.

Set the `SEPAY_*` values in `.env` (see `.env.example`). SePay cannot reach `localhost`: in its Test
mode create a webhook of the type that is received through SePay CLI, with HMAC-SHA256, install the CLI
(`npm install -g sepay-cli`), log in (`sepay login`), then run from the repo root:

```bash
node infra/scripts/start-sepay.mjs           # the whole shop + the webhook listener
node infra/scripts/start-sepay.mjs --check   # only report what is missing
```

Or without the script and without the CLI on your machine: the `sepay-listener` container
(`infra/sepay-listener/`) runs the same listener, so plain `docker compose up -d --build` in
`infra/` is enough after one login (kept in the `sepay-config` volume, lost on `down -v`):

```bash
cd infra && docker compose exec sepay-listener sepay login --insecure-storage
docker compose logs -f sepay-listener        # says when it is ready, or what is missing
```

Use one of the two, not both. The container does nothing until someone logs in inside it.
With no `SEPAY_*` values the shop still runs: `CARD` works and a `SEPAY` order is cancelled with a
clear reason.
Without SePay: `node scripts/simulate-sepay.mjs <code> <amount>` sends a signed fake webhook.
Use an empty `payment_db` when moving from Test mode to Live: SePay does not say that transaction
ids are unique across the two.

## Responsibilities
- `GET /payments/:orderId` — payment status/amount/method/transaction-code-or-reason for a
  given order (internal/debug use, not routed through `api-gateway`).
- `POST /payments/sepay/webhook`, `GET /payments/:orderId/users/:userId/transfer-info`,
  `POST /payments/:orderId/confirm-refund` — bank transfers, routed by `api-gateway`.
- `GET /health` — plain, no-auth health check for the Compose healthcheck.
- There is no `POST /payments`: checkout creates payments through the saga events only.

## Language
`Accept-Language` selects `en` (default) or `vi` for `message`; texts are in
`src/common/i18n/messages.ts`. `payments.failure_reason` stores a message key with its parameters
(`i18n:{"key":"reason.PAYMENT_BELOW_MINIMUM","params":{"minAmount":1000000}}`), so a repeated
`payment.failed` keeps its `reasonCode` and `GET /payments/:orderId` returns the reason in the
reader's language. Older plain-text rows are returned as they are. Rules:
[ADR 0007](../infra/docs/adr/0007-english-and-vietnamese.md).

## Structure (route → service → repository → db, with DI / SOLID)
```
src/
  routes/         # HTTP controllers (payments, health), DTOs (no business logic)
  services/       # PaymentsService — the mock success/fail decision, idempotency
  repositories/   # payment (Postgres) + order-saga-event publisher/consumer (RabbitMQ)
  db/             # entities/enums/migrations, TypeORM connection setup
  config/         # TypeORM options, env wiring
  common/         # response envelope, error filter, request language, i18n catalog
```

## Data
- Postgres database `payment_db`, tables `payments` and `sepay_transactions`. See [`.env.example`](.env.example).
- Migrations are TypeORM-CLI-generated (the one exception is the hand-written enum value
  addition in `RefundStatusAndWidenAmount`, which `migration:generate` handles poorly):
  ```bash
  npm run migration:generate -- src/db/migrations/<Name>
  npm run migration:run
  npm run migration:revert
  ```

## Integration
- Consumes `payment.create.requested` / `payment.refund.requested`, publishes
  `payment.completed`/`payment.failed`/`payment.refunded`, all on
  the `order-saga-events` topic exchange — see `infra/contracts/order-checkout-saga.md` for
  the exact payload shapes and delivery guarantees.
- `GET /payments/:orderId` is internal/debug only, not routed through `api-gateway`.

## Commands
```bash
npm run build            # tsc via nest build
npm run lint              # eslint, no --fix
npm test                  # jest unit tests (*.spec.ts)
npm run start:dev         # nest start --watch
```
