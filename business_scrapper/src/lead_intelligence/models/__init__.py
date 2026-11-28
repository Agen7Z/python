"""
Domain models for Lead Intelligence.

This package contains Pydantic models for:
- Search requests and parameters
- Business entities and contact information
- Processing outcomes and failures
- Provider responses (Serper, etc.)
- Search provider models (location, query, results, etc.)
"""
from .business import (
    Business,
    BusinessCategory,
    BusinessLocation,
    Contact,
    ContactType,
    ExtractionStatus,
    LeadQuality,
    LeadScore,
)
from .failures import (
    ExtractionOutcome,
    FailureReason,
    ProcessingFailure,
    ProviderError,
    ProviderErrorType,
)
from .search import (
    NormalizationError,
    NormalizedUrl,
    SearchLocation,
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)

__all__ = [
    # Search
    "SearchRequest",
    "SearchQuery",
    "SearchLocation",
    "SearchResult",
    "SearchPage",
    "SearchResponse",
    # URL normalization
    "NormalizedUrl",
    "NormalizationError",
    # Business
    "Business",
    "BusinessCategory",
    "BusinessLocation",
    "Contact",
    "ContactType",
    "ExtractionStatus",
    "LeadScore",
    "LeadQuality",
    # Failures
    "ProcessingFailure",
    "FailureReason",
    "ProviderError",
    "ProviderErrorType",
    "ExtractionOutcome",
]