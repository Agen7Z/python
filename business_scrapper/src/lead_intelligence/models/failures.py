"""
Failure and error models for Lead Intelligence.

These models capture processing failures, provider errors, and extraction
outcomes for observability and retry logic.
"""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .business import ExtractionStatus


class FailureReason(StrEnum):
    """Reasons why a business/contact extraction might fail."""
    # Network/connection failures
    CONNECTION_TIMEOUT = "connection_timeout"
    CONNECTION_REFUSED = "connection_refused"
    DNS_RESOLUTION_FAILED = "dns_resolution_failed"
    SSL_ERROR = "ssl_error"
    TOO_MANY_REDIRECTS = "too_many_redirects"

    # HTTP failures
    HTTP_4XX = "http_4xx"
    HTTP_5XX = "http_5xx"
    HTTP_429_RATE_LIMITED = "http_429_rate_limited"

    # Content failures
    CONTENT_TOO_LARGE = "content_too_large"
    INVALID_CONTENT_TYPE = "invalid_content_type"
    MALFORMED_HTML = "malformed_html"
    EMPTY_RESPONSE = "empty_response"

    # Security blocks
    SSRF_BLOCKED = "ssrf_blocked"
    PRIVATE_IP_BLOCKED = "private_ip_blocked"
    BLOCKED_BY_WAF = "blocked_by_waf"
    CAPTCHA_CHALLENGE = "captcha_challenge"

    # Extraction failures
    NO_CONTACT_PAGE_FOUND = "no_contact_page_found"
    NO_CONTACTS_EXTRACTED = "no_contacts_extracted"
    EXTRACTION_PARSE_ERROR = "extraction_parse_error"

    # Provider failures
    PROVIDER_ERROR = "provider_error"
    PROVIDER_RATE_LIMITED = "provider_rate_limited"
    PROVIDER_QUOTA_EXCEEDED = "provider_quota_exceeded"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_MALFORMED_RESPONSE = "provider_malformed_response"

    # Business logic
    DUPLICATE_BUSINESS = "duplicate_business"
    INVALID_BUSINESS_DATA = "invalid_business_data"
    EXTRACTION_SKIPPED = "extraction_skipped"

    # Unknown
    UNKNOWN = "unknown"


class ProviderErrorType(StrEnum):
    """Types of provider (Serper) errors."""
    AUTHENTICATION_FAILED = "authentication_failed"
    INVALID_REQUEST = "invalid_request"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXCEEDED = "quota_exceeded"
    SERVER_ERROR = "server_error"
    MALFORMED_RESPONSE = "malformed_response"
    UNKNOWN = "unknown"


class ProviderError(BaseModel):
    """
    Error from external provider (Serper Places API).

    Includes classification for retry logic.
    """
    error_type: ProviderErrorType
    message: Annotated[str, Field(min_length=1)]
    status_code: int | None = None
    provider_error_code: str | None = None
    retry_after_seconds: int | None = None
    raw_response: dict[str, Any] | None = None
    occurred_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def is_retryable(self) -> bool:
        """Whether this error should trigger a retry."""
        return self.error_type in {
            ProviderErrorType.RATE_LIMITED,
            ProviderErrorType.SERVER_ERROR,
        }

    @property
    def is_fatal(self) -> bool:
        """Whether this error should stop processing entirely."""
        return self.error_type in {
            ProviderErrorType.AUTHENTICATION_FAILED,
            ProviderErrorType.QUOTA_EXCEEDED,
        }


class ProcessingFailure(BaseModel):
    """
    Record of a processing failure for a specific business or URL.

    Used for tracking, debugging, and deciding whether to retry.
    """
    id: int | None = None  # Database ID
    business_id: int | None = None  # FK to business if applicable
    url: str | None = None  # URL that failed
    failure_reason: FailureReason
    error_message: Annotated[str, Field(min_length=1)]
    error_details: dict[str, Any] | None = None
    stage: Annotated[str, Field(
        min_length=1,
        description="Pipeline stage: search, fetch, extract, merge, score, export"
    )]
    attempt_number: Annotated[int, Field(ge=1, default=1)]
    is_retryable: bool = True
    occurred_at: datetime = Field(default_factory=datetime.utcnow)
    resolved_at: datetime | None = None
    resolution: str | None = None

    @property
    def age_seconds(self) -> float:
        """Age of failure in seconds."""
        from datetime import datetime as dt
        return (dt.utcnow() - self.occurred_at).total_seconds()


class ExtractionOutcome(BaseModel):
    """
    Outcome of contact extraction for a single business.

    Captures both success and failure details for reporting.
    """
    business_id: int | None = None
    provider_place_id: str
    business_name: str
    status: ExtractionStatus
    contacts_found: Annotated[int, Field(ge=0, default=0)]
    emails_found: Annotated[int, Field(ge=0, default=0)]
    phones_found: Annotated[int, Field(ge=0, default=0)]
    pages_fetched: Annotated[int, Field(ge=0, default=0)]
    fetch_duration_seconds: Annotated[float, Field(ge=0.0, default=0.0)]
    failures: Annotated[list[ProcessingFailure], Field(default_factory=list)]
    source_urls: Annotated[list[str], Field(default_factory=list)]
    completed_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def is_success(self) -> bool:
        return self.status == ExtractionStatus.COMPLETE

    @property
    def is_partial(self) -> bool:
        return self.status == ExtractionStatus.PARTIAL

    @property
    def has_failures(self) -> bool:
        return len(self.failures) > 0