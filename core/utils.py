from functools import wraps

from django.core.cache import cache
from django.http import JsonResponse


def get_client_ip(request):
    """Extract client IP address cleanly."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


def rate_limit_ip(limit=30, window=60, key_prefix='api'):
    """Per-IP sliding-window cache rate limiter returning HTTP 429 when exceeded."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            ip = get_client_ip(request)
            cache_key = f'rl:{key_prefix}:{ip}'
            current = cache.get(cache_key)
            if current is None:
                cache.set(cache_key, 1, timeout=window)
            elif current >= limit:
                return JsonResponse(
                    {'error': 'Too many requests. Please wait a moment and try again.'},
                    status=429,
                )
            else:
                try:
                    cache.incr(cache_key)
                except ValueError:
                    cache.set(cache_key, current + 1, timeout=window)
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
