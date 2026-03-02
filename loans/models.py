from django.db import models


class Loan(models.Model):
    loan_id = models.AutoField(primary_key=True)
    # String reference avoids circular import with customers app
    customer = models.ForeignKey(
        'customers.Customer',
        on_delete=models.CASCADE,
        related_name='loans'
    )
    loan_amount = models.DecimalField(max_digits=14, decimal_places=2)
    tenure = models.IntegerField(help_text="Tenure in months")
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2)
    monthly_repayment = models.DecimalField(max_digits=12, decimal_places=2)
    emis_paid_on_time = models.IntegerField(default=0)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'loans'

    def __str__(self):
        return f"Loan {self.loan_id} - Customer {self.customer_id}"

    @property
    def repayments_left(self):
        from django.utils import timezone
        today = timezone.now().date()
        if self.end_date and today >= self.end_date:
            return 0
        if self.start_date:
            months_passed = (today.year - self.start_date.year) * 12 + (today.month - self.start_date.month)
            return max(0, self.tenure - months_passed)
        return self.tenure