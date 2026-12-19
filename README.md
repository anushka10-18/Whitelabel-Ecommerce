# White-label Store (Django)

One codebase, one website per vendor. Each shop owner gets **their own** online store –
their name, logo, colours, products, prices, policies and customers – so they are not
dependent on a marketplace. The repository ships with a demo shop called **AURA**.

## Quick start (Windows)

Double-click **`START_STORE.bat`**. The first run will:

1. create a Python virtual environment and install Django + Pillow,
2. create a `.env` file with a random `SECRET_KEY`,
3. set up the database,
4. ask you to create the **store owner** username and password,
5. offer to load the AURA demo catalogue,
6. start the site at <http://127.0.0.1:8000/>.

Owner dashboard: <http://127.0.0.1:8000/admin-panel/>

## Quick start (macOS / Linux)

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python setup_env.py
python manage.py migrate
python manage.py createsuperuser
python seed_data.py          # optional demo catalogue (skipped if you already have products)
python manage.py runserver
```

`python manage.py test` runs the automated tests.

## Setting up a store for a new vendor

Everything is done from the dashboard – no code changes:

| Dashboard page | What the vendor sets |
| --- | --- |
| **Store settings** | Name, tagline, logo, brand colours, announcement bar, contact email/phone, WhatsApp number, address, GSTIN, social links, delivery fee, free-delivery limit, gift wrap, Cash on Delivery on/off, return days, and the four policy pages |
| **Home banners** | The large slides on the home page |
| **Categories** | Categories and sub-categories |
| **Products** | Title, brand, SKU, price, optional MRP, colour, material, highlights, photos, size chart, sizes with stock per size, featured flag |
| **Coupons** | Percentage or flat codes with minimum order, cap, expiry and usage limit |
| **Reviews** | Approve or hide customer reviews (only real buyers can write one) |
| **Orders** | Order and payment status; cancelling returns stock automatically |
| **Subscribers** | Newsletter emails, downloadable as CSV |

The policy pages (shipping, returns/refunds, privacy, terms, contact) are linked in the
footer. Payment gateways such as Razorpay check for them before activating an account.

## How money and stock work

* Prices in the bag and at checkout are always read from the database.
* Stock is checked and reduced inside one database transaction when the order is placed.
* Products with sizes keep stock per size.
* New orders start as **Pending / payment Pending**. For Cash on Delivery the owner marks
  payment **Paid** after delivery.
* Online payments use **Razorpay** (see below).
* Ratings, discounts and "best seller" labels come only from real reviews, the vendor's
  MRP and real sales.

## Online payments (Razorpay)

1. Create a Razorpay account, switch to **Test Mode**, and generate API keys
   (Account & Settings → API Keys).
2. Put them in `.env` as `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` and restart.
   The checkout then shows **Pay online – UPI, cards, net banking, wallets**.
   Without keys the store offers Cash on Delivery only.
3. Test payment: in the popup choose UPI and enter `success@razorpay`
   (or `failure@razorpay` to see a failed payment). No real money moves in test mode.

How it works:

* Place order → the order is saved as *payment Pending*, stock is reserved, and a Razorpay
  order is created for the exact total.
* The Razorpay popup opens. After payment the server checks Razorpay's signature
  (HMAC-SHA256 with your secret). Only then is the order marked **Paid** and the
  confirmation email sent.
* A failed or closed payment can be retried from *Your orders → Pay now*. Unpaid online
  orders are cancelled after **30 minutes** and their stock is returned
  (`python manage.py expire_unpaid_orders` can also be run from a scheduler).
* **Webhook** (after going live): Razorpay → Webhooks → URL
  `https://<your-domain>/payments/razorpay/webhook/`, events `payment.captured`,
  `payment.failed`, `order.paid`; put the webhook secret in `RAZORPAY_WEBHOOK_SECRET`.
  This confirms payments even if the customer closes the browser at the wrong moment.
* **Going live:** complete Razorpay KYC, generate **live** keys (`rzp_live_...`), replace
  the two lines in `.env`, restart. No code changes.
* Refunds are made from the Razorpay dashboard; then set the order's payment to *Refunded*.

## Configuration (`.env`)

See `.env.example`. Important keys:

* `SECRET_KEY` – long random value (created by `setup_env.py`).
* `DEBUG` – `True` only on your own computer.
* `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` – your domain when live.
* `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` – optional real "Sign in with Google".
  The button is hidden when these are empty.
* `EMAIL_HOST` … – optional SMTP for order emails. Without it emails are printed in the terminal.
* `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` – online payments.

## Put it online for a demo

See **DEPLOY_PYTHONANYWHERE.md** – free hosting with a permanent database, ready in ~15 minutes.

## Going live (checklist)

* `DEBUG=False`, a strong `SECRET_KEY`, correct `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
  HTTPS-only cookies, HSTS and HTTPS redirect switch on automatically when `DEBUG=False`.
* Use PostgreSQL or MySQL instead of SQLite for real traffic.
* Run `python manage.py collectstatic` and serve `staticfiles/` and `media/` from the web
  server (e.g. Nginx) or add WhiteNoise.
* Run with Gunicorn (Linux) behind Nginx, or a platform such as Render/Railway/PythonAnywhere.
* Replace the sample policy text and demo images (the demo uses Unsplash photo links).
* Never commit `.env`, `db.sqlite3`, `media/` or `venv/` (they are in `.gitignore`).

## Project layout

```
apps/products        products, sizes (variants), photos, reviews
apps/orders          orders, coupons, order placement service
apps/cart            session bag (stores only ids + quantities)
apps/storefront      customer pages, accounts, store settings, banners, policy pages
apps/admin_dashboard the store owner's dashboard
templates/           HTML templates
static/css/          styles (brand colours are injected from Store settings)
```
