"""Used by deploy_pythonanywhere.sh: switch .env to live-site settings (keeps existing keys)."""
import sys, getpass
from pathlib import Path
site = sys.argv[1]
env = Path('.env')
lines = env.read_text(encoding='utf-8-sig').splitlines()
def setval(key, value, only_if_empty=False):
    global lines
    for i, line in enumerate(lines):
        stripped = line.strip().lstrip('#').strip()
        if stripped.split('=', 1)[0].strip() == key:
            current = stripped.split('=', 1)[1].strip() if '=' in stripped else ''
            if only_if_empty and current and not line.strip().startswith('#'):
                return
            lines[i] = f"{key}={value}"
            return
    lines.append(f"{key}={value}")
setval('DEBUG', 'False')
setval('ALLOWED_HOSTS', site)
setval('CSRF_TRUSTED_ORIGINS', f'https://{site}')
setval('SECURE_SSL_REDIRECT', 'False')   # PythonAnywhere's "Force HTTPS" switch does this instead
current = {l.split('=', 1)[0].strip(): l.split('=', 1)[1].strip() for l in lines if '=' in l and not l.strip().startswith('#')}
if not current.get('RAZORPAY_KEY_ID') and sys.stdin.isatty():
    print("  Razorpay TEST keys (press Enter to skip and use Cash on Delivery only):")
    key_id = input("  RAZORPAY_KEY_ID: ").strip()
    if key_id:
        secret = getpass.getpass("  RAZORPAY_KEY_SECRET (hidden while typing): ").strip()
        setval('RAZORPAY_KEY_ID', key_id)
        setval('RAZORPAY_KEY_SECRET', secret)
env.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print("  .env ready for", site)
