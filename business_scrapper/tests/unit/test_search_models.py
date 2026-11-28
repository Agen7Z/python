"""
Unit tests for search models.

These tests validate the core search request/response contracts and
type safety across the Lead Intelligence platform.
"""
import pytest
from pydantic import ValidationError

from lead_intelligence.models import (
    SearchLocation,
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)


class TestSearchLocation:
    """Test SearchLocation model."""

    def test_valid_location(self):
        """Test creation of valid SearchLocation."""
        location = SearchLocation(
            country_code="US",
            city="New York",
            district="Manhattan",
        )
        assert location.country_code == "US"
        assert location.city == "New York"
        assert location.district == "Manhattan"
        assert location.normalized_key == "US|new york|manhattan"

    def test_location_normalization(self):
        """Test automatic normalization of location fields."""
        location = SearchLocation(
            country_code="fr",
            city="paris",
            district="île-de-france",
        )
        assert location.country_code == "FR"
        assert location.city == "Paris"
        assert location.normalized_key == "FR|paris|île-de-france"

    def test_location_without_district(self):
        """Test SearchLocation without optional district."""
        location = SearchLocation(
            country_code="JP",
            city="Tokyo",
        )
        assert location.country_code == "JP"
        assert location.city == "Tokyo"
        assert location.district is None
        assert location.normalized_key == "JP|tokyo"

    def test_location_equality(self):
        """Test equality based on normalized key."""
        loc1 = SearchLocation(
            country_code="US",
            city="New York",
            district="Manhattan",
        )
        loc2 = SearchLocation(
            country_code="US",
            city="new york",
            district="MANHATTAN",
        )
        loc3 = SearchLocation(
            country_code="US",
            city="new york",
        )
        assert loc1 == loc2
        assert loc1 != loc3

    def test_location_hash(self):
        """Test hashability for use in sets/dicts."""
        location = SearchLocation(
            country_code="CA",
            city="Toronto",
        )
        location_set = {location, location}
        assert len(location_set) == 1


class TestSearchQuery:
    """Test SearchQuery model."""

    def test_valid_query(self):
        """Test creation of valid SearchQuery."""
        location = SearchLocation(country_code="US", city="New York")
        query = SearchQuery(
            location=location,
            query="adventure tour company",
            max_results=50,
            language="en",
        )
        assert query.location == location
        assert query.query == "adventure tour company"
        assert query.max_results == 50
        assert query.language == "en"
        assert query.signature == "US|new york|adventure tour company|50|en"

    def test_query_normalization(self):
        """Test automatic query normalization."""
        location = SearchLocation(country_code="DE", city="Berlin")
        query = SearchQuery(
            location=location,
            query="  trekking operator  ",
            max_results=10,
        )
        assert query.query == "trekking operator"
        assert query.signature == "DE|berlin|trekking operator|10|en"

    def test_default_values(self):
        """Test default values for optional fields."""
        location = SearchLocation(country_code="GB", city="London")
        query = SearchQuery(
            location=location,
            query="travel agency",
        )
        assert query.max_results == 20  # Default from model
        assert query.language == "en"   # Default from model

    def test_validation_errors(self):
        """Test validation errors for invalid queries."""
        location = SearchLocation(country_code="US", city="New York")

        # Too long query
        with pytest.raises(ValidationError):
            SearchQuery(
                location=location,
                query="x" * 201,
            )

        # Invalid max_results (too high)
        with pytest.raises(ValidationError):
            SearchQuery(
                location=location,
                query="travel agency",
                max_results=101,
            )

        # Invalid language format
        with pytest.raises(ValidationError):
            SearchQuery(
                location=location,
                query="travel agency",
                language="invalid",
            )


class TestSearchResult:
    """Test SearchResult model."""

    def test_valid_result(self):
        """Test creation of valid SearchResult."""
        result = SearchResult(
            place_id="ChIJ...",
            name="Adventure Tours Ltd.",
            address="123 Main St, New York, NY",
            categories=["Tour Operator", "Adventure Sports"],
            website="https://adventure-tours.example.com",
            phone="+1-555-123-4567",
            rating=4.5,
            review_count=42,
            latitude=40.7128,
            longitude=-74.0060,
        )
        assert result.place_id == "ChIJ..."
        assert result.name == "Adventure Tours Ltd."
        assert result.website == "https://adventure-tours.example.com"
        assert result.phone == "+1-555-123-4567"
        assert result.rating == 4.5
        assert result.review_count == 42

    def test_result_without_optional_fields(self):
        """Test SearchResult with minimal required fields."""
        result = SearchResult(
            place_id="unknown",
            name="Unknown Business",
            categories=["Unknown"],
        )
        assert result.place_id == "unknown"
        assert result.address is None
        assert result.website is None
        assert result.phone is None
        assert result.rating is None
        assert result.review_count is None
        assert result.latitude is None
        assert result.longitude is None

    def test_website_validation(self):
        """Test website URL validation."""
        # Valid website
        result1 = SearchResult(
            place_id="1",
            name="Test",
            website="https://example.com",
            categories=["Test"],
        )
        assert result1.website == "https://example.com"

        # Invalid website (no protocol)
        result2 = SearchResult(
            place_id="2",
            name="Test",
            website="example.com",
            categories=["Test"],
        )
        assert result2.website is None

        # Empty website string
        result3 = SearchResult(
            place_id="3",
            name="Test",
            website="",
            categories=["Test"],
        )
        assert result3.website is None


class TestSearchPage:
    """Test SearchPage model."""

    def test_valid_page(self):
        """Test creation of valid SearchPage."""
        results = [
            SearchResult(
                place_id="1",
                name="Business A",
                categories=["Category A"],
            ),
            SearchResult(
                place_id="2",
                name="Business B",
                categories=["Category B"],
            ),
        ]
        page = SearchPage(
            results=results,
            page_number=1,
            total_results=10,
            has_next_page=True,
            next_page_token="token_123",
        )
        assert page.results == results
        assert page.page_number == 1
        assert page.total_results == 10
        assert page.has_next_page is True
        assert page.next_page_token == "token_123"

    def test_default_values(self):
        """Test default values for optional fields."""
        results = [
            SearchResult(
                place_id="1",
                name="Business",
                categories=["Test"],
            ),
        ]
        page = SearchPage(
            results=results,
            page_number=1,
            total_results=5,
        )
        assert page.has_next_page is False
        assert page.next_page_token is None

    def test_results_property(self):
        """Test SearchPage.results property."""
        result1 = SearchResult(place_id="1", name="Business A", categories=["A"])
        result2 = SearchResult(place_id="2", name="Business B", categories=["B"])

        page = SearchPage(
            results=[result1, result2],
            page_number=1,
            total_results=2,
        )
        assert page.results == [result1, result2]
        assert page.results[0] is result1
        assert page.results[1] is result2


class TestSearchResponse:
    """Test SearchResponse model."""

    def test_valid_response(self):
        """Test creation of valid SearchResponse."""
        request = SearchRequest(
            query=SearchQuery(
                location=SearchLocation(country_code="US", city="New York"),
                query="trekking",
            ),
            requested_by="test_user",
        )

        results = [
            SearchResult(
                place_id="1",
                name="Business A",
                categories=["Category A"],
            ),
        ]

        page = SearchPage(
            results=results,
            page_number=1,
            total_results=1,
        )

        response = SearchResponse(
            request=request,
            pages=[page],
            total_results=1,
            fetch_duration_seconds=2.5,
            provider_credits_used=1,
            errors=[],
        )
        assert response.request == request
        assert response.pages == [page]
        assert response.total_results == 1
        assert response.fetch_duration_seconds == 2.5
        assert response.provider_credits_used == 1
        assert response.errors == []
        assert response.all_results == results
        assert response.is_partial is False

    def test_partial_response(self):
        """Test SearchResponse with errors is partial."""
        request = SearchRequest(
            query=SearchQuery(
                location=SearchLocation(country_code="US", city="New York"),
                query="trekking",
            ),
            requested_by="test_user",
        )

        page = SearchPage(
            results=[],
            page_number=1,
            total_results=0,
            has_next_page=False,
        )

        response = SearchResponse(
            request=request,
            pages=[page],
            total_results=0,
            fetch_duration_seconds=1.0,
            provider_credits_used=0,
            errors=["Timeout on second page"],
        )
        assert response.is_partial is True
        assert len(response.errors) == 1


class TestModelContracts:
    """Test model contracts and type consistency."""

    def test_request_signature_consistency(self):
        """Test that signature is consistent across instances."""
        location = SearchLocation(country_code="US", city="New York")
        query1 = SearchQuery(
            location=location,
            query="trekking company",
            max_results=50,
        )
        query2 = SearchQuery(
            location=location,
            query="trekking company",
            max_results=50,
        )
        assert query1.signature == query2.signature

    def test_location_normalization_consistency(self):
        """Test that location normalization is consistent."""
        location1 = SearchLocation(
            country_code="US",
            city="new york",
            district="MANHATTAN",
        )
        location2 = SearchLocation(
            country_code="us",
            city="New York",
            district="manhattan",
        )
        assert location1 == location2
        assert location1.normalized_key == location2.normalized_key

    def test_result_website_validation(self):
        """Test that website validation works across models."""
        valid_urls = [
            "https://example.com",
            "http://example.com",
            "https://example.com/path",
        ]
        invalid_urls = [
            "example.com",
            "ftp://example.com",
            "",
            "https://",
            "https://",  # Ensure https:// specifically is invalid
        ]

        for url in valid_urls:
            result = SearchResult(
                place_id="test",
                name="Test",
                website=url,
                categories=["Test"],
            )
            assert result.website is not None

        for url in invalid_urls:
            result = SearchResult(
                place_id="test",
                name="Test",
                website=url,
                categories=["Test"],
            )
            assert result.website is None