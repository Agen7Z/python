"""
Unit tests for Serper Places API provider.

These tests mock httpx.AsyncClient to verify:
- Payload construction
- Retry logic with exponential backoff
- Rate limiting handling
- Circuit breaker behavior
- Redirect handling
- Pagination
- Error mapping
"""

import asyncio
import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from lead_intelligence.config import get_settings
from lead_intelligence.models import SearchLocation, SearchPage, SearchQuery
from lead_intelligence.search.provider import SerperClient, SerperClientConfig, SerperClientState

# Fixtures

@pytest.fixture
def mock_settings(monkeypatch):
    """Mock settings for tests."""
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("API_SECRET_KEY", "b" * 32)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/testdb")
    monkeypatch.setenv("SERPER_API_KEY", "test-api-key-12345")
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def sample_query():
    """Sample search query for tests."""
    return SearchQuery(
        location=SearchLocation(country_code="US", city="New York"),
        query="adventure tour company",
        max_results=20,
        language="en",
    )


@pytest.fixture
def serper_client(mock_settings):
    """Create a SerperClient with test config."""
    config = SerperClientConfig(
        api_key="test-api-key-12345",
        base_url="https://test.serper.dev",
        timeout_seconds=5.0,
        max_retries=3,
        rate_limit_rps=10.0,
        monthly_budget_usd=100.0,
        max_results_per_query=20,
        circuit_breaker_failure_threshold=3,
        circuit_breaker_timeout_seconds=60,
        retry_backoff_base_seconds=0.1,
        retry_backoff_max_seconds=1.0,
        retry_jitter_factor=0.0,
    )
    return SerperClient(config=config)


@pytest.fixture
def mock_response():
    """Create a mock httpx.Response."""
    def _create(data: dict, status_code: int = 200, headers: dict = None):
        response = MagicMock(spec=httpx.Response)
        response.status_code = status_code
        # Use a very old reset time to ensure rate limit is always expired
        default_headers = {
            "X-RateLimit-Limit": "100",
            "X-RateLimit-Remaining": "99",
            "X-RateLimit-Reset": "0",
        }
        response.headers = headers or default_headers
        response.json.return_value = data
        response.raise_for_status = MagicMock()
        if status_code >= 400:
            response.raise_for_status.side_effect = httpx.HTTPStatusError(
                f"HTTP {status_code}", request=MagicMock(), response=response
            )
        return response
    return _create


# Tests

class TestSerperClientInitialization:
    """Test SerperClient initialization and configuration."""

    def test_client_creation_with_config(self, mock_settings):
        """Test client creation with explicit config."""
        config = SerperClientConfig(
            api_key="test-key",
            base_url="https://custom.serper.dev",
            timeout_seconds=30.0,
            max_retries=5,
        )
        client = SerperClient(config=config)
        assert client.config.api_key == "test-key"
        assert client.config.base_url == "https://custom.serper.dev"
        assert client.config.timeout_seconds == 30.0
        assert client.config.max_retries == 5

    def test_client_creation_from_settings(self, mock_settings):
        """Test client creation using settings."""
        client = SerperClient()
        assert client.config.api_key == "test-api-key-12345"
        assert client.config.base_url == "https://google.serper.dev"

    def test_initial_state(self, serper_client):
        """Test initial circuit breaker state."""
        assert serper_client._circuit_breaker_state == SerperClientState.CLOSED
        assert serper_client._failure_count == 0
        assert serper_client._last_failure_time is None
        assert serper_client._credits_used_usd == 0.0


class TestSerperClientSearch:
    """Test basic search functionality."""

    @pytest.mark.asyncio
    async def test_search_success(self, serper_client, sample_query, mock_response):
        """Test successful search returns parsed results."""
        mock_data = {
            "organic": [
                {
                    "placeId": "ChIJ123",
                    "title": "Adventure Tours Inc",
                    "address": {"formattedAddress": "123 Main St, New York, NY"},
                    "category": "Tour Operator",
                    "website": "https://adventure-tours.com",
                    "phone": "+1-555-1234",
                    "rating": 4.5,
                    "reviews": {"total": 42},
                    "coordinates": {"latitude": 40.7128, "longitude": -74.0060},
                }
            ],
            "hasNextPage": False,
            "nextPageToken": None,
        }

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert isinstance(page, SearchPage)
        assert page.page_number == 1
        assert len(page.results) == 1
        assert page.results[0].place_id == "ChIJ123"
        assert page.results[0].name == "Adventure Tours Inc"
        assert page.results[0].website == "https://adventure-tours.com"
        assert page.results[0].rating == 4.5
        assert page.has_next_page is False

    @pytest.mark.asyncio
    async def test_search_payload_construction(self, serper_client, sample_query, mock_response):
        """Test that search constructs correct query parameters."""
        mock_data = {"organic": [], "hasNextPage": False}

        captured_params = {}

        async def capture_get(url, params, headers):
            captured_params.update(params)
            return mock_response(mock_data)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=capture_get)
            serper_client._client = mock_client

            await serper_client.search(sample_query, page=2, page_token="token123")

        assert captured_params["q"] == "adventure tour company"
        assert captured_params["gl"] == "US"
        assert captured_params["hl"] == "en"
        assert captured_params["num"] == 20
        assert captured_params["page"] == 2
        assert captured_params["pageToken"] == "token123"

    @pytest.mark.asyncio
    async def test_search_headers(self, serper_client, sample_query, mock_response):
        """Test that search includes correct headers."""
        mock_data = {"organic": [], "hasNextPage": False}

        captured_headers = {}

        async def capture_get(url, params, headers):
            captured_headers.update(headers)
            return mock_response(mock_data)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=capture_get)
            serper_client._client = mock_client

            await serper_client.search(sample_query)

        assert captured_headers["X-API-Key"] == "test-api-key-12345"
        assert "User-Agent" in captured_headers


class TestSerperClientRetries:
    """Test retry logic with exponential backoff."""

    @pytest.mark.asyncio
    async def test_retry_on_5xx(self, serper_client, sample_query, mock_response):
        """Test retry on 5xx server errors."""
        call_count = 0

        async def flaky_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                return mock_response({}, status_code=500)
            return mock_response({"organic": [], "hasNextPage": False}, status_code=200)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=flaky_get)
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert call_count == 3
        assert isinstance(page, SearchPage)

    @pytest.mark.asyncio
    async def test_retry_on_timeout(self, serper_client, sample_query, mock_response):
        """Test retry on timeout errors."""
        call_count = 0

        async def flaky_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise httpx.TimeoutException("Request timed out")
            return mock_response({"organic": [], "hasNextPage": False})

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=flaky_get)
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert call_count == 2
        assert isinstance(page, SearchPage)

    @pytest.mark.asyncio
    async def test_retry_on_connection_error(self, serper_client, sample_query, mock_response):
        """Test retry on connection errors."""
        call_count = 0

        async def flaky_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise httpx.ConnectError("Connection failed")
            return mock_response({"organic": [], "hasNextPage": False})

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=flaky_get)
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert call_count == 2

    @pytest.mark.asyncio
    async def test_no_retry_on_4xx(self, serper_client, sample_query, mock_response):
        """Test no retry on 4xx client errors."""
        call_count = 0

        async def failing_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return mock_response({"error": "Invalid query"}, status_code=400)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=failing_get)
            serper_client._client = mock_client

            with pytest.raises(httpx.HTTPStatusError):
                await serper_client.search(sample_query)

        assert call_count == 1  # No retry on 4xx

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self, serper_client, sample_query, mock_response):
        """Test exception raised after max retries exceeded."""
        call_count = 0

        async def always_fail(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return mock_response({}, status_code=500)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=always_fail)
            serper_client._client = mock_client

            with pytest.raises(RuntimeError, match="Search failed after max retries"):
                await serper_client.search(sample_query)

        assert call_count == 4  # Initial + 3 retries


class TestSerperClientRateLimiting:
    """Test rate limiting handling."""

    @pytest.mark.asyncio
    async def test_rate_limit_429_with_retry_after(
        self, serper_client, sample_query, mock_response
    ):
        """Test handling of 429 with Retry-After header."""
        call_count = 0

        async def rate_limited_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_response(
                    {},
                    status_code=429,
                    headers={"Retry-After": "0"}  # Immediate retry for test
                )
            return mock_response({"organic": [], "hasNextPage": False})

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=rate_limited_get)
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert call_count == 2
        assert isinstance(page, SearchPage)

    @pytest.mark.asyncio
    async def test_rate_limit_exhausted(self, serper_client, sample_query, mock_response):
        """Test exception when rate limit retries exhausted."""
        call_count = 0

        async def always_rate_limited(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return mock_response(
                {},
                status_code=429,
                headers={"Retry-After": "0"}
            )

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=always_rate_limited)
            serper_client._client = mock_client

            with pytest.raises(RuntimeError, match="Rate limit exceeded after max retries"):
                await serper_client.search(sample_query)

        assert call_count == 4  # Initial + 3 retries


class TestSerperClientCircuitBreaker:
    """Test circuit breaker behavior."""

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_threshold(
        self, serper_client, sample_query, mock_response
    ):
        """Test circuit breaker opens after failure threshold."""
        # Make failures happen
        async def always_fail(*args, **kwargs):
            return mock_response({}, status_code=500)

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=always_fail)
            serper_client._client = mock_client

            # Fail 3 times (threshold = 3)
            for _ in range(3):
                try:
                    await serper_client.search(sample_query)
                except Exception:
                    pass

        assert serper_client._circuit_breaker_state == SerperClientState.OPEN

    @pytest.mark.asyncio
    async def test_circuit_breaker_blocks_requests_when_open(
        self, serper_client, sample_query, mock_response
    ):
        """Test circuit breaker blocks requests when open."""
        # Force open state
        serper_client._circuit_breaker_state = SerperClientState.OPEN
        serper_client._last_failure_time = datetime.utcnow()

        with pytest.raises(RuntimeError, match="Circuit breaker is open"):
            await serper_client.search(sample_query)

    @pytest.mark.asyncio
    async def test_circuit_breaker_half_open_after_timeout(
        self, serper_client, sample_query, mock_response
    ):
        """Test circuit breaker transitions to half-open after timeout."""
        serper_client._circuit_breaker_state = SerperClientState.OPEN
        serper_client._last_failure_time = datetime.utcnow()
        serper_client.config.circuit_breaker_timeout_seconds = 0  # Immediate

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(
                return_value=mock_response({"organic": [], "hasNextPage": False})
            )
            serper_client._client = mock_client

            await serper_client.search(sample_query)

        assert serper_client._circuit_breaker_state == SerperClientState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_closes_on_success_in_half_open(
        self, serper_client, sample_query, mock_response
    ):
        """Test circuit breaker closes on success in half-open state."""
        serper_client._circuit_breaker_state = SerperClientState.HALF_OPEN
        serper_client._failure_count = 1

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(
                return_value=mock_response({"organic": [], "hasNextPage": False})
            )
            serper_client._client = mock_client

            await serper_client.search(sample_query)

        assert serper_client._circuit_breaker_state == SerperClientState.CLOSED
        assert serper_client._failure_count == 0


class TestSerperClientPagination:
    """Test pagination handling."""

    @pytest.mark.asyncio
    async def test_search_all_pages_single(self, serper_client, sample_query, mock_response):
        """Test search_all_pages with single page."""
        mock_data = {"organic": [{"placeId": "1", "title": "Biz"}], "hasNextPage": False}

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            response = await serper_client.search_all_pages(sample_query, max_pages=1)

        assert response.total_results == 1
        assert len(response.pages) == 1

    @pytest.mark.asyncio
    async def test_search_all_pages_multiple(self, serper_client, sample_query, mock_response):
        """Test search_all_pages with multiple pages."""
        call_count = 0

        async def paginated_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_response({
                    "organic": [{"placeId": "1", "title": "Biz 1"}],
                    "hasNextPage": True,
                    "nextPageToken": "token2"
                })
            return mock_response({
                "organic": [{"placeId": "2", "title": "Biz 2"}],
                "hasNextPage": False,
            })

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=paginated_get)
            serper_client._client = mock_client

            response = await serper_client.search_all_pages(sample_query, max_pages=5)

        assert response.total_results == 2
        assert len(response.pages) == 2
        assert response.pages[0].next_page_token == "token2"

    @pytest.mark.asyncio
    async def test_search_all_pages_max_pages_limit(
        self, serper_client, sample_query, mock_response
    ):
        """Test search_all_pages respects max_pages limit."""
        async def always_has_next(*args, **kwargs):
            return mock_response({
                "organic": [{"placeId": str(call_count), "title": f"Biz {call_count}"}],
                "hasNextPage": True,
                "nextPageToken": f"token{call_count + 1}"
            })

        call_count = 0
        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=always_has_next)
            serper_client._client = mock_client

            response = await serper_client.search_all_pages(sample_query, max_pages=2)

        assert len(response.pages) == 2


class TestSerperClientBudgetTracking:
    """Test credit/budget tracking."""

    @pytest.mark.asyncio
    async def test_credits_tracked_from_header(self, serper_client, sample_query, mock_response):
        """Test credits used tracked from X-Credits-Used header."""
        call_count = 0

        async def tracking_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_response(
                    {"organic": [], "hasNextPage": False},
                    headers={"X-Credits-Used": "1.5"}
                )
            return mock_response({"organic": [], "hasNextPage": False})

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=tracking_get)
            serper_client._client = mock_client

            await serper_client.search(sample_query)
            credits = await serper_client.get_credits_used()

        assert credits == 1.5

    @pytest.mark.asyncio
    async def test_budget_exceeded_raises(self, serper_client, sample_query, mock_response):
        """Test exception when monthly budget exceeded."""
        serper_client._credits_used_usd = 99.0
        serper_client.config.monthly_budget_usd = 100.0

        async def budget_get(*args, **kwargs):
            return mock_response(
                {"organic": [], "hasNextPage": False},
                headers={"X-Credits-Used": "2.0"}  # Exceeds budget
            )

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(side_effect=budget_get)
            serper_client._client = mock_client

            with pytest.raises(RuntimeError, match="monthly budget exceeded"):
                await serper_client.search(sample_query)


class TestSerperClientResponseParsing:
    """Test response parsing and mapping."""

    @pytest.mark.asyncio
    async def test_parse_missing_optional_fields(self, serper_client, sample_query, mock_response):
        """Test parsing when optional fields are missing."""
        mock_data = {
            "organic": [
                {
                    "placeId": "ChIJ123",
                    "title": "Minimal Biz",
                    # No address, category, website, phone, rating, reviews, coordinates
                }
            ],
            "hasNextPage": False,
        }

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        result = page.results[0]
        assert result.place_id == "ChIJ123"
        assert result.name == "Minimal Biz"
        assert result.address is None
        assert result.categories == [""]  # category missing defaults to empty string
        assert result.website is None
        assert result.phone is None
        assert result.rating is None
        assert result.review_count is None
        assert result.latitude is None
        assert result.longitude is None

    @pytest.mark.asyncio
    async def test_parse_multiple_results(self, serper_client, sample_query, mock_response):
        """Test parsing multiple results in one page."""
        mock_data = {
            "organic": [
                {"placeId": "1", "title": "Biz 1", "category": "Cat A"},
                {"placeId": "2", "title": "Biz 2", "category": "Cat B"},
                {"placeId": "3", "title": "Biz 3", "category": "Cat C"},
            ],
            "hasNextPage": False,
        }

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert len(page.results) == 3
        assert [r.name for r in page.results] == ["Biz 1", "Biz 2", "Biz 3"]

    @pytest.mark.asyncio
    async def test_website_validation_in_provider_data(
        self, serper_client, sample_query, mock_response
    ):
        """Test website URLs are validated when parsing."""
        mock_data = {
            "organic": [
                {"placeId": "1", "title": "Valid Site", "website": "https://valid.com"},
                {"placeId": "2", "title": "Invalid Site", "website": "not-a-url"},
                {"placeId": "3", "title": "Empty Site", "website": ""},
                {"placeId": "4", "title": "Bare Scheme", "website": "https://"},
            ],
            "hasNextPage": False,
        }

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert page.results[0].website == "https://valid.com"
        assert page.results[1].website is None
        assert page.results[2].website is None
        assert page.results[3].website is None


class TestSerperClientEdgeCases:
    """Test edge cases and error conditions."""

    @pytest.mark.asyncio
    async def test_malformed_json_response(self, serper_client, sample_query):
        """Test handling of malformed JSON response."""
        response = MagicMock(spec=httpx.Response)
        response.status_code = 200
        response.headers = {"X-RateLimit-Limit": "100", "X-RateLimit-Remaining": "99"}
        response.json.side_effect = json.JSONDecodeError("Invalid JSON", "", 0)
        response.raise_for_status = MagicMock()

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=response)
            serper_client._client = mock_client

            with pytest.raises(json.JSONDecodeError):
                await serper_client.search(sample_query)

    @pytest.mark.asyncio
    async def test_empty_organic_array(self, serper_client, sample_query, mock_response):
        """Test handling of empty organic results."""
        mock_data = {"organic": [], "hasNextPage": False}

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert len(page.results) == 0
        assert page.total_results == 0

    @pytest.mark.asyncio
    async def test_place_id_fallback(self, serper_client, sample_query, mock_response):
        """Test place_id fallback when missing."""
        mock_data = {
            "organic": [
                {"title": "No Place ID Biz"}  # No placeId field
            ],
            "hasNextPage": False,
        }

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            page = await serper_client.search(sample_query)

        assert page.results[0].place_id.startswith("unknown_")

    @pytest.mark.asyncio
    async def test_concurrent_requests(self, serper_client, sample_query, mock_response):
        """Test multiple concurrent searches."""
        mock_data = {"organic": [{"placeId": "1", "title": "Biz"}], "hasNextPage": False}

        with patch.object(serper_client, "_client") as mock_client:
            mock_client.get = AsyncMock(return_value=mock_response(mock_data))
            serper_client._client = mock_client

            # Run 5 concurrent searches
            tasks = [serper_client.search(sample_query) for _ in range(5)]
            pages = await asyncio.gather(*tasks)

        assert len(pages) == 5
        assert all(len(p.results) == 1 for p in pages)


class TestSerperClientContextManager:
    """Test async context manager functionality."""

    @pytest.mark.asyncio
    async def test_context_manager(self, serper_client):
        """Test async context manager opens and closes client."""
        async with serper_client as client:
            assert client._client is not None
            assert isinstance(client._client, httpx.AsyncClient)

        assert serper_client._client is None

    @pytest.mark.asyncio
    async def test_close_idempotent(self, serper_client):
        """Test close can be called multiple times."""
        await serper_client.close()
        await serper_client.close()  # Should not raise


if __name__ == "__main__":
    pytest.main([__file__, "-v"])