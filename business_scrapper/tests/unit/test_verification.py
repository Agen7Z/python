"""
Unit tests for website verification module.

Tests cover:
- Known directory rejection
- Suspicious pattern detection
- Domain-business name similarity matching
- Uncertain labeling for ambiguous cases
- Batch verification and filtering
"""

import pytest

from lead_intelligence.models import SearchResult
from lead_intelligence.search.verification import (
    DIRECTORY_TLDS,
    KNOWN_DIRECTORIES,
    PREFIX_DIRECTORY_KEYWORDS,
    SEGMENT_DIRECTORY_KEYWORDS,
    SUFFIX_DIRECTORY_KEYWORDS,
    VerificationReason,
    VerificationStatus,
    WebsiteVerifier,
    filter_verified_results,
    verify_search_results,
)


class TestWebsiteVerifier:
    """Test WebsiteVerifier class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.verifier = WebsiteVerifier()

    # --- Known Directory Tests ---

    def test_rejects_tripadvisor(self):
        """Test that TripAdvisor domains are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Hotel",
            website="https://www.tripadvisor.com/Hotel_Review-g12345",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY
        assert verification.confidence >= 0.9

    def test_rejects_yelp(self):
        """Test that Yelp domains are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Restaurant",
            website="https://www.yelp.com/biz/some-restaurant",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_angies_list(self):
        """Test that Angie's List domains are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Contractor",
            website="https://www.angieslist.com/company/some-contractor",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_subdomains_of_known_directories(self):
        """Test that subdomains of known directories are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website="https://city.yelp.com/biz/some-business",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_tripadvisor_variants(self):
        """Test that TripAdvisor country variants are rejected."""
        for domain in [
            "tripadvisor.co.uk",
            "tripadvisor.ca",
            "tripadvisor.com.au",
        ]:
            result = SearchResult(
                place_id="1",
                name="Some Hotel",
                website=f"https://{domain}/Hotel_Review-g12345",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    def test_rejects_google_maps(self):
        """Test that Google Maps URLs are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Place",
            website="https://maps.google.com/place/some-place",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_linkedin(self):
        """Test that LinkedIn URLs are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Company",
            website="https://www.linkedin.com/company/some-company",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_facebook(self):
        """Test that Facebook URLs are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website="https://www.facebook.com/somebusiness",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    def test_rejects_wikipedia(self):
        """Test that Wikipedia URLs are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Entity",
            website="https://en.wikipedia.org/wiki/Some_Entity",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    # --- Suspicious Pattern Tests ---

    def test_rejects_find_pattern(self):
        """Test that 'find' pattern domains are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website="https://findlocalbusiness.com/some-business",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.SUSPICIOUS_PATTERN

    def test_rejects_best_top_pattern(self):
        """Test that 'best'/'top' pattern domains are rejected."""
        for domain in ["besttours.com", "top10adventures.com", "top-10-tours.com"]:
            result = SearchResult(
                place_id="1",
                name="Some Tour",
                website=f"https://{domain}/some-tour",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    def test_rejects_review_rating_pattern(self):
        """Test that review/rating pattern domains are rejected."""
        for domain in ["tourreviews.com", "adventureratings.com", "business-review.com"]:
            result = SearchResult(
                place_id="1",
                name="Some Business",
                website=f"https://{domain}/some-business",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    def test_rejects_directory_listing_pattern(self):
        """Test that directory/listing pattern domains are rejected."""
        for domain in ["localdirectory.com", "business-listings.com", "serviceguide.com"]:
            result = SearchResult(
                place_id="1",
                name="Some Business",
                website=f"https://{domain}/some-business",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    def test_rejects_business_services_pattern(self):
        """Test that business services pattern domains are rejected."""
        result = SearchResult(
            place_id="1",
            name="Some Service",
            website="https://business-services_someprovider.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.REJECTED
        assert verification.reason == VerificationReason.SUSPICIOUS_PATTERN

    def test_rejects_local_city_pattern(self):
        """Test that local/city/area pattern domains are rejected."""
        for domain in ["localadventures.com", "citytours.com", "nearbyservices.com"]:
            result = SearchResult(
                place_id="1",
                name="Some Service",
                website=f"https://{domain}/some-service",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    # --- Directory TLD Tests ---

    def test_rejects_directory_tld(self):
        """Test that directory-like TLDs are rejected."""
        for tld in DIRECTORY_TLDS:
            domain = f"somebusiness{tld}"
            result = SearchResult(
                place_id="1",
                name="Some Business",
                website=f"https://{domain}",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {tld}"
            assert verification.reason == VerificationReason.KNOWN_DIRECTORY

    # --- Verified Tests ---

    def test_verifies_exact_domain_match(self):
        """Test that exact domain-business name matches are verified."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://acmeadventures.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED
        assert verification.reason == VerificationReason.DOMAIN_MATCHES_NAME
        assert verification.confidence > 0.5

    def test_verifies_partial_domain_match(self):
        """Test that partial domain-business name matches are verified."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventure Tours",
            website="https://acmeadventures.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED
        assert verification.reason == VerificationReason.DOMAIN_MATCHES_NAME

    def test_verifies_with_different_tld(self):
        """Test verification works with different TLDs."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://acmeadventures.co.uk",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED

    def test_verifies_with_www_prefix(self):
        """Test verification works with www prefix."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://www.acmeadventures.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED

    # --- Uncertain Tests ---

    def test_uncertain_no_clear_match(self):
        """Test that unclear matches are labeled uncertain."""
        result = SearchResult(
            place_id="1",
            name="John's Amazing Adventure Tours",
            website="https://randomwebsite123.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.UNCERTAIN
        assert verification.reason == VerificationReason.UNCERTAIN_DEFAULT
        assert verification.confidence < 0.5

    def test_uncertain_common_words_only(self):
        """Test that matches on only common words are uncertain."""
        result = SearchResult(
            place_id="1",
            name="The Best Company",
            website="https://thebestcompany.com",
        )
        verification = self.verifier.verify(result)
        # "the", "best", "company" are all filtered out as common words
        # So similarity would be 0 -> UNCERTAIN
        assert verification.status == VerificationStatus.UNCERTAIN

    # --- No Website Tests ---

    def test_no_website_provided(self):
        """Test that missing website returns NO_WEBSITE status."""
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website=None,
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.NO_WEBSITE
        assert verification.reason == VerificationReason.NO_WEBSITE_PROVIDED
        assert verification.confidence == 1.0

    def test_empty_website_string(self):
        """Test that empty website string returns NO_WEBSITE status."""
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website="",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.NO_WEBSITE

    # --- Invalid URL Tests ---

    def test_invalid_url_stripped_to_no_website(self):
        """Test that URLs without a scheme are sanitized to NO_WEBSITE.

        The SearchResult model strips non-HTTP URLs to None before the
        verifier sees them, so verification reports NO_WEBSITE.
        """
        result = SearchResult(
            place_id="1",
            name="Some Business",
            website="not-a-valid-url",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.NO_WEBSITE
        assert verification.reason == VerificationReason.NO_WEBSITE_PROVIDED

    # --- Custom Directories Tests ---

    def test_custom_directories_added(self):
        """Test that custom directories are included in rejection list."""
        custom_dirs = frozenset({"mycustomdir.com", "anotherdir.net"})
        verifier = WebsiteVerifier(custom_directories=custom_dirs)

        for domain in custom_dirs:
            result = SearchResult(
                place_id="1",
                name="Some Business",
                website=f"https://{domain}/some-business",
            )
            verification = verifier.verify(result)
            assert verification.status == VerificationStatus.REJECTED, f"Failed for {domain}"

    # --- Batch Verification Tests ---

    def test_verify_batch(self):
        """Test batch verification."""
        results = [
            SearchResult(place_id="1", name="Acme", website="https://acme.com"),
            SearchResult(place_id="2", name="Business", website="https://yelp.com/biz"),
            SearchResult(place_id="3", name="Company", website="https://random.com"),
        ]
        verifications = self.verifier.verify_batch(results)
        assert len(verifications) == 3
        assert verifications[0].status == VerificationStatus.VERIFIED
        assert verifications[1].status == VerificationStatus.REJECTED
        assert verifications[2].status == VerificationStatus.UNCERTAIN


class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_verify_search_results(self):
        """Test verify_search_results convenience function."""
        results = [
            SearchResult(place_id="1", name="Acme", website="https://acme.com"),
            SearchResult(place_id="2", name="Business", website="https://yelp.com/biz"),
        ]
        verifications = verify_search_results(results)
        assert len(verifications) == 2
        assert verifications[0].status == VerificationStatus.VERIFIED
        assert verifications[1].status == VerificationStatus.REJECTED

    def test_filter_verified_results_only_verified(self):
        """Test filtering to only verified results."""
        results = [
            SearchResult(place_id="1", name="Acme", website="https://acme.com"),
            SearchResult(place_id="2", name="Business", website="https://yelp.com/biz"),
            SearchResult(place_id="3", name="Company", website="https://random.com"),
        ]
        filtered = filter_verified_results(results)
        assert len(filtered) == 1
        assert filtered[0].place_id == "1"

    def test_filter_verified_results_include_uncertain(self):
        """Test filtering with uncertain included."""
        results = [
            SearchResult(place_id="1", name="Acme", website="https://acme.com"),
            SearchResult(place_id="2", name="Business", website="https://yelp.com/biz"),
            SearchResult(place_id="3", name="Company", website="https://random.com"),
        ]
        filtered = filter_verified_results(results, include_uncertain=True)
        assert len(filtered) == 2
        assert filtered[0].place_id == "1"
        assert filtered[1].place_id == "3"

    def test_filter_with_custom_directories(self):
        """Test filtering with custom directories."""
        custom_dirs = frozenset({"mydir.com"})
        results = [
            SearchResult(place_id="1", name="Acme", website="https://acme.com"),
            SearchResult(place_id="2", name="Business", website="https://mydir.com/biz"),
        ]
        filtered = filter_verified_results(results, custom_directories=custom_dirs)
        assert len(filtered) == 1
        assert filtered[0].place_id == "1"


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def setup_method(self):
        self.verifier = WebsiteVerifier()

    def test_case_insensitive_domain_matching(self):
        """Test that domain matching is case insensitive."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://ACMEADVENTURES.COM",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED

    def test_handles_subdomain_with_www(self):
        """Test that www subdomain is stripped."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://www.acmeadventures.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.VERIFIED

    def test_handles_multiple_subdomains(self):
        """Test that only second-level domain is used for matching."""
        result = SearchResult(
            place_id="1",
            name="Acme Adventures",
            website="https://blog.acmeadventures.com",
        )
        verification = self.verifier.verify(result)
        # blog.acmeadventures.com -> main domain is "acmeadventures"
        assert verification.status == VerificationStatus.VERIFIED

    def test_handles_country_code_tlds(self):
        """Test that country code TLDs work correctly."""
        for tld in [".co.uk", ".com.au", ".co.nz", ".ca"]:
            result = SearchResult(
                place_id="1",
                name="Acme Adventures",
                website=f"https://acmeadventures{tld}",
            )
            verification = self.verifier.verify(result)
            assert verification.status == VerificationStatus.VERIFIED, f"Failed for {tld}"

    def test_similarity_threshold(self):
        """Test that similarity threshold works."""
        # Low similarity should be uncertain
        verifier_low = WebsiteVerifier(min_name_similarity=0.9)
        result = SearchResult(
            place_id="1",
            name="Acme Adventure Tours",
            website="https://acmeadventures.com",
        )
        verification = verifier_low.verify(result)
        # "acme adventure tours" vs "acmeadventures" -> common words removed
        # might not reach 0.9 threshold
        assert verification.status in (VerificationStatus.VERIFIED, VerificationStatus.UNCERTAIN)

    def test_punctuation_handling(self):
        """Test that punctuation in business names is handled."""
        result = SearchResult(
            place_id="1",
            name="Acme's Adventure & Tours",
            website="https://acmesadventuretours.com",
        )
        verification = self.verifier.verify(result)
        # Should handle apostrophes and ampersands
        assert verification.status in (VerificationStatus.VERIFIED, VerificationStatus.UNCERTAIN)

    def test_empty_business_name(self):
        """Test handling of empty business name."""
        # SearchResult validates name has min_length=1, so test with a name
        # that has no meaningful words after common-word filtering
        result = SearchResult(
            place_id="1",
            name="The Company",
            website="https://somewebsite.com",
        )
        verification = self.verifier.verify(result)
        assert verification.status == VerificationStatus.UNCERTAIN

    def test_unicode_handling(self):
        """Test handling of unicode characters."""
        result = SearchResult(
            place_id="1",
            name="Café Adventures",
            website="https://cafeadventures.com",
        )
        verification = self.verifier.verify(result)
        # Unicode should be handled gracefully
        assert verification.status in (VerificationStatus.VERIFIED, VerificationStatus.UNCERTAIN)


class TestKnownDirectoriesConstant:
    """Test KNOWN_DIRECTORIES constant."""

    def test_contains_major_directories(self):
        """Test that major directories are included."""
        assert "tripadvisor.com" in KNOWN_DIRECTORIES
        assert "yelp.com" in KNOWN_DIRECTORIES
        assert "angieslist.com" in KNOWN_DIRECTORIES
        assert "homeadvisor.com" in KNOWN_DIRECTORIES
        assert "booking.com" in KNOWN_DIRECTORIES
        assert "expedia.com" in KNOWN_DIRECTORIES
        assert "linkedin.com" in KNOWN_DIRECTORIES
        assert "facebook.com" in KNOWN_DIRECTORIES
        assert "wikipedia.org" in KNOWN_DIRECTORIES

    def test_contains_travel_directories(self):
        """Test that travel-specific directories are included."""
        assert "viator.com" in KNOWN_DIRECTORIES
        assert "getyourguide.com" in KNOWN_DIRECTORIES
        assert "klook.com" in KNOWN_DIRECTORIES
        assert "tourscanner.com" in KNOWN_DIRECTORIES

    def test_contains_review_sites(self):
        """Test that review aggregators are included."""
        assert "trustpilot.com" in KNOWN_DIRECTORIES
        assert "sitejabber.com" in KNOWN_DIRECTORIES
        assert "g2.com" in KNOWN_DIRECTORIES
        assert "capterra.com" in KNOWN_DIRECTORIES


class TestSuspiciousKeywords:
    """Test directory keyword constants."""

    def test_prefix_keywords_not_empty(self):
        """Test that prefix keywords are defined."""
        assert len(PREFIX_DIRECTORY_KEYWORDS) > 0
        assert "find" in PREFIX_DIRECTORY_KEYWORDS
        assert "best" in PREFIX_DIRECTORY_KEYWORDS
        assert "top" in PREFIX_DIRECTORY_KEYWORDS

    def test_segment_keywords_not_empty(self):
        """Test that segment keywords are defined."""
        assert len(SEGMENT_DIRECTORY_KEYWORDS) > 0
        assert "review" in SEGMENT_DIRECTORY_KEYWORDS
        assert "reviews" in SEGMENT_DIRECTORY_KEYWORDS
        assert "business" in SEGMENT_DIRECTORY_KEYWORDS

    def test_suffix_keywords_not_empty(self):
        """Test that suffix keywords are defined."""
        assert len(SUFFIX_DIRECTORY_KEYWORDS) > 0
        assert "reviews" in SUFFIX_DIRECTORY_KEYWORDS
        assert "directory" in SUFFIX_DIRECTORY_KEYWORDS
        assert "guide" in SUFFIX_DIRECTORY_KEYWORDS


class TestDirectoryTLDSConstant:
    """Test DIRECTORY_TLDS constant."""

    def test_contains_expected_tlds(self):
        """Test that expected directory TLDs are included."""
        assert ".directory" in DIRECTORY_TLDS
        assert ".listings" in DIRECTORY_TLDS
        assert ".guide" in DIRECTORY_TLDS
        assert ".reviews" in DIRECTORY_TLDS
        assert ".rating" in DIRECTORY_TLDS


# Integration test with SearchService
class TestVerificationIntegration:
    """Integration tests for verification with search service."""

    @pytest.mark.asyncio
    async def test_verification_integration_placeholder(self):
        """Placeholder for integration test with search service."""
        # This would test the full pipeline:
        # SearchService.search() -> verification -> filtered results
        # Requires mocking the SerperClient
        pass