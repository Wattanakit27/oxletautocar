# Oxlet Auto — Car Tracking (Django)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# system deps สำหรับ psycopg2-binary / Pillow
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# รวม static (whitenoise)
RUN python manage.py collectstatic --noinput || true

EXPOSE 8000

# entrypoint: migrate แล้วค่อยรัน gunicorn
CMD sh -c "python manage.py migrate --noinput && \
    gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3"
