"""
Orchestrator for the full lead processing pipeline.

Coordinates search, result-to-business conversion, deduplication, scoring,
logging, and export. Built on top of the SearchService plus the dedup,
exporter, and pipeline-logging helpers so the whole flow can be driven
end-to-end (and unit-tested with a mocked SearchService).
"""

from __future__ import annotations

from lead_intelligence.models.business import (
    Business,
    BusinessCategory,
    BusinessLocation,
    Contact,
    ContactType,
    ExtractionStatus,
)
from lead_intelligence.models.search import SearchResult
from lead_intelligence.search.service import SearchService
from lead_intelligence.services.deduplicator import is_duplicate, merge_businesses
from lead_intelligence.services.exporter import LeadExporter
from lead_intelligence.services.pipeline_logging import PipelineStats, RedactingLogger

# Safe mapping of provider contact_status strings to ExtractionStatus.
_STATUS_MAP = {s.value: s for s in ExtractionStatus}


def business_from_search_result(
    result: SearchResult,
    country_code: str,
    city: str,
) -> Business:
    """Convert a raw SearchResult into an enriched Business entity.

    The search provider returns flat contact lists (emails/phones as strings);
    this shapes them into the domain Business/Contact models so the rest of the
    pipeline can dedupe, score, and export.
    """
    location = BusinessLocation(
        country_code=country_code,
        city=city,
        address=result.address,
        latitude=result.latitude,
        longitude=result.longitude,
    )
    categories = [BusinessCategory(name=name) for name in result.categories]
    source_url = result.website or result.contact_source_url or "serper"

    contacts: list[Contact] = []
    for email in result.emails:
        contacts.append(
            Contact(
                contact_type=ContactType.EMAIL,
                normalized_value=email.lower(),
                original_value=email,
                source_url=source_url,
            )
        )
    for phone in result.phones:
        contacts.append(
            Contact(
                contact_type=ContactType.PHONE,
                normalized_value=phone,
                original_value=phone,
                source_url=source_url,
            )
        )

    return Business(
        display_name=result.name,
        normalized_name=result.name.lower(),
        website=result.website,
        categories=categories,
        primary_location=location,
        contacts=contacts,
        extraction_status=_STATUS_MAP.get(result.contact_status, ExtractionStatus.NOT_ATTEMPTED),
        provider_place_id=result.place_id,
        source_urls=[result.website] if result.website else [],
    )


class LeadPipelineOrchestrator:
    """Runs the full search → convert → merge → score → export pipeline."""

    def __init__(self, search_service: SearchService, output_dir: str | None = None):
        self.search_service = search_service
        self.exporter = LeadExporter(output_dir) if output_dir else None
        self.logger = RedactingLogger("lead_intelligence.pipeline")

    async def run_pipeline(
        self,
        queries: list[str],
        country_code: str,
        city: str,
        max_results_per_query: int | None = None,
        export_filename: str | None = None,
    ) -> PipelineStats:
        """Execute the full pipeline for a list of queries in a location.

        Args:
            queries: Search query strings to run.
            country_code: ISO 3166-1 alpha-2 country code (e.g. "NP").
            city: Target city for the search.
            max_results_per_query: Max results per search (None for default).
            export_filename: Optional CSV filename; None to skip export.
        """
        stats = PipelineStats()
        all_businesses: list[Business] = []

        for query in queries:
            self.logger.info("pipeline_query_start", query=query, country=country_code, city=city)
            try:
                response = await self.search_service.search_by_location(
                    country_code=country_code,
                    city=city,
                    query=query,
                    max_results=max_results_per_query or 20,
                )
                stats.provider_credits_used += response.provider_credits_used
                stats.fetch_errors += len(response.errors)
                stats.leads_searched += len(response.all_results)
                # Record redacted error summaries for non-fatal fetch errors.
                if response.errors:
                    stats.record_errors(
                        [f"Search '{query}': {e}" for e in response.errors]
                    )

                new_businesses = [
                    business_from_search_result(r, country_code, city) for r in response.all_results
                ]
                stats.emails_extracted += sum(len(b.emails) for b in new_businesses)
                stats.phones_extracted += sum(len(b.phones) for b in new_businesses)

                # Count and record redacted per-result contact-extraction errors.
                for r in response.all_results:
                    if r.contact_errors:
                        stats.extraction_errors += len(r.contact_errors)
                        stats.record_errors(
                            [f"Contact extraction '{r.name}': {e}" for e in r.contact_errors]
                        )

                # Deduplicate against everything accumulated so far.
                for b in new_businesses:
                    existing = next(
                        (e for e in all_businesses if is_duplicate(b, e)),
                        None,
                    )
                    if existing is not None:
                        merge_businesses(existing, b)
                        stats.leads_discarded_duplicates += 1
                    else:
                        all_businesses.append(b)

                self.logger.info(
                    "pipeline_query_complete",
                    query=query,
                    found=len(response.all_results),
                    kept=len(all_businesses),
                    duplicates=stats.leads_discarded_duplicates,
                )

            except Exception as e:
                stats.record_error(f"Search failed for '{query}': {e}")
                self.logger.warning(
                    "pipeline_query_failed",
                    query=query,
                    error=f"{type(e).__name__}: {e}",
                )
                continue

        stats.leads_merged = len(all_businesses)

        # Score all unique businesses.
        for b in all_businesses:
            b.calculate_lead_score()

        # Export if requested. Export failures are recorded in stats so the
        # run still completes with a redacted error summary (D.10).
        if export_filename:
            if self.exporter:
                try:
                    export_path = self.exporter.export_csv(all_businesses, export_filename)
                    self.logger.info(
                        "pipeline_export_complete",
                        export_path=str(export_path),
                        total_leads=len(all_businesses),
                    )
                except Exception as e:
                    stats.record_error(f"Export failed for '{export_filename}': {e}")
                    self.logger.error(
                        "pipeline_export_failed",
                        filename=export_filename,
                        error=f"{type(e).__name__}: {e}",
                    )
            else:
                self.logger.error(
                    "pipeline_export_skipped", reason="No output directory configured"
                )

        stats.log_summary()
        return stats
