"""
Tests for the full pipeline orchestrator.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from lead_intelligence.models.search import (
    SearchLocation,
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from lead_intelligence.search.service import SearchService
from lead_intelligence.services.pipeline_orchestrator import LeadPipelineOrchestrator


def _request() -> SearchRequest:
    return SearchRequest(
        query=SearchQuery(
            location=SearchLocation(country_code="NP", city="Kathmandu"),
            query="trekking",
        ),
        requested_by="test",
    )


def _make_result(
    place_id: str,
    name: str,
    website: str | None = None,
    emails: list[str] | None = None,
    phones: list[str] | None = None,
) -> SearchResult:
    return SearchResult(
        place_id=place_id,
        name=name,
        address="Thamel, Kathmandu",
        website=website,
        categories=["Trekking"],
        emails=emails or [],
        phones=phones or [],
    )


@pytest.fixture
def orchestrator(tmp_path):
    mock_search = MagicMock(spec=SearchService)
    return LeadPipelineOrchestrator(mock_search, output_dir=tmp_path), tmp_path


@pytest.mark.asyncio
async def test_orchestrator_basic_flow(orchestrator, tmp_path):
    # Arrange
    orch, _ = orchestrator
    mock_search = orch.search_service

    page = SearchPage(results=[
        _make_result(
            place_id="abc",
            name="Acme Trekking",
            website="https://acmetrekking.com",
            emails=["info@acmetrekking.com"],
            phones=["+977981234567"],
        )
    ], page_number=1, total_results=1)
    response = SearchResponse(
        request=_request(),
        pages=[page],
        total_results=1,
        fetch_duration_seconds=0.5,
        provider_credits_used=1,
    )
    mock_search.search_by_location = AsyncMock(return_value=response)

    # Act
    stats = await orch.run_pipeline(
        queries=["trekking companies"],
        country_code="NP",
        city="Kathmandu",
        export_filename="test_export.csv",
    )

    # Assert
    assert stats.leads_searched == 1
    assert stats.leads_merged == 1
    assert stats.provider_credits_used > 0
    assert stats.duration_seconds > 0
    assert stats.error_count == 0
    assert (tmp_path / "test_export.csv").exists()


@pytest.mark.asyncio
async def test_orchestrator_error_is_recorded(orchestrator):
    orch, _ = orchestrator
    orch.search_service.search_by_location = AsyncMock(side_effect=RuntimeError("boom"))

    stats = await orch.run_pipeline(
        queries=["trekking"],
        country_code="NP",
        city="Kathmandu",
    )

    assert stats.error_count == 1
    assert stats.leads_merged == 0


@pytest.mark.asyncio
async def test_orchestrator_deduplicates_across_queries(orchestrator):
    orch, _ = orchestrator
    result_a = _make_result(
        place_id="a",
        name="Acme Trekking",
        website="https://acmetrekking.com",
        emails=["info@acmetrekking.com"],
        phones=["+977981234567"],
    )
    # Same domain + name + city -> duplicate, different place_id
    result_b = _make_result(
        place_id="b",
        name="Acme Trekking",
        website="https://acmetrekking.com",
        emails=["sales@acmetrekking.com"],
        phones=["+977987654321"],
    )

    responses = [
        SearchResponse(
            request=_request(),
            pages=[SearchPage(results=[result_a], page_number=1, total_results=1)],
            total_results=1,
            fetch_duration_seconds=0.1,
            provider_credits_used=1,
        ),
        SearchResponse(
            request=_request(),
            pages=[SearchPage(results=[result_b], page_number=1, total_results=1)],
            total_results=1,
            fetch_duration_seconds=0.1,
            provider_credits_used=1,
        ),
    ]
    orch.search_service.search_by_location = AsyncMock(side_effect=responses)

    stats = await orch.run_pipeline(
        queries=["trekking", "adventure tours"],
        country_code="NP",
        city="Kathmandu",
    )

    assert stats.leads_searched == 2
    assert stats.leads_merged == 1
    assert stats.leads_discarded_duplicates == 1


@pytest.mark.asyncio
async def test_orchestrator_export_failure_recorded(orchestrator):
    """D.10: an export failure is redacted into stats and does not crash the run."""
    orch, _ = orchestrator

    page = SearchPage(
        results=[
            _make_result(place_id="x", name="Solo", emails=["solo@solo.com"])
        ],
        page_number=1,
        total_results=1,
    )
    response = SearchResponse(
        request=_request(),
        pages=[page],
        total_results=1,
        fetch_duration_seconds=0.1,
        provider_credits_used=1,
    )
    orch.search_service.search_by_location = AsyncMock(return_value=response)

    def _explode(businesses, filename):
        raise OSError("disk full")

    orch.exporter.export_csv = _explode

    stats = await orch.run_pipeline(
        queries=["trekking"],
        country_code="NP",
        city="Kathmandu",
        export_filename="out.csv",
    )

    assert stats.error_count == 1
    assert "Export failed" in stats.errors[0]
    assert stats.leads_merged == 1
