# user-service

Accounts, login and access control. Python 3.11, FastAPI, async SQLAlchemy, Alembic.

## Responsibilities

- Register, login and JWT issuing (HS256); forgot, reset and change password.
- Profile and address book of the logged-in user.
- Roles and permissions (RBAC), and assigning roles to users.
- `/internal/v1/users/{userId}/permissions` for the gateway (header `X-Internal-Key`): current
  permissions, account status and the time before which tokens are revoked.
- `GET /health` for Docker. The API reference is at `/docs` while the service runs.

Messages are in English or Vietnamese, chosen by `Accept-Language`
([ADR 0007](../infra/docs/adr/0007-english-and-vietnamese.md)). The response envelope is in
[`infra/contracts/README.md`](../infra/contracts/README.md).

## Structure

```
app/
  main.py         # middleware, routers, handlers that build the error envelope
  routers/        # HTTP endpoints; dependencies.py: current user, permission check, paging
  services/       # business rules; they open and close the transactions
  repositories/   # SQL queries; they never commit
  schemas/        # request and response models; rules.py: validation rules
  db/             # engine, session and ORM models
  core/           # settings, error codes, message catalog, passwords and tokens, request id
alembic/          # migrations, applied by entrypoint.sh at startup
tests/
```

## Design notes

- **Connections.** Services do their database work inside `async with session.begin()`. Leaving the
  block returns the connection, so a request never holds two. bcrypt runs in a worker thread,
  between two transactions.
- **Token revocation.** A password change or reset sets `users.tokens_valid_after`. Older tokens are
  refused here and in the gateway.
- **Role rules.** `ADMIN` and `CUSTOMER` cannot be renamed or deleted, the last active administrator
  keeps the `ADMIN` role, and nobody can assign a role with permissions they do not have.
  Creating or editing a role follows the same rule, except for administrators.
- **New message.** Add the text to both languages in `app/core/i18n.py`; a test compares the keys.

## Run

Normally started by Docker Compose, see [`infra/README.md`](../infra/README.md). Settings are in
[`.env.example`](.env.example); `DATABASE_URL`, `JWT_SECRET` and `INTERNAL_API_KEY` are required.
Database: `auth_db`. The migrations create a local administrator: `admin` / `Admin@123`.

Without Compose:

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # point DATABASE_URL to your Postgres
alembic upgrade head
uvicorn app.main:app --port 3001 --reload
```

After a model change: `alembic revision --autogenerate -m "<description>"`, then review the file.

## Test

```bash
pytest
```

The tests that need Postgres are skipped unless `TEST_DATABASE_URL` is set. They **drop everything**
in that database, so its name must contain `test`:

```bash
docker run -d --rm --name user-test-pg -p 55432:5432 \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=user_test postgres:16
TEST_DATABASE_URL=postgresql+asyncpg://app:app@localhost:55432/user_test pytest
docker stop user-test-pg
```
