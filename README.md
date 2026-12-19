<p align="center">
  <img src="docs/banner.svg" alt="White-Label Store Banner" width="100%" />
</p>

<h1 align="center">White-Label Store — Django E-Commerce Platform</h1>

<p align="center">
  One codebase, one branded online store per vendor. Built with <strong>Django 5.2</strong>, featuring a customizable owner dashboard, size-based inventory, transactional orders, coupons, verified reviews, and <strong>Razorpay</strong> online payments — shipping with the <strong>AURA</strong> demo catalogue.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" />
  <img src="https://img.shields.io/badge/Django-5.2.7-092E20?logo=django&logoColor=white" alt="Django 5.2.7" />
  <img src="https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Pillow-11.x-3b82f6" alt="Pillow" />
  <img src="https://img.shields.io/badge/Payments-Razorpay-02042B?logo=razorpay&logoColor=white" alt="Razorpay" />
</p>

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement & Solution](#problem-statement--solution)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Installation & Setup](#installation--setup)
- [Running Locally](#running-locally)
- [Razorpay & Environment Configuration](#razorpay--environment-configuration)
- [Project Structure](#project-structure)
- [Deployment & Additional Docs](#deployment--additional-docs)
- [Future Improvements](#future-improvements)
- [Contributing](#contributing)
- [License](#license)

---

## Project Overview

**White-Label Store** gives each independent shop owner their own customizable online storefront — complete with their store name, logo, brand colors, products, pricing, policy pages, and customers — without code changes. Every setting is controlled directly from the built-in owner dashboard (`/admin-panel/`), and the repo ships with an optional **AURA** demo catalogue (`seed_data.py`).

---

## Problem Statement & Solution

| Problem | Proposed Solution |
| --- | --- |
| Independent vendors often depend on crowded marketplaces with little control over branding, pricing, or customer ownership. | Deliver a reusable, self-hosted Django e-commerce codebase where any vendor can configure branding, policies, inventory, coupons, and payments straight from `/admin-panel/`. |

---

## Key Features

Verified from `README.md`, `apps/`, `config/urls.py`, and `.env.example`:

- **No-Code Vendor Branding (`/admin-panel/`)** — Store name, tagline, logo, dynamic brand colors, announcement bar, contact info, WhatsApp widget, address, GSTIN, social links, delivery fee, free-delivery threshold, gift wrap, Cash on Delivery toggle, return window, and policy pages (shipping, returns/refunds, privacy, terms, contact).
- **Rich Product Catalogue (`apps/products`)** — Categories & sub-categories, SKU, price & optional MRP, color, material, highlights, multiple photos, size charts, per-size stock variants, and featured flags.
- **Session Shopping Bag (`apps/cart`)** — Stores product IDs and quantities while reading authoritative prices directly from the database.
- **Transactional Orders & Coupons (`apps/orders`)** — Atomic stock checks and decrements during order placement; percentage or flat discount coupons with min-order, cap, expiry, and usage limits; cancelling an order restores stock automatically.
- **Razorpay Online Payments** — Creates Razorpay orders, verifies HMAC-SHA256 signatures server-side, supports retries from *Your orders → Pay now*, handles webhook confirmation (`/payments/razorpay/webhook/`), and includes `expire_unpaid_orders` management command (30-minute expiry).
- **Verified Buyer Reviews** — Owner can approve or hide reviews; only real buyers can submit them.
- **Home Banners & Newsletter** — Manage hero slides and export newsletter subscribers as CSV.
- **Optional Google Sign-In & SMTP Email** — Gracefully enabled when keys are configured in `.env`.
- **Automated Test Suite** — Run via `python manage.py test`.

---

## Technology Stack

Verified from `requirements.txt`, `config/`, and `apps/`:

- **Backend:** Python 3.x, Django `5.2.7`
- **Image Processing:** Pillow `>=11.0.0,<12`
- **Database:** SQLite (local/demo default; ready for PostgreSQL/MySQL in production)
- **Payments:** Razorpay Checkout + HMAC-SHA256 signature & webhook verification
- **Templates & Styling:** Django HTML templates + dynamic CSS brand color injection (`templates/partials/brand_colors.html`)

---

## How It Works

1. **Store Settings** inject brand colors, logo, contact info, and policies dynamically across the storefront templates.
2. Customers browse products, manage their session cart (`apps/cart`), optionally apply coupons, and place orders at checkout.
3. During checkout, `apps/orders` verifies and reserves stock inside a single database transaction using DB-authoritative pricing.
4. For online orders, Razorpay collects payment and the backend verifies the HMAC-SHA256 signature (or webhook event) before marking the order **Paid** and sending confirmation email.
5. Unpaid online orders expire after 30 minutes via `python manage.py expire_unpaid_orders`, returning reserved stock automatically.

---

## Architecture

```mermaid
flowchart LR
    C[Customer] --> SF[apps/storefront]
    C --> CART[apps/cart - Session Bag]
    C --> PROD[apps/products]
    SF & CART --> ORD[apps/orders - Transactional]
    ORD --> RZP[Razorpay API & Webhook]
    ORD --> DB[(Database: SQLite / Postgres)]
    O[Store Owner] --> ADM[apps/admin_dashboard]
    ADM --> DB
    ADM -->|Dynamic Brand Settings| SF
```

---

## Installation & Setup

**Prerequisites:** Python 3.10+ recommended.

### Option A — Windows One-Click Start

Double-click **`START_STORE.bat`**. On first run, it automatically creates a virtual environment, installs dependencies, generates `.env` with a random `SECRET_KEY`, runs migrations, prompts for a store-owner superuser, optionally seeds the AURA demo catalogue, and starts the server.

### Option B — Manual Setup (macOS / Linux / Windows)

```bash
git clone https://github.com/anushka10-18/Whitelabel-Ecommerce.git
cd Whitelabel-Ecommerce

python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

pip install -r requirements.txt
python setup_env.py
python manage.py migrate
python manage.py createsuperuser
python seed_data.py           # Optional AURA demo catalogue
```

---

## Running Locally

```bash
python manage.py runserver
```

- **Storefront:** `http://127.0.0.1:8000/`
- **Owner Dashboard:** `http://127.0.0.1:8000/admin-panel/`
- **Django Admin:** `http://127.0.0.1:8000/admin/`
- **Run Tests:** `python manage.py test`
- **Expire Unpaid Orders:** `python manage.py expire_unpaid_orders`

---

## Razorpay & Environment Configuration

Copy `.env.example` to `.env` (or run `python setup_env.py`). Key environment variables:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Strong random Django secret key |
| `DEBUG` | `True` locally; **must** be `False` in production |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Allowed domains when deployed |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Enable online payments (leave empty for COD only) |
| `RAZORPAY_WEBHOOK_SECRET` | Verify webhook events (`payment.captured`, `payment.failed`, `order.paid`) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional Google OAuth sign-in |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Optional SMTP for order confirmation emails |

---

## Project Structure

```text
Whitelabel-Ecommerce/
├── LICENSE                      # MIT License
├── README.md                    # Project documentation
├── .env.example                 # Environment variable template
├── requirements.txt             # Django==5.2.7, Pillow
├── manage.py                    # Django CLI entry point
├── setup_env.py                 # Generates .env with random SECRET_KEY
├── configure_live_env.py        # Helper for live environment setup
├── seed_data.py                 # Optional AURA demo catalogue seeder
├── START_STORE.bat              # Windows one-click launcher
├── deploy_pythonanywhere.sh     # PythonAnywhere deploy script
├── DEPLOY_PYTHONANYWHERE.md     # Deployment guide
├── Product_Requirements.md      # Product requirements doc
├── GIT_WORKFLOW.md              # Git workflow guide
├── CHANGES.md                   # Changelog
├── docs/
│   └── banner.svg               # Repository banner
├── config/                      # Django settings, urls, wsgi, asgi, envfile, middleware
├── apps/
│   ├── products/                # Products, variants/sizes, images, reviews
│   ├── cart/                    # Session-based shopping bag
│   ├── orders/                  # Orders, coupons, Razorpay integration & commands
│   ├── storefront/              # Customer pages, auth, store settings, banners, policies
│   └── admin_dashboard/         # No-code vendor owner dashboard
├── templates/                   # Storefront, admin dashboard, email & brand partial templates
└── static/                      # Static CSS/JS assets
```

---

## Deployment & Additional Docs

- **[DEPLOY_PYTHONANYWHERE.md](DEPLOY_PYTHONANYWHERE.md)** — Step-by-step free demo deployment guide.
- **[Product_Requirements.md](Product_Requirements.md)** — Detailed requirements document.
- **[CHANGES.md](CHANGES.md)** — Recent changes and updates.
- **[GIT_WORKFLOW.md](GIT_WORKFLOW.md)** — Repository branching & workflow notes.

For production traffic, set `DEBUG=False`, switch from SQLite to PostgreSQL/MySQL, run `python manage.py collectstatic`, and serve behind Gunicorn + Nginx (never commit `.env`, `db.sqlite3`, or `media/`).

---

## Future Improvements

- Add Docker / `docker-compose.yml` configuration for containerized deployment with PostgreSQL.
- Add automated CI workflow (GitHub Actions) running `python manage.py test`.
- Integrate WhiteNoise or S3-compatible media storage for cloud deployments.
- Add invoice PDF generation and order shipment tracking webhooks.

---

## Contributing

Contributions are welcome! Fork the repo, create a branch (`git checkout -b feature/your-feature`), run `python manage.py test`, commit your changes, and open a Pull Request.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
