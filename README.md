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
- Usernames are case-insensitive: `Ravi` and `ravi` are the same account.
- After 3 failed attempts for a username from one IP, login for that username from that IP is locked
  for 60 seconds (`429 LOGIN_LOCKED`). A successful login resets the count. Failed and blocked logins are
  logged with the username and client IP.
- Expired tokens are deleted by a daily job inside the server (`python manage.py purge_expired_tokens`
  does the same on demand).

## User administration (admin only)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/api/users/?page=0&size=20` | | Page of users: `{content, page, size, totalElements, totalPages, first, last}` |
| POST | `/api/users/` | `{username, password, role}` | 201, the new user |
| PATCH | `/api/users/{id}/role/` | `{role}` | The updated user |
| PUT | `/api/users/{id}/password/` | `{password}` | 204 |
| POST | `/api/users/{id}/block/` | | The blocked user |
| POST | `/api/users/{id}/unblock/` | | The re-enabled user |

- Roles that can be assigned: `AUDITOR`, `TECHNICIAN`. Admin accounts come from `seed_demo` and cannot be
  changed through the API, so an admin cannot lock themselves out.
- Blocking or resetting a password logs the user out of every session.
- Access is removed by blocking rather than deleting, so the user's name stays on the records they created.
- Usernames: 3-150 characters, letters, digits, `.`, `_`, `-`, unique ignoring case. Passwords: 12-128
  characters, no spaces.

## Warehouse

The floor is a 5x5 grid, A1 to E5. A1 is the transfer point; the other 24 locations hold one pallet each.
The 25 locations and the shuttle are inserted by the SQL migrations; `seed_demo` adds 21 sample pallets
(9 in stock, 12 unloaded) spread over the past 7 days, once.

| Method | Path | Roles | Body |
|---|---|---|---|
| GET | `/api/locations/` | All | All 25 locations in row order, each with its pallet or `null` |
| GET | `/api/locations/{code}/` | All | One location and its pallet |
| POST | `/api/locations/{code}/load/` | Technician, Admin | `{palletNumber, barcode, productName, quantity}` |
| POST | `/api/locations/{code}/unload/` | Technician, Admin | `{palletId}` of the pallet the user saw |
| GET | `/api/shuttle/` | All | `{id, status, batteryPercent}` |

Rules:
- Loading into an occupied location gives `409 LOCATION_OCCUPIED`; unloading an empty one `409 LOCATION_EMPTY`.
  A1 can't be loaded or unloaded (`409 NOT_A_STORAGE_LOCATION`).
- Pallet number and barcode are stored in upper case and must be unique among pallets in stock
  (`409 PALLET_ALREADY_IN_STOCK`); a pallet can come back after it has been unloaded.
- Unload sends the id of the pallet shown on the map. If another session has since replaced that pallet,
  the unload is refused with `409 PALLET_CHANGED` instead of removing a different pallet.
- Unloaded pallets are kept with status `UNLOADED`, when and by whom; this is the occupancy history.
- One pallet per location, and unique pallet number/barcode in stock, are enforced by partial unique
  indexes, so two simultaneous loads can't both succeed.

## Auditor dashboard (auditor and admin)

| Method | Path | Returns |
|---|---|---|
| GET | `/api/dashboard/` | `{capacity, occupied, free, occupancyPercent, history, recentActivity}` |
| GET | `/api/pallets/?status=IN_STOCK&search=rice&page=0&size=20` | Page of pallets, newest first; filter by status, search number/barcode/product |

- `history` has 7 days ending today. A day's `occupied` is the number of pallets in stock at the end of
  that day in warehouse time (`TIME_ZONE`, Asia/Kolkata); today's value is the live count, so the chart
  always ends at the current state. `free` is capacity minus occupied.
- History is derived from pallet load/unload times, not stored separately, so it can't drift from the
  current state. The sample pallets are anchored to the day `seed_demo` runs and give 5, 8, 11, 8, 10, 12, 9.
- `recentActivity` is the last 10 loads and unloads with time and user.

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
| `warehouse/security/` | Token filter, role permission, token service, password encoder, login lockout |
| `warehouse/services/` | Business logic |
| `warehouse/resources/` | Endpoints, global error handler, health check |
| `warehouse/config/` | Request logging filter (request ID, access log), daily scheduler |
| `warehouse/management/commands/` | `seed_demo` (demo accounts and sample pallets), `purge_expired_tokens` |

## Tests

```bash
python manage.py test
```
