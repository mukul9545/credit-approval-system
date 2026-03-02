from django.utils import timezone


def calculate_emi(loan_amount: float, annual_interest_rate: float, tenure_months: int) -> float:
    """EMI using compound interest (reducing balance): P*r*(1+r)^n / ((1+r)^n - 1)"""
    if annual_interest_rate == 0:
        return round(loan_amount / tenure_months, 2)
    monthly_rate = annual_interest_rate / (12 * 100)
    emi = loan_amount * monthly_rate * ((1 + monthly_rate) ** tenure_months) / \
          (((1 + monthly_rate) ** tenure_months) - 1)
    return round(emi, 2)


def calculate_credit_score(customer) -> int:
    from .models import Loan

    loans = Loan.objects.filter(customer=customer)

    # If current debt exceeds approved limit, score = 0
    if customer.current_debt > customer.approved_limit:
        return 0

    total_loans = loans.count()
    if total_loans == 0:
        return 50  # neutral score for no history

    current_year = timezone.now().year

    # i. Past loans paid on time (40 pts)
    total_emis = sum(l.tenure for l in loans)
    total_paid_on_time = sum(l.emis_paid_on_time for l in loans)
    on_time_ratio = total_paid_on_time / total_emis if total_emis > 0 else 0
    on_time_score = on_time_ratio * 40

    # ii. Number of loans (20 pts)
    loan_count_score = max(0, 20 - (total_loans * 2))

    # iii. Loan activity in current year (20 pts)
    current_year_loans = loans.filter(start_date__year=current_year).count()
    activity_score = max(0, 20 - (current_year_loans * 5))

    # iv. Loan volume vs approved limit (20 pts)
    total_loan_volume = sum(float(l.loan_amount) for l in loans)
    approved_limit = float(customer.approved_limit)
    volume_score = max(0, 20 - (total_loan_volume / approved_limit * 10)) if approved_limit > 0 else 0

    return min(100, int(on_time_score + loan_count_score + activity_score + volume_score))


def check_loan_eligibility(customer, loan_amount: float, interest_rate: float, tenure: int):
    from .models import Loan

    credit_score = calculate_credit_score(customer)

    # Reject if current EMIs > 50% of monthly salary
    today = timezone.now().date()
    active_loans = Loan.objects.filter(customer=customer, end_date__gte=today)
    current_emi_sum = sum(float(l.monthly_repayment) for l in active_loans)

    if current_emi_sum > 0.5 * float(customer.monthly_salary):
        return {'approval': False, 'credit_score': credit_score,
                'corrected_interest_rate': interest_rate, 'monthly_installment': 0}

    # Determine minimum rate based on credit score
    if credit_score > 50:
        min_rate, approved = 0, True
    elif credit_score > 30:
        min_rate, approved = 12, True
    elif credit_score > 10:
        min_rate, approved = 16, True
    else:
        return {'approval': False, 'credit_score': credit_score,
                'corrected_interest_rate': interest_rate, 'monthly_installment': 0}

    corrected_rate = interest_rate if interest_rate >= min_rate else min_rate
    monthly_installment = calculate_emi(loan_amount, corrected_rate, tenure)

    return {'approval': approved, 'credit_score': credit_score,
            'corrected_interest_rate': corrected_rate, 'monthly_installment': monthly_installment}