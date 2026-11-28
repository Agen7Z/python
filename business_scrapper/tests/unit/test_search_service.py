"""
Unit tests for SearchService with website verification integration.

Tests cover:
- Search service initialization and configuration
- Website verification integration
- Filtering based on verification status
- Custom directory handling
"""
from unittest.mock import AsyncMock, patch

import pytest

from lead_intelligence.config import get_settings
from lead_intelligence.models import (
    SearchLocation,
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from lead_intelligence.search.service import SearchService, SearchServiceConfig


@pytest.fixture
def mock_settings(monkeypatch):
    """Mock settings for tests."""
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("API_SECRET_KEY", "b" * 32)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/testdb")
    monkeypatch.setenv("SERPER_API_KEY", "test-api-key-12345")
    get_settings.cache_clear()
    return get_settings()


class MockSerperClient:
    """Mock Serper client for testing."""

    def __init__(self):
        self.search_all_pages = AsyncMock()
        self.close = AsyncMock()
        self.get_rate_limit_info = AsyncMock()


@pytest.fixture
def mock_serper_client():
    """Create a mock Serper client."""
    return MockSerperClient()


@pytest.fixture
def sample_search_response():
    """Create a sample search response with mixed result types."""
    return SearchResponse(
        request=SearchRequest(
            query=SearchQuery(
                location=SearchLocation(country_code="US", city="New York"),
                query="adventure tours",
                max_results=20,
            ),
            requested_by="test",
        ),
        pages=[
            SearchPage(
                results=[
                    SearchResult(
                        place_id="1",
                        name="Acme Adventure Tours",
                        website="https://acmeadventures.com",
                    ),
                    SearchResult(
                        place_id="2",
                        name="Some Hotel",
                        website="https://www.tripadvisor.com/Hotel_Review-g12345",
                    ),
                    SearchResult(
                        place_id="3",
                        name="Random Business",
                        website="https://randomwebsite123.com",
                    ),
                    SearchResult(
                        place_id="4",
                        name="No Website Business",
                        website=None,
                    ),
                ],
                page_number=1,
                total_results=4,
                has_next_page=False,
            )
        ],
        total_results=4,
        fetch_duration_seconds=0.5,
        provider_credits_used=1,
        errors=[],
    )


class TestSearchServiceInitialization:
    """Test SearchService initialization."""

    def test_default_config(self, mock_settings):
        """Test default configuration values."""
        service = SearchService()
        assert service.config.default_max_results == 20
        assert service.config.enable_verification is True
        assert service.config.verification_min_similarity == 0.6
        assert service.config.include_uncertain_in_results is False

    def test_custom_config(self, mock_settings):
        """Test custom configuration."""
        config = SearchServiceConfig(
            default_max_results=50,
            enable_verification=False,
            verification_min_similarity=0.8,
            include_uncertain_in_results=True,
            custom_directories=frozenset({"mydir.com"}),
        )
        service = SearchService(config=config)
        assert service.config.default_max_results == 50
        assert service.config.enable_verification is False
        assert service.config.verification_min_similarity == 0.8
        assert service.config.include_uncertain_in_results is True
        assert "mydir.com" in service.config.custom_directories

    def test_verifier_initialized_with_config(self, mock_settings):
        """Test that verifier is initialized with config settings."""
        config = SearchServiceConfig(
            verification_min_similarity=0.75,
            custom_directories=frozenset({"custom.com"}),
        )
        service = SearchService(config=config)
        assert service._verifier.min_name_similarity == 0.75
        assert "custom.com" in service._verifier.directories


class TestSearchServiceVerificationIntegration:
    """Test SearchService with website verification."""

    @pytest.mark.asyncio
    async def test_search_with_verification_enabled(
        self, mock_serper_client, sample_search_response
    ):
        """Test that search verifies websites when enabled."""
        mock_serper_client.search_all_pages.return_value = sample_search_response

        config = SearchServiceConfig(enable_verification=True)
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        # Should have 2 results: Acme (verified) and Random (uncertain -> filtered out)
        # tripadvisor is rejected, no-website is no_website -> filtered out
        total_results = sum(page.total_results for page in response.pages)
        # With default include_uncertain=False, only VERIFIED should remain
        assert total_results == 1
        assert response.pages[0].results[0].place_id == "1"

    @pytest.mark.asyncio
    async def test_search_with_verification_disabled(
        self, mock_serper_client, sample_search_response
    ):
        """Test that search returns all results when verification is disabled."""
        mock_serper_client.search_all_pages.return_value = sample_search_response

        config = SearchServiceConfig(enable_verification=False)
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        # Should have all 4 results
        total_results = sum(page.total_results for page in response.pages)
        assert total_results == 4

    @pytest.mark.asyncio
    async def test_search_include_uncertain(self, mock_serper_client, sample_search_response):
        """Test that uncertain results are included when configured."""
        mock_serper_client.search_all_pages.return_value = sample_search_response

        config = SearchServiceConfig(
            enable_verification=True,
            include_uncertain_in_results=True,
        )
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        # Should have 2 results: Acme (verified) and Random (uncertain)
        # tripadvisor is rejected, no-website is no_website -> filtered out
        total_results = sum(page.total_results for page in response.pages)
        assert total_results == 2
        place_ids = {r.place_id for r in response.pages[0].results}
        assert place_ids == {"1", "3"}

    @pytest.mark.asyncio
    async def test_search_override_verification(self, mock_serper_client, sample_search_response):
        """Test that verify_websites parameter overrides config."""
        mock_serper_client.search_all_pages.return_value = sample_search_response

        config = SearchServiceConfig(enable_verification=True)
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            # Override to disable verification
            response = await service.search(request, verify_websites=False)

        total_results = sum(page.total_results for page in response.pages)
        assert total_results == 4

    @pytest.mark.asyncio
    async def test_search_custom_directories(self, mock_serper_client):
        """Test that custom directories are used in verification."""
        # Add a custom directory result
        response_with_custom = SearchResponse(
            request=SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            ),
            pages=[
                SearchPage(
                    results=[
                        SearchResult(
                            place_id="1",
                            name="Acme Adventure Tours",
                            website="https://acmeadventures.com",
                        ),
                        SearchResult(
                            place_id="2",
                            name="Custom Directory Business",
                            website="https://mydir.com/business/123",
                        ),
                    ],
                    page_number=1,
                    total_results=2,
                    has_next_page=False,
                )
            ],
            total_results=2,
            fetch_duration_seconds=0.5,
            provider_credits_used=1,
            errors=[],
        )
        mock_serper_client.search_all_pages.return_value = response_with_custom

        config = SearchServiceConfig(
            enable_verification=True,
            custom_directories=frozenset({"mydir.com"}),
        )
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        # mydir.com should be rejected, only Acme remains
        total_results = sum(page.total_results for page in response.pages)
        assert total_results == 1
        assert response.pages[0].results[0].place_id == "1"

    @pytest.mark.asyncio
    async def test_search_empty_response(self, mock_serper_client):
        """Test search with empty response."""
        empty_response = SearchResponse(
            request=SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            ),
            pages=[],
            total_results=0,
            fetch_duration_seconds=0.5,
            provider_credits_used=1,
            errors=[],
        )
        mock_serper_client.search_all_pages.return_value = empty_response

        config = SearchServiceConfig(enable_verification=True)
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        assert response.total_results == 0
        assert len(response.pages) == 0

    @pytest.mark.asyncio
    async def test_search_multiple_pages(self, mock_serper_client):
        """Test search with multiple pages."""
        page1 = SearchPage(
            results=[
                SearchResult(
                    place_id="1",
                    name="Acme Adventure Tours",
                    website="https://acmeadventures.com",
                ),
            ],
            page_number=1,
            total_results=1,
            has_next_page=True,
            next_page_token="token2",
        )
        page2 = SearchPage(
            results=[
                SearchResult(
                    place_id="2",
                    name="TripAdvisor Hotel",
                    website="https://www.tripadvisor.com/Hotel_Review-g12345",
                ),
            ],
            page_number=2,
            total_results=1,
            has_next_page=False,
        )

        multi_page_response = SearchResponse(
            request=SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            ),
            pages=[page1, page2],
            total_results=2,
            fetch_duration_seconds=1.0,
            provider_credits_used=2,
            errors=[],
        )
        mock_serper_client.search_all_pages.return_value = multi_page_response

        config = SearchServiceConfig(enable_verification=True)
        service = SearchService(config=config)

        with patch.object(service, '_search_client', mock_serper_client):
            request = SearchRequest(
                query=SearchQuery(
                    location=SearchLocation(country_code="US", city="New York"),
                    query="adventure tours",
                ),
                requested_by="test",
            )
            response = await service.search(request)

        # Only page 1 result (Acme) should remain verified
        total_results = sum(page.total_results for page in response.pages)
        assert total_results == 1
        assert response.pages[0].results[0].place_id == "1"
        # Page 2 should be empty after filtering
        assert len(response.pages[1].results) == 0


class TestSearchServiceConvenienceMethods:
    """Test convenience methods."""

    @pytest.mark.asyncio
    async def test_search_by_location(self, mock_serper_client, sample_search_response):
        """Test search_by_location convenience method."""
        mock_serper_client.search_all_pages.return_value = sample_search_response

        service = SearchService()

        with patch.object(service, '_search_client', mock_serper_client):
            response = await service.search_by_location(
                country_code="US",
                city="New York",
                query="adventure tours",
                max_results=20,
                requested_by="test",
            )

        assert response.total_results > 0

    @pytest.mark.asyncio
    async def test_get_search_suggestions(self, mock_serper_client):
        """Test get_search_suggestions method."""
        mock_serper_client.get_rate_limit_info.return_value = None

        service = SearchService()

        with patch.object(service, '_search_client', mock_serper_client):
            suggestions = await service.get_search_suggestions(
                partial_query="adventure",
                location_hint=SearchLocation(country_code="US", city="New York"),
            )

        assert len(suggestions) > 0
        assert len(suggestions) <= 5

    @pytest.mark.asyncio
    async def test_check_duplicates(self):
        """Test check_duplicates method."""
        service = SearchService()

        existing = [
            SearchResult(place_id="1", name="Business 1", website="https://biz1.com"),
            SearchResult(place_id="2", name="Business 2", website="https://biz2.com"),
        ]
        new_results = [
            SearchResult(place_id="2", name="Business 2", website="https://biz2.com"),
            SearchResult(place_id="3", name="Business 3", website="https://biz3.com"),
        ]

        unique, duplicates = await service.check_duplicates(existing, new_results)

        assert len(unique) == 1
        assert unique[0].place_id == "3"
        assert len(duplicates) == 1
        assert duplicates[0].place_id == "2"