# Dynamic Retail Pricing

A retail web application with dynamic pricing, flash sales and customer segments.
Built with Flask (Python) and PostgreSQL.

## Setup

1. Install PostgreSQL and pgAdmin 4.
2. Create a role `retail_app` and a database `retail_pricing` (see the setup notes).
3. Create a virtual environment and install packages:

       py -m venv venv
       venv\Scripts\activate
       python -m pip install -r requirements.txt

4. Copy `.env.example` to `.env` and set `DB_PASSWORD` and `SECRET_KEY`.
5. Run `sql/01_schema.sql`, then the logic and seed scripts in pgAdmin:
   - `sql/02_logic.sql` (triggers, procedures, views, indexes)
   - `python seed/seed_data.py` (sample data)
6. Start the app:

       python run.py

   Open http://127.0.0.1:5000/login

## Test accounts (password: password123)

- Admin: admin@retail.pk
- Customer: customer1@example.com

## Tests

    python -m pytest -q tests/test_pricing.py

## Main features

- Customer: product search, product detail, cart, checkout with coupons, order history
- Admin: dashboard, products and categories, pricing rules, coupons, flash sales,
  order status updates, customer segments (RFM), price what-if simulator
- Database: 15 tables, triggers (price floor guard, stock price rule, price history),
  stored procedures (flash sale, aging markdown), views, indexes, transactions