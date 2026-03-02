#!/bin/bash
set -e

echo "Waiting for postgres..."
while ! python -c "import psycopg2; psycopg2.connect(host='$DB_HOST', dbname='$DB_NAME', user='$DB_USER', password='$DB_PASSWORD')" 2>/dev/null; do
    sleep 1
done
echo "PostgreSQL started"

if [ "$SERVICE_NAME" = "web" ]; then
    echo "Running migrations..."
    python manage.py makemigrations customers loans
    python manage.py migrate

    echo "Step 1: Ingesting customer data..."
    python -c "
import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'credit_system.settings')
django.setup()
from customers.tasks import ingest_customer_data
ingest_customer_data()
"

    echo "Step 2: Ingesting loan data..."
    python -c "
import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'credit_system.settings')
django.setup()
from loans.tasks import ingest_loan_data
ingest_loan_data()
"

    echo "All data ingested. Starting server..."
    exec python manage.py runserver 0.0.0.0:8000
else
    exec celery -A credit_system worker --loglevel=info
fi