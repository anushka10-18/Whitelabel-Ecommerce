"""Tiny Razorpay client (no extra package needed – uses Python's standard library).

Only three things are needed for a store:
  * create a Razorpay "order" for the amount to be paid,
  * verify the signature the checkout popup returns after payment,
  * verify the signature on webhooks Razorpay sends to the server.
Keys come from .env (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET / RAZORPAY_WEBHOOK_SECRET).
"""
import base64
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

logger = logging.getLogger(__name__)
API_BASE = 'https://api.razorpay.com/v1'


class RazorpayError(Exception):
    pass


def is_configured():
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET) and not key_problem()


def is_test_mode():
    return settings.RAZORPAY_KEY_ID.startswith('rzp_test_')


def to_paise(amount):
    return int((Decimal(amount) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _request(method, path, payload=None):
    token = base64.b64encode(f"{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}".encode()).decode()
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{API_BASE}{path}", data=data, method=method)
    req.add_header('Authorization', f'Basic {token}')
    req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', 'replace')
        logger.error("Razorpay API %s %s failed: %s %s", method, path, exc.code, body)
        try:
            message = json.loads(body)['error']['description']
        except (ValueError, KeyError, TypeError):
            message = f"HTTP {exc.code}"
        raise RazorpayError(message) from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        logger.error("Razorpay API %s %s unreachable: %s", method, path, exc)
        raise RazorpayError("Could not reach Razorpay. Please check the internet connection.") from exc


def create_order(amount, receipt, notes=None):
    """Create a Razorpay order. Returns the response dict (its 'id' looks like order_XXXX)."""
    return _request('POST', '/orders', {
        'amount': to_paise(amount),
        'currency': 'INR',
        'receipt': receipt[:40],
        'notes': notes or {},
    })


def _hmac(secret, message):
    return hmac.new(secret.encode(), message if isinstance(message, bytes) else message.encode(),
                    hashlib.sha256).hexdigest()


def verify_payment_signature(razorpay_order_id, razorpay_payment_id, signature):
    """Signature returned by the checkout popup: HMAC_SHA256(order_id|payment_id, key_secret)."""
    if not (razorpay_order_id and razorpay_payment_id and signature and settings.RAZORPAY_KEY_SECRET):
        return False
    expected = _hmac(settings.RAZORPAY_KEY_SECRET, f"{razorpay_order_id}|{razorpay_payment_id}")
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(body, signature):
    """Webhook header X-Razorpay-Signature = HMAC_SHA256(raw body, webhook secret)."""
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not (secret and signature):
        return False
    return hmac.compare_digest(_hmac(secret, body), signature)


def key_problem():
    """Plain-language description of an obviously wrong key setup, or '' if it looks fine."""
    key_id, secret = settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET
    if not key_id and not secret:
        return 'No Razorpay keys found in .env (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are empty).'
    if not key_id:
        return 'RAZORPAY_KEY_ID is missing in .env.'
    if not secret:
        return 'RAZORPAY_KEY_SECRET is missing in .env.'
    if secret.startswith('rzp_'):
        return 'RAZORPAY_KEY_SECRET looks like a Key ID (starts with rzp_). The ID and secret may be swapped.'
    if not key_id.startswith(('rzp_test_', 'rzp_live_')):
        return 'RAZORPAY_KEY_ID should start with rzp_test_ (test mode) or rzp_live_ (live mode).'
    if ' ' in key_id or ' ' in secret:
        return 'A Razorpay key contains a space. Copy it again without spaces.'
    return ''


def check_connection():
    """Ask Razorpay whether the keys work. Returns (ok, message)."""
    problem = key_problem()
    if problem:
        return False, problem
    try:
        _request('GET', '/orders?count=1')
    except RazorpayError as exc:
        text = str(exc)
        if 'auth' in text.lower() or '401' in text:
            text += ' – the Key ID or Key Secret is wrong. Copy both again from Razorpay > Account & Settings > API Keys.'
        return False, text
    mode = 'TEST' if is_test_mode() else 'LIVE'
    return True, f'Connected to Razorpay ({mode} mode). Online payments are working.'
