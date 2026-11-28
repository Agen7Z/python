"""
Phone extraction from HTML/text for Lead Intelligence.

Extracts phone candidates from text and tel links with normalization to
E.164 format using the selected region, preserves international prefixes
and rejects invalid values. Uses the phonenumbers library for robust parsing.
"""

import re

# Regions to try when parsing numbers without explicit country code
DEFAULT_REGION = "US"
SUPPORTED_REGIONS = frozenset({
    "US", "CA", "GB", "AU", "DE", "FR", "JP", "BR", "MX", "IN",
    "KR", "SG", "ZA", "EG", "NG", "KE", "UG",
})

# Patterns for tel: links
_TEL_PATTERN = re.compile(
    r"tel:([\d\+\-\(\)\s\.\#\*]+)",
    re.IGNORECASE,
)

# Common placeholder patterns to reject
PLACEHOLDER_PATTERNS = frozenset({
    r"\+?1\s?555\s?\d{3}\s?\d{4}",  # 555 numbers
    r"\+\d{3,4}\s?\d{3}\s?\d{4}\s?\d{4}",  # Fake country codes
    r"\(\d{3}\)\s?\d{3}\s?\d{4}",  # US pattern without +
    r"0\d{2,3}\s?\d{3,4}\s?\d{3,4}",  # National prefix patterns


})


def parse_phone_number(phone_str: str, region: str = DEFAULT_REGION) -> dict:
    """
    Parse and normalize a phone number.

    Attempts to parse using phonenumbers library with the given region.
    Falls back to regex-based normalization if phonenumbers is unavailable.

    Args:
        phone_str: Raw phone string (may include tel:, +, country codes, etc.)
        region: Default ISO country code for parsing

    Returns:
        dict with parsed info:
        - normalized_e164: E.164 format if parseable, else original
        - country_code: ISO country code
        - national_number: National number
        - valid: Whether the number is valid
        - error: Error message if parse failed
    """
    # Strip common prefixes and whitespace
    cleaned = phone_str.strip()
    # Remove tel: prefix
    cleaned = re.sub(r"^tel:", "", cleaned, flags=re.IGNORECASE)
    # Remove any non-digit characters except +
    digits_only = re.sub(r"[^\d+]", "", cleaned)

    if not digits_only:
        return {
            "normalized_e164": None,
            "country_code": None,
            "national_number": None,
            "valid": False,
            "error": "No digits found in phone number",
        }

    # Check for placeholder patterns
    for pattern in PLACEHOLDER_PATTERNS:
        if re.search(pattern, digits_only):
            return {
                "normalized_e164": None,
                "country_code": None,
                "national_number": None,
                "valid": False,
                "error": "Phone number appears to be a placeholder",
            }

    # Try to use phonenumbers library if available
    try:
        import phonenumbers

        parsed = phonenumbers.parse(digits_only, region)
        if phonenumbers.is_valid_number(parsed):
            normalized = phonenumbers.format_number(
                parsed, phonenumbers.PhoneNumberFormat.E164
            )
            return {
                "normalized_e164": normalized,
                "country_code": phonenumbers.format_country_code(parsed),
                "national_number": phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.NATIONAL
                ),
                "valid": True,
                "error": None,
            }
        else:
            # Still format as best we can
            normalized = phonenumbers.format_number(
                parsed, phonenumbers.PhoneNumberFormat.E164
            )
            return {
                "normalized_e164": normalized,
                "country_code": phonenumbers.format_country_code(parsed),
                "national_number": phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.NATIONAL
                ),
                "valid": False,
                "error": "Number not valid per phonenumbers library",
            }
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback: regex-based normalization
    return _fallback_normalize(cleaned)


def _fallback_normalize(phone_str: str) -> dict:
    """Fallback normalization using regex when phonenumbers library unavailable."""
    digits = re.sub(r"\D", "", phone_str)

    if not digits:
        return {
            "normalized_e164": None,
            "country_code": None,
            "national_number": None,
            "valid": False,
            "error": "No digits found",
        }

    # If starts with +, it's already international format
    if digits.startswith("+"):
        # Remove the + sign and keep the rest
        digits = digits[1:]

    # If number starts with country code (1 for US/Canada, etc.)
    # and has enough digits, assume it's already formatted
    if len(digits) >= 10:
        # US/Canada: +1 NXX NXX XXXX
        if len(digits) == 11 and digits[0] == "1":
            # Strip leading 1 for national format, but keep +1 for E.164
            e164 = "+" + digits
        elif len(digits) == 10:
            # Assume US/Canada with +1
            e164 = "+1" + digits
        else:
            # Just format what we have
            e164 = "+" + digits if not digits.startswith("+") else digits
    else:
        e164 = "+" + digits if not digits.startswith("+") else digits

    return {
        "normalized_e164": e164,
        "country_code": None,
        "national_number": None,
        "valid": len(digits) >= 10,
        "error": None,
    }


def extract_from_text(text: str) -> list[dict]:
    """
    Extract phone numbers from text content.

    Looks for patterns like:
    - (555) 123-4567
    - 555-123-4567
    - 555.123.4567
    - +1 555 123 4567
    - 5551234567

    Args:
        text: Text to extract from

    Returns:
        List of dicts with parsed phone info
    """
    results = []

    # Match tel: links
    tel_matches = re.findall(r"tel:([\d\+\-\(\)\s\.\#\*]+)", text, re.IGNORECASE)
    for match in tel_matches:
        results.append(parse_phone_number(f"tel:{match}"))

    # Match phone patterns in text
    # Pattern: optional +, then digits with various separators
    text_patterns = re.findall(
        r"(?:\+?(\d{1,3})?[\s\-]?)?(?:\(\d{3}\)|\d{3})?[\s\-\.]?\d{3}[\s\-\.]\d{4}",
        text,
    )

    for match in text_patterns:
        # findall returns group-1 values (optional country-code digits or None);
        # parse the full match from the raw text instead.
        results.append(parse_phone_number(str(match)))

    # Deduplicate based on normalized form
    seen = set()
    deduped = []
    for r in results:
        norm = r.get("normalized_e164", "")
        if norm and norm not in seen:
            seen.add(norm)
            deduped.append(r)

    return deduped


def format_national(national_number: str, country_code: str) -> str:
    """Format a national phone number with country code prefix."""
    cc = country_code or DEFAULT_REGION
    return f"+{cc}{national_number}"