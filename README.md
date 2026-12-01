# warehouse-api

Django REST Framework API for the warehouse management system.

Supported Python: 3.11 to 3.14.

## Start locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then put your own disposable passwords in it
set -a; source .env; set +a
python manage.py migrate --noinput
python manage.py seed_demo      # creates/updates the three demo accounts
python manage.py runserver 127.0.0.1:8000 --noreload
```

Check it is up: `curl http://127.0.0.1:8000/health/` returns `{"status": "ok"}`.

Set `SQLITE_PATH` to choose the SQLite file (default `./db.sqlite3`). See `.env.example` for all variables.

`seed_demo` is safe to run repeatedly: it updates the same three users and never touches other accounts.

## Authentication

- `POST /api/auth/login/` with `{"username", "password"}` returns `{"token", "expiresAt", "user"}`.
- Send the token on every other request: `Authorization: Token <token>`. It expires after 1 hour.
- `GET /api/auth/me/` returns the current user; `POST /api/auth/logout/` ends that login.
- The token filter (`warehouse/security/token_authentication_filter.py`) resolves the token and puts the
  user in `request.user`. Role and status are read from the database on every request, so a role change or a block
  applies immediately, even to tokens issued earlier.
- Login is limited to 5 attempts per minute per client IP (`LOGIN_THROTTLE_RATE`).

## Errors

Every error has the same body, built by `warehouse/resources/error_handler.py`:

```json
{"code": "SESSION_EXPIRED", "message": "Your session has expired. Please log in again.",
 "requestId": "6f2d6a31-..."}
```

`code` is a stable value for clients; the HTTP status carries the status. `requestId` is also sent as
the `X-Request-Id` header and printed on every log line for that request, so an error can be traced
in the logs. A caller can pass its own `X-Request-Id`.

## Run with Docker

```bash
cp .env.example .env     # put your own disposable demo passwords in it
docker compose up --build
```

This applies the SQL migrations, seeds the demo accounts and serves the API on http://localhost:8000.
Restarting re-runs both steps safely.

## Database

The schema is hand-written SQL in `warehouse/db/migration/`, versioned Flyway style
(`V1.1__create_users_table.sql`, `V1.2__create_auth_tokens_table.sql`, ...): `V1.x` is the initial
schema, one file per table, and `V2` onwards are later changes. Applied files are never edited. Each file has a thin Django
migration in `warehouse/migrations/`, so `python manage.py migrate` applies them in order and records
them. The SQL runs unchanged on SQLite (local, evaluation) and PostgreSQL (hosted).

Demo accounts are not in the SQL: their passwords come from the `EVAL_*` variables, so `seed_demo`
creates them.

## Code layout

| Path | Contents |
|---|---|
| `config/` | Django settings, URL routes, WSGI entry point |
| `warehouse/db/migration/` | Versioned SQL schema |
| `warehouse/model/db/` | Models mapped onto the SQL tables |
| `warehouse/model/constants/` | Enums such as `Role`, `AccountStatus` |
| `warehouse/model/request/` | Request classes (validate the body) |
| `warehouse/model/response/` | Response classes, including `ErrorResponse` |
| `warehouse/model/exception/` | API exceptions |
| `warehouse/security/` | Token filter, token service, password encoder |
| `warehouse/services/` | Business logic |
| `warehouse/resources/` | Endpoints, global error handler, health check |
| `warehouse/common/` | Request logging filter |
| `warehouse/management/commands/` | `seed_demo` |

## Tests

```bash
python manage.py test
```
