"""
Tests for lead data exporter.

Covers roadmap D.06-D.09:
- D.06 Excel: consistent headers, phone-as-text, sensible widths, string cells
- D.07 CSV: UTF-8, equivalent fields, correct quoting
- D.08 formula injection prevention (incl. leading whitespace / control chars)
- D.09 safe filenames, unique output paths, atomic writes, cleanup
"""
from pathlib import Path

import openpyxl
import pytest

from lead_intelligence.models.business import (
    Business,
    BusinessCategory,
    BusinessLocation,
    Contact,
    ContactType,
)
from lead_intelligence.services.exporter import HEADERS, LeadExporter


@pytest.fixture
def exporter(tmp_path):
    return LeadExporter(tmp_path)


@pytest.fixture
def business():
    return Business(
        display_name="Test Co",
        normalized_name="test co",
        website="https://test.co",
        primary_location=BusinessLocation(country_code="US", city="NY", address="123 Main St"),
        categories=[BusinessCategory(name="Trekking")],
        contacts=[
            Contact(
                contact_type=ContactType.PHONE,
                normalized_value="+15551234567",
                original_value="+1 555-123-4567",
                source_url="https://test.co",
            ),
            Contact(
                contact_type=ContactType.EMAIL,
                normalized_value="info@test.co",
                original_value="info@test.co",
                source_url="https://test.co",
            ),
        ],
    )


def test_formula_injection_prevention(exporter, business, tmp_path):
    # Test formula injection
    business.display_name = "=SUM(1+1)"

    path = exporter.export_csv([business], "test.csv")
    content = path.read_text()
    assert "SUM" in content
    assert content.startswith("Name")
    assert content.split("\n")[1].startswith("'=SUM(1+1)")


def test_formula_injection_leading_whitespace(exporter, business):
    """D.08: dangerous prefixes after whitespace/control chars must be neutralized."""
    business.display_name = "  \t=CMD('calc')"
    row = [exporter._sanitize_cell(business.display_name)]
    assert row[0].startswith("'")
    assert "calc" in row[0]


@pytest.mark.parametrize(
    "payload",
    ["=cmd|'calc'", "+cmd|'calc'", "-cmd", "@SUM(A1)", "\r=SUM(1)"],
)
def test_formula_injection_all_prefixes(exporter, payload):
    out = exporter._sanitize_cell(payload)
    assert out.startswith("'")


def test_numeric_and_phone_values_unquoted(exporter):
    """E.164 phones and plain signed numbers must NOT gain an apostrophe."""
    assert exporter._sanitize_cell("+15551234567") == "+15551234567"
    assert exporter._sanitize_cell("+1 (555) 123-4567") == "+1 (555) 123-4567"
    assert exporter._sanitize_cell("-42") == "-42"
    # but +/- followed by non-numeric content stays neutralized
    assert exporter._sanitize_cell("+CMD").startswith("'")


def test_reserved_filename_rejected(exporter):
    with pytest.raises(ValueError):
        exporter._get_safe_path("con.txt")
    with pytest.raises(ValueError):
        exporter._get_safe_path("nul")


def test_safe_filenames(exporter):
    with pytest.raises(ValueError, match="Insecure filename"):
        exporter._get_safe_path("../etc/passwd")
    with pytest.raises(ValueError):
        exporter._get_safe_path("")


def test_atomic_write(exporter, business, tmp_path):
    path = exporter.export_csv([business], "test.csv")
    assert path.exists()
    assert not Path(str(path) + ".tmp").exists()


def test_unique_output_paths(exporter, business, tmp_path):
    """D.09: same filename in a second run must not overwrite the first."""
    p1 = exporter.export_csv([business], "leads.csv")
    p2 = exporter.export_csv([business], "leads.csv")
    assert p1 != p2
    assert p1.exists() and p2.exists()


def test_csv_headers_and_quoting(exporter, business, tmp_path):
    """D.07: consistent headers, equivalent fields, correct quoting, UTF-8."""
    business.display_name = 'Acme "Trek" Co'
    path = exporter.export_csv([business], "test.csv")
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    assert lines[0] == ",".join(HEADERS)
    assert '"Acme ""Trek"" Co"' in lines[1]
    # E.164 phone and email present as plain text
    assert "+15551234567" in lines[1]
    assert "info@test.co" in lines[1]


def test_excel_strings_and_phone_text(exporter, business, tmp_path):
    """D.06: explicit string cells, phone column forced to text."""
    path = exporter.export_excel([business], "test.xlsx")
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    assert [c.value for c in ws[1]] == HEADERS
    phone_cell = ws.cell(row=2, column=HEADERS.index("Phone") + 1)
    assert phone_cell.data_type == "s"
    assert phone_cell.number_format == "@"
    assert phone_cell.value == "+15551234567"
    # All data cells are explicit strings
    for row in ws.iter_rows(min_row=2, max_row=2):
        for cell in row:
            assert cell.data_type == "s", f"{cell.coordinate} is not a string cell"


def test_excel_formula_injection(exporter, business, tmp_path):
    """D.08: Excel path neutralizes formula payloads too."""
    business.display_name = "=SUM(1+1)"
    path = exporter.export_excel([business], "test.xlsx")
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    assert ws["A2"].value.startswith("'=")
    assert ws["A2"].data_type == "s"


def test_excel_column_widths_sensible(exporter, business, tmp_path):
    """D.06: column widths are set, min 12, capped at 60."""
    path = exporter.export_excel([business], "test.xlsx")
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    for i in range(1, len(HEADERS) + 1):
        width = ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width
        assert 12 <= width <= 60, f"column {i} width {width} not sensible"


def test_exporter_empty_business(exporter, tmp_path):
    """No contacts/location must export cleanly with empty cells."""
    b = Business(display_name="Bare", normalized_name="bare")
    p_csv = exporter.export_csv([b], "bare.csv")
    p_xl = exporter.export_excel([b], "bare.xlsx")
    assert p_csv.exists() and p_xl.exists()
    assert "Bare,,,,," in p_csv.read_text(encoding="utf-8")
