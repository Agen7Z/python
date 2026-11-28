"""
Matching and deduplication rules for Lead Intelligence.

Implements rules D.01 and D.02:
- Matching rules for website domain, E.164 phone, and normalized name/address.
- Deterministic merging of business records and contacts while preserving provenance.
"""

import re
from typing import TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from lead_intelligence.models.business import Business, Contact


def normalize_domain(website: str) -> str:
    """Normalize website to base domain for deduplication."""
    if not website:
        return ""
    parsed = urlparse(website)
    host = parsed.netloc.lower() or parsed.path.lower()
    # Strip port if present
    if ":" in host:
        host = host.split(":")[0]
    # Remove common subdomains
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_name(name: str) -> str:
    """Normalize business name for comparison."""
    if not name:
        return ""
    # Lowercase
    normalized = name.lower()
    # Strip common legal suffixes
    normalized = re.sub(
        r"\b(ltd|inc|llc|corp|co|company|group|tours|adventures?|pvt|gmbh|sa)\b",
        "",
        normalized,
    )
    # Remove non-alphanumeric chars
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    # Collapse whitespace
    return " ".join(normalized.split())


def normalize_address(address: str) -> str:
    """Normalize address string for comparison."""
    if not address:
        return ""
    normalized = address.lower()
    # Remove common abbreviations
    normalized = re.sub(
        r"\b(st|street|rd|road|ave|avenue|dr|drive|ln|lane|ct|court|blvd|boulevard|suite|ste|apt|unit)\b",
        "",
        normalized,
    )
    # Remove non-alphanumeric chars
    normalized = re.sub(r"[^\w\s]", "", normalized)
    return " ".join(normalized.split())


def match_businesses(biz1: "Business", biz2: "Business") -> float:
    """
    Calculate match confidence score between two Business records.

    Returns float from 0.0 (no match) to 1.0 (exact match).
    Threshold for considering a duplicate is >= 0.85.
    """
    # 1. Domain match (Strongest single signal: 0.95)
    if biz1.website and biz2.website:
        d1 = normalize_domain(biz1.website)
        d2 = normalize_domain(biz2.website)
        if d1 and d2 and d1 == d2:
            return 0.95

    # 2. E.164 Phone match (Very strong signal: 0.90)
    phones1 = {c.normalized_value for c in biz1.phones if c.normalized_value}
    phones2 = {c.normalized_value for c in biz2.phones if c.normalized_value}
    if phones1 and phones2 and (phones1 & phones2):
        return 0.90

    # 3. Name + Location match
    n1 = normalize_name(biz1.display_name)
    n2 = normalize_name(biz2.display_name)
    if n1 and n2 and n1 == n2:
        # Exact normalized name match
        a1 = normalize_address(
            biz1.primary_location.address if biz1.primary_location else ""
        )
        a2 = normalize_address(
            biz2.primary_location.address if biz2.primary_location else ""
        )
        c1 = (
            biz1.primary_location.city.lower()
            if biz1.primary_location and biz1.primary_location.city
            else ""
        )
        c2 = (
            biz2.primary_location.city.lower()
            if biz2.primary_location and biz2.primary_location.city
            else ""
        )

        if a1 and a2 and a1 == a2:
            return 0.95  # Name + address match
        if c1 and c2 and c1 == c2:
            return 0.85  # Name + city match

    return 0.0


def is_duplicate(biz1: "Business", biz2: "Business") -> bool:
    """Check if two business records represent the same entity."""
    return match_businesses(biz1, biz2) >= 0.85


def merge_contacts(
    existing_contacts: list["Contact"], new_contacts: list["Contact"]
) -> list["Contact"]:
    """
    Merge contact lists deterministically while preserving provenance.

    Unique key: (contact_type, normalized_value)
    """
    seen: dict[tuple[str, str], Contact] = {}

    for c in existing_contacts:
        ctype = c.contact_type
        ctype_val = ctype.value if hasattr(ctype, "value") else str(ctype)
        key = (ctype_val, c.normalized_value.lower())
        seen[key] = c

    for new_c in new_contacts:
        ctype_new = new_c.contact_type
        ctype_new_val = ctype_new.value if hasattr(ctype_new, "value") else str(ctype_new)
        key = (ctype_new_val, new_c.normalized_value.lower())
        if key in seen:
            # Update timestamps and keep highest confidence
            existing = seen[key]
            existing.last_seen = max(existing.last_seen, new_c.last_seen)
            if new_c.confidence > existing.confidence:
                existing.confidence = new_c.confidence
        else:
            seen[key] = new_c

    return list(seen.values())


def merge_businesses(target: "Business", source: "Business") -> "Business":
    """
    Merge source Business into target Business deterministically.

    Target fields take priority, missing fields populated from source.
    Contacts are merged without duplicates, keeping initial provenance.
    """
    # 1. Update display fields if target is missing them
    if not target.website and source.website:
        target.website = source.website

    if not target.primary_location and source.primary_location:
        target.primary_location = source.primary_location

    if not target.provider_place_id and source.provider_place_id:
        target.provider_place_id = source.provider_place_id

    # 2. Combine categories
    existing_cats = {c.name.lower() for c in target.categories}
    for cat in source.categories:
        if cat.name.lower() not in existing_cats:
            target.categories.append(cat)
            existing_cats.add(cat.name.lower())

    # 3. Combine source URLs
    existing_urls = set(target.source_urls)
    for url in source.source_urls:
        if url not in existing_urls:
            target.source_urls.append(url)
            existing_urls.add(url)

    # 4. Merge contacts
    target.contacts = merge_contacts(target.contacts, source.contacts)

    # 5. Recalculate lead score
    target.calculate_lead_score()

    return target
