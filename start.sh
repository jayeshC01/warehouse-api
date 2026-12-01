#!/bin/sh
# Hosted start (free hosts have no release step): migrate, seed demo accounts, then serve
set -e
python manage.py migrate --noinput
python manage.py seed_demo
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" --timeout 30 --graceful-timeout 20
