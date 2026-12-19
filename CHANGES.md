# Changes

## Version Arya8 – search suggestions
- Typing in the header search box opens a dropdown (like Amazon/Flipkart): completed words ("shi" → "shirt", "linen sh" → "linen shirt"), matching products with photo and price, matching categories ("shirt in Western Fashion") and brands, plus "See all N results".
- Keyboard friendly (↑ ↓ Enter Esc), works on phones, remembers the shopper's recent searches on their own browser.
- Search now matches the start of words, so "shi" finds "Shirt" but not "Fashion". The results page and the dropdown use the same rules.

## Version Arya7 – ready for online hosting
- `deploy_pythonanywhere.sh` + `configure_live_env.py`: one-command setup on PythonAnywhere (virtualenv, packages, live `.env`, Razorpay keys prompt, migrate, static files, owner account, WSGI file).
- Step-by-step guide: `DEPLOY_PYTHONANYWHERE.md`.
- Friendly 404 and 500 error pages for the live site.

## Version Arya6 – finds your Razorpay keys
- Also reads `.env.txt` (Notepad often saves `.env` as `.env.txt`), files saved as "Unicode" (UTF-16), lowercase names and `:` instead of `=`.
- When online payments are OFF, the black window and Dashboard → Store settings list every env file in the folder and what was found in each, and say exactly what to fix (keys in `.env.example`, a `#` in front, a wrong name…).

## Version Arya5 – easier Razorpay setup
- `.env` reader fixed: an empty `RAZORPAY_KEY_ID=` line no longer hides your real key further down; Notepad's hidden BOM, spaces around `=`, quotes and `export` are handled.
- The black window now prints **Online payments: ON (TEST mode)** or **OFF – reason** when the store starts.
- Dashboard → Store settings explains exactly what is wrong with the keys (missing, swapped, wrong prefix, spaces) and has a **Test Razorpay connection** button.
- The store owner (not customers) sees a note at checkout when online payment is hidden because keys are missing.
- Payment page test-mode help now lists a test card and net banking (they work even when UPI is turned off for the Razorpay account).
- 4 new tests (57 total).

## Version Arya4 – Razorpay online payments
- Checkout offers **Pay online – UPI, cards, net banking, wallets** when Razorpay keys are in `.env` (COD stays available if enabled).
- Server-side signature verification before an order is marked Paid; tampered or mismatched payments are rejected.
- Stock is reserved while the customer pays; unpaid online orders are cancelled after 30 minutes and stock is returned.
- Failed/closed payments can be retried (*Your orders → Pay now*), and the bank's failure reason is shown.
- Webhook endpoint `/payments/razorpay/webhook/` (signature + amount checked) for confirmations when the browser is closed.
- Dashboard shows Razorpay payment/order IDs with a link to the Razorpay dashboard; Store settings shows whether online payments are ON (TEST/LIVE).
- Confirmation email is sent only after successful payment for online orders.
- 12 new automated tests (53 total).

## Version Arya3 – review fixes

## Security & payments
- Removed the fake "Sign in with Google" page, which logged anyone in as any email (including the owner). Google sign-in is now the real OAuth flow, checks `state`, needs a verified email, never signs in staff accounts, and is hidden unless keys are set.
- Customers can only see their own orders. The old lookups by order number, session or part of the name are gone.
- Every `?next=` / Referer redirect is checked, so links can no longer send people to other websites after they log in.
- Orders start as **Pending** with payment **Pending**. Nothing is marked "Paid" automatically.
- Bag and checkout prices always come from the database.
- Stock is locked and reduced in one transaction. Sizes have their own stock.
- Checkout no longer fills in a fake Bengaluru address or phone number. The phone number and PIN code are checked.
- Reviews need a logged-in customer who bought the product, and stay hidden until the owner approves them.
- Logout needs a POST. Passwords use Django's validators. Uploads are limited to 5 MB.
- Production security settings switch on when `DEBUG=False`, and `SECRET_KEY` is required.

## White-label
- **Store settings** page: name, logo, colours, announcement, contact, WhatsApp, address, GSTIN, socials, delivery fee and free-delivery limit, gift wrap, COD on/off, return days, policy pages.
- Home-page banners, categories and sub-categories, coupons, review moderation and newsletter subscribers are all managed from the dashboard.
- Real product fields: brand, SKU, MRP, colour (+ swatch), material, highlights, sizes with stock, several photos, size chart, featured.
- Removed the made-up ratings, review counts, ×1.28 MRP, "best seller", "% claimed", countdown timers, "Tomorrow delivery" and bank offers.
- Order confirmation email to the customer and the store owner.

## Clean-up
- The Admin button is only shown to staff. The IP-location lookups to third-party sites are gone (customers type their PIN code instead).
- `START_STORE.bat` no longer has a password inside. It creates `.env` and asks you to create the owner account.
- `seed_data.py` no longer deletes products or resets passwords. It only loads the demo catalogue into an empty store.
- Time zone is Asia/Kolkata. Fixed the sideways scroll on mobile and a sticky-header problem.
- 41 automated tests (`python manage.py test`).

## Database
Run `python manage.py migrate`. Old orders are fixed automatically: they were all saved as "Paid", so Delivered orders are now marked Paid and all other orders go back to Pending.
