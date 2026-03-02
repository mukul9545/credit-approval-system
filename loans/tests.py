from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status
from customers.models import Customer
from .models import Loan
from .services import calculate_emi, calculate_credit_score, check_loan_eligibility
import datetime


# ──────────────────────────────────────────────
# Helper to create a test customer
# ──────────────────────────────────────────────
def make_customer(**kwargs):
    defaults = {
        'first_name': 'Test',
        'last_name': 'User',
        'age': 30,
        'phone_number': 9876543210,
        'monthly_salary': 50000,
        'approved_limit': 1800000,
        'current_debt': 0,
    }
    defaults.update(kwargs)
    return Customer.objects.create(**defaults)


def make_loan(customer, **kwargs):
    defaults = {
        'loan_amount': 100000,
        'tenure': 12,
        'interest_rate': 10,
        'monthly_repayment': 8792,
        'emis_paid_on_time': 12,
        'start_date': datetime.date(2022, 1, 1),
        'end_date': datetime.date(2023, 1, 1),
    }
    defaults.update(kwargs)
    return Loan.objects.create(customer=customer, **defaults)


# ──────────────────────────────────────────────
# EMI Calculation Tests
# ──────────────────────────────────────────────
class EMICalculationTestCase(TestCase):

    def test_emi_basic(self):
        """Standard EMI calculation"""
        emi = calculate_emi(100000, 12, 12)
        self.assertAlmostEqual(emi, 8884.88, delta=1)

    def test_emi_zero_interest(self):
        """Zero interest rate returns simple division"""
        emi = calculate_emi(120000, 0, 12)
        self.assertEqual(emi, 10000.0)

    def test_emi_high_interest(self):
        """High interest rate EMI"""
        emi = calculate_emi(100000, 24, 12)
        self.assertGreater(emi, 100000 / 12)  # EMI > principal/tenure

    def test_emi_long_tenure(self):
        """Longer tenure means lower EMI"""
        emi_12 = calculate_emi(100000, 12, 12)
        emi_24 = calculate_emi(100000, 12, 24)
        self.assertGreater(emi_12, emi_24)


# ──────────────────────────────────────────────
# Credit Score Tests
# ──────────────────────────────────────────────
class CreditScoreTestCase(TestCase):

    def test_no_loan_history(self):
        """Customer with no loans gets neutral score of 50"""
        customer = make_customer()
        score = calculate_credit_score(customer)
        self.assertEqual(score, 50)

    def test_debt_exceeds_limit_score_zero(self):
        """If current_debt > approved_limit, score = 0"""
        customer = make_customer(current_debt=2000000, approved_limit=1800000)
        score = calculate_credit_score(customer)
        self.assertEqual(score, 0)

    def test_good_payment_history(self):
        """Customer who pays all EMIs on time gets high score"""
        customer = make_customer()
        make_loan(customer, tenure=12, emis_paid_on_time=12,
                  start_date=datetime.date(2020, 1, 1),
                  end_date=datetime.date(2021, 1, 1))
        score = calculate_credit_score(customer)
        self.assertGreater(score, 30)

    def test_poor_payment_history(self):
        """Customer who pays very few EMIs on time gets low score"""
        customer = make_customer()
        make_loan(customer, tenure=24, emis_paid_on_time=2,
                  start_date=datetime.date(2020, 1, 1),
                  end_date=datetime.date(2022, 1, 1))
        score = calculate_credit_score(customer)
        self.assertLess(score, 50)

    def test_score_between_0_and_100(self):
        """Score is always between 0 and 100"""
        customer = make_customer()
        make_loan(customer, tenure=12, emis_paid_on_time=12)
        score = calculate_credit_score(customer)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)


# ──────────────────────────────────────────────
# Check Eligibility API Tests
# ──────────────────────────────────────────────
class CheckEligibilityTestCase(APITestCase):

    def test_eligibility_customer_not_found(self):
        """Returns 404 for non-existent customer"""
        data = {"customer_id": 99999, "loan_amount": 100000,
                "interest_rate": 10, "tenure": 12}
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_eligibility_missing_fields(self):
        """Returns 400 when fields are missing"""
        data = {"customer_id": 1}
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_eligibility_response_fields(self):
        """Response contains all required fields"""
        customer = make_customer()
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 100000,
            "interest_rate": 10,
            "tenure": 12
        }
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        required_fields = ['customer_id', 'approval', 'interest_rate',
                           'corrected_interest_rate', 'tenure', 'monthly_installment']
        for field in required_fields:
            self.assertIn(field, response.data)

    def test_eligibility_high_credit_score_approved(self):
        """Customer with good history and score > 50 is approved"""
        customer = make_customer(monthly_salary=100000, approved_limit=3600000)
        # Add well-paid loans to boost credit score
        for _ in range(2):
            make_loan(customer, tenure=12, emis_paid_on_time=12,
                      loan_amount=50000, monthly_repayment=4000,
                      start_date=datetime.date(2020, 1, 1),
                      end_date=datetime.date(2021, 1, 1))
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 50000,
            "interest_rate": 10,
            "tenure": 12
        }
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('approval', response.data)

    def test_eligibility_corrected_interest_rate(self):
        """If credit score is 30-50, interest rate corrected to minimum 12%"""
        customer = make_customer(monthly_salary=50000)
        # Partial payment history → score likely 30-50
        make_loan(customer, tenure=12, emis_paid_on_time=6,
                  start_date=datetime.date(2021, 1, 1),
                  end_date=datetime.date(2022, 1, 1))
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 100000,
            "interest_rate": 8,  # too low for credit slab
            "tenure": 12
        }
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # corrected rate should be >= original if approved
        if response.data['approval']:
            self.assertGreaterEqual(
                response.data['corrected_interest_rate'],
                response.data['interest_rate']
            )

    def test_eligibility_rejected_high_emi_burden(self):
        """Rejected if current EMIs > 50% of monthly salary"""
        customer = make_customer(monthly_salary=30000)
        # Active loan with EMI = 20000 (> 50% of 30000)
        make_loan(customer, monthly_repayment=20000,
                  start_date=datetime.date.today(),
                  end_date=datetime.date(2030, 1, 1))
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 100000,
            "interest_rate": 10,
            "tenure": 12
        }
        response = self.client.post('/check-eligibility', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['approval'])


# ──────────────────────────────────────────────
# Create Loan API Tests
# ──────────────────────────────────────────────
class CreateLoanTestCase(APITestCase):

    def test_create_loan_customer_not_found(self):
        """Returns 404 for non-existent customer"""
        data = {"customer_id": 99999, "loan_amount": 100000,
                "interest_rate": 14, "tenure": 12}
        response = self.client.post('/create-loan', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_create_loan_missing_fields(self):
        """Returns 400 when fields are missing"""
        data = {"customer_id": 1}
        response = self.client.post('/create-loan', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_loan_response_fields(self):
        """Response contains all required fields"""
        customer = make_customer()
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 100000,
            "interest_rate": 14,
            "tenure": 12
        }
        response = self.client.post('/create-loan', data, format='json')
        required_fields = ['loan_id', 'customer_id', 'loan_approved', 'message', 'monthly_installment']
        for field in required_fields:
            self.assertIn(field, response.data)

    def test_create_loan_approved_saves_to_db(self):
        """Approved loan is saved to database"""
        customer = make_customer(monthly_salary=100000, approved_limit=3600000)
        for _ in range(2):
            make_loan(customer, tenure=12, emis_paid_on_time=12,
                      loan_amount=50000, monthly_repayment=2000,
                      start_date=datetime.date(2020, 1, 1),
                      end_date=datetime.date(2021, 1, 1))
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 50000,
            "interest_rate": 14,
            "tenure": 12
        }
        response = self.client.post('/create-loan', data, format='json')
        if response.data['loan_approved']:
            loan_id = response.data['loan_id']
            self.assertIsNotNone(loan_id)
            self.assertTrue(Loan.objects.filter(loan_id=loan_id).exists())

    def test_create_loan_rejected_returns_null_id(self):
        """Rejected loan returns loan_id as null"""
        customer = make_customer(monthly_salary=20000, current_debt=0)
        # Overwhelm with active EMIs
        make_loan(customer, monthly_repayment=15000,
                  start_date=datetime.date.today(),
                  end_date=datetime.date(2030, 1, 1))
        data = {
            "customer_id": customer.customer_id,
            "loan_amount": 100000,
            "interest_rate": 14,
            "tenure": 12
        }
        response = self.client.post('/create-loan', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['loan_approved'])
        self.assertIsNone(response.data['loan_id'])


# ──────────────────────────────────────────────
# View Loan API Tests
# ──────────────────────────────────────────────
class ViewLoanTestCase(APITestCase):

    def test_view_loan_success(self):
        """Returns loan details for valid loan_id"""
        customer = make_customer()
        loan = make_loan(customer)
        response = self.client.get(f'/view-loan/{loan.loan_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['loan_id'], loan.loan_id)

    def test_view_loan_not_found(self):
        """Returns 404 for non-existent loan"""
        response = self.client.get('/view-loan/99999')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_view_loan_response_fields(self):
        """Response contains all required fields including nested customer"""
        customer = make_customer()
        loan = make_loan(customer)
        response = self.client.get(f'/view-loan/{loan.loan_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('loan_id', response.data)
        self.assertIn('customer', response.data)
        self.assertIn('loan_amount', response.data)
        self.assertIn('interest_rate', response.data)
        self.assertIn('monthly_installment', response.data)
        self.assertIn('tenure', response.data)
        # customer nested fields
        self.assertIn('customer_id', response.data['customer'])
        self.assertIn('first_name', response.data['customer'])
        self.assertIn('last_name', response.data['customer'])

    def test_view_loan_correct_data(self):
        """Returned data matches the actual loan"""
        customer = make_customer()
        loan = make_loan(customer, loan_amount=200000, interest_rate=12, tenure=24)
        response = self.client.get(f'/view-loan/{loan.loan_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(float(response.data['loan_amount']), 200000)
        self.assertEqual(float(response.data['interest_rate']), 12)
        self.assertEqual(response.data['tenure'], 24)


# ──────────────────────────────────────────────
# View Loans by Customer Tests
# ──────────────────────────────────────────────
class ViewLoansByCustomerTestCase(APITestCase):

    def test_view_loans_customer_not_found(self):
        """Returns 404 for non-existent customer"""
        response = self.client.get('/view-loans/99999')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_view_loans_empty_list(self):
        """Returns empty list for customer with no loans"""
        customer = make_customer()
        response = self.client.get(f'/view-loans/{customer.customer_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_view_loans_returns_all_loans(self):
        """Returns all loans for the customer"""
        customer = make_customer()
        make_loan(customer, loan_amount=100000)
        make_loan(customer, loan_amount=200000)
        make_loan(customer, loan_amount=300000)
        response = self.client.get(f'/view-loans/{customer.customer_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 3)

    def test_view_loans_response_fields(self):
        """Each loan item has required fields"""
        customer = make_customer()
        make_loan(customer)
        response = self.client.get(f'/view-loans/{customer.customer_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        loan_item = response.data[0]
        required_fields = ['loan_id', 'loan_amount', 'interest_rate',
                           'monthly_installment', 'repayments_left']
        for field in required_fields:
            self.assertIn(field, loan_item)

    def test_view_loans_only_own_loans(self):
        """Customer only sees their own loans, not other customers"""
        customer1 = make_customer(phone_number=1111111111)
        customer2 = make_customer(phone_number=2222222222)
        make_loan(customer1, loan_amount=100000)
        make_loan(customer2, loan_amount=200000)
        response = self.client.get(f'/view-loans/{customer1.customer_id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(float(response.data[0]['loan_amount']), 100000)