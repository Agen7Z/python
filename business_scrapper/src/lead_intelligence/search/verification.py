"""
Official website verification for Lead Intelligence.

Provides heuristics to verify whether a discovered website is the official
business website versus a directory, aggregator, or unrelated page.
Labels uncertain candidates rather than claiming verification.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse

from lead_intelligence.models import SearchResult


class VerificationStatus(StrEnum):
    """Verification status for a business website."""
    VERIFIED = "verified"          # High confidence official site
    UNCERTAIN = "uncertain"        # Plausible but not confirmed
    REJECTED = "rejected"          # Known directory/aggregator/unrelated
    NO_WEBSITE = "no_website"      # No website provided


class VerificationReason(StrEnum):
    """Reason for the verification decision."""
    DOMAIN_MATCHES_NAME = "domain_matches_name"
    HAS_CONTACT_PAGE = "has_contact_page"
    HAS_ABOUT_PAGE = "has_about_page"
    KNOWN_DIRECTORY = "known_directory"
    KNOWN_AGGREGATOR = "known_aggregator"
    SUSPICIOUS_PATTERN = "suspicious_pattern"
    NO_MATCH = "no_match"
    NO_WEBSITE_PROVIDED = "no_website_provided"
    UNCERTAIN_DEFAULT = "uncertain_default"


# Known business directories and aggregators to reject
KNOWN_DIRECTORIES = frozenset({
    # Global directories
    "tripadvisor.com",
    "tripadvisor.co.uk",
    "tripadvisor.ca",
    "tripadvisor.com.au",
    "yelp.com",
    "yelp.ca",
    "yelp.co.uk",
    "angie.com",
    "angieslist.com",
    "homeadvisor.com",
    "thumbtack.com",
    "bark.com",
    "porch.com",
    "manta.com",
    "merchantcircle.com",
    "superpages.com",
    "yellowpages.com",
    "yp.com",
    "whitepages.com",
    "dexknows.com",
    "citysearch.com",
    "insiderpages.com",
    "judysbook.com",
    "kudzu.com",
    "local.com",
    "localbusiness.com",
    "bizapedia.com",
    "cortera.com",
    "hoovers.com",
    "dnb.com",
    "dunandbradstreet.com",
    "companieshouse.gov.uk",
    "opencorporates.com",
    "crunchbase.com",
    "craft.co",
    "owler.com",
    "zoominfo.com",
    "apollo.io",
    "seamless.ai",
    "lead411.com",
    "datanyze.com",
    "clearbit.com",
    "fullcontact.com",
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "pinterest.com",
    # Travel-specific directories
    "booking.com",
    "expedia.com",
    "hotels.com",
    "agoda.com",
    "airbnb.com",
    "vrbo.com",
    "hostelworld.com",
    "hostelbookers.com",
    "trip.com",
    "ctrip.com",
    "skyscanner.net",
    "kayak.com",
    "momondo.com",
    "trivago.com",
    "viator.com",
    "getyourguide.com",
    "klook.com",
    "musement.com",
    "tourscanner.com",
    "tourradar.com",
    "stride.travel",
    "tourhq.com",
    "withlocals.com",
    "freetour.com",
    "showaround.com",
    "guides4me.com",
    # Review/aggregator sites
    "trustpilot.com",
    "sitejabber.com",
    "consumeraffairs.com",
    "resellerratings.com",
    "g2.com",
    "capterra.com",
    "softwareadvice.com",
    "getapp.com",
    "financesonline.com",
    "toptenreviews.com",
    "pcmag.com",
    "techradar.com",
    "tomsguide.com",
    # Map/location directories
    "maps.google.com",
    "google.com/maps",
    "maps.apple.com",
    "bing.com/maps",
    "mapquest.com",
    "here.com",
    "openstreetmap.org",
    "waze.com",
    # Other
    "wikipedia.org",
    "wikidata.org",
    "foursquare.com",
    "swarmapp.com",
    "aroundme.com",
    "localistico.com",
    "localistico.com.br",
    "nearby.com",
})

# Known directory-like TLDs
DIRECTORY_TLDS = frozenset({
    ".directory",
    ".listings",
    ".guide",
    ".reviews",
    ".rating",
})

# Multi-part TLDs (e.g., co.uk) where the registrable domain is one part deeper
MULTI_PART_TLDS = frozenset({
    "co.uk", "com.au", "co.nz", "co.jp", "com.br", "com.mx", "co.in",
    "com.sg", "co.za", "com.tr", "co.kr", "com.my", "com.ph", "com.hk",
    "com.cn", "co.id", "co.th", "com.vn", "co.ke", "co.ug", "com.eg",
    "com.ar", "com.co", "com.pe", "com.ec", "com.tw", "co.cr", "com.ng",
})

# Keywords indicating a domain likely starts a directory/aggregator
PREFIX_DIRECTORY_KEYWORDS = frozenset({
    "find", "best", "top", "top10", "compare", "review", "rating",
    "directory", "listing", "guide", "local", "city", "nearby",
    "discover", "explore", "search",
})

# Keywords indicating a standalone segment (hyphen/underscore/digit separated)
# is directory-like
SEGMENT_DIRECTORY_KEYWORDS = frozenset({
    "find", "get", "best", "top", "compare", "review", "reviews", "rating",
    "ratings", "directory", "listing", "listings", "guide", "advisor",
    "recommend", "suggest", "local", "city", "area", "region", "nearby",
    "search", "discover", "explore", "business", "company", "service",
    "provider", "vendor", "supplier",
})

# Keywords indicating a domain likely ends with a directory/aggregator word
SUFFIX_DIRECTORY_KEYWORDS = frozenset({
    "reviews", "ratings", "directory", "listings", "guide", "advisor",
    "recommend", "suggest", "listing", "review", "rating",
})

# Common/generic words that do not help identify a specific business
# Exported for testing and external use
COMMON_WORDS = frozenset({
    "inc", "llc", "ltd", "limited", "corp", "corporation", "company", "co",
    "group", "holdings", "international", "intl", "global", "worldwide",
    "enterprises", "enterprise", "services", "service", "solutions",
    "solution", "systems", "technologies", "technology", "tech", "digital",
    "online", "web", "net", "com", "org", "biz", "info", "us", "uk", "ca",
    "au", "eu", "the", "and", "or", "for", "of", "in", "on", "at", "by",
    "to", "from", "with", "a", "an", "best", "top", "top10", "new",
    "premium", "quality", "professional", "specialist", "experts", "expert",
    "official", "welcome", "home",
})


@dataclass(frozen=True)
class VerificationResult:
    """Result of website verification."""
    status: VerificationStatus
    reason: VerificationReason
    confidence: float  # 0.0 - 1.0
    details: dict


class WebsiteVerifier:
    """
    Verifies whether a website is likely the official business website.

    Uses multiple heuristics:
    1. Reject known directories/aggregators
    2. Reject directory-like TLDs
    3. Reject domains with directory-like keyword patterns
    4. Check domain name similarity to business name
    """

    def __init__(
        self,
        custom_directories: frozenset[str] | None = None,
        min_name_similarity: float = 0.6,
    ):
        """
        Initialize verifier.

        Args:
            custom_directories: Additional directory domains to reject
            min_name_similarity: Minimum coverage ratio for domain/name match
        """
        self.directories = KNOWN_DIRECTORIES | (custom_directories or frozenset())
        self.min_name_similarity = min_name_similarity

    def verify(self, result: SearchResult) -> VerificationResult:
        """
        Verify a search result's website.

        Args:
            result: SearchResult with website field

        Returns:
            VerificationResult with status, reason, confidence
        """
        if not result.website:
            return VerificationResult(
                status=VerificationStatus.NO_WEBSITE,
                reason=VerificationReason.NO_WEBSITE_PROVIDED,
                confidence=1.0,
                details={"message": "No website provided in search result"},
            )

        domain = self._extract_domain(result.website)
        if not domain:
            return VerificationResult(
                status=VerificationStatus.REJECTED,
                reason=VerificationReason.SUSPICIOUS_PATTERN,
                confidence=0.9,
                details={"message": "Invalid or unparseable website URL", "url": result.website},
            )

        # 1. Check known directories
        if self._is_known_directory(domain):
            return VerificationResult(
                status=VerificationStatus.REJECTED,
                reason=VerificationReason.KNOWN_DIRECTORY,
                confidence=0.95,
                details={"domain": domain, "message": "Known business directory/aggregator"},
            )

        # 2. Check directory-like TLDs
        if self._has_directory_tld(domain):
            return VerificationResult(
                status=VerificationStatus.REJECTED,
                reason=VerificationReason.KNOWN_DIRECTORY,
                confidence=0.85,
                details={"domain": domain, "message": "Directory-like TLD"},
            )

        # 3. Check suspicious patterns
        if self._has_suspicious_pattern(domain):
            return VerificationResult(
                status=VerificationStatus.REJECTED,
                reason=VerificationReason.SUSPICIOUS_PATTERN,
                confidence=0.8,
                details={
                    "domain": domain,
                    "message": "Suspicious domain pattern (likely directory/aggregator)",
                },
            )

        # 4. Check domain-business name similarity
        name_similarity = self._calculate_name_similarity(result.name, domain)
        if name_similarity >= self.min_name_similarity:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                reason=VerificationReason.DOMAIN_MATCHES_NAME,
                confidence=min(0.9, 0.5 + name_similarity * 0.4),
                details={
                    "domain": domain,
                    "business_name": result.name,
                    "similarity": name_similarity,
                    "message": f"Domain matches business name (coverage: {name_similarity:.2f})",
                },
            )

        # 5. Default: uncertain - plausible but not confirmed
        return VerificationResult(
            status=VerificationStatus.UNCERTAIN,
            reason=VerificationReason.UNCERTAIN_DEFAULT,
            confidence=0.4,
            details={
                "domain": domain,
                "business_name": result.name,
                "similarity": name_similarity,
                "message": "Plausible website but cannot confirm as official; manual review "
                "recommended",
            },
        )

    def verify_batch(self, results: list[SearchResult]) -> list[VerificationResult]:
        """Verify multiple search results."""
        return [self.verify(r) for r in results]

    def _extract_domain(self, url: str) -> str | None:
        """Extract domain (netloc) from URL, normalizing www prefix."""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            if domain.startswith("www."):
                domain = domain[4:]
            return domain or None
        except Exception:
            return None

    def _extract_main_domain(self, domain: str) -> str:
        """
        Extract the registrable (second-level) domain, handling multi-part TLDs.

        E.g., "blog.acmeadventures.com" -> "acmeadventures"
              "acmeadventures.co.uk"    -> "acmeadventures"
              "acmeadventures.com"      -> "acmeadventures"
        """
        parts = domain.split(".")
        if len(parts) <= 1:
            return parts[0]
        if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_PART_TLDS:
            return parts[-3]
        return parts[-2]

    def _is_known_directory(self, domain: str) -> bool:
        """Check if domain is a known directory (exact or subdomain)."""
        for known in self.directories:
            if domain == known or domain.endswith("." + known):
                return True
        return False

    def _has_directory_tld(self, domain: str) -> bool:
        """Check if domain uses a directory-like TLD."""
        return any(domain.endswith(tld) for tld in DIRECTORY_TLDS)

    def _has_suspicious_pattern(self, domain: str) -> bool:
        """
        Check for directory-like keyword patterns in the registrable domain.

        Matches if:
        - The domain starts with a directory keyword (e.g., "findbusiness.com")
        - The domain contains a directory keyword as a standalone segment
          (e.g., "business-review.com", "top-10-tours.com")
        - The domain ends with a directory keyword (e.g., "tourreviews.com")
        """
        main = self._extract_main_domain(domain)
        if not main:
            return False

        # Prefix check
        for kw in PREFIX_DIRECTORY_KEYWORDS:
            if main.startswith(kw):
                return True

        # Standalone segment check (split on hyphens, underscores, digits)
        segments = re.split(r"[-_\d]+", main)
        for seg in segments:
            if seg in SEGMENT_DIRECTORY_KEYWORDS:
                return True

        # Suffix check
        for kw in SUFFIX_DIRECTORY_KEYWORDS:
            if main.endswith(kw):
                return True

        return False

    def _calculate_name_similarity(self, business_name: str, domain: str) -> float:
        """
        Calculate coverage of business-name words within the registrable domain.

        Returns the fraction of meaningful name words that appear as a
        substring of the registrable domain. A value of 1.0 means every
        meaningful word in the business name is present in the domain.
        """
        name_words = set(re.findall(r"[a-z0-9]+", business_name.lower()))
        name_words -= COMMON_WORDS

        if not name_words:
            return 0.0

        main_domain = self._extract_main_domain(domain)
        if not main_domain:
            return 0.0

        matches = sum(1 for word in name_words if word in main_domain)
        return matches / len(name_words)


def verify_search_results(
    results: list[SearchResult],
    custom_directories: frozenset[str] | None = None,
) -> list[VerificationResult]:
    """
    Convenience function to verify a batch of search results.

    Args:
        results: List of SearchResult objects
        custom_directories: Additional directory domains to reject

    Returns:
        List of VerificationResult objects
    """
    verifier = WebsiteVerifier(custom_directories=custom_directories)
    return verifier.verify_batch(results)


def filter_verified_results(
    results: list[SearchResult],
    custom_directories: frozenset[str] | None = None,
    include_uncertain: bool = False,
) -> list[SearchResult]:
    """
    Filter search results to only verified (and optionally uncertain) ones.

    Args:
        results: List of SearchResult objects
        custom_directories: Additional directory domains to reject
        include_uncertain: Whether to include UNCERTAIN results

    Returns:
        Filtered list of SearchResult objects
    """
    verifications = verify_search_results(results, custom_directories)
    allowed = {VerificationStatus.VERIFIED}
    if include_uncertain:
        allowed.add(VerificationStatus.UNCERTAIN)

    return [
        result
        for result, verification in zip(results, verifications, strict=False)
        if verification.status in allowed
    ]
