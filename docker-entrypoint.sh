#!/bin/sh
set -e

case "$1" in
  web)
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
    exec gunicorn videoflix.wsgi:application \
      --bind 0.0.0.0:8002 \
      --workers "${WEB_CONCURRENCY:-3}" \
      --threads 2 \
      --access-logfile -
    ;;
  worker)
    exec python manage.py rqworker default --with-scheduler
    ;;
  cron)
    exec python manage.py rqcron videoflix.cron
    ;;
  *)
    exec "$@"
    ;;
esac
