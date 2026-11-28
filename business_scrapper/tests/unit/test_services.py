"""
Unit tests for Phase D services: deduplication, scoring, and lead processing.
"""
from datetime import datetime

from lead_intelligence.models.business import (
    Business,
    BusinessCategory,
    BusinessLocation,
    Contact,
    ContactType,
)
from lead_intelligence.services.deduplicator import (
    is_duplicate,
    match_businesses,
    merge_businesses,
    merge_contacts,
    normalize_address,
    normalize_domain,
    normalize_name,
)
from lead_intelligence.services.scorer import (
    ScoringConfig,
    calculate_lead_score,
    determine_quality,
    update_business_score,
)

# ── Fixtures ────────────────────────────────────────────────────────────────


def _base_business(
    name="Trekking Co", website="https://trekking.co", city="Kathmandu", address="Thamel"
):
    return Business(
        display_name=name,
        normalized_name=name.lower(),
        website=website,
        primary_location=BusinessLocation(
            country_code="NP",
            city=city,
            address=address,
        ),
        categories=[BusinessCategory(name="Trekking")],
    )


# ── normalize_domain tests ───────────────────────────────────────────────────


class TestNormalizeDomain:
    def test_strips_www(self):
        assert normalize_domain("https://www.example.com/path") == "example.com"

    def test_preserves_subdomain(self):
        assert normalize_domain("https://blog.example.com") == "blog.example.com"

    def test_handles_port(self):
        assert normalize_domain("https://example.com:8443/") == "example.com"

    def test_case_insensitive(self):
        assert normalize_domain("https://EXAMPLE.COM") == "example.com"

    def test_empty_input(self):
        assert normalize_domain("") == ""


# ── normalize_name tests ─────────────────────────────────────────────────────


class TestNormalizeName:
    def test_strips_suffix(self):
        assert normalize_name("Acme Trekking Ltd.") == "acme trekking"

    def test_removes_punctuation(self):
        assert normalize_name("Bob's Auto Repair") == "bob s auto repair"

    def test_case_insensitive(self):
        assert normalize_name("ALPINE EXPLORATIONS INC") == "alpine explorations"

    def test_no_change_when_clean(self):
        assert normalize_name("Mountain Guide Nepal") == "mountain guide nepal"


# ── normalize_address tests ──────────────────────────────────────────────────


class TestNormalizeAddress:
    def test_expands_abbreviations(self):
        addr = normalize_address("123 Main Street Suite 400")
        assert "street" not in addr
        assert "suite" not in addr

    def test_removes_non_alphanumeric(self):
        addr = normalize_address("Kathmandu, Nepal #5")
        assert "#" not in addr
        assert "," not in addr

    def test_preserves_numbers(self):
        addr = normalize_address("Block B, 42nd Street")
        assert "42nd" in addr


# ── match_businesses / is_duplicate tests ────────────────────────────────────


class TestMatchBusinesses:
    def test_same_website(self):
        a = _base_business()
        b = _base_business(website="https://www.trekking.co/about")
        assert match_businesses(a, b) >= 0.90

    def test_different_domains(self):
        a = _base_business(website="https://a.com")
        b = _base_business(website="https://b.com", name="Completely Different Biz Name")
        assert match_businesses(a, b) < 0.85

    def test_same_phone(self):
        a = _base_business()
        a.contacts = [Contact(
            contact_type=ContactType.PHONE,
            normalized_value="+9779841234567",
            original_value="+977 984-123-4567",
            source_url="https://a.com/contact",
        )]
        b = _base_business(website="https://other.biz")
        b.contacts = [Contact(
            contact_type=ContactType.PHONE,
            normalized_value="+9779841234567",
            original_value="+977 984-123-4567",
            source_url="https://other.biz",
        )]
        assert match_businesses(a, b) >= 0.90

    def test_same_name_and_address(self):
        a = _base_business(address="Thamel marg, kathmandu")
        b = _base_business(name="Trekking Company", website="https://different.com",
                           address="Thamel Marg, Kathmandu")
        score = match_businesses(a, b)
        assert score >= 0.85

    def test_completely_different(self):
        a = _base_business()
        b = _base_business(name="Different Name", website="https://xyz.com", city="London")
        assert match_businesses(a, b) < 0.50

    def test_is_duplicate_true(self):
        a = _base_business(website="https://acme-trek.com")
        b = _base_business(website="https://acme-trek.com/about", name="Acme Trekking Inc")
        assert is_duplicate(a, b) is True

    def test_is_duplicate_false(self):
        a = _base_business(website="https://a.com")
        b = _base_business(website="https://b.com", name="Another Biz", city="Lhasa")
        assert is_duplicate(a, b) is False


# ── merge_contacts tests ─────────────────────────────────────────────────────


class TestMergeContacts:
    def test_deduplicates_email(self):
        existing = [Contact(contact_type=ContactType.EMAIL, normalized_value="info@biz.com",
                            original_value="info@biz.com", source_url="https://a.com")]
        new = [Contact(contact_type=ContactType.EMAIL, normalized_value="info@biz.com",
                       original_value="INFO@BIZ.COM", source_url="https://b.com")]
        merged = merge_contacts(existing, new)
        assert len(merged) == 1

    def test_adds_new_email(self):
        existing = [Contact(contact_type=ContactType.EMAIL, normalized_value="a@x.com",
                            original_value="a@x.com", source_url="https://a.com")]
        new = [Contact(contact_type=ContactType.EMAIL, normalized_value="b@x.com",
                       original_value="b@x.com", source_url="https://b.com")]
        merged = merge_contacts(existing, new)
        assert len(merged) == 2

    def test_updates_last_seen(self):
        older = datetime.utcnow()
        newer = older
        existing = [Contact(contact_type=ContactType.EMAIL, normalized_value="e@x.com",
                            original_value="e@x.com", source_url="a", last_seen=older)]
        new_contact = Contact(contact_type=ContactType.EMAIL, normalized_value="e@x.com",
                              original_value="e@x.com", source_url="b", last_seen=newer)
        merged = merge_contacts(existing, [new_contact])
        assert merged[0].last_seen == newer


# ── merge_businesses tests ───────────────────────────────────────────────────


class TestMergeBusinesses:
    def test_merges_categories(self):
        target = _base_business()
        source = _base_business(website="https://other.com")
        source.categories.append(BusinessCategory(name="Adventure Tour"))
        result = merge_businesses(target, source)
        names = {c.name.lower() for c in result.categories}
        assert "trekking" in names
        assert "adventure tour" in names

    def test_merges_source_urls(self):
        target = _base_business()
        target.source_urls = ["https://t.com"]
        source = _base_business(website="https://s.com")
        source.source_urls = ["https://s.com"]
        result = merge_businesses(target, source)
        assert "https://s.com" in result.source_urls

    def test_prefer_existing_field(self):
        """Existing fields should not be overwritten by empty values."""
        target = _base_business(website="https://target.com")
        source = _base_business(website=None)
        result = merge_businesses(target, source)
        assert result.website == "https://target.com"


# ── Scorer tests ─────────────────────────────────────────────────────────────


class TestScorer:
    def test_high_quality_full(self):
        biz = _base_business()
        biz.contacts = [
            Contact(contact_type=ContactType.EMAIL, normalized_value="a@b.com",
                    original_value="a@b.com", source_url="https://b.com"),
            Contact(contact_type=ContactType.PHONE, normalized_value="+15551234567",
                    original_value="+1 555-123-4567", source_url="https://b.com"),
        ]
        result = calculate_lead_score(biz)
        assert result["score"] == 100  # cap
        assert result["quality"] == "high"

    def test_medium_quality_partial(self):
        biz = _base_business()
        biz.website = None
        biz.primary_location.address = None
        biz.categories = []
        biz.contacts = [
            Contact(contact_type=ContactType.EMAIL, normalized_value="a@b.com",
                    original_value="a@b.com", source_url="https://b.com"),
            Contact(contact_type=ContactType.PHONE, normalized_value="+15551234567",
                    original_value="+15551234567", source_url="https://b.com"),
        ]
        result = calculate_lead_score(biz)
        # email (30) + phone (20) + multi_contact_bonus (15) = 65, quality should be medium
        assert result["score"] == 65
        assert result["quality"] == "medium"

    def test_low_quality_no_contacts(self):
        biz = _base_business()
        biz.primary_location.address = None
        result = calculate_lead_score(biz)
        assert result["score"] < 50
        assert result["quality"] == "low"

    def test_custom_config(self):
        cfg = ScoringConfig(
            email_weight=50,
            phone_weight=0,
            website_weight=10,
            address_weight=0,
            category_weight=0,
            multi_contact_bonus_weight=0,
        )
        biz = _base_business()
        biz.website = None
        biz.primary_location.address = None
        biz.categories = []
        biz.contacts = [
            Contact(contact_type=ContactType.EMAIL, normalized_value="x@y.com",
                    original_value="x@y.com", source_url="http://y.com"),
        ]
        result = calculate_lead_score(biz, config=cfg)
        assert result["score"] == 50

    def test_update_business_score_mutates(self):
        biz = _base_business()
        updated = update_business_score(biz)
        assert biz.lead_score is not None
        assert updated["score"] == biz.lead_score["score"]  # type: ignore[index]


class TestDetermineQuality:
    def test_high(self):
        assert determine_quality(90, ScoringConfig()) == "high"

    def test_medium(self):
        assert determine_quality(70, ScoringConfig()) == "medium"

    def test_low(self):
        assert determine_quality(30, ScoringConfig()) == "low"

    def test_boundary_high(self):
        assert determine_quality(80.0, ScoringConfig()) == "high"

    def test_boundary_medium(self):
        assert determine_quality(50.0, ScoringConfig()) == "medium"
