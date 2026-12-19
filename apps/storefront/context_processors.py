from django.conf import settings

from .models import StoreSettings


def store_context(request):
    return {
        'store': StoreSettings.load(),
        'google_login_enabled': bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
    }
