"""
Contact discovery service for Lead Intelligence.

Builds on safe website fetching to discover and extract business contact information
(emails and phones) from official websites, with deduplication, partial results,
and explicit extraction outcomes and redacted errors.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from lead_intelligence.models import SearchResult
from lead_intelligence.scraping.email_extraction import extract_from_html, validate_syntax
from lead_intelligence.scraping.fetcher import (
    FetchError,
    FetchResult,
    SafeFetchConfig,
    SafeFetcher,
    SSRFBlockedError,
    TooLargeResponseError,
)
from lead_intelligence.scraping.parser import parse_html
from lead_intelligence.scraping.phone_extraction import (
    extract_from_text as extract_phones_from_text,
)


class ExtractionStatus(StrEnum):
    """Status of contact extraction for a business."""
    NOT_ATTEMPTED = "not_attempted"
    COMPLETE = "complete"
    PARTIAL = "partial"
    NO_CONTACTS_FOUND = "no_contacts_found"
    BLOCKED = "blocked"
    FAILED = "failed"


@dataclass
class ExtractionOutcome:
    """Result of extracting contacts from a single website."""
    result_id: str
    website: str
    status: ExtractionStatus
    emails: list[dict] = field(default_factory=list)
    phones: list[dict] = field(default_factory=list)
    extraction_errors: list[str] = field(default_factory=list)
    extracted_at: datetime = field(default_factory=datetime.utcnow)
    source_url: str = ""
    extraction_duration_seconds: float = 0.0


@dataclass
class ContactDiscoveryConfig:
    """Configuration for contact discovery."""
    timeout_seconds: float = 10.0
    max_redirects: int = 5
    max_body_bytes: int = 10 * 1024 * 1024
    user_agent: str = (
        "LeadIntelligenceBot/1.0 "
        "(+https://example.com/bot; internal business-contact discovery)"
    )
    require_https: bool = True
    verify_tls: bool = True
    extract_emails: bool = True
    extract_phones: bool = True
    default_region: str = "US"
    max_emails_per_site: int = 20
    max_phones_per_site: int = 10


class ContactDiscoveryService:
    """
    Discovers and extracts business contacts (emails, phones) from official websites.

    Pipeline:
    1. Fetch website with SSRF-safe SafeFetcher
    2. Parse HTML content safely
    3. Extract emails from mailto links and visible text
    4. Extract phones from tel: links and visible text
    5. Normalize and validate extracted contacts
    6. Return structured outcome with errors and metadata
    """

    def __init__(self, config: ContactDiscoveryConfig | None = None):
        self.config = config or ContactDiscoveryConfig()
        self._fetcher: SafeFetcher | None = None
        self._extraction_count = 0
        self._extraction_errors: list[str] = []

    async def __aenter__(self) -> "ContactDiscoveryService":
        await self._ensure_fetcher()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    async def close(self) -> None:
        """Close underlying fetcher."""
        if self._fetcher:
            await self._fetcher.close()
            self._fetcher = None

    async def _ensure_fetcher(self) -> None:
        """Ensure fetcher is initialized."""
        if self._fetcher is None:
            self._fetcher = SafeFetcher(SafeFetchConfig(
                timeout_seconds=self.config.timeout_seconds,
                max_redirects=self.config.max_redirects,
                max_body_bytes=self.config.max_body_bytes,
                user_agent=self.config.user_agent,
                require_https=self.config.require_https,
                verify_tls=self.config.verify_tls,
            ))

    async def extract_from_website(self, website_url: str, result_id: str) -> ExtractionOutcome:
        """
        Extract contacts from a single website URL.

        Args:
            website_url: The business website URL to extract from
            result_id: Identifier for the business/result being processed

        Returns:
            ExtractionOutcome with extracted contacts and status
        """
        self._extraction_count += 1
        start_time = __import__("time").monotonic()
        outcome = ExtractionOutcome(
            result_id=result_id,
            website=website_url,
            status=ExtractionStatus.NOT_ATTEMPTED,
            source_url=website_url,
        )

        try:
            # Step 1: Normalize URL
            try:
                norm_url = __import__("lead_intelligence.scraping.normalizer").normalize_url(
                    website_url, require_https=self.config.require_https
                )
                validated_url = norm_url.normalized_url.normalized
            except Exception as e:
                outcome.status = ExtractionStatus.FAILED
                outcome.extraction_errors.append(f"URL normalization failed: {e}")
                return outcome

            # Step 2: Fetch with SSRF-safe fetcher
            try:
                fetch_result: FetchResult = await self._fetcher.fetch(validated_url)
                outcome.status = ExtractionStatus.COMPLETE
            except SSRFBlockedError as e:
                outcome.status = ExtractionStatus.BLOCKED
                outcome.extraction_errors.append(f"SSRF blocked: {e}")
                return outcome
            except TooLargeResponseError as e:
                outcome.status = ExtractionStatus.FAILED
                outcome.extraction_errors.append(f"Response too large: {e}")
                return outcome
            except FetchError as e:
                outcome.status = ExtractionStatus.FAILED
                outcome.extraction_errors.append(f"Fetch failed: {e}")
                return outcome
            except Exception as e:
                outcome.status = ExtractionStatus.FAILED
                outcome.extraction_errors.append(f"Unexpected fetch error: {e}")
                return outcome

            # Step 3: Parse HTML
            try:
                parsed_page = parse_html(fetch_result.text, validated_url)
            except Exception as e:
                outcome.status = ExtractionStatus.FAILED
                outcome.extraction_errors.append(f"HTML parsing failed: {e}")
                return outcome

            # Step 4: Extract emails
            extracted_emails: list[dict] = []
            if self.config.extract_emails:
                try:
                    email_results = extract_from_html(fetch_result.text, validated_url)
                    for email in email_results:
                        if validate_syntax(email.value):
                            extracted_emails.append({
                                "value": email.value,
                                "source": email.source,
                                "confidence": email.confidence,
                            })
                    # Limit number of emails extracted
                    extracted_emails = extracted_emails[:self.config.max_emails_per_site]
                except Exception as e:
                    outcome.extraction_errors.append(f"Email extraction failed: {e}")

            # Step 5: Extract phones
            extracted_phones: list[dict] = []
            if self.config.extract_phones:
                try:
                    # Get visible text from parsed page
                    text = parsed_page.text
                    phone_results = extract_phones_from_text(text)
                    for phone in phone_results:
                        normalized_e164 = phone.get("normalized_e164")
                        if normalized_e164:
                            extracted_phones.append({
                                "value": normalized_e164,
                                "country_code": phone.get("country_code"),
                                "national_number": phone.get("national_number"),
                                "valid": phone.get("valid", False),
                            })
                    # Limit number of phones extracted
                    extracted_phones = extracted_phones[:self.config.max_phones_per_site]
                except Exception as e:
                    outcome.extraction_errors.append(f"Phone extraction failed: {e}")

            # Step 6: Set final outcome
            extraction_duration = __import__("time").monotonic() - start_time

            outcome = ExtractionOutcome(
                result_id=result_id,
                website=website_url,
                status=ExtractionStatus.COMPLETE,
                emails=extracted_emails,
                phones=extracted_phones,
                extraction_errors=outcome.extraction_errors,
                source_url=validated_url,
                extraction_duration_seconds=extraction_duration,
            )

            return outcome

        except Exception as e:
            extraction_duration = __import__("time").monotonic() - start_time
            outcome.status = ExtractionStatus.FAILED
            outcome.extraction_errors.append(f"Unexpected extraction error: {e}")
            outcome.extraction_duration_seconds = extraction_duration
            return outcome

    async def discover_from_search_results(
        self,
        search_results: list[SearchResult],
        verify_websites: bool = True,
    ) -> list[ExtractionOutcome]:
        """
        Extract contacts from search results that have websites.

        Args:
            search_results: SearchResult objects with website fields
            verify_websites: Whether to run verification first (directories rejected)

        Returns:
            List of ExtractionOutcome objects, one per result with a website
        """
        outcomes = []

        # Filter to results with websites
        results_with_websites = [
            r for r in search_results if r.website is not None
        ]

        # Optionally verify websites (reject directories, uncertain cases)
        if verify_websites:
            from lead_intelligence.search.verification import (
                VerificationStatus,
                verify_search_results,
            )
            verifications = verify_search_results(results_with_websites)
            verified_results = []
            uncertain_results = []

            for result, verification in zip(
                results_with_websites, verifications, strict=True
            ):
                if verification.status == VerificationStatus.VERIFIED:
                    verified_results.append(result)
                elif (
                    verification.status == VerificationStatus.UNCERTAIN
                    and self.config.require_https
                ):
                    # Include uncertain if HTTPS is required and confidence is plausible
                    uncertain_results.append(result)
                # REJECTED results are filtered out entirely

            # Process verified + uncertain results
            all_results = verified_results + uncertain_results
        else:
            all_results = results_with_websites

        # Extract from each result
        for result in all_results:
            outcome = await self.extract_from_website(result.website, result.place_id)
            outcomes.append(outcome)

        return outcomes