#!/usr/bin/env sh
# Container entrypoint: prepare the app, then hand off to gunicorn (PID 1 via exec).
# Runs under DJANGO_ENV=prod, so config.settings loads config/settings/prod.py.
set -e

# Apply database migrations.
python manage.py migrate --noinput

# Collect static assets (incl. the compiled assets/dist/app.css) for WhiteNoise.
python manage.py collectstatic --noinput

# Bind to the platform-provided PORT (Fly/Render/etc.), defaulting to 8000.
: "${PORT:=8000}"

# exec so gunicorn becomes PID 1 and receives container signals directly.
exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT}" \
    --workers "${WEB_CONCURRENCY:-3}" \
    --access-logfile - \
    --error-logfile -
