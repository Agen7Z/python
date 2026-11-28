"""
Tests for D.10: structured redacted logging, processing counters and error
summaries.

Covers:
- redact(): API keys, emails, hex secrets, E.164 phones, extra secrets
- PipelineStats: counters, error recording/redaction/truncation, summary
- RedactingLogger: secret scrubbing before emission
- Orchestrator wiring: fetch errors, extraction errors, failure logging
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
from lead_intelligence.services.pipeline_logging import (
    PipelineStats,
    RedactingLogger,
    redact,
)
from lead_intelligence.services.pipeline_orchestrator import LeadPipelineOrchestrator

# ── redact() ─────────────────────────────────────────────────────────────────


def test_redact_api_key_colon():
    assert redact("api_key: abc123def456") == "api_key: [REDACTED]"


def test_redact_api_key_equals():
    assert redact("x-api-key=SECRET99") == "x-api-key: [REDACTED]"


def test_redact_api_key_variants():
    assert "apikey" in redact("apikey: 12345").lower()
    # underscored / dashed / no-separator forms all masked
    assert redact("api-key: 12345").endswith("[REDACTED]")
    assert "API_KEY" in redact("API_KEY: 12345")


def test_redact_email():
    out = redact("mail user@example.com now")
    assert "[EMAIL]" in out
    assert "user@example.com" not in out


def test_redact_phone_e164():
    assert redact("+97714567890") == "[PHONE]"
    assert redact("call +97714567890 now") == "call [PHONE] now"


def test_redact_hex_secret():
    # A 32-char hex string is treated as a leaked secret.
    token = "0123456789abcdef0123456789abcdef"
    out = redact(f"token {token}")
    assert token not in out
    assert "[SECRET]" in out


def test_redact_extra_secret():
    out = redact("value MySuperSecret", extra_secrets={"MySuperSecret"})
    assert "MySuperSecret" not in out
    assert "[REDACTED]" in out


def test_redact_empty_returns_input():
    assert redact("") == ""
    assert redact(None) is None  # type: ignore[arg-type]


def test_redact_preserves_plain_numbers():
    # Ordinary numbers must not be swallowed (only E.164 +N forms).
    assert redact("timeout after 30s at 10:00:00") == "timeout after 30s at 10:00:00"
    assert redact("3 leads found") == "3 leads found"


# ── PipelineStats ────────────────────────────────────────────────────────────


def test_stats_default_counters_zero():
    s = PipelineStats()
    assert s.leads_searched == 0
    assert s.leads_merged == 0
    assert s.fetch_errors == 0
    assert s.extraction_errors == 0
    assert s.error_count == 0
    assert s.errors == []


def test_stats_duration_positive():
    import time

    s = PipelineStats()
    time.sleep(0.01)
    assert s.duration_seconds > 0


def test_stats_record_error_redacts_and_truncates():
    s = PipelineStats()
    s.record_error("api_key: topsecret " + "x" * 500)
    assert len(s.errors) == 1
    assert "topsecret" not in s.errors[0]
    assert "[REDACTED]" in s.errors[0]
    # Truncated to first 200 chars of the redacted string.
    assert len(s.errors[0]) <= 200


def test_stats_record_errors_bulk():
    s = PipelineStats()
    s.record_errors(["one", "two", "three"])
    assert s.errors == ["one", "two", "three"]
    assert s.error_count == 3


def test_stats_summary_shape():
    s = PipelineStats()
    s.leads_searched = 5
    s.leads_merged = 3
    s.fetch_errors = 1
    s.extraction_errors = 2
    s.errors.append("boom")
    summ = s.summary()
    assert summ["leads_searched"] == 5
    assert summ["leads_merged"] == 3
    assert summ["fetch_errors"] == 1
    assert summ["extraction_errors"] == 2
    assert summ["error_count"] == 1
    assert "duration_seconds" in summ
    assert isinstance(summ["provider_credits_used"], float)


def test_stats_log_summary_emits(caplog):
    s = PipelineStats()
    s.fetch_errors = 2
    s.record_error("a failed thing")
    import logging

    with caplog.at_level(logging.INFO, logger="lead_intelligence.pipeline"):
        s.log_summary()
    # A summary record carrying structured fields is emitted.
    assert any("pipeline_run_summary" in r.message for r in caplog.records)


# ── RedactingLogger ─────────────────────────────────────────────────────────


def test_redacting_logger_scrubs_values(caplog):
    import logging

    log = RedactingLogger("lead_intelligence.test", extra_secrets={"MySecret"})
    with caplog.at_level(logging.INFO, logger="lead_intelligence.test"):
        log.info("event_x", detail="MySecret", who="a@b.com")
    emitted = caplog.records[-1]
    msg = emitted.getMessage()
    assert "MySecret" not in msg
    assert "a@b.com" not in msg
    assert "[REDACTED]" in msg
    assert "[EMAIL]" in msg


def test_redacting_logger_warning_and_error(caplog):
    import logging

    log = RedactingLogger("lead_intelligence.test")
    with caplog.at_level(logging.INFO, logger="lead_intelligence.test"):
        log.warning("w_event", v="x")
        log.error("e_event", v="y")
    levels = [r.levelname for r in caplog.records[-2:]]
    assert "WARNING" in levels
    assert "ERROR" in levels


# ── Orchestrator wiring (D.10 counters + summaries) ─────────────────────────


def _request() -> SearchRequest:
    return SearchRequest(
        query=SearchQuery(
            location=SearchLocation(country_code="NP", city="Kathmandu"),
            query="trekking",
        ),
        requested_by="test",
    )


def _result(place_id: str, **kw) -> SearchResult:
    return SearchResult(
        place_id=place_id,
        name=kw.get("name", "Acme"),
        address="Thamel",
        website=kw.get("website"),
        categories=kw.get("categories", ["Trekking"]),
        emails=kw.get("emails", []),
        phones=kw.get("phones", []),
        contact_errors=kw.get("contact_errors", []),
    )


@pytest.mark.asyncio
async def test_orchestrator_records_fetch_errors_as_summaries():
    response = SearchResponse(
        request=_request(),
        pages=[SearchPage(results=[_result("p1", name="Acme")], page_number=1, total_results=1)],
        total_results=1,
        fetch_duration_seconds=0.1,
        provider_credits_used=1,
        errors=["rate limited on page 2"],
    )
    mock_search = MagicMock(spec=SearchService)
    mock_search.search_by_location = AsyncMock(return_value=response)

    orch = LeadPipelineOrchestrator(mock_search, output_dir=None)
    stats = await orch.run_pipeline(queries=["trekking"], country_code="NP", city="Kathmandu")

    assert stats.fetch_errors == 1
    assert any("rate limited" in e for e in stats.errors)
    # Error is a redacted summary, capped at 200 chars.
    assert all(len(e) <= 200 for e in stats.errors)


@pytest.mark.asyncio
async def test_orchestrator_records_extraction_errors():
    result = _result("p1", name="Acme", contact_errors=["blocked by anti-bot"])
    response = SearchResponse(
        request=_request(),
        pages=[SearchPage(results=[result], page_number=1, total_results=1)],
        total_results=1,
        fetch_duration_seconds=0.1,
        provider_credits_used=1,
    )
    mock_search = MagicMock(spec=SearchService)
    mock_search.search_by_location = AsyncMock(return_value=response)

    orch = LeadPipelineOrchestrator(mock_search, output_dir=None)
    stats = await orch.run_pipeline(queries=["trekking"], country_code="NP", city="Kathmandu")

    assert stats.extraction_errors == 1
    assert any("blocked by anti-bot" in e for e in stats.errors)


@pytest.mark.asyncio
async def test_orchestrator_logs_query_failure(caplog):
    import logging

    mock_search = MagicMock(spec=SearchService)
    mock_search.search_by_location = AsyncMock(side_effect=RuntimeError("boom"))

    orch = LeadPipelineOrchestrator(mock_search, output_dir=None)
    with caplog.at_level(logging.WARNING, logger="lead_intelligence.pipeline"):
        stats = await orch.run_pipeline(queries=["trekking"], country_code="NP", city="Kathmandu")

    assert stats.error_count == 1
    assert any(r.levelname == "WARNING" and "pipeline_query_failed" in r.message
               for r in caplog.records)
