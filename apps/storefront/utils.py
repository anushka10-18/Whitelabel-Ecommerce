from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme


def is_safe_url(request, url):
    return bool(url) and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure())


def safe_next_url(request, *candidates, fallback='/'):
    """First candidate that points to this site; otherwise the fallback. Blocks open redirects."""
    for url in candidates:
        if is_safe_url(request, url):
            return url
    return fallback


def safe_redirect(request, *candidates, fallback='/'):
    """Redirect to ?next / POST next / Referer only if it stays on this site."""
    referer = request.META.get('HTTP_REFERER')
    return redirect(safe_next_url(request, *candidates, referer, fallback=fallback))
