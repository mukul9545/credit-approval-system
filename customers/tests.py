from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from .models import Customer


class RegisterCustomerTestCase(APITestCase):

    def test_register_customer_success(self):
        """Test successful customer registration"""
        data = {
            "first_name": "John",
            "last_name": "Doe",
            "age": 30,
            "monthly_income": 50000,
            "phone_number": 9876543210
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['name'], 'John Doe')
        self.assertEqual(response.data['age'], 30)
        self.assertEqual(response.data['monthly_income'], '50000.00')
        self.assertIn('customer_id', response.data)
        self.assertIn('approved_limit', response.data)

    def test_approved_limit_calculation(self):
        """approved_limit = 36 * monthly_income rounded to nearest lakh"""
        data = {
            "first_name": "Jane",
            "last_name": "Smith",
            "age": 25,
            "monthly_income": 50000,
            "phone_number": 9876543211
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # 36 * 50000 = 1800000 → already at lakh boundary
        self.assertEqual(int(response.data['approved_limit']), 1800000)

    def test_approved_limit_rounded_to_lakh(self):
        """Test rounding: 36 * 45000 = 1620000 → 1600000"""
        data = {
            "first_name": "Alice",
            "last_name": "Brown",
            "age": 28,
            "monthly_income": 45000,
            "phone_number": 9876543212
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # 36 * 45000 = 1620000 → rounds to 1600000
        self.assertEqual(int(response.data['approved_limit']), 1600000)

    def test_register_missing_fields(self):
        """Test registration with missing required fields"""
        data = {
            "first_name": "John",
            "last_name": "Doe"
            # missing age, monthly_income, phone_number
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_invalid_data_types(self):
        """Test registration with wrong data types"""
        data = {
            "first_name": "John",
            "last_name": "Doe",
            "age": "not_a_number",
            "monthly_income": 50000,
            "phone_number": 9876543210
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_customer_saved_to_db(self):
        """Test customer is actually saved to database"""
        data = {
            "first_name": "Bob",
            "last_name": "Wilson",
            "age": 35,
            "monthly_income": 80000,
            "phone_number": 9876543213
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        customer_id = response.data['customer_id']
        self.assertTrue(Customer.objects.filter(customer_id=customer_id).exists())

    def test_register_response_fields(self):
        """Test all required fields are present in response"""
        data = {
            "first_name": "Test",
            "last_name": "User",
            "age": 40,
            "monthly_income": 60000,
            "phone_number": 9876543214
        }
        response = self.client.post('/register', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        required_fields = ['customer_id', 'name', 'age', 'monthly_income', 'approved_limit', 'phone_number']
        for field in required_fields:
            self.assertIn(field, response.data)