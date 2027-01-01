# ADR 0008 — Two backend stacks: FastAPI and NestJS

## Status

Accepted. Changes the language choices that ADRs 0002, 0003 and 0006 mention; their decisions stay.

## Context

`user-service` and `order-service` were written in Java with Spring Boot, next to three NestJS and
two FastAPI services. Three backend stacks are a lot for a small team: three ways to write a
consumer, a migration, a test or a Dockerfile. The project is also moving towards LLM agents and
machine learning, which are written in Python and will call the order and user domains.

## Decision

Rewrite both services in Python with FastAPI, async SQLAlchemy and Alembic, with the layout that
`recommendation-service` already had.

- **Callers do not notice.** HTTP routes, JSON, error codes, queues, event payloads and database
  tables are the same. The language support of ADR 0007 was added at the same time.
- **The saga design of ADR 0003 stays**: transactional outbox with publisher confirms, idempotency
  keys in Postgres, optimistic locking and a reconciliation job.
- **Alembic starts from one baseline** that produces the schema of the last Flyway migration. A
  database created by the Java services is not upgraded; recreate it (`docker compose down -v`).

## Alternatives considered

- **NestJS.** It would reuse the saga consumer and publisher code of `product-service`, and keep
  Python for AI only. But JavaScript has no decimal type for money, TypeORM does not check the
  version column on update by itself, and the agent work would still cross a language border.
- **Keep Java.** Working code and no migration risk, but a third stack to maintain.

## Consequences

- Each of the two services runs one process with an event loop. Password hashing runs in a worker
  thread, and the background jobs of `order-service` run as tasks in the same process.
- Connection use needs care in async code: a unit of work takes one pooled connection, and none is
  held during a call to another service. The load test once found a deadlock from breaking this rule
  ([test report](../test-report.md), section 4.1).
- The numbers in the test report were measured with the Java versions of these two services.
