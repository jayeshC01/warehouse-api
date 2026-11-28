# warehouse-api

Django REST Framework API for the warehouse management system.

Supported Python: 3.11 to 3.14.

## Start locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:8000 --noreload
```

Check it is up: `curl http://127.0.0.1:8000/health/` returns `{"status": "ok"}`.

Set `SQLITE_PATH` to choose the SQLite file (default `./db.sqlite3`). See `.env.example` for all variables.
