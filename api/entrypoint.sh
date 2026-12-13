#!/bin/sh
set -e

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Collecting static files..."
python manage.py collectstatic --noinput --clear >/dev/null

echo "Ensuring demo accounts exist..."
python manage.py ensure_demo_users

exec "$@"
