# warehouse-api

Django REST Framework API for the warehouse management system: token login with roles (admin, auditor,
technician), user administration, a 5x5 warehouse map with pallet load/unload, shuttle status and an
auditor dashboard with 7-day occupancy history.

- Supported Python: 3.11 to 3.14 (CI runs 3.13).
- Local and evaluation database: SQLite, no database server needed. Hosted: PostgreSQL.

## Deployed version

- **API**: https://warehouse-api-lst6.onrender.com (health check: [`/health/`](https://warehouse-api-lst6.onrender.com/health/))
- **UI**: https://warehouse-ui.jayesh01-edu.workers.dev/login ([warehouse-ui](https://github.com/jayeshC01/warehouse-ui))
- **Hosting**: Render free web service (this Dockerfile, started with `./start.sh`), PostgreSQL on Neon (free).
- **Demo usernames**: `demo_admin`, `demo_auditor`, `demo_technician`; passwords are submitted separately.
- **Cold start**: the free instance sleeps after about 15 minutes idle; the first request then takes 30–60 s.

## Features

**Access and security**
- **Token login** with roles ADMIN, AUDITOR, TECHNICIAN; tokens expire after 1 hour and are revoked on
  logout, block or password reset. Role and status are re-read on every request, so changes apply at once.
  → [Authentication](#authentication)
- **Role-based access on every endpoint**, enforced by the API (not just hidden in the UI); everything
  requires login unless explicitly public. → [Role access](#role-access)
- **Login lockout** (rate limiting): 3 failed attempts for a username from one IP lock it for 60 seconds;
  a forged `X-Forwarded-For` can't get around it. → [Authentication](#authentication)
- **Request rate limits**: 120 requests/min per IP before login and 100/min per user after
  (`429 RATE_LIMITED` with `Retry-After`), shared by all server processes. → [HTTP hardening](#http-hardening)
- **Password policy** 12-128 characters, no spaces, with a message naming the exact rule broken; passwords
  hashed with PBKDF2, tokens stored only as SHA-256 hashes.
- **HTTP hardening**: `Cache-Control: no-store`, 64 KB body limit, JSON only, CORS limited to the UI,
  HTTPS redirect and HSTS when hosted. → [HTTP hardening](#http-hardening)

**Warehouse**
- **User administration** for admins: create users, change role, reset password, block/unblock;
  paginated user list. → [User administration](#user-administration-admin-only)
- **Warehouse map** of 25 locations with pallet details, **load** and **unload** with business rules
  (one pallet per location, A1 is the transfer point, unique pallet number/barcode in stock, stale-map
  protection). → [Warehouse](#warehouse)
- **Shuttle status** from the database. → [Warehouse](#warehouse)
- **Auditor dashboard**: current counts, 7-day occupancy history, recent activity, searchable paginated
  pallet list. → [Auditor dashboard](#auditor-dashboard-auditor-and-admin)

**Reliability and operations**
- **Atomic, race-safe writes**: every change runs in a transaction; database constraints, pessimistic row
  locks and optimistic version checks keep simultaneous requests correct and stop two admins overwriting
  each other's changes. → [Data integrity and concurrency](#data-integrity-and-concurrency)
- **Idempotency keys**: a retried or double-clicked create user, load or unload with the same
  `Idempotency-Key` runs once and gets the original response back. → [Idempotency](#idempotency)
- **One error format** for every failure: `{code, message, requestId}`, from a global error handler;
  internal details never reach the client. → [Errors](#errors)
- **Request tracing**: every request gets a request ID, returned in the `X-Request-Id` header and every
  error body, and printed on every log line for that request. → [Logging](#logging)
- **Access log**: one line per request with method, path, status and duration. → [Logging](#logging)
- **Audit log** of who did what: logins, user administration and stock operations. → [Logging](#logging)
- **Security event log**: failed logins, lockouts, blocked users trying to log in. → [Logging](#logging)
- **Daily cleanup** of expired tokens, idempotency keys older than 24 hours and old failed-login records,
  in the server or from cron (`python manage.py daily_cleanup`). → [Authentication](#authentication)
- **Health check** that verifies the database (`/health/`).
- **Versioned SQL migrations** (Flyway style) and a **re-runnable seed** with demo accounts and sample
  history. → [Database](#database)
- **Tests and CI**: 63 tests, including threaded concurrency tests, run by GitHub Actions on SQLite and
  PostgreSQL with a coverage minimum, plus lint, a dependency vulnerability audit and Dependabot. → [Tests](#tests)

## First-time local setup

macOS / Linux shown; on Windows use `.venv\Scripts\activate` and set the variables in your shell.

**1. Clone and create a virtual environment**

```bash
git clone https://github.com/jayeshC01/warehouse-api.git
cd warehouse-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**2. Create your `.env`**

```bash
cp .env.example .env
```

Edit `.env` and give each demo account its own disposable password (12-128 characters, no spaces).
One way to generate one: `python3 -c "import secrets; print(secrets.token_urlsafe(18))"`.
Optionally set `SQLITE_PATH=./local.sqlite3` (default `./db.sqlite3`). `.env` is git-ignored; never commit it.

**3. Load the variables, create the schema and seed**

```bash
set -a; source .env; set +a
python manage.py migrate --noinput
python manage.py seed_demo
```

`migrate` runs the versioned SQL files (tables, the 25 locations, the shuttle). `seed_demo` creates the
three demo accounts from the `EVAL_*` variables and adds 21 sample pallets with 7 days of history.
Both are safe to run again: nothing is duplicated and non-demo users and pallets are left alone.
Re-running `seed_demo` restores a demo account's role and status; if its password changed, the account's
existing sessions end. The three usernames must differ ignoring case and follow the username rule.

**4. Start the server**

```bash
python manage.py runserver 127.0.0.1:8000 --noreload
```

**5. Check it works**

```bash
curl http://127.0.0.1:8000/health/
# {"status": "ok"}

TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login/ -H "Content-Type: application/json" \
  -d "{\"username\":\"$EVAL_ADMIN_USERNAME\",\"password\":\"$EVAL_ADMIN_PASSWORD\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl http://127.0.0.1:8000/api/locations/ -H "Authorization: Token $TOKEN"
```

**6. Run the tests**

```bash
python manage.py test
```

Every new terminal needs `source .venv/bin/activate` and `set -a; source .env; set +a` again.

### Or with Docker

```bash
cp .env.example .env     # set the passwords as in step 2
docker compose up --build
```

This migrates, seeds and serves the API with gunicorn (2 workers) on http://localhost:8000, with the
database in a Docker volume. Restarting repeats migrate and seed safely.

## Environment variables

| Variable | Used for |
|---|---|
| `EVAL_ADMIN_USERNAME`, `EVAL_ADMIN_PASSWORD` | Demo admin created by `seed_demo` |
| `EVAL_AUDITOR_USERNAME`, `EVAL_AUDITOR_PASSWORD` | Demo auditor |
| `EVAL_TECHNICIAN_USERNAME`, `EVAL_TECHNICIAN_PASSWORD` | Demo technician |
| `SQLITE_PATH` | SQLite file; when set, SQLite is used even if `DATABASE_URL` is set |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names (default `127.0.0.1,localhost`) |
| `CORS_ALLOWED_ORIGINS` | UI origins allowed to call the API; locally any `localhost` port is allowed |
| `DJANGO_ENV=production` | Hosted mode: requires `DJANGO_SECRET_KEY`, turns on HTTPS redirect and HSTS |
| `DJANGO_SECRET_KEY` | Required in production |
| `DATABASE_URL` | Hosted PostgreSQL, e.g. `postgres://user:pass@host:5432/db` (needs `requirements-prod.txt`) |
| `WEB_CONCURRENCY` | gunicorn worker processes in the Docker image (default 2) |
| `PORT` | Port the Docker image listens on (default 8000; set by most hosts) |
| `THROTTLE_ANON_RATE`, `THROTTLE_USER_RATE` | Request limits per IP before login and per user (default `120/min`, `100/min`) |
| `IN_PROCESS_SCHEDULER=false` | Turn off the cleanup thread when the host's cron runs `python manage.py daily_cleanup` |

`evaluation.json` tells the evaluator to run `seed_demo` and to use `/health/` as the ready check.

### Local vs hosted operation

- **Production image**: the `Dockerfile` installs `requirements-prod.txt` (PostgreSQL driver, gunicorn),
  runs as an unprivileged user and starts gunicorn on `$PORT` with `$WEB_CONCURRENCY` workers.
- **Release step**: run `python manage.py migrate` (and `seed_demo` for the demo accounts) once per deploy,
  before new instances start; the image's default command doesn't migrate. Free hosts without a release
  step use `./start.sh` as the start command, which migrates, seeds and then starts gunicorn.
- **Several workers or instances are safe**: login lockout counts are in the database (`login_attempts`),
  so every process sees the same count and it survives restarts. The daily cleanup is idempotent; on a
  host with cron, set `IN_PROCESS_SCHEDULER=false` and schedule `python manage.py daily_cleanup` daily.
- **Database**: local/evaluation uses SQLite (`SQLITE_PATH` or `db.sqlite3`) with `BEGIN IMMEDIATE` write
  transactions; hosted uses PostgreSQL (`DATABASE_URL`) with `SELECT ... FOR UPDATE` row locks.
- **Production HTTP & proxy hardening (`DJANGO_ENV=production`)**: requires `DJANGO_SECRET_KEY`, restricts CORS
  to `CORS_ALLOWED_ORIGINS`, enables HTTPS redirect (exempting `/` and `/health/`) and HSTS (1 hour), and
  sets `NUM_PROXIES = 1` so client IPs are read from one trusted reverse proxy.

## Authentication

- `POST /api/auth/login/` with `{"username", "password"}` returns `{"token", "expiresAt", "user"}`.
- Send the token on every other request: `Authorization: Token <token>`. It expires after 1 hour.
- `GET /api/auth/me/` returns the current user; `POST /api/auth/logout/` ends that login.
- The token filter (`warehouse/security/token_authentication_filter.py`) resolves the token and puts the
  user in `request.user`. Role and status are read from the database on every request, so a role change
  or a block applies immediately, even to tokens issued earlier.
- Tokens are random and only their SHA-256 hash is stored; passwords are hashed with PBKDF2.
- Usernames are case-insensitive: `Ravi` and `ravi` are the same account.
- After 3 failed attempts for a username from one IP, login for that username from that IP is locked
  for 60 seconds (`429 LOGIN_LOCKED`). A successful login resets the count. Counts are kept in the
  `login_attempts` table, recorded after the login transaction so a failed login can't roll them back.
- Expired tokens are deleted by the daily cleanup (`python manage.py daily_cleanup` runs it on demand).

## Role access

| | Admin | Auditor | Technician | Not logged in |
|---|---|---|---|---|
| Health check | ✓ | ✓ | ✓ | ✓ |
| Login | ✓ | ✓ | ✓ | ✓ |
| Map, pallet details, shuttle, own profile, logout | ✓ | ✓ | ✓ | 401 |
| Load, unload | ✓ | 403 | ✓ | 401 |
| Dashboard, pallet list | ✓ | ✓ | 403 | 401 |
| User administration | ✓ | 403 | 403 | 401 |

Enforced by `HasRole` (`warehouse/security/role_permission.py`) from each endpoint's `allowed_roles`.
`401` means not logged in or session ended; `403` means logged in without the right role.

## User administration (admin only)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/api/users/?page=0&size=20` | | Page of users: `{content, page, size, totalElements, totalPages, first, last}` |
| POST | `/api/users/` | `{username, password, role}` | 201, the new user |
| PATCH | `/api/users/{id}/role/` | `{role, version}` | The updated user |
| PUT | `/api/users/{id}/password/` | `{password, version}` | 204 |
| POST | `/api/users/{id}/block/` | `{version}` | The blocked user |
| POST | `/api/users/{id}/unblock/` | `{version}` | The re-enabled user |

Every user in a response carries a `version`. Each change sends the version the admin saw; if another
admin (or another tab) changed the user in the meantime, the change is refused with `409 USER_CHANGED`
instead of silently overwriting theirs. See [Data integrity and concurrency](#data-integrity-and-concurrency).

- Roles that can be assigned: `AUDITOR`, `TECHNICIAN`. Admin accounts come from `seed_demo` and cannot be
  changed through the API, so an admin cannot lock themselves out.
- Blocking or resetting a password logs the user out of every session.
- Access is removed by blocking rather than deleting, so the user's name stays on the records they created.
- Usernames: 3-150 characters, letters, digits, `.`, `_`, `-`, unique ignoring case. Passwords: 12-128
  characters, no spaces; a rejected password gets a message naming the rule it broke.

## Warehouse

The floor is a 5x5 grid, A1 to E5. A1 is the transfer point; the other 24 locations hold one pallet each.

| Method | Path | Roles | Body / result |
|---|---|---|---|
| GET | `/api/locations/` | All | All 25 locations in row order, each with its pallet or `null` |
| GET | `/api/locations/{code}/` | All | One location and its pallet |
| POST | `/api/locations/{code}/load/` | Technician, Admin | `{palletNumber, barcode, productName, quantity}` |
| POST | `/api/locations/{code}/unload/` | Technician, Admin | `{palletId}` of the pallet the user saw |
| GET | `/api/shuttle/` | All | `{id, status, batteryPercent}` |

- Loading into an occupied location gives `409 LOCATION_OCCUPIED`; unloading an empty one `409 LOCATION_EMPTY`.
  A1 can't be loaded or unloaded (`409 NOT_A_STORAGE_LOCATION`).
- Pallet number and barcode are stored in upper case and must be unique among pallets in stock
  (`409 PALLET_ALREADY_IN_STOCK`); a pallet can come back after it has been unloaded.
- Unload sends the id of the pallet shown on the map. If another session has since replaced that pallet,
  the unload is refused with `409 PALLET_CHANGED` instead of removing a different pallet.
- Unloaded pallets are kept with status `UNLOADED`, when and by whom; this is the occupancy history.
- One pallet per location and unique pallet number/barcode in stock are enforced by partial unique
  indexes, so two simultaneous loads can't both succeed. Every write runs in a transaction.

## Data integrity and concurrency

Several people can use the system at once (two technicians, several tabs), so every write is designed to
stay correct when requests arrive together:

- **Transactions**: each service method that writes runs in one database transaction
  (`@transaction.atomic`, like Spring's `@Transactional`): it commits only if the whole operation succeeds
  and rolls back on any exception. For example blocking a user and ending their sessions happen together
  or not at all.
- **Database constraints as the final guard**: partial unique indexes allow only one in-stock pallet per
  location and unique pallet numbers/barcodes in stock; a `LOWER(username)` unique index makes usernames
  unique ignoring case; check constraints reject bad values. Two simultaneous loads into one cell: one
  succeeds, the other gets `409 LOCATION_OCCUPIED`.
- **Pessimistic locking (row locks)**: unload locks the pallet row, so two simultaneous unloads can't both
  succeed. User changes and login lock the user row (`SELECT ... FOR UPDATE`), so changes to one user run
  one at a time and a password reset can't be beaten by a login already in progress.
- **Optimistic locking (version)**: `users.version` goes up by one on every change. Role change, password
  reset, block and unblock must send the version the admin saw. Two admins changing the same user from the
  same screen state: the first succeeds, the second gets `409 USER_CHANGED` ("changed by someone else,
  refresh"), so no one's change is silently overwritten. The same applies when both try the same
  operation: it is applied once. The row lock makes the version check and the write atomic.
- **Stale screens**: unload carries the id of the pallet the user saw; if it has changed, `409 PALLET_CHANGED`.
- Verified with simultaneous requests on SQLite and PostgreSQL.

## Idempotency

A double-click or a network retry can send the same request twice, and when the first response is lost
the client can't tell whether it worked. The operations that create or remove something accept an
`Idempotency-Key` header (1-100 letters, digits, `-`, `_`; the UI sends a new UUID per user action):

| Endpoint | Without a key, a duplicate gets | With the same key, a duplicate gets |
|---|---|---|
| `POST /api/locations/{code}/load/` | `409 LOCATION_OCCUPIED` | the original `201` response |
| `POST /api/locations/{code}/unload/` | `409 LOCATION_EMPTY` | the original `200` response |
| `POST /api/users/` | `409 USERNAME_TAKEN` | the original `201` response |

Either way the operation never runs twice; the key makes the retry report success correctly.

- Keys are per user and stored in `idempotency_keys` with a hash of method, path and body. A replayed
  response has the header `Idempotent-Replayed: true`.
- The same key with a different request gets `422 IDEMPOTENCY_KEY_REUSED`.
- The key row is written in the same transaction as the operation. Two identical requests at the same
  moment: the second waits on the unique `(user_id, idempotency_key)` index and then replays the first
  one's response (verified on SQLite and PostgreSQL).
- Only successful responses are remembered: if the operation fails, the key is rolled back with it, so a
  later retry with the same key runs again.
- Keys are kept for 24 hours and then deleted by the daily job.
- Changing a role, blocking, unblocking and resetting a password are protected by `version` instead: the
  first request advances `users.version` and any duplicate retry with the same `version` is refused with
  `409 USER_CHANGED`, so the update is applied only once without needing an `Idempotency-Key`.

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

Every error has the same body, built by the global handler in `warehouse/resources/error_handler.py`:

```json
{"code": "LOCATION_OCCUPIED", "message": "That location already holds a pallet. Choose a free location.",
 "requestId": "6f2d6a31-..."}
```

`code` is a stable value for clients and the HTTP status carries the status. Rate limits answer
`429 LOGIN_LOCKED` (failed logins) or `429 RATE_LIMITED` (too many requests), both with `Retry-After`. Unexpected errors return
`500 SERVER_ERROR` with a generic message; the details go only to the log.

## Logging

All logs go to standard output (the console locally, the platform's log viewer when hosted), one line
per event, in this format:

```
<time> <level> [<request id>] <logger> - <message>
```

Example of one technician session:

```
2026-12-01 09:03:17,763 INFO  [7045cead-...] warehouse.audit - 'demo_technician' logged in from ip=127.0.0.1
2026-12-01 09:03:17,764 INFO  [7045cead-...] warehouse.config.request_logging_filter - POST /api/auth/login/ -> 200 (182 ms)
2026-12-01 09:03:17,774 INFO  [5acc2b46-...] warehouse.audit - demo_technician loaded pallet AUDIT-1 (Audit check, qty 3) into C5
2026-12-01 09:03:17,775 INFO  [5acc2b46-...] warehouse.config.request_logging_filter - POST /api/locations/C5/load/ -> 201 (9 ms)
2026-12-01 09:03:20,102 WARNING [9b1e...] warehouse.resources.error_handler - 409 LOCATION_OCCUPIED: That location already holds a pallet. Choose a free location.
2026-12-01 09:03:20,103 WARNING [9b1e...] warehouse.config.request_logging_filter - POST /api/locations/C5/load/ -> 409 (4 ms)
```

| What | Logger | Level | Example |
|---|---|---|---|
| **Request ID** on every line | all | | Taken from an inbound `X-Request-Id` if it is short and plain (letters, digits, `-`), otherwise a new UUID. Returned in the `X-Request-Id` response header and in every error body, so a user's error can be found in the log. |
| **Access log**: one line per request | `warehouse.config.request_logging_filter` | INFO (2xx/3xx), WARNING (4xx), ERROR (5xx) | `GET /api/locations/ -> 200 (3 ms)` |
| **Audit log**: who did what, written only once the change has committed (`transaction.on_commit`) | `warehouse.audit` | INFO | `demo_admin blocked 'kiran'`, `demo_admin changed the role of 'kiran' to AUDITOR`, `demo_admin reset the password of 'kiran'`, `demo_technician unloaded pallet P-100 from B2`, login and logout |
| **Security events** | `warehouse.services.auth_service` | WARNING | `Failed login for username='kiran' from ip=10.0.0.5`, `... (now locked)`, `Blocked user 'kiran' tried to log in` |
| **Handled errors** (4xx) | `warehouse.resources.error_handler` | WARNING | `404 LOCATION_NOT_FOUND: Location not found. Use A1 to E5.` |
| **Unexpected errors** (5xx) | `warehouse.resources.error_handler` | ERROR, with stack trace | `Unhandled exception` + traceback; the client only gets the generic message |
| **Database problems** | `warehouse.resources.error_handler`, `warehouse.resources.health_resource` | ERROR | `Database error`, `Health check: database unreachable` |
| **Idempotent replays** | `warehouse.services.idempotency_service` | INFO / WARNING | `Replayed the response for Idempotency-Key 'a1b2…'`, key reused for a different request |
| **Scheduled jobs** | `warehouse.config.scheduler` | INFO / ERROR | `Purged 3 expired login tokens`, `Purged 12 idempotency keys older than 24 hours`, `Purged 4 old failed-login records` |

Never logged: passwords, tokens, request bodies. Usernames are logged quoted (`%r`), so a username with a
line break can't fake an extra log line.

Useful filters: `grep warehouse.audit` for the audit trail, `grep <request id>` for everything about one
request, `grep "Failed login"` for password guessing. Logging is configured in `LOGGING` in
`config/settings.py`; during tests it is silenced below ERROR.

## HTTP hardening

- API responses are sent with `Cache-Control: no-store` (they carry tokens and stock data).
- Request bodies over 64 KB are refused with `413 PAYLOAD_TOO_LARGE` before they are read. A chunked body
  (no `Content-Length`) can't be measured up front, so it is refused with `411 LENGTH_REQUIRED`.
- `page` is capped at 100,000 so a huge value gives `400`, not a database error.
- Request rate limits (DRF throttling): 120/min per client IP for requests without a login, 100/min per
  user after login, set by `THROTTLE_ANON_RATE` / `THROTTLE_USER_RATE`. Over the limit: `429 RATE_LIMITED`
  with `Retry-After`. Counts are kept in Django's database cache (`cache_entries`), so they hold across
  workers. The limits are well above normal use (the UI polls the map every few seconds) and stop runaway
  clients and floods; the health check isn't limited. The per-IP limit is deliberately higher than the
  per-user one: password guessing is already stopped by the per-username lockout, and many people (or an
  automated test suite) can sign in from one IP.
- Only JSON is accepted and returned. CORS allows only the configured UI origins, the headers
  `Authorization`, `Content-Type`, `Idempotency-Key`, `X-Request-Id`, and lets the UI read
  `X-Request-Id`, `Retry-After` and `Idempotent-Replayed`.
- Hosted (`DJANGO_ENV=production`): HTTPS redirect and HSTS, except `/` and `/health/` so platform
  health checks over internal HTTP get a 200; the client IP is read from one trusted proxy only.

## Database

The schema is hand-written SQL in `warehouse/db/migration/`, versioned Flyway style: `V1.x` is the
initial schema, one file per table, and `V2` onwards are later changes. Applied files are never edited.
Each file has a thin Django migration in `warehouse/migrations/`, so `python manage.py migrate` applies
them in order and records them. The SQL runs unchanged on SQLite and PostgreSQL.

| File | Table |
|---|---|
| `V1.1__create_users_table.sql` | `users`: id, username (unique ignoring case), password hash, role, status |
| `V1.2__create_auth_tokens_table.sql` | `auth_tokens`: token hash, user, expiry |
| `V1.3__create_locations_table.sql` | `locations`: the 25 cells, A1 as `TRANSFER`, the rest `STORAGE` (rows inserted here) |
| `V1.4__create_pallets_table.sql` | `pallets`: details, location, status, loaded/unloaded at and by |
| `V1.5__create_shuttles_table.sql` | `shuttles`: id, status, battery (one row inserted here) |
| `V1.6__create_idempotency_keys_table.sql` | `idempotency_keys`: user, key, request hash, stored response |
| `V2__add_version_to_users.sql` | adds `users.version` for optimistic locking (a change, so a new version) |
| `V3__create_login_attempts_table.sql` | `login_attempts`: failed-login count and lock time per username + IP |
| `V4__create_cache_table.sql` | `cache_entries`: Django's database cache, used for request rate limits |

Demo accounts and sample pallets are not in the SQL: passwords come from the `EVAL_*` variables and the
sample dates are relative to the setup day, so `seed_demo` creates them.

## Repository structure

```
warehouse-api/
├── manage.py
├── requirements.txt              Django, DRF, CORS, dj-database-url (local and evaluation)
├── requirements-prod.txt         + PostgreSQL driver and gunicorn (hosted)
├── requirements-dev.txt          + ruff, pip-audit, coverage (CI and local checks)
├── ruff.toml, .coveragerc        lint rules; coverage settings (minimum 90%)
├── .env.example                  variable names with placeholder values
├── evaluation.json               setup command and ready path for the evaluator
├── Dockerfile, docker-compose.yml, .dockerignore
├── .github/workflows/tests.yml   CI: lint, dependency audit, tests with coverage on SQLite and PostgreSQL
├── .github/dependabot.yml        weekly update PRs for pip packages, GitHub Actions and the Docker image
├── config/                       Django project
│   ├── settings.py               database, security, CORS, logging
│   ├── urls.py                   every route
│   └── wsgi.py                   server entry point; starts the cleanup thread
└── warehouse/                    the application
    ├── db/
    │   ├── migration/            versioned SQL (V1.1 … V1.6, V2 … V4)
    │   └── flyway.py             runs a SQL file from a Django migration
    ├── migrations/               one thin migration per SQL file
    ├── models.py                 registers the models with Django
    ├── model/
    │   ├── constants/            Role, AccountStatus, LocationType, PalletStatus, ShuttleStatus
    │   ├── db/                   User, AuthToken, Location, Pallet, Shuttle, IdempotencyKey (mapped onto the SQL tables)
    │   ├── request/              request classes: validate incoming bodies and query parameters
    │   ├── response/             response classes, ErrorResponse, PageResponse
    │   └── exception/            business exceptions (auth, user, warehouse, request)
    ├── security/
    │   ├── token_authentication_filter.py   reads the token, loads the user into request.user
    │   ├── role_permission.py               HasRole: checks request.user.role against the endpoint
    │   ├── token_service.py                 issue, resolve, revoke, purge tokens
    │   ├── password_encoder.py              hashing and the password policy
    │   └── login_attempt_guard.py           3-strike lockout
    ├── services/                 business logic and transactions: auth, user, warehouse, dashboard, idempotency
    ├── resources/                endpoints, global error handler, health check
    ├── config/
    │   ├── request_logging_filter.py        request ID and access log
    │   ├── http_filters.py                  body size limit, no-store header
    │   ├── audit_log.py                     audit lines written on commit
    │   └── scheduler.py                     daily cleanup of tokens, idempotency keys, failed logins
    ├── management/commands/      seed_demo, daily_cleanup
    └── tests/                    test_auth, test_users, test_warehouse, test_dashboard, test_concurrency
```

A request flows: `request_logging_filter` (request ID) → security and size filters → token filter
(`request.user`) → `HasRole` → resource (validates with a request class) → service (transaction) →
response class → JSON. Any exception on the way ends in the global error handler.

## Tests

```bash
python manage.py test
```

63 tests covering login and lockout, request rate limits, roles on every route, user administration,
version checks on every user change, load/unload rules, stale-map unloads, idempotent retries, the
dashboard history, seeding and the HTTP filters.

`test_concurrency` starts requests at the same moment on separate threads and database connections
(`TransactionTestCase` with a `threading.Barrier`): two admins changing one user, three wrong passwords
counted together, `ravi` / `RAVI` created together, two loads into one cell, a double-clicked load with
one idempotency key, two unloads of one pallet, and a login racing a password reset. On SQLite the test database is a file
(`test_db.sqlite3`, removed afterwards) so threads get real locking.

### CI

GitHub Actions (`.github/workflows/tests.yml`) runs on every push and pull request:

- **quality**: `ruff check .` (lint rules in `ruff.toml`) and `pip-audit -r requirements-prod.txt` (known
  vulnerabilities in the pinned dependencies);
- **test (sqlite, postgres)**: `manage.py check`, a check that models and migrations match, and the tests
  under `coverage`; the job fails if coverage drops below 90% (currently 95%).

Dependabot opens weekly pull requests for new versions of the pip packages, the GitHub Actions and the
Docker base image. The same checks locally:

```bash
pip install -r requirements-dev.txt
ruff check . && pip-audit -r requirements-prod.txt && coverage run manage.py test && coverage report
```
