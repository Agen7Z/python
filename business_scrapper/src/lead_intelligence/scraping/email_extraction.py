"""
Email extraction from HTML/text for Lead Intelligence.

Extracts email candidates from visible text and mailto links with conservative
normalization, syntax validation, and placeholder rejection.
"""

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

# Regex for email-like patterns in text
_EMAIL_CANDIDATE_PATTERN = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

# Regex for mailto links
_MAILTO_PATTERN = re.compile(
    r"mailto:([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
    re.IGNORECASE,
)

# Common placeholder/no-reply patterns to reject
PLACEHOLDER_PATTERNS = frozenset({
    r"no-reply",
    r"donotreply",
    r"noreply",
    r"placeholder",
    r"example\.com$",
    r"example\.org$",
    r"test\.com$",
    r"test\.org$",
})

# Domains that are known to not be business contacts
GENERIC_DOMAINS = frozenset({
    "example.com",
    "example.org",
    "example.net",
    "test.com",
    "test.org",
    "testing.example",
    "invalid",
    "localhost",
    "127.0.0.1",
    "localdomain",
})


@dataclass
class ExtractedEmail:
    """An extracted email with source and validation metadata."""
    value: str
    source: str  # "mailto", "text", "auto-extract"
    confidence: float = 1.0  # 0.0 - 1.0
    details: dict = None

    def __post_init__(self):
        if self.details is None:
            self.details = {}


def extract_from_text(text: str, source: str = "text") -> list[ExtractedEmail]:
    """
    Extract email candidates from plain text.

    Args:
        text: Text to extract emails from
        source: Source description for metadata

    Returns:
        List of extracted emails with validation metadata
    """
    raw_matches = _EMAIL_CANDIDATE_PATTERN.findall(text)
    extracted = []

    for raw in raw_matches:
        # Normalize: lowercase, strip whitespace
        email = raw.strip().lower()

        # Skip generic placeholders
        skip = False
        for pattern in PLACEHOLDER_PATTERNS:
            if re.search(pattern, email, re.IGNORECASE):
                skip = True
                break
        if skip:
            continue

        # Skip known generic domains
        domain = email.split("@")[-1] if "@" in email else ""
        if domain in GENERIC_DOMAINS:
            continue

        # Basic syntax validation
        # Must have at least one char before @, domain has at least one . after @
        if "@" not in email:
            continue

        parts = email.split("@")
        if len(parts) != 2:
            continue

        local_part, domain_part = parts

        # Local part must not be empty
        if not local_part:
            continue

        # Domain must have at least one dot and chars around it
        if "." not in domain_part:
            continue

        # TLD must be at least 2 chars
        tld = domain_part.split(".")[-1]
        if len(tld) < 2:
            continue

        extracted.append(ExtractedEmail(value=email, source=source))

    # Deduplicate while preserving order
    seen = set()
    deduped = []
    for e in extracted:
        if e.value not in seen:
            seen.add(e.value)
            deduped.append(e)

    return deduped


def extract_from_html(html: str, _base_url: str = "") -> list[ExtractedEmail]:
    """
    Extract emails from HTML content.

    Extracts from:
    1. mailto: links
    2. Visible text content

    Args:
        html: HTML content
        _base_url: Base URL for resolving relative links (reserved for future use)

    Returns:
        List of extracted emails
    """
    from lead_intelligence.scraping.parser import _extract_emails_from_soup

    soup = _extract_emails_from_soup(html)

    emails = []

    # From mailto links
    for link in soup.find_all("a", href=re.compile(r"^mailto:", re.IGNORECASE)):
        href = link["href"]
        email_match = _MAILTO_PATTERN.match(href)
        if email_match:
            email = email_match.group(1).strip().lower()
            extracted = extract_from_text(email, source="mailto")
            emails.extend(extracted)

    # From visible text
    page_text = soup.get_text(" ", strip=True)
    text_emails = extract_from_text(page_text, source="text")
    emails.extend(text_emails)

    # Deduplicate
    seen = set()
    deduped = []
    for e in emails:
        if e.value not in seen:
            seen.add(e.value)
            deduped.append(e)

    return deduped


def _extract_emails_from_soup(html: str) -> BeautifulSoup:
    """Parse HTML and return BeautifulSoup object."""
    return BeautifulSoup(html, "html.parser")


def validate_syntax(email: str) -> bool:
    """
    Validate email syntax per RFC 5322 simplified rules.

    Checks for:
    - Single @ sign
    - Non-empty local part
    - Domain has at least one dot
    - TLD is at least 2 chars
    """
    if "@" not in email:
        return False

    parts = email.split("@")
    if len(parts) != 2:
        return False

    local_part, domain_part = parts

    if not local_part or not domain_part:
        return False

    if "." not in domain_part:
        return False

    tld = domain_part.split(".")[-1]
    if len(tld) < 2:
        return False

    return True