import os
import openpyxl
from celery import shared_task
from django.conf import settings


@shared_task
def ingest_loan_data():
    from customers.models import Customer
    from .models import Loan
    from django.db import connection

    file_path = os.path.join(settings.BASE_DIR, 'data', 'loan_data.xlsx')
    if not os.path.exists(file_path):
        print(f"[Ingestion] loan_data.xlsx not found at {file_path}")
        return "File not found"

    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    created_count = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue

        # Columns: Customer, Loan ID, Loan Amount, Tenure, Interest Rate,
        #          Monthly Payment, EMIs Paid on Time, Date of Approval, End Date
        customer_id, loan_id, loan_amount, tenure, interest_rate, \
            monthly_repayment, emis_paid_on_time, start_date, end_date = row[:9]

        try:
            customer = Customer.objects.get(customer_id=customer_id)
        except Customer.DoesNotExist:
            print(f"[Ingestion] Customer {customer_id} not found, skipping loan {loan_id}")
            continue

        _, created = Loan.objects.update_or_create(
            loan_id=loan_id,
            defaults={
                'customer': customer,
                'loan_amount': loan_amount or 0,
                'tenure': tenure or 0,
                'interest_rate': interest_rate or 0,
                'monthly_repayment': monthly_repayment or 0,
                'emis_paid_on_time': emis_paid_on_time or 0,
                'start_date': start_date,
                'end_date': end_date,
            }
        )
        if created:
            created_count += 1

    # Reset sequence so new loans get IDs after the ingested ones
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT setval(
                pg_get_serial_sequence('loans', 'loan_id'),
                (SELECT MAX(loan_id) FROM loans)
            )
        """)

    print(f"[Ingestion] Loan ingestion complete. {created_count} new records created.")
    return f"Done: {created_count} loans created"