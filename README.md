# 🏦 Credit Approval System

A production-ready REST API for credit approval built with **Django**, **Celery**, **PostgreSQL**, and **Docker**. The system evaluates loan eligibility based on customer credit scores derived from historical loan data.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Setup & Installation](#setup--installation)
- [API Endpoints](#api-endpoints)
- [Credit Score Logic](#credit-score-logic)
- [EMI Calculation](#emi-calculation)
- [Running Tests](#running-tests)
- [Docker Services](#docker-services)

---

## Overview

The Credit Approval System allows:

- Registering new customers with auto-calculated credit limits
- Checking loan eligibility based on a dynamic credit score
- Creating loans with corrected interest rates based on credit slabs
- Viewing loan details and customer loan history

Customer and loan data is ingested automatically from Excel files on startup using Celery background workers.

---

## Tech Stack

| Technology              | Purpose                    |
| ----------------------- | -------------------------- |
| Django 4.2              | Web framework              |
| Django REST Framework   | API layer                  |
| PostgreSQL 15           | Primary database           |
| Celery 5.3              | Background task processing |
| Redis 7                 | Message broker for Celery  |
| Docker + Docker Compose | Containerization           |
| openpyxl                | Excel file ingestion       |

---

## Project Structure

```
credit-approval-system/
│
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh              # Startup: migrate → ingest data → run server
├── requirements.txt
├── manage.py
│
├── data/                      # Place Excel files here
│   ├── customer_data.xlsx
│   └── loan_data.xlsx
│
├── credit_system/             # Django project config
│   ├── settings.py
│   ├── urls.py
│   └── celery.py
│
├── customers/                 # Customer app
│   ├── models.py              # Customer model
│   ├── views.py               # POST /register
│   ├── serializers.py
│   ├── tasks.py               # Celery: ingest customer_data.xlsx
│   └── tests.py
│
└── loans/                     # Loans app
    ├── models.py              # Loan model
    ├── views.py               # All loan endpoints
    ├── services.py            # Credit score + EMI logic
    ├── serializers.py
    ├── tasks.py               # Celery: ingest loan_data.xlsx
    └── tests.py
```

---

## Setup & Installation

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop) installed and running
- Git

### Steps

**1. Clone the repository**

```bash
git clone https://github.com/yourusername/credit-approval-system.git
cd credit-approval-system
```

**2. Add your Excel data files**

Place both files inside the `data/` folder:

```
data/
├── customer_data.xlsx
└── loan_data.xlsx
```

**3. Start the application**

```bash
docker-compose up --build
```

This single command will:

- Start PostgreSQL and Redis
- Run Django database migrations
- Ingest customer and loan data from Excel files
- Start the API server on `http://localhost:8000`
- Start the Celery worker

**4. Verify it's running**

Open `http://localhost:8000` — you should see the Django URL listing.

### Useful Commands

```bash
# Start (after first build)
docker-compose up

# Stop everything
docker-compose down

# Stop and wipe database
docker-compose down -v

# View logs
docker-compose logs web
docker-compose logs celery
```

---

## API Endpoints

### `POST /register`

Register a new customer. Approved limit is auto-calculated as `36 × monthly_income` rounded to nearest lakh.

**Request:**

```json
{
  "first_name": "John",
  "last_name": "Doe",
  "age": 30,
  "monthly_income": 50000,
  "phone_number": 9876543210
}
```

**Response:** `201 Created`

```json
{
  "customer_id": 301,
  "name": "John Doe",
  "age": 30,
  "monthly_income": "50000.00",
  "approved_limit": 1800000,
  "phone_number": 9876543210
}
```

---

### `POST /check-eligibility`

Check if a customer is eligible for a loan based on their credit score.

**Request:**

```json
{
  "customer_id": 1,
  "loan_amount": 100000,
  "interest_rate": 10,
  "tenure": 12
}
```

**Response:** `200 OK`

```json
{
  "customer_id": 1,
  "approval": true,
  "interest_rate": 10,
  "corrected_interest_rate": 16,
  "tenure": 12,
  "monthly_installment": 9137.45
}
```

---

### `POST /create-loan`

Create a loan if the customer is eligible.

**Request:**

```json
{
  "customer_id": 1,
  "loan_amount": 100000,
  "interest_rate": 14,
  "tenure": 24
}
```

**Response (Approved):** `201 Created`

```json
{
  "loan_id": 10001,
  "customer_id": 1,
  "loan_approved": true,
  "message": "Loan approved successfully.",
  "monthly_installment": 4805.31
}
```

**Response (Rejected):** `200 OK`

```json
{
  "loan_id": null,
  "customer_id": 1,
  "loan_approved": false,
  "message": "Loan not approved due to low credit score or high EMI burden.",
  "monthly_installment": 0
}
```

---

### `GET /view-loan/<loan_id>`

View details of a specific loan including customer info.

**Response:** `200 OK`

```json
{
  "loan_id": 5930,
  "customer": {
    "customer_id": 14,
    "first_name": "Aaron",
    "last_name": "Garcia",
    "phone_number": 9629317944,
    "age": 63
  },
  "loan_amount": "900000.00",
  "interest_rate": "8.20",
  "monthly_installment": "15344.00",
  "tenure": 129
}
```

---

### `GET /view-loans/<customer_id>`

View all loans for a specific customer.

**Response:** `200 OK`

```json
[
  {
    "loan_id": 5930,
    "loan_amount": "900000.00",
    "interest_rate": "8.20",
    "monthly_installment": "15344.00",
    "repayments_left": 0
  }
]
```

---

## Credit Score Logic

Credit score is calculated out of **100** based on the following components:

| Component                     | Weight | Description                         |
| ----------------------------- | ------ | ----------------------------------- |
| Past loans paid on time       | 40 pts | Ratio of EMIs paid on time          |
| Number of loans taken         | 20 pts | Fewer loans = higher score          |
| Loan activity in current year | 20 pts | Less recent activity = higher score |
| Loan volume vs approved limit | 20 pts | Lower volume ratio = higher score   |

### Approval Rules

| Credit Score                  | Decision                            |
| ----------------------------- | ----------------------------------- |
| > 50                          | ✅ Approve loan                     |
| 30 – 50                       | ✅ Approve with interest rate > 12% |
| 10 – 30                       | ✅ Approve with interest rate > 16% |
| < 10                          | ❌ Reject                           |
| Current EMIs > 50% of salary  | ❌ Reject                           |
| Current debt > approved limit | ❌ Score = 0                        |

> If the requested interest rate is below the minimum for the credit slab, the `corrected_interest_rate` in the response will reflect the minimum allowed rate.

---

## EMI Calculation

Uses the **compound interest reducing balance** formula:

```
EMI = P × r × (1 + r)^n / ((1 + r)^n - 1)
```

Where:

- `P` = Principal loan amount
- `r` = Monthly interest rate (annual rate / 1200)
- `n` = Tenure in months

---

## Running Tests

```bash
# Run all tests
docker-compose exec web python manage.py test --verbosity=2

# Run only customer tests
docker-compose exec web python manage.py test customers

# Run only loan tests
docker-compose exec web python manage.py test loans
```

**Test Coverage — 25 test cases:**

| Module                 | Tests   |
| ---------------------- | ------- |
| Customer Registration  | 7 tests |
| EMI Calculation        | 4 tests |
| Credit Score Logic     | 5 tests |
| Check Eligibility API  | 6 tests |
| Create Loan API        | 4 tests |
| View Loan API          | 4 tests |
| View Loans by Customer | 5 tests |

---

## Docker Services

| Service  | Description            | Port |
| -------- | ---------------------- | ---- |
| `web`    | Django API server      | 8000 |
| `db`     | PostgreSQL database    | 5432 |
| `redis`  | Redis message broker   | 6379 |
| `celery` | Background task worker | —    |

---

## Data Ingestion

On startup, the system automatically ingests data from:

- `data/customer_data.xlsx` — customer records (300 customers)
- `data/loan_data.xlsx` — historical loan records

Ingestion runs **sequentially** — customers first, then loans — to maintain referential integrity. PostgreSQL sequences are reset after ingestion so new records don't conflict with existing IDs.

Mukul Yadav
mukul.yadav.9545@gmail.com
