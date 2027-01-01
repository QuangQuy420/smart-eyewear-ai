# order-service

Cart, checkout and orders. It also runs the checkout saga. Python 3.11, FastAPI, SQLAlchemy.

## Responsibilities

- Cart per user in Redis, kept in sync with product changes from RabbitMQ.
- Checkout with an `Idempotency-Key`, order history, cancellation and admin status updates.
- Saga orchestration: reserve stock → pay → confirm, or compensate. Commands go through a
  transactional outbox.
- Background jobs: resend or cancel stuck orders, clean up old idempotency keys.
- Saga logs and runtime saga settings for the admin area.

Contract: [`order-checkout-saga.md`](../infra/contracts/order-checkout-saga.md). Reasons behind the
design: [ADR 0003](../infra/docs/adr/0003-transactional-outbox-and-idempotency.md).

## Structure

```
app/
  main.py         # builds the services, starts and stops the background work, mounts the routers
  routers/        # HTTP endpoints; dependencies.py: paging, filters, acting user
  services/       # business rules; saga_replies.py: what each reply does to an order
  messaging/      # RabbitMQ connection, queue declarations, consumers
  jobs/           # outbox relay, reconciliation, idempotency cleanup
  repositories/   # SQL queries, Redis carts, product-service client
  schemas/        # request, response and message models
  db/             # engine, session and ORM models
  core/           # settings, errors, message catalog, request id
alembic/          # migrations, applied by entrypoint.sh at startup
tests/
```

## Design notes

- **Connections.** A unit of work uses at most one database connection and does not wait for
  product-service, Redis or the broker while it holds it. The outbox relay is the exception: it
  keeps its row locks until the broker confirms the batch.
- **Concurrency.** Orders have a `version` column. A lost race is a 409 for a request; a message or
  a job loads the order again. One cart is changed under a Redis lock.
- **Failed messages.** A bad message goes to the dead-letter queue at once. Any other failure is
  requeued after 2 s, 4 s, 8 s... up to 60 s, so a short outage does not use up the delivery limit.
- **Outages.** The service starts without the broker and reconnects on its own. Events wait in the
  outbox meanwhile.
- **Languages.** Saga logs and status notes are stored as a message key with parameters and are
  translated when they are read. Text that a person typed stays as it is. For a new message, add
  both languages to `app/core/i18n.py`; a test compares the keys.

## Run

Normally started by Docker Compose, see [`infra/README.md`](../infra/README.md). Settings are in
[`.env.example`](.env.example). Database: `order_db`.

Without Compose:

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # point the hosts to your Postgres, Redis and RabbitMQ
alembic upgrade head
uvicorn app.main:app --port 3003 --reload
```

After a model change: `alembic revision --autogenerate -m "<description>"`, then review the file.

## Test

```bash
pytest
```

The integration tests are skipped unless all three `TEST_*` variables are set. They **delete all
data** in that database and that Redis, and read from the service's queues, so use throwaway
containers. The database name must contain `test`:

```bash
docker run -d --rm --name order-test-pg -p 55432:5432 \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=order_test postgres:16
docker run -d --rm --name order-test-redis -p 56379:6379 redis:7-alpine
docker run -d --rm --name order-test-mq -p 55672:5672 rabbitmq:3-management-alpine
# wait a few seconds for RabbitMQ
TEST_DATABASE_URL=postgresql+asyncpg://app:app@localhost:55432/order_test \
TEST_REDIS_URL=redis://localhost:56379 \
TEST_RABBITMQ_URL=amqp://guest:guest@localhost:55672/ pytest
docker stop order-test-pg order-test-redis order-test-mq
```
