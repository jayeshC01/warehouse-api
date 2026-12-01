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

## Key features

**Access and security**

- **Token login** lets users sign in and stay signed in for a shift. Login returns a random token that is
  valid for 1 hour; only its SHA-256 hash is stored, and logout, blocking or a password reset deletes it.
  → [API endpoints](#api-endpoints)
- **Role checks on every endpoint** stop users doing what their role doesn't allow, even when they call the
  API directly. Each endpoint lists its allowed roles, and the role is re-read from the database on every
  request, so a role change or a block applies immediately (`403 ACCESS_DENIED`).
- **Login lockout** stops password guessing. Three failed attempts for one username from one IP lock it for
  60 seconds (`429 LOGIN_LOCKED` with `Retry-After`). The counts are kept in the `login_attempts` table, so
  every server process sees them, and a forged `X-Forwarded-For` header is ignored.
- **Request rate limits** stop floods and runaway clients. Each IP may send 120 requests a minute before
  login and each user 100 a minute after (`429 RATE_LIMITED` with `Retry-After`); the counts are kept in a
  database cache table shared by all processes. → [HTTP hardening](#http-hardening)
- **Password rules and hashing** protect accounts from weak or leaked passwords. Passwords must be 12–128
  characters with no spaces, and a rejected one gets a message naming the rule it broke. They are hashed with
  PBKDF2, and unknown usernames are checked against a dummy hash so the response time doesn't reveal which
  usernames exist.
- **HTTP hardening** keeps private data out of caches and refuses oversized or cross-site requests. Every
  response has `Cache-Control: no-store`, bodies over 64 KB are refused, only JSON is accepted, CORS allows
  only the UI's origin, and the hosted API redirects to HTTPS with HSTS. → [HTTP hardening](#http-hardening)

**Warehouse**

- **Load and unload rules** keep stock correct. A location holds one pallet, A1 never stores a pallet, and a
  pallet number or barcode can't be in stock twice; the database enforces these with constraints, not only
  the code.
- **Stale-map protection** stops a user unloading a different pallet from the one they saw. Unload sends the
  pallet's id, and if the location now holds another pallet the API answers `409 PALLET_CHANGED`.
- **User administration** lets admins manage access. An admin can create auditor, technician or admin
  accounts, change roles, reset passwords, and block or unblock accounts; blocking is used instead of deleting,
  so history keeps the user's name. Admin accounts can't be changed or blocked, so admins can't lock each other
  out, and a role change only moves between auditor and technician.
- **Shuttle status** shows one shuttle's id, status and battery, read from the database.
- **The auditor dashboard** shows occupancy now and over the last 7 days. Each day's value is the number of
  pallets in stock at midnight, counted from load and unload times, so there is no separate history table;
  today's value is the live count. → [DESIGN.md §6](https://github.com/jayeshC01/warehouse-ui/blob/main/DESIGN.md#6-historical-chart-what-a-daily-value-means)

**Reliability**

- **Idempotency keys** stop a double click, or a retry after a lost response, from running an operation twice.
  The key is saved in the same transaction as the operation, so a second request with the same key waits for
  the first and then gets the first one's stored response back (`Idempotent-Replayed: true`). Requests are
  compared by a hash of the method, path and parsed body with sorted keys, so the same fields in another
  order count as the same request; the same key with different data gets `422 IDEMPOTENCY_KEY_REUSED`.
- **Row locks** stop two simultaneous requests on the same pallet or user from both succeeding.
  `SELECT … FOR UPDATE` makes the second request wait until the first commits, and it then sees the new state,
  for example `409 LOCATION_EMPTY` after a double unload.
- **Version checks on user changes** make sure that when two admins change the same user at once, one succeeds
  and the other safely fails. Each change sends the `version` its screen loaded; the row lock makes the second
  request wait until the first commits, and because the first raised the version, the second gets
  `409 USER_CHANGED` instead of overwriting it. → [DESIGN.md §8](https://github.com/jayeshC01/warehouse-ui/blob/main/DESIGN.md#8-failure-handling-and-concurrency)
- **One error format** lets the UI show every failure the same way. A global handler turns every exception
  into `{code, message, requestId}`, and internal details stay in the log.
- **Request tracing** links an error the user saw to its log lines. Every request gets an ID, which is
  returned in the `X-Request-Id` header and every error body and printed on every log line.
  → [Tracing a failure](#tracing-a-failure)
- **Access, audit and security logs** show what happened and who did it. There is one access line per
  request, an audit line for each login and change (written only after it commits), and a warning for each
  failed login or lockout. → [Logging](#logging)
- **Daily cleanup** keeps tables small. It deletes expired tokens, idempotency keys older than 24 hours and old
  failed-login records, either in the server or through `python manage.py daily_cleanup`.
- **The health check** tells hosts and the evaluator when the API is ready. `/health/` queries the database
  and answers `503` if it can't reach it.
- **Versioned migrations and a re-runnable seed** give the same schema everywhere and make setup safe to
  repeat. Hand-written SQL files run in order, and `seed_demo` creates or updates the demo accounts without
  ever duplicating them. → [Database](#database)
- **Tests and CI** catch regressions. 66 Django tests, including threaded concurrency tests, run on SQLite and
  PostgreSQL in GitHub Actions, together with a coverage minimum, lint and a dependency audit. → [Tests](#tests)

## First-time local setup

Needs Docker with Docker Compose.

**1. Clone**

```bash
git clone https://github.com/jayeshC01/warehouse-api.git
cd warehouse-api
```

**2. Create your `.env`**

```bash
cp .env.example .env
```

Edit `.env` and give each demo account its own disposable password (12–128 characters, no spaces). One way to
generate one: `python3 -c "import secrets; print(secrets.token_urlsafe(18))"`. `.env` is git-ignored; never
commit it.

**3. Start**

```bash
docker compose up --build
```

This creates the schema (`migrate`), adds the three demo accounts and 21 sample pallets with 7 days of history
(`seed_demo`), and serves the API with gunicorn on http://localhost:8000. The database is kept in a Docker
volume. Restarting is safe: nothing is duplicated and non-demo data is left alone.

**4. Check it works**

```bash
curl http://localhost:8000/health/
# {"status": "ok"}
```

Then start the UI: [warehouse-ui README](https://github.com/jayeshC01/warehouse-ui#run-locally).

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

## API endpoints

Logged-in requests send `Authorization: Token <token>` (from login; valid 1 hour). `401` = not logged in or
session ended; `403` = wrong role. Rules, validation and error codes: [DESIGN.md](https://github.com/jayeshC01/warehouse-ui/blob/main/DESIGN.md) §4–§8.

### Public

| Method | Path | Purpose |
|---|---|---|
| GET | `/health/` | Ready check; `503` if the database is unreachable |
| POST | `/api/auth/login/` | `{username, password}` → `{token, expiresAt, user}` |

### Any logged-in user

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/auth/me/` | Current user |
| POST | `/api/auth/logout/` | End this login |
| GET | `/api/locations/` | All 25 locations with their pallets |
| GET | `/api/locations/{code}/` | One location and its pallet |
| GET | `/api/shuttle/` | `{id, status, batteryPercent}` |

### Technician and admin

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/locations/{code}/load/` | `{palletNumber, barcode, productName, quantity}`; accepts `Idempotency-Key` |
| POST | `/api/locations/{code}/unload/` | `{palletId}` of the pallet the user saw; accepts `Idempotency-Key` |

### Auditor and admin

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/dashboard/` | Counts, 7-day `history`, last 10 loads/unloads |
| GET | `/api/pallets/?status=&search=&page=&size=` | Pallet history, newest first |

### Admin

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/users/?page=&size=` | Users, by name |
| POST | `/api/users/` | `{username, password, role}` (role `ADMIN`, `AUDITOR` or `TECHNICIAN`); accepts `Idempotency-Key` |
| PATCH | `/api/users/{id}/role/` | `{role, version}` |
| PUT | `/api/users/{id}/password/` | `{password, version}`; ends the user's sessions |
| POST | `/api/users/{id}/block/` | `{version}`; ends the user's sessions |
| POST | `/api/users/{id}/unblock/` | `{version}` |

Every error has the body `{code, message, requestId}`, e.g.
`{"code": "LOCATION_OCCUPIED", "message": "That location already holds a pallet. Choose a free location.", "requestId": "6f2d…"}`.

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

### Tracing a failure

The request ID links what the user saw to the log:

1. The UI shows the API's message and, under it, **"Reference: <request id>"** (the `requestId` of the
   error body; also in the `X-Request-Id` response header).
2. `grep <request id>` on the log returns every line of that request: the error handler line (status, error
   code, message), any audit or security line, and the access line (method, path, status, duration).
3. For a `500`, the error handler line is followed by the stack trace; the client only got the generic
   message and the reference.

Example: a stale-map unload (`Reference: 3f2a…` in the UI):

```
WARNING [3f2a...] warehouse.resources.error_handler - 409 PALLET_CHANGED: The pallet at that location has changed. Refresh the map and try again.
WARNING [3f2a...] warehouse.config.request_logging_filter - POST /api/locations/B2/unload/ -> 409 (5 ms)
```

| To find | Filter |
|---|---|
| Everything about one request | its request ID |
| Who did what (logins, logouts, loads, unloads, user changes) | `warehouse.audit` |
| Password guessing | `Failed login`; lockouts: `now locked` |
| Blocked users trying to log in | `Blocked user` |
| Rate-limited or locked requests | `429` (`RATE_LIMITED`, `LOGIN_LOCKED`) |
| Conflicts | `409` (and the code, e.g. `LOCATION_OCCUPIED`, `USER_CHANGED`) |
| Retries answered from the stored response | `Replayed the response`; key misuse: `reused for a different request` |
| Server or database errors | ` ERROR ` (`Unhandled exception`, `Database error`) |
| Daily cleanup | `warehouse.config.scheduler` |

Logging is configured in `LOGGING` in `config/settings.py`; during tests it is silenced below ERROR.

## HTTP hardening

- `Cache-Control: no-store` on every response (they carry tokens and stock data).
- Bodies over 64 KB → `413 PAYLOAD_TOO_LARGE`; a chunked body without `Content-Length` → `411 LENGTH_REQUIRED`.
- `page` is capped at 100,000, so a huge value gives `400`, not a database error.
- Rate limits are set by `THROTTLE_ANON_RATE` (default 120/min per IP) and `THROTTLE_USER_RATE` (100/min per
  user); the health check isn't limited. The per-IP limit is higher because many people, or the test suite,
  sign in from one IP, and password guessing is already stopped by the lockout.
- CORS allows only the configured UI origins and the headers `Authorization`, `Content-Type`,
  `Idempotency-Key`, `X-Request-Id`; the UI may read `X-Request-Id`, `Retry-After`, `Idempotent-Replayed`.
- Hosted (`DJANGO_ENV=production`): HTTPS redirect and HSTS, except `/` and `/health/`; the client IP is read
  from one trusted proxy only.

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

66 tests covering login and lockout, request rate limits, roles on every route, user administration,
version checks on every user change, load/unload rules, stale-map unloads, idempotent retries, the
dashboard history, seeding and the HTTP filters.

`test_concurrency` starts requests at the same moment on separate threads and database connections
(`TransactionTestCase` with a `threading.Barrier`): two admin sessions changing one user, three wrong passwords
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

### Recorded results

- Date: 1 December 2026; SQLite; `python manage.py test`.
- Result: **66 tests, all passed** (`Ran 66 tests … OK`), exit code 0.
- CI runs the same tests on SQLite and PostgreSQL 17 on every push.

## Known limitations

### Deployment

- **Cold start**: the free Render instance sleeps after about 15 minutes idle; the first request then
  takes 30–60 seconds.
- **Free-tier limits**: Render 750 instance hours a month; Neon 0.5 GB storage and pauses when idle
  (about 1 second to wake).
- **Availability**: kept online for 14 days after the deadline as far as the free plans allow; no paid
  upgrades.
- **Start-up work**: `start.sh` runs `migrate` and `seed_demo` on every start (both safe to repeat), and the
  daily cleanup runs at start-up because the free host sleeps.

### Application

- **Admin accounts can't be changed or blocked once created**, so a mistaken admin account stays until it is
  removed in the database.
- **Lockout is per username + IP**; guessing one account's password from many IPs is slowed only by the
  per-IP rate limit.
- **Fixed 1-hour sessions**, no idle timeout or refresh.
- **No password blocklist**; only length and no-whitespace rules.
- **Rate-limit and lockout counts live in the database**, not Redis; fine at this scale.
- **The users list** is sorted by name with no search.

## Attribution and pre-existing work

- **Libraries**: Django, Django REST Framework, django-cors-headers, dj-database-url; hosted only:
  psycopg and gunicorn. All open source, used as pip dependencies without modification.
- **AI assistance**: Claude Code was used throughout; see
  [AI_USAGE.md](https://github.com/jayeshC01/warehouse-ui/blob/main/AI_USAGE.md) in the UI repository.
- All application code, tests and documentation in this repository were written for this assessment.

## Documentation

- Design and decisions: [DESIGN.md](https://github.com/jayeshC01/warehouse-ui/blob/main/DESIGN.md)
- UI, Playwright tests and full local setup: [warehouse-ui README](https://github.com/jayeshC01/warehouse-ui#readme)
