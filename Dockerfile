FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY . .

# Run as an unprivileged user; /data holds the SQLite file when one is used
RUN useradd --system --uid 1000 app && mkdir -p /data && chown app /data
USER app

EXPOSE 8000
# Migrations are a separate release step: `python manage.py migrate` before starting new instances
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --timeout 30 --graceful-timeout 20"]
