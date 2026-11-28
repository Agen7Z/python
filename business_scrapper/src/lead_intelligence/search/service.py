"""
Search service for Lead Intelligence.

Orchestrates the search workflow: validating requests, delegating to the
Serper client, handling pagination, and returning structured responses.
"""

from pydantic import BaseModel, Field, ValidationError

from lead_intelligence.config import get_settings
from lead_intelligence.models import (
    SearchLocation,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from lead_intelligence.scraping.contact_discovery import (
    ContactDiscoveryConfig,
    ContactDiscoveryService,
)
from lead_intelligence.search.verification import (
    VerificationStatus,
    WebsiteVerifier,
)


class SearchServiceConfig(BaseModel):
    """Configuration for the search service."""
    default_max_results: int = Field(ge=1, le=100, default=20)
    default_max_pages: int | None = None
    enable_client_validation: bool = True
    validate_search_requests: bool = True
    # Verification settings
    enable_verification: bool = True
    verification_min_similarity: float = Field(default=0.6, ge=0.0, le=1.0)
    include_uncertain_in_results: bool = False
    custom_directories: frozenset[str] = Field(default_factory=frozenset)
    # Contact discovery settings
    enable_contact_discovery: bool = True
    contact_discovery_timeout: float = 10.0
    extract_emails: bool = True
    extract_phones: bool = True


class SearchService:
    """
    Service for executing searches with business discovery.

    Features:
    - Request validation and normalization
    - Provider client management
    - Duplicate detection across searches
    - Result aggregation and scoring
    - Error handling and fallback strategies
    """

    def __init__(self, config: SearchServiceConfig | None = None):
        self.config = config or SearchServiceConfig()
        self._search_client = None
        self._settings = get_settings()
        self._verifier = WebsiteVerifier(
            custom_directories=self.config.custom_directories,
            min_name_similarity=self.config.verification_min_similarity,
        )

    async def __aenter__(self) -> "SearchService":
        await self._ensure_client()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    async def close(self) -> None:
        """Clean up resources."""
        if self._search_client:
            await self._search_client.close()
            self._search_client = None

    async def _ensure_client(self) -> None:
        """Ensure search client is available."""
        if self._search_client is None:
            from .provider import SerperClient
            self._search_client = SerperClient()

    def _normalize_query(self, query: SearchQuery) -> SearchQuery:
        """Normalize and validate search query."""
        normalized_location = SearchLocation(
            country_code=query.location.country_code,
            city=query.location.city,
            district=query.location.district,
        )

        normalized_query = SearchQuery(
            location=normalized_location,
            query=query.query,
            max_results=query.max_results,
            language=query.language,
        )

        return normalized_query

    def _validate_request(self, request: SearchRequest) -> SearchRequest:
        """Validate and normalize search request."""
        if self.config.validate_search_requests:
            request.query = self._normalize_query(request.query)

        return request

    async def search(
        self,
        request: SearchRequest,
        max_pages: int | None = None,
        verify_websites: bool | None = None,
    ) -> SearchResponse:
        """
        Execute a search with the given request.

        Args:
            request: Search request containing query and metadata
            max_pages: Maximum number of pages to fetch
            verify_websites: Override config's enable_verification setting

        Returns:
            SearchResponse with aggregated results

        Raises:
            ValidationError: If request is invalid
            RuntimeError: If search fails
        """
        validated_request = self._validate_request(request)

        await self._ensure_client()

        if max_pages is None:
            max_pages = self.config.default_max_pages

        try:
            response = await self._search_client.search_all_pages(
                query=validated_request.query,
                max_pages=max_pages,
            )

            # Verify websites if enabled
            verification_enabled = (
                verify_websites if verify_websites is not None else self.config.enable_verification
            )
            if verification_enabled:
                response = await self._verify_response(response)

            return response

        except ValidationError:
            raise
        except Exception as e:
            raise RuntimeError(f"Search failed: {e}") from e

    async def _verify_response(self, response: SearchResponse) -> SearchResponse:
        """Verify websites in search response and optionally filter."""
        if not response.pages:
            return response

        # Flatten all results for batch verification
        all_results = []
        page_indices = []  # Track which page each result came from
        for page_idx, page in enumerate(response.pages):
            for result in page.results:
                all_results.append(result)
                page_indices.append(page_idx)

        if not all_results:
            return response

        # Run verification
        verifications = self._verifier.verify_batch(all_results)

        # Filter results based on verification status
        allowed_statuses = {VerificationStatus.VERIFIED}
        if self.config.include_uncertain_in_results:
            allowed_statuses.add(VerificationStatus.UNCERTAIN)

        # Build new pages with filtered results
        new_pages = []
        for _page_idx, page in enumerate(response.pages):
            filtered_results = []
            for _result_idx, result in enumerate(page.results):
                flat_idx = all_results.index(result) if result in all_results else -1
                if flat_idx >= 0 and verifications[flat_idx].status in allowed_statuses:
                    filtered_results.append(result)

            new_pages.append(page.model_copy(update={
                "results": filtered_results,
                "total_results": len(filtered_results),
            }))

        # Enable contact discovery if configured
        if self.config.enable_contact_discovery:
            # Initialize contact discovery service
            discovery_config = ContactDiscoveryConfig(
                timeout_seconds=self.config.contact_discovery_timeout,
                extract_emails=self.config.extract_emails,
                extract_phones=self.config.extract_phones,
            )
            async with ContactDiscoveryService(discovery_config) as discovery_service:
                # Extract contacts from verified websites
                outcomes = await discovery_service.discover_from_search_results(
                    filtered_results,
                    verify_websites=False,  # Already verified above
                )
                # Attach outcomes to results
                for result, outcome in zip(filtered_results, outcomes, strict=False):
                    result.contact_status = outcome.status
                    result.emails = [e["value"] for e in outcome.emails]
                    result.phones = [p["value"] for p in outcome.phones]
                    result.contact_errors = outcome.extraction_errors
                    result.contact_source_url = outcome.source_url
                    result.contact_extracted_at = outcome.extracted_at
                    result.contact_extraction_duration = outcome.extraction_duration_seconds

        return response.model_copy(update={
            "pages": new_pages,
            "total_results": sum(p.total_results for p in new_pages),
        })

    async def search_by_location(
        self,
        country_code: str,
        city: str,
        query: str,
        max_results: int = 20,
        requested_by: str = "system",
    ) -> SearchResponse:
        """
        Convenience method for location-based search.

        Args:
            country_code: ISO 3166-1 alpha-2 country code
            city: City name
            query: Search query string
            max_results: Maximum number of results
            requested_by: Identifier of the requester

        Returns:
            SearchResponse with search results
        """
        location = SearchLocation(
            country_code=country_code.upper(),
            city=city,
        )

        search_query = SearchQuery(
            location=location,
            query=query,
            max_results=max_results,
        )

        request = SearchRequest(
            query=search_query,
            requested_by=requested_by,
        )

        return await self.search(request)

    async def get_search_suggestions(
        self,
        partial_query: str,
        location_hint: SearchLocation | None = None,
    ) -> list[str]:
        """
        Get search suggestions based on partial query.

        Args:
            partial_query: Partial query string
            location_hint: Optional location hint

        Returns:
            List of suggested queries
        """
        await self._ensure_client()

        await self._search_client.get_rate_limit_info()

        suggestions = []

        if "company" not in partial_query.lower():
            suggestions.append(f"{partial_query} company")

        if "near" not in partial_query.lower() and location_hint:
            suggestions.append(
                f"{partial_query} near {location_hint.city}, {location_hint.country_code}"
            )

        if "tour" not in partial_query.lower():
            suggestions.append(f"{partial_query} tour")

        if "adventure" not in partial_query.lower():
            suggestions.append(f"{partial_query} adventure")

        return suggestions[:5]

    async def check_duplicates(
        self,
        existing_businesses: list[SearchResult],
        new_results: list[SearchResult],
    ) -> tuple[list[SearchResult], list[SearchResult]]:
        """
        Check for duplicates between existing and new search results.

        Args:
            existing_businesses: Existing search results
            new_results: New search results to check

        Returns:
            Tuple of (new_results, duplicates_found)
        """
        existing_place_ids = {business.place_id for business in existing_businesses}
        duplicates = []
        unique_results = []

        for business in new_results:
            if business.place_id in existing_place_ids:
                duplicates.append(business)
            else:
                unique_results.append(business)

        return unique_results, duplicates