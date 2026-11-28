"""
Serper Places API client for Lead Intelligence.

Implements bounded retries, rate limiting, error handling, and pagination
for the Serper Places API. Uses httpx for HTTP requests with configurable
timeouts and headers.
"""
import asyncio
import time
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Any

import httpx
from pydantic import BaseModel, Field

from lead_intelligence.config import get_settings
from lead_intelligence.models import (
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)


class SerperRateLimitInfo(BaseModel):
    """Serper API rate limit information."""
    limit: Annotated[int, Field(ge=0)]
    remaining: Annotated[int, Field(ge=0)]
    reset_time: Annotated[datetime, Field(default_factory=datetime.utcnow)]

    @property
    def is_expired(self) -> bool:
        return datetime.utcnow() >= self.reset_time

    @property
    def time_until_reset_seconds(self) -> float:
        return max(0.0, (self.reset_time - datetime.utcnow()).total_seconds())


class SerperClientConfig(BaseModel):
    """Configuration for the Serper client."""
    api_key: str = Field(min_length=1)
    base_url: str = Field(default="https://google.serper.dev")
    timeout_seconds: float = Field(default=30.0, ge=1.0, le=60.0)
    max_retries: int = Field(default=3, ge=0, le=10)
    rate_limit_rps: float = Field(default=10.0, ge=0.1, le=100.0)
    monthly_budget_usd: float = Field(default=100.0, ge=0.0)
    max_results_per_query: int = Field(default=100, ge=1, le=100)
    user_agent: str = Field(default="LeadIntelligence/0.1 (+https://yourcompany.com/bot)")

    # Circuit breaker settings
    circuit_breaker_failure_threshold: int = Field(default=3, ge=1, le=10)
    circuit_breaker_timeout_seconds: int = Field(default=60, ge=10, le=300)

    # Retry settings
    retry_backoff_base_seconds: float = Field(default=1.0, ge=0.1, le=10.0)
    retry_backoff_max_seconds: float = Field(default=30.0, ge=1.0, le=60.0)
    retry_jitter_factor: float = Field(
        default=0.1,
        ge=0.0,
        le=1.0,
    )


class SerperClientState(StrEnum):
    """Circuit breaker states."""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class SerperClient:
    """
    Client for the Serper Places API with circuit breaker and retry logic.

    Features:
    - Exponential backoff with jitter
    - Circuit breaker for transient failures
    - Rate limiting and budget tracking
    - Structured error handling
    - Automatic pagination
    """

    def __init__(self, config: SerperClientConfig | None = None):
        self.config = config or SerperClientConfig(
            api_key=get_settings().serper_api_key,
            base_url=get_settings().serper_base_url,
            timeout_seconds=get_settings().serper_timeout_seconds,
            max_retries=get_settings().serper_max_retries,
            rate_limit_rps=get_settings().serper_rate_limit_rps,
            monthly_budget_usd=get_settings().serper_monthly_budget_usd,
            max_results_per_query=100,
            circuit_breaker_failure_threshold=3,
            circuit_breaker_timeout_seconds=60,
            retry_backoff_base_seconds=1.0,
            retry_backoff_max_seconds=30.0,
            retry_jitter_factor=0.1,
        )
        self._rate_limit_info: SerperRateLimitInfo | None = None
        self._circuit_breaker_state = SerperClientState.CLOSED
        self._failure_count = 0
        self._last_failure_time: datetime | None = None
        self._client: httpx.AsyncClient | None = None
        self._credits_used_usd: float = 0.0

    async def __aenter__(self) -> "SerperClient":
        await self._ensure_client()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    async def close(self) -> None:
        """Clean up HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _ensure_client(self) -> None:
        """Ensure HTTP client is ready."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.config.timeout_seconds,
                headers={
                    "X-API-Key": self.config.api_key,
                    "User-Agent": self.config.user_agent,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                limits=httpx.Limits(
                    max_keepalive_connections=10,
                    max_connections=20,
                    keepalive_expiry=30.0,
                ),
            )

    async def _check_circuit_breaker(self) -> bool:
        """Check if circuit breaker allows requests."""
        if self._circuit_breaker_state == SerperClientState.OPEN:
            if self._last_failure_time:
                time_since_failure = (datetime.utcnow() - self._last_failure_time).total_seconds()
                if time_since_failure >= self.config.circuit_breaker_timeout_seconds:
                    self._circuit_breaker_state = SerperClientState.HALF_OPEN
                    self._failure_count = 0
                else:
                    return False

        return True

    async def _record_failure(self) -> None:
        """Record a failure for circuit breaker tracking."""
        self._failure_count += 1
        self._last_failure_time = datetime.utcnow()

        if self._failure_count >= self.config.circuit_breaker_failure_threshold:
            self._circuit_breaker_state = SerperClientState.OPEN

    async def _record_success(self) -> None:
        """Record a success for circuit breaker tracking."""
        if self._circuit_breaker_state == SerperClientState.HALF_OPEN:
            self._circuit_breaker_state = SerperClientState.CLOSED
            self._failure_count = 0
            self._last_failure_time = None

    def _calculate_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff with jitter."""
        base = self.config.retry_backoff_base_seconds ** attempt
        max_backoff = self.config.retry_backoff_max_seconds
        backoff = min(base, max_backoff)

        if self.config.retry_jitter_factor > 0:
            jitter = backoff * self.config.retry_jitter_factor
            backoff += (jitter * 2) - jitter

        return backoff

    async def _wait_for_rate_limit(self) -> None:
        """Wait if we're approaching rate limit."""
        if self._rate_limit_info and not self._rate_limit_info.is_expired:
            wait_time = self._rate_limit_info.time_until_reset_seconds
            if wait_time > 0:
                await asyncio.sleep(wait_time)

    async def _update_rate_limit_info(self, response: httpx.Response) -> None:
        """Update rate limit information from response headers."""
        if "X-RateLimit-Limit" in response.headers:
            limit = int(response.headers["X-RateLimit-Limit"])
        else:
            limit = 100  # Default assumption

        if "X-RateLimit-Remaining" in response.headers:
            remaining = int(response.headers["X-RateLimit-Remaining"])
        else:
            remaining = limit

        if "X-RateLimit-Reset" in response.headers:
            reset_timestamp = int(response.headers["X-RateLimit-Reset"])
            reset_time = datetime.fromtimestamp(reset_timestamp)
        else:
            reset_time = datetime.utcnow() + timedelta(seconds=60)

        self._rate_limit_info = SerperRateLimitInfo(
            limit=limit,
            remaining=remaining,
            reset_time=reset_time,
        )

    async def _update_credits_used(self, response: httpx.Response) -> None:
        """Update credits used from response headers."""
        if "X-Credits-Used" in response.headers:
            credits_used = float(response.headers["X-Credits-Used"])
            self._credits_used_usd += credits_used

        if self._credits_used_usd > self.config.monthly_budget_usd:
            raise RuntimeError("Serper API monthly budget exceeded")

    async def search(
        self,
        query: SearchQuery,
        page: int = 1,
        page_token: str | None = None,
    ) -> SearchPage:
        """
        Execute a Serper Places search.

        Args:
            query: Search query parameters
            page: Page number (1-indexed)
            page_token: Optional pagination token

        Returns:
            SearchPage with results and pagination info
        """
        if not await self._check_circuit_breaker():
            raise RuntimeError("Circuit breaker is open")

        await self._wait_for_rate_limit()

        params = {
            "q": query.query,
            "gl": query.location.country_code,
            "hl": query.language,
            "num": query.max_results,
            "page": page,
        }

        if page_token:
            params["pageToken"] = page_token

        headers = {
            "X-API-Key": self.config.api_key,
            "User-Agent": self.config.user_agent,
        }

        for attempt in range(self.config.max_retries + 1):
            try:
                await self._ensure_client()
                response = await self._client.get(
                    f"{self.config.base_url}/places/v1/search",
                    params=params,
                    headers=headers,
                )

                await self._update_rate_limit_info(response)
                await self._update_credits_used(response)

                if response.status_code == 429:
                    await self._record_failure()
                    if attempt < self.config.max_retries:
                        retry_after = int(
                            response.headers.get("Retry-After", self._calculate_backoff(attempt))
                        )
                        await asyncio.sleep(retry_after)
                        continue
                    else:
                        raise RuntimeError("Rate limit exceeded after max retries")

                response.raise_for_status()

                data = response.json()

                await self._record_success()

                return self._parse_search_response(data, query, page, page_token)

            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500:
                    await self._record_failure()
                    if attempt < self.config.max_retries:
                        backoff = self._calculate_backoff(attempt)
                        await asyncio.sleep(backoff)
                        continue
                    else:
                        raise RuntimeError("Search failed after max retries") from e
                raise

            except (httpx.ConnectError, httpx.TimeoutException):
                await self._record_failure()
                if attempt < self.config.max_retries:
                    backoff = self._calculate_backoff(attempt)
                    await asyncio.sleep(backoff)
                    continue
                raise

            except Exception:
                await self._record_failure()
                if attempt < self.config.max_retries:
                    backoff = self._calculate_backoff(attempt)
                    await asyncio.sleep(backoff)
                    continue
                raise

        raise RuntimeError("Search failed after max retries")

    def _parse_search_response(
        self,
        data: dict[str, Any],
        query: SearchQuery,
        page: int,
        page_token: str | None = None,
    ) -> SearchPage:
        """Parse Serper API response to SearchPage."""
        del query, page_token  # unused in this parser variant
        search_results = []

        for place in data.get("organic", []):
            address_obj = place.get("address")
            address = address_obj.get("formattedAddress") if address_obj else None
            rating = float(place.get("rating", 0)) if place.get("rating") else None
            reviews_obj = place.get("reviews")
            review_count = reviews_obj.get("total") if reviews_obj else None
            coords_obj = place.get("coordinates")
            latitude = float(coords_obj.get("latitude", 0)) if coords_obj else None
            longitude = float(coords_obj.get("longitude", 0)) if coords_obj else None
            result = SearchResult(
                place_id=place.get("placeId", f"unknown_{page}_{len(search_results)}"),
                name=place.get("title", ""),
                address=address,
                categories=[place.get("category", "")],
                website=place.get("website"),
                phone=place.get("phone"),
                rating=rating,
                review_count=review_count,
                latitude=latitude,
                longitude=longitude,
                provider_data={"organic": place},
            )
            search_results.append(result)

        has_next = data.get("hasNextPage", False)
        next_token = data.get("nextPageToken")

        return SearchPage(
            results=search_results,
            page_number=page,
            total_results=len(search_results),
            has_next_page=has_next,
            next_page_token=next_token,
            provider_metadata={"raw_response": data},
        )

    async def search_all_pages(
        self,
        query: SearchQuery,
        max_pages: int | None = None,
    ) -> SearchResponse:
        """
        Execute a search across all pages until complete or max_pages reached.

        Args:
            query: Search query parameters
            max_pages: Maximum number of pages to fetch (None for unlimited)

        Returns:
            SearchResponse with aggregated results
        """
        pages: list[SearchPage] = []
        start_time = time.time()

        page = 1
        page_token = None

        while max_pages is None or len(pages) < max_pages:
            page_data = await self.search(query, page, page_token)
            pages.append(page_data)

            if not page_data.has_next_page:
                break

            page_token = page_data.next_page_token
            page += 1

        total_results = sum(page.total_results for page in pages)
        fetch_duration = time.time() - start_time

        request = SearchRequest(
            query=query,
            requested_by="system",
            idempotency_key=f"{query.signature}_{int(start_time)}",
        )

        return SearchResponse(
            request=request,
            pages=pages,
            total_results=total_results,
            fetch_duration_seconds=fetch_duration,
            provider_credits_used=self._credits_used_usd,
            errors=[],
        )

    async def get_rate_limit_info(self) -> SerperRateLimitInfo | None:
        """Get current rate limit information."""
        await self._ensure_client()
        await self._wait_for_rate_limit()

        response = await self._client.get(
            f"{self.config.base_url}/places/v1/search",
            params={"q": "test", "gl": "US", "hl": "en", "num": 1},
        )

        await self._update_rate_limit_info(response)
        return self._rate_limit_info

    async def get_credits_used(self) -> float:
        """Get credits used for current session."""
        return self._credits_used_usd