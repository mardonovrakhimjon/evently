#!/bin/sh
set -e

# Wait for database if postgres is used
if [ "$USE_SQLITE" != "True" ] && [ "$USE_SQLITE" != "true" ] && [ "$USE_SQLITE" != "1" ]; then
    echo "PostgreSQL bazasiga ulanish tekshirilmoqda (${DB_HOST:-db}:${DB_PORT:-5432})..."
    python - <<'END'
import os, sys, time, socket

host = os.getenv("DB_HOST", "db")
port = int(os.getenv("DB_PORT", "5432"))

start_time = time.time()
while True:
    try:
        with socket.create_connection((host, port), timeout=2):
            print(f"PostgreSQL ({host}:{port}) ga muvaffaqiyatli ulandi!")
            break
    except OSError:
        if time.time() - start_time > 60:
            print("PostgreSQL ga ulanishda timeout yuz berdi!", file=sys.stderr)
            sys.exit(1)
        print(f"Baza hali tayyor emas ({host}:{port}), 1 soniya kutilmoqda...")
        time.sleep(1)
END
fi

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    # Run migrations
    echo "Migratsiyalar qo'llanilmoqda..."
    python manage.py migrate --noinput

    # Collect static files
    echo "Statik fayllar to'planmoqda..."
    python manage.py collectstatic --noinput || true

    # Ensure initial admin user exists from .env
    python - <<'END'
import os, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.contrib.auth import get_user_model
User = get_user_model()
email = os.getenv("ADMIN_EMAIL")
password = os.getenv("ADMIN_PASSWORD")
if email and password and not User.objects.filter(email=email).exists():
    User.objects.create_superuser(email=email, password=password, first_name="Asosiy", last_name="Admin")
    print(f"Boshlang'ich admin yaratildi: {email}")
END
fi

echo "Tayyorgarlik yakunlandi. Asosiy jarayon ishga tushirilmoqda: $@"
exec "$@"
