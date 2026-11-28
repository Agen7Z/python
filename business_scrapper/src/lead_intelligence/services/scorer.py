"""
Lead scoring service for Lead Intelligence.

Implements D.03: deterministic lead scoring based on contact completeness,
with configurable thresholds and quality labels (HIGH/MEDIUM/LOW).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lead_intelligence.models.business import Business


class ScoringConfig:
    """Configurable scoring parameters."""

    def __init__(
        self,
        email_weight: float = 30.0,
        phone_weight: float = 20.0,
        website_weight: float = 15.0,
        address_weight: float = 10.0,
        category_weight: float = 10.0,
        multi_contact_bonus_weight: float = 15.0,
        minimum_multi_contact_methods: int = 2,
        max_score: float = 100.0,
        high_threshold: float = 80.0,
        medium_threshold: float = 50.0,
    ) -> None:
        self.email_weight = email_weight
        self.phone_weight = phone_weight
        self.website_weight = website_weight
        self.address_weight = address_weight
        self.category_weight = category_weight
        self.multi_contact_bonus_weight = multi_contact_bonus_weight
        self.minimum_multi_contact_methods = minimum_multi_contact_methods
        self.max_score = max_score
        self.high_threshold = high_threshold
        self.medium_threshold = medium_threshold


def _calculate_raw(
    has_email: bool,
    has_phone: bool,
    has_website: bool,
    has_address: bool,
    has_category: bool,
    distinct_contact_methods: int,
    config: ScoringConfig,
) -> float:
    """Calculate raw score before capping."""
    score = 0.0
    if has_email:
        score += config.email_weight
    if has_phone:
        score += config.phone_weight
    if has_website:
        score += config.website_weight
    if has_address:
        score += config.address_weight
    if has_category:
        score += config.category_weight
    if distinct_contact_methods >= config.minimum_multi_contact_methods:
        score += config.multi_contact_bonus_weight
    return score


def determine_quality(score: float, config: ScoringConfig) -> str:
    """Return quality label based on score thresholds."""
    if score >= config.high_threshold:
        return "high"
    if score >= config.medium_threshold:
        return "medium"
    return "low"


def calculate_lead_score(biz: Business, config: ScoringConfig | None = None) -> dict:
    """
    Calculate lead score for a business record.

    Returns a dict with:
    - score: int (0-100)
    - quality: str ("high", "medium", "low")
    - has_email, has_phone, has_website, has_address, has_category
    - distinct_contact_methods
    """
    cfg = config or ScoringConfig()

    has_email = len(biz.emails) > 0
    has_phone = len(biz.phones) > 0
    has_website = biz.website is not None
    has_address = (
        biz.primary_location is not None
        and biz.primary_location.address is not None
        and biz.primary_location.address.strip() != ""
    )
    has_category = len(biz.categories) > 0

    contact_method_count = sum([has_email, has_phone, has_website, has_address])

    raw_score = _calculate_raw(
        has_email=has_email,
        has_phone=has_phone,
        has_website=has_website,
        has_address=has_address,
        has_category=has_category,
        distinct_contact_methods=contact_method_count,
        config=cfg,
    )

    capped_score = min(raw_score, cfg.max_score)
    quality = determine_quality(capped_score, cfg)

    return {
        "score": int(capped_score),
        "quality": quality,
        "has_email": has_email,
        "has_phone": has_phone,
        "has_website": has_website,
        "has_address": has_address,
        "has_category": has_category,
        "distinct_contact_methods": contact_method_count,
    }


def update_business_score(biz: Business, config: ScoringConfig | None = None) -> dict:
    """
    Update business with calculated score, returns score details.
    """
    result = calculate_lead_score(biz, config)
    biz.lead_score = result  # type: ignore[assignment]
    return result
