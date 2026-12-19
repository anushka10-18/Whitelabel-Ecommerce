#!/bin/bash
# One-time setup of this store on PythonAnywhere (free account).
# Run it in a PythonAnywhere "Bash console" from inside the project folder:
#     bash deploy_pythonanywhere.sh
# Safe to run again after uploading a new version (it keeps .env, the database and uploaded photos).
set -e
cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"
SITE="${USER}.pythonanywhere.com"
VENV="$HOME/.virtualenvs/store"

echo "== Store setup for https://${SITE} =="

# 1. Python + packages
PY=""
for v in 3.12 3.13 3.11 3.10; do
  if command -v "python$v" >/dev/null 2>&1; then PY="python$v"; break; fi
done
if [ -z "$PY" ]; then echo "No Python 3.10+ found."; exit 1; fi
if [ ! -x "$VENV/bin/python" ]; then
  echo "[1/6] Creating virtualenv with $PY (choose the SAME Python version for the web app) ..."
  "$PY" -m venv "$VENV"
fi
echo "[2/6] Installing packages ..."
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r requirements.txt

# 2. .env for a live site
echo "[3/6] Preparing .env ..."
"$VENV/bin/python" setup_env.py
"$VENV/bin/python" configure_live_env.py "$SITE"

# 3. Database, static files, owner account
echo "[4/6] Database ..."
"$VENV/bin/python" manage.py migrate --noinput
"$VENV/bin/python" manage.py collectstatic --noinput -v0
mkdir -p media
echo "[5/6] Store owner account ..."
if ! "$VENV/bin/python" manage.py shell -c "from django.contrib.auth.models import User; import sys; sys.exit(0 if User.objects.filter(is_superuser=True).exists() else 3)"; then
  echo "  Create the store owner login:"
  "$VENV/bin/python" manage.py createsuperuser
  read -r -p "  Load the AURA demo catalogue? [y/N] " demo
  if [[ "$demo" =~ ^[Yy] ]]; then "$VENV/bin/python" seed_data.py; fi
fi
"$VENV/bin/python" manage.py check_razorpay || true

# 4. WSGI file (created by PythonAnywhere when you add the web app)
WSGI="/var/www/${USER}_pythonanywhere_com_wsgi.py"
echo "[6/6] Web app config ..."
if [ -f "$WSGI" ]; then
  cat > "$WSGI" <<WSGIEOF
import os, sys
path = '${PROJECT_DIR}'
if path not in sys.path:
    sys.path.insert(0, path)
os.chdir(path)
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
WSGIEOF
  echo "  WSGI file updated: $WSGI"
else
  echo "  !! $WSGI not found yet. Create the web app first (Web tab > Add a new web app > Manual configuration), then run this script again."
fi
touch "$WSGI" 2>/dev/null || true

cat <<DONE

==================================================================
Almost done. In the PythonAnywhere "Web" tab set:
  Source code:      ${PROJECT_DIR}
  Working directory: ${PROJECT_DIR}
  Virtualenv:       ${VENV}
  Python version:   must be $("$VENV/bin/python" -c "import sys;print(f\"{sys.version_info[0]}.{sys.version_info[1]}\")") (Web tab > Python version)
  Static files:     URL /static/  ->  ${PROJECT_DIR}/staticfiles
                    URL /media/   ->  ${PROJECT_DIR}/media
  Security:         Force HTTPS = ON
Then press the green "Reload" button and open:
  https://${SITE}/              (store)
  https://${SITE}/admin-panel/  (owner dashboard)
==================================================================
DONE
