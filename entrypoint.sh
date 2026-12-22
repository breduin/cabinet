#!/bin/sh
set -e

# Если передана команда (docker compose run web python manage.py test и т.п.),
# выполняем только её — без миграций и запуска сервера.
if [ "$#" -gt 0 ]; then
    exec "$@"
fi

echo "==> Применяю миграции..."
python manage.py migrate --noinput

if [ "${LOAD_DEMO_DATA:-1}" = "1" ]; then
    echo "==> Загружаю демо-данные (идемпотентно)..."
    python manage.py load_demo
fi

echo "==> Собираю статику..."
python manage.py collectstatic --noinput --clear

BIND_PORT="${PORT:-${APP_PORT:-8000}}"

if [ "${DJANGO_DEBUG:-0}" = "1" ]; then
    echo "==> Запуск Django dev-сервера на 0.0.0.0:${BIND_PORT}"
    exec python manage.py runserver "0.0.0.0:${BIND_PORT}"
else
    echo "==> Запуск Gunicorn на 0.0.0.0:${BIND_PORT}"
    exec gunicorn config.wsgi:application \
        --bind "0.0.0.0:${BIND_PORT}" \
        --workers "${GUNICORN_WORKERS:-2}" \
        --access-logfile - \
        --error-logfile -
fi
