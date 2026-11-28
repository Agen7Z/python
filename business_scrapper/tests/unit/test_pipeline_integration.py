"""
Full mocked pipeline integration test: search → dedupe → score → export.

Exercises the orchestrator end-to-end against a mocked SearchService and a
real exporter, verifying that deduplication, scoring, and CSV output all
behave correctly without touching the network.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from lead_intelligence.models.business import LeadQuality
from lead_intelligence.models.search import (
    SearchLocation,
    SearchPage,
    SearchQuery,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from lead_intelligence.search.service import SearchService
from lead_intelligence.services.pipeline_orchestrator import (
    LeadPipelineOrchestrator,
    business_from_search_result,
)


def _request() -> SearchRequest:
    return SearchRequest(
        query=SearchQuery(
            location=SearchLocation(country_code="NP", city="Kathmandu"),
            query="trekking",
        ),
        requested_by="test",
    )


def _result(place_id: str, name: str, **kwargs) -> SearchResult:
    return SearchResult(
        place_id=place_id,
        name=name,
        address=kwargs.get("address", "Thamel, Kathmandu"),
        website=kwargs.get("website"),
        categories=kwargs.get("categories", ["Trekking"]),
        emails=kwargs.get("emails", []),
        phones=kwargs.get("phones", []),
    )


@pytest.fixture
def mock_search_service():
    return MagicMock(spec=SearchService)


@pytest.mark.asyncio
async def test_full_pipeline_dedupe_and_export(mock_search_service, tmp_path):
    # Arrange: two results that are the same entity (same domain), seen twice.
    acme = _result(
        "acme-1",
        "Acme Trekking",
        website="https://acmetrekking.com",
        emails=["info@acmetrekking.com"],
        phones=["+977981234567"],
    )
    acme_dup = _result(
        "acme-2",
        "Acme Trekking",
        website="https://acmetrekking.com/about",
        emails=["sales@acmetrekking.com"],
    )
    response = SearchResponse(
        request=_request(),
        pages=[SearchPage(results=[acme, acme_dup], page_number=1, total_results=2)],
        total_results=2,
        fetch_duration_seconds=0.5,
        provider_credits_used=2,
    )
    mock_search_service.search_by_location = AsyncMock(return_value=response)

    orch = LeadPipelineOrchestrator(mock_search_service, output_dir=tmp_path)

    # Act
    stats = await orch.run_pipeline(
        queries=["trekking companies"],
        country_code="NP",
        city="Kathmandu",
        export_filename="leads.csv",
    )

    # Assert dedupe collapsed two results into one business.
    assert stats.leads_searched == 2
    assert stats.leads_merged == 1
    assert stats.leads_discarded_duplicates == 1

    # Exported CSV holds exactly one data row for the merged lead.
    csv_path = tmp_path / "leads.csv"
    assert csv_path.exists()
    content = csv_path.read_text(encoding="utf-8")
    lines = content.strip().splitlines()
    assert lines[0] == "Name,Website,Category,Address,Phone,Email"
    assert len(lines) == 2  # header + one lead

    # The surviving lead must be the fully-populated one (it carried the phone).
    assert "Acme Trekking" in lines[1]
    assert "info@acmetrekking.com" in lines[1]
    assert "+977981234567" in lines[1]


@pytest.mark.asyncio
async def test_pipeline_scores_high_quality_lead(mock_search_service, tmp_path):
    full = _result(
        "full",
        "Full Service Co",
        website="https://fullservice.co",
        emails=["contact@fullservice.co"],
        phones=["+977981234567"],
        categories=["Trekking", "Tourism"],
    )
    # A fully populated lead (email + phone + website + address + category)
    # should score 100 → HIGH quality after conversion + scoring.
    converted = business_from_search_result(full, "NP", "Kathmandu")
    converted.calculate_lead_score()
    assert converted.lead_score.score == 100
    assert converted.lead_score.quality == LeadQuality.HIGH

    response = SearchResponse(
        request=_request(),
        pages=[SearchPage(results=[full], page_number=1, total_results=1)],
        total_results=1,
        fetch_duration_seconds=0.2,
        provider_credits_used=1,
    )
    mock_search_service.search_by_location = AsyncMock(return_value=response)

    orch = LeadPipelineOrchestrator(mock_search_service, output_dir=tmp_path)
    await orch.run_pipeline(
        queries=["tour operators"],
        country_code="NP",
        city="Kathmandu",
        export_filename="scored.csv",
    )

    assert (tmp_path / "scored.csv").exists()


@pytest.mark.asyncio
async def test_pipeline_records_fetch_errors(mock_search_service, tmp_path):
    response = SearchResponse(
        request=_request(),
        pages=[],
        total_results=0,
        fetch_duration_seconds=0.1,
        provider_credits_used=0,
        errors=["rate limited on page 2"],
    )
    mock_search_service.search_by_location = AsyncMock(return_value=response)

    orch = LeadPipelineOrchestrator(mock_search_service, output_dir=tmp_path)
    stats = await orch.run_pipeline(
        queries=["trekking"],
        country_code="NP",
        city="Kathmandu",
    )

    assert stats.fetch_errors == 1
    assert stats.leads_merged == 0
