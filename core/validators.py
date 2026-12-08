import re

from django.core.exceptions import ValidationError


INDIAN_MOBILE_REGEX = re.compile(r'^[6-9]\d{9}$')


def normalize_indian_phone(value):
    """Strip whitespace, dashes, +91, or leading 0 from an Indian mobile number."""
    digits = re.sub(r'[\s\-()]+', '', str(value or '').strip())
    if digits.startswith('+91'):
        digits = digits[3:]
    elif digits.startswith('91') and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith('0') and len(digits) == 11:
        digits = digits[1:]
    return digits


def validate_indian_phone(value):
    """Validate that the input represents a 10-digit Indian mobile number (6-9 start)."""
    digits = normalize_indian_phone(value)
    if not INDIAN_MOBILE_REGEX.match(digits):
        raise ValidationError(
            'Please enter a valid 10-digit Indian mobile number (starting with 6, 7, 8, or 9).'
        )
    return digits
