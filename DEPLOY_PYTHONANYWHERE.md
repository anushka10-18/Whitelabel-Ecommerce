# Put the store online (PythonAnywhere, free)

Your link will be **https://YOURUSERNAME.pythonanywhere.com**. It takes about 15 minutes the first time.

## 1. Create the account
1. Go to <https://www.pythonanywhere.com> and click **Pricing & signup → Create a Beginner account** (free).
2. The **username** becomes your link, so choose a good one (e.g. `aurastore`).
3. Confirm your email.

## 2. Create the web app
1. Open the **Web** tab → **Add a new web app** → Next.
2. Choose **Manual configuration** (not "Django").
3. Choose **Python 3.12** → Next.

## 3. Upload the project
1. Open the **Files** tab and click **Upload a file**. Upload **whitelabel-ecommerce_Arya7.zip**.
   Don't upload the `venv` folder. It's Windows-only and too big.
2. *(Optional)* To keep your own products and orders, also upload your **db.sqlite3**. You can move it into the project folder after step 4.1.

## 4. Run the setup script
Open **Consoles → Bash** and type:
```bash
unzip -o whitelabel-ecommerce_Arya7.zip
cd whitelabel-ecommerce_Arya7
# optional: mv ~/db.sqlite3 .        (if you uploaded your own database)
bash deploy_pythonanywhere.sh
```
The script will:
- install Django and Pillow
- create `.env` for the live site (`DEBUG=False`, your domain, HTTPS)
- ask for your Razorpay **test** keys (press Enter to skip; the secret is hidden while you type)
- set up the database and static files
- ask you to create the store owner login and offer to load the demo catalogue
- write the WSGI file

It prints the exact values for the next step.

## 5. Finish in the Web tab
| Setting | Value |
| --- | --- |
| Source code | `/home/YOURUSERNAME/whitelabel-ecommerce_Arya7` |
| Working directory | same as above |
| Virtualenv | `/home/YOURUSERNAME/.virtualenvs/store` |
| Static files | URL `/static/` → `/home/YOURUSERNAME/whitelabel-ecommerce_Arya7/staticfiles` |
|  | URL `/media/` → `/home/YOURUSERNAME/whitelabel-ecommerce_Arya7/media` |
| Security | **Force HTTPS: ON** |

Click the green **Reload** button. Then open:
- `https://YOURUSERNAME.pythonanywhere.com/` for the store
- `https://YOURUSERNAME.pythonanywhere.com/admin-panel/` for the owner dashboard

## Good to know
- **Free account expiry:** the free web app stops after one month. In the Web tab click
  **"Run until 1 month from today"** before it expires. It's free and takes one click.
- **Razorpay works:** `api.razorpay.com` is on PythonAnywhere's list of allowed sites for free accounts.
  Use Test Mode keys for the demo (test card `4718 6091 0820 4366`, any future date, any CVV).
- **Emails** (order confirmations) aren't sent on the free plan. They're written to the server log, which is fine for a demo.
- **Updating later:** upload the new zip, run `unzip -o` and `bash deploy_pythonanywhere.sh` again,
  then **Reload**. Your `.env`, database and uploaded photos are kept.
- **Something wrong?** Web tab → **Error log** (bottom of the page) shows the reason.
- The project files are visible only to you. Visitors only see the website.
