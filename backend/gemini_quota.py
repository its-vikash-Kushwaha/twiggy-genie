"""Classify Gemini retry hints without exposing provider error payloads."""
import math

MAX_RETRY_DELAY = 30


def seconds(value):
    try:
        number = float(str(value).removesuffix('s'))
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


async def retry_hint(response):
    """Return daily exhaustion and the largest structured retry delay."""
    delays = [seconds(response.headers.get('Retry-After'))]
    daily = False
    try:
        await response.aread()
        details = response.json()['error']['details']
    except (ValueError, TypeError, KeyError):
        details = []
    for detail in details if isinstance(details, list) else []:
        if not isinstance(detail, dict):
            continue
        kind = str(detail.get('@type', '')).rsplit('.', 1)[-1]
        if kind == 'RetryInfo':
            delays.append(seconds(detail.get('retryDelay')))
        if kind == 'QuotaFailure':
            violations = detail.get('violations', [])
            if isinstance(violations, list):
                daily |= any(
                    'perday' in str(entry.get('quotaId', '')).casefold()
                    for entry in violations if isinstance(entry, dict)
                )
    return daily, max((delay for delay in delays if delay is not None), default=None)
