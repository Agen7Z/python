"""
Search-related models for the Lead Intelligence platform.

These models define the search request/response contracts used throughout
the pipeline, from user input to provider interaction to result storage.
"""
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, field_validator


class NormalizedUrl(BaseModel):
    """
    Normalized and validated URL for safe fetching.

    Includes original, normalized, and canonical forms for deduplication.
    """
    original: Annotated[str, Field(description="Original URL as provided")]
    normalized: Annotated[str, Field(description="Normalized URL with safety checks applied")]
    canonical: Annotated[str, Field(description="Canonical form for deduplication")]
    scheme: Annotated[str, Field(description="URL scheme (http/https)")]
    host: Annotated[str, Field(description="Hostname (lowercase)")]
    port: Annotated[int | None, Field(description="Port if non-standard")]
    path: Annotated[str, Field(description="Normalized path")]
    query: Annotated[str, Field(description="Query string")]
    fragment: Annotated[str, Field(description="URL fragment")]


class NormalizationError(BaseModel):
    """
    Error details for a failed URL normalization.

    Used for tracking and debugging normalization failures.
    """
    url: Annotated[
        str, Field(description="The URL that failed normalization")
    ]
    error: Annotated[str, Field(description="Error message")]
    error_type: Annotated[
        str,
        Field(description="Type of error (validation, ssrf, scheme, port, etc.)"),
    ]


class SearchLocation(BaseModel):
    """
    Geographic search target.

    Uses ISO 3166-1 alpha-2 country codes for consistency.
    City is free text but should be normalized for deduplication.
    """
    country_code: Annotated[
        str,
        Field(
            min_length=2,
            max_length=2,
            pattern=r"^[A-Z]{2}$",
            description="ISO 3166-1 alpha-2 country code (e.g., 'US', 'FR', 'JP')",
        ),
    ]
    city: Annotated[
        str,
        Field(
            min_length=1,
            max_length=100,
            description="City name for search",
        ),
    ]
    district: Annotated[
        str,
        Field(max_length=100, description="Optional district/state/region for disambiguation"),
    ] | None = None

    @field_validator("country_code", mode="before")
    @classmethod
    def validate_country_code(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.upper()
        return v

    @field_validator("city", mode="before")
    @classmethod
    def validate_city(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().title()
        return v

    @property
    def normalized_key(self) -> str:
        """Generate a normalized key for deduplication."""
        parts = [self.country_code, self.city.lower()]
        if self.district:
            parts.append(self.district.lower())
        return "|".join(parts)

    def __hash__(self) -> int:
        return hash(self.normalized_key)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SearchLocation):
            return NotImplemented
        return self.normalized_key == other.normalized_key


class SearchQuery(BaseModel):
    """
    Search query parameters.

    Combines location with business category/query and result limits.
    """
    location: SearchLocation
    query: Annotated[str, Field(
        min_length=1,
        max_length=200,
        description="Search query (e.g., 'trekking company', 'adventure tour operator')"
    )]
    max_results: Annotated[int, Field(
        ge=1,
        le=100,
        description="Maximum number of results to return (1-100)"
    )] = 20
    language: Annotated[str, Field(
        min_length=2,
        max_length=5,
        pattern=r"^[a-z]{2}(-[A-Z]{2})?$",
        description="Language code for results (e.g., 'en', 'en-US', 'fr')"
    )] = "en"

    @field_validator("query")
    @classmethod
    def validate_query(cls, v: str) -> str:
        return v.strip()

    @property
    def signature(self) -> str:
        """Generate a signature for duplicate detection."""
        return (
            f"{self.location.normalized_key}"
            f"|{self.query.lower()}"
            f"|{self.max_results}"
            f"|{self.language}"
        )


class SearchRequest(BaseModel):
    """
    Complete search request from user/API.

    Includes the query parameters plus metadata for tracking.
    """
    query: SearchQuery
    requested_by: Annotated[str, Field(
        min_length=1,
        max_length=100,
        description="Identifier of the user/requester"
    )]
    idempotency_key: Annotated[
        str,
        Field(max_length=64, description="Optional client-provided key for idempotent requests"),
    ] | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    def get_duplicate_signature(self) -> str:
        """Get the signature used for duplicate detection."""
        return self.query.signature


class SearchResult(BaseModel):
    """
    Individual business result from search provider.

    Represents a raw result before contact extraction and enrichment.
    """
    place_id: Annotated[str, Field(
        min_length=1,
        description="Provider's unique identifier for this place"
    )]
    name: Annotated[str, Field(
        min_length=1,
        max_length=200,
        description="Business name as returned by provider"
    )]
    address: Annotated[
        str,
        Field(max_length=500, description="Formatted address from provider"),
    ] | None = None
    categories: Annotated[
        list[str],
        Field(default_factory=list, description="Business categories from provider"),
    ]
    website: Annotated[
        str,
        Field(max_length=500, description="Business website URL if provided"),
    ] | None = None
    phone: Annotated[
        str,
        Field(max_length=50, description="Phone number as returned by provider"),
    ] | None = None
    rating: Annotated[
        float,
        Field(ge=0.0, le=5.0, description="Average rating if available"),
    ] | None = None
    review_count: Annotated[
        int,
        Field(ge=0, description="Number of reviews if available"),
    ] | None = None
    latitude: Annotated[
        float,
        Field(ge=-90.0, le=90.0, description="Latitude coordinate"),
    ] | None = None
    longitude: Annotated[
        float,
        Field(ge=-180.0, le=180.0, description="Longitude coordinate"),
    ] | None = None
    provider_data: Annotated[
        dict[str, Any],
        Field(default_factory=dict, description="Raw provider data for provenance/debugging"),
    ]
    # Contact discovery fields - added during extraction pipeline
    contact_status: Annotated[
        str,
        Field(
            default="not_attempted",
            description=(
                "Status of contact extraction: not_attempted, complete, partial, "
                "no_contacts_found, blocked, failed"
            ),
        ),
    ] = "not_attempted"
    emails: Annotated[
        list[str],
        Field(default_factory=list, description="Extracted email addresses"),
    ]
    phones: Annotated[
        list[str],
        Field(default_factory=list, description="Extracted phone numbers (E.164 format)"),
    ]
    contact_errors: Annotated[
        list[str],
        Field(default_factory=list, description="Errors encountered during contact extraction"),
    ]
    contact_source_url: Annotated[
        str,
        Field(default="", description="Source URL from which contacts were extracted"),
    ] = ""
    contact_extracted_at: Annotated[
        datetime,
        Field(
            default_factory=datetime.utcnow,
            description="Timestamp when contacts were extracted",
        ),
    ]
    contact_extraction_duration: Annotated[
        float,
        Field(default=0.0, ge=0.0, description="Duration of contact extraction in seconds"),
    ] = 0.0

    @field_validator("website")
    @classmethod
    def validate_website(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                return None
            # Basic URL validation - must have scheme and at least one character after
            if not (v.startswith("http://") or v.startswith("https://")):
                return None
            # Ensure there's at least something after the scheme
            if v in ("http://", "https://"):
                return None
        return v


class SearchPage(BaseModel):
    """
    Single page of search results from provider.

    Includes pagination metadata.
    """
    results: Annotated[list[SearchResult], Field(
        default_factory=list,
        description="Business results on this page"
    )]
    page_number: Annotated[int, Field(
        ge=1,
        description="Page number (1-indexed)"
    )]
    total_results: Annotated[int, Field(
        ge=0,
        description="Total results reported by provider"
    )]
    has_next_page: Annotated[bool, Field(
        default=False,
        description="Whether another page exists"
    )]
    next_page_token: Annotated[str, Field(description="Token for fetching next page")] | None = None
    provider_metadata: Annotated[dict[str, Any], Field(
        default_factory=dict,
        description="Provider-specific pagination metadata"
    )]

    @property
    def all_results(self) -> list[SearchResult]:
        """Return all results on this page (alias for results)."""
        return self.results.copy()


class SearchResponse(BaseModel):
    """
    Complete search response aggregating all pages.

    This is the output of the search service before extraction.
    """
    request: SearchRequest
    pages: Annotated[list[SearchPage], Field(
        default_factory=list,
        description="All pages fetched"
    )]
    total_results: Annotated[int, Field(
        ge=0,
        description="Total unique results across all pages"
    )]
    fetch_duration_seconds: Annotated[float, Field(
        ge=0.0,
        description="Total time spent fetching from provider"
    )]
    provider_credits_used: Annotated[int, Field(
        ge=0,
        description="Provider API credits consumed"
    )]
    errors: Annotated[list[str], Field(
        default_factory=list,
        description="Non-fatal errors encountered during search"
    )]

    @property
    def all_results(self) -> list[SearchResult]:
        """Flatten all results from all pages."""
        return [result for page in self.pages for result in page.results]

    @property
    def is_partial(self) -> bool:
        """Whether the search completed with errors or was truncated (more pages exist)."""
        return len(self.errors) > 0 or any(page.has_next_page for page in self.pages)