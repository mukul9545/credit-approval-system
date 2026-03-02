import os
import openpyxl
from celery import shared_task
from django.conf import settings


@shared_task
def ingest_customer_data():
    from .models import Customer
    from django.db import connection

    file_path = os.path.join(settings.BASE_DIR, 'data', 'customer_data.xlsx')
    if not os.path.exists(file_path):
        print(f"[Ingestion] customer_data.xlsx not found at {file_path}")
        return "File not found"

    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    created_count = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue

        # Columns: Customer ID, First Name, Last Name, Age, Phone Number, Monthly Salary, Approved Limit
        customer_id, first_name, last_name, age, phone_number, monthly_salary, approved_limit = row[:7]

        _, created = Customer.objects.update_or_create(
            customer_id=customer_id,
            defaults={
                'first_name': first_name or '',
                'last_name': last_name or '',
                'age': age or 0,
                'phone_number': phone_number or 0,
                'monthly_salary': monthly_salary or 0,
                'approved_limit': approved_limit or 0,
                'current_debt': 0,
            }
        )
        if created:
            created_count += 1

    # Reset sequence so new customers get IDs after the ingested ones
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT setval(
                pg_get_serial_sequence('customers', 'customer_id'),
                (SELECT MAX(customer_id) FROM customers)
            )
        """)

    print(f"[Ingestion] Customer ingestion complete. {created_count} new records created.")
    return f"Done: {created_count} customers created"