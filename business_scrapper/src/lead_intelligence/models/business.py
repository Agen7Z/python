"""
Business and contact models for Lead Intelligence.

These models represent the core domain entities after extraction and enrichment.
"""
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator


class ContactType(StrEnum):
    """Types of contact information we extract."""
    EMAIL = "email"
    PHONE = "phone"
    WEBSITE = "website"
    ADDRESS = "address"
    SOCIAL_MEDIA = "social_media"


class ExtractionStatus(StrEnum):
    """Status of contact extraction for a business."""
    NOT_ATTEMPTED = "not_attempted"
    COMPLETE = "complete"
    PARTIAL = "partial"
    NO_CONTACTS_FOUND = "no_contacts_found"
    BLOCKED = "blocked"
    FAILED = "failed"


class LeadQuality(StrEnum):
    """Quality tier based on completeness score."""
    HIGH = "high"      # score >= 80
    MEDIUM = "medium"  # score >= 50
    LOW = "low"        # score < 50


class LeadScore(BaseModel):
    """
    Lead scoring based on contact completeness.

    Scoring v1 (configurable later):
    - Email: +30
    - Phone: +20
    - Website: +15
    - Address: +10
    - Category: +10
    - At least 2 distinct contact methods: +15
    - Cap: 100
    """
    score: Annotated[int, Field(ge=0, le=100, description="Total score 0-100")]
    quality: LeadQuality
    has_email: bool = False
    has_phone: bool = False
    has_website: bool = False
    has_address: bool = False
    has_category: bool = False
    distinct_contact_methods: int = 0

    @property
    def is_qualified(self) -> bool:
        """Whether this lead meets minimum quality threshold."""
        return self.quality in (LeadQuality.HIGH, LeadQuality.MEDIUM)

    @classmethod
    def calculate(
        cls,
        has_email: bool,
        has_phone: bool,
        has_website: bool,
        has_address: bool,
        has_category: bool,
        distinct_contact_methods: int,
    ) -> "LeadScore":
        """Calculate score from contact presence flags."""
        score = 0
        if has_email:
            score += 30
        if has_phone:
            score += 20
        if has_website:
            score += 15
        if has_address:
            score += 10
        if has_category:
            score += 10
        if distinct_contact_methods >= 2:
            score += 15

        score = min(score, 100)

        if score >= 80:
            quality = LeadQuality.HIGH
        elif score >= 50:
            quality = LeadQuality.MEDIUM
        else:
            quality = LeadQuality.LOW

        return cls(
            score=score,
            quality=quality,
            has_email=has_email,
            has_phone=has_phone,
            has_website=has_website,
            has_address=has_address,
            has_category=has_category,
            distinct_contact_methods=distinct_contact_methods,
        )


class BusinessCategory(BaseModel):
    """Business category with optional provider-specific code."""
    name: Annotated[str, Field(min_length=1, max_length=100)]
    provider_code: str | None = None
    source: Annotated[str, Field(default="serper", description="Source of category")]


class Contact(BaseModel):
    """
    A single piece of contact information for a business.

    Includes both normalized and original values for provenance.
    """
    id: int | None = None  # Database ID
    business_id: int | None = None  # FK to business
    contact_type: ContactType
    normalized_value: Annotated[str, Field(
        min_length=1,
        description="Normalized/standardized value (e.g., E.164 phone, lowercase email)"
    )]
    original_value: Annotated[str, Field(
        min_length=1,
        description="Original value as found on source"
    )]
    source_url: Annotated[str, Field(
        min_length=1,
        description="URL where this contact was found"
    )]
    source_page_type: Annotated[str, Field(
        default="unknown",
        description="Type of page (contact, about, homepage, etc.)"
    )]
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    last_seen: datetime = Field(default_factory=datetime.utcnow)
    verification_status: Annotated[str, Field(
        default="unverified",
        description="Verification status: unverified, verified, bounced, invalid"
    )]
    confidence: Annotated[float, Field(
        ge=0.0,
        le=1.0,
        default=0.5,
        description="Confidence this is a valid business contact (0-1)"
    )]

    @field_validator("normalized_value")
    @classmethod
    def validate_normalized(cls, v: str) -> str:
        return v.strip()

    @field_validator("original_value")
    @classmethod
    def validate_original(cls, v: str) -> str:
        return v.strip()


class BusinessLocation(BaseModel):
    """
    Business physical location.

    Separates the search target location from the actual business location.
    """
    id: int | None = None
    business_id: int | None = None
    country_code: Annotated[str, Field(min_length=2, max_length=2, pattern=r"^[A-Z]{2}$")]
    city: Annotated[str, Field(min_length=1, max_length=100)]
    district: str | None = None
    address: Annotated[str, Field(max_length=500)] | None = None
    latitude: float | None = None
    longitude: float | None = None
    is_primary: bool = True
    source: Annotated[str, Field(default="extracted", description="Source of location data")]

    @field_validator("country_code")
    @classmethod
    def validate_country_code(cls, v: str) -> str:
        return v.upper()

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return v.strip().title()


class Business(BaseModel):
    """
    Core business entity.

    Represents a discovered business with all extracted contacts and metadata.
    """
    id: int | None = None  # Database ID
    display_name: Annotated[str, Field(min_length=1, max_length=200)]
    normalized_name: Annotated[str, Field(min_length=1, max_length=200)]
    website: str | None = None
    categories: Annotated[list[BusinessCategory], Field(default_factory=list)]
    primary_location: BusinessLocation | None = None
    additional_locations: Annotated[list[BusinessLocation], Field(default_factory=list)]
    contacts: Annotated[list[Contact], Field(default_factory=list)]
    extraction_status: ExtractionStatus = ExtractionStatus.NOT_ATTEMPTED
    lead_score: LeadScore | None = None
    provider_place_id: str | None = None  # Original Serper place_id
    source_urls: Annotated[list[str], Field(default_factory=list)]
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_extraction_at: datetime | None = None
    extraction_error: str | None = None

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("normalized_name")
    @classmethod
    def validate_normalized_name(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("website")
    @classmethod
    def validate_website(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                return None
            if not (v.startswith("http://") or v.startswith("https://")):
                return None
        return v

    @property
    def emails(self) -> list[Contact]:
        return [c for c in self.contacts if c.contact_type == ContactType.EMAIL]

    @property
    def phones(self) -> list[Contact]:
        return [c for c in self.contacts if c.contact_type == ContactType.PHONE]

    @property
    def has_contacts(self) -> bool:
        return len(self.contacts) > 0

    def calculate_lead_score(self) -> LeadScore:
        """Calculate and set lead score based on current contacts."""
        has_email = len(self.emails) > 0
        has_phone = len(self.phones) > 0
        has_website = self.website is not None
        loc = self.primary_location
        has_address = loc is not None and loc.address is not None
        has_category = len(self.categories) > 0

        contact_methods = sum([
            has_email,
            has_phone,
            has_website,
            has_address,
        ])

        self.lead_score = LeadScore.calculate(
            has_email=has_email,
            has_phone=has_phone,
            has_website=has_website,
            has_address=has_address,
            has_category=has_category,
            distinct_contact_methods=contact_methods,
        )
        return self.lead_score