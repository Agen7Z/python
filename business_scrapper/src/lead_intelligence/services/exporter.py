"""
Service for exporting lead data to various formats (CSV, Excel).

Implements security measures:
- Formula injection prevention
- Safe filename generation
- Atomic file writes
- UTF-8 CSV exports
"""

import csv
import io
import logging
import re
import time
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils import get_column_letter

from lead_intelligence.models.business import Business

logger = logging.getLogger(__name__)

# Characters that, at the start of a cell value, make Excel/LibreOffice
# evaluate it as a formula when imported from CSV.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")

# A value starting with +/- is only an injection vector when it contains
# non-numeric content. Plain (signed) numbers, E.164 phone numbers and
# version-ish strings are safe to pass through unmodified.
_NUMERIC_BODY_RE = re.compile(r"[0-9+\-.() ]*")

# Windows reserved device names that would fail or misbehave if used as filenames.
_WINDOWS_RESERVED = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 9)),
})

# Consistent column headers shared by CSV and Excel exports (D.06/D.07)
HEADERS = ["Name", "Website", "Category", "Address", "Phone", "Email"]


class LeadExporter:
    """Exporter for Business lead data."""

    def __init__(self, output_dir: Path | str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _sanitize_cell(self, value: Any) -> str:
        """Neutralize potential formula injection and illegal chars."""
        if value is None:
            return ""

        # Strip leading/trailing whitespace so control characters can't hide
        # a formula prefix (D.08: "including leading whitespace").
        str_val = str(value).strip()
        if not str_val:
            return ""

        # Prevent formula injection: prepend a quote (Excel ignores a leading
        # apostrophe when parsing, and it renders harmlessly in CSV).
        # Exception: a +/- start followed by purely numeric content (signed
        # numbers, E.164 phone numbers) is not a formula, so leave it as-is
        # to keep phones/numbers clean in both formats.
        if str_val.startswith(("=", "@")):
            str_val = "'" + str_val
        elif str_val[0] in "+-" and not _NUMERIC_BODY_RE.fullmatch(str_val[1:]):
            str_val = "'" + str_val

        # Remove illegal Excel characters (openpyxl's ILLEGAL_CHARACTERS_RE
        # keeps \t, which is legal inside a shared string).
        return ILLEGAL_CHARACTERS_RE.sub("", str_val)

    def _get_safe_path(self, filename: str, timestamp: int | None = None) -> Path:
        """Create a safe, unique path in the output directory.

        - Rejects any ``..`` traversal component and empty results
        - Sanitizes the name, then guards against Windows reserved device names
        - Appends a timestamp on collision so existing files are never
          overwritten (D.09 "unique output paths")
        """
        base_path = self.output_dir.resolve()
        if ".." in Path(filename).parts:
            raise ValueError(f"Insecure filename: {filename!r}")

        # Sanitize: keep only word chars, hyphen, underscore, space and one dot
        safe_name = re.sub(r"[^\w\-_\. ]", "_", filename).strip()
        if not safe_name:
            raise ValueError(f"Insecure filename: {filename!r}")

        # Windows reserved device names (e.g. "con", "aux") are rejected even
        # with an extension like "aux.txt".
        stem = safe_name.rsplit(".", 1)[0].upper()
        if stem in _WINDOWS_RESERVED:
            raise ValueError(f"Reserved filename: {filename!r}")

        target_path = (base_path / safe_name).resolve()
        if target_path.parent != base_path:
            raise ValueError(f"Insecure filename: {filename}")

        # Unique output: never overwrite an existing file — append a
        # timestamp, and on the (rare) same-second collision a counter.
        if target_path.is_file() and timestamp is not None:
            stem, sep, ext = safe_name.partition(".")
            if not sep:
                ext = ""
            candidate = f"{stem}_{timestamp}{('.' + ext) if ext else ''}"
            target_path = (base_path / candidate).resolve()
            counter = 1
            while target_path.is_file():
                candidate = f"{stem}_{timestamp}_{counter}{('.' + ext) if ext else ''}"
                target_path = (base_path / candidate).resolve()
                counter += 1

        return target_path

    def _atomic_write(self, path: Path, content: str | bytes, mode: str = "w") -> None:
        """Write content to a temporary file then rename to destination."""
        temp_path = path.with_suffix(f"{path.suffix}.tmp")
        try:
            if "b" in mode:
                with temp_path.open(mode) as f:
                    f.write(content)  # type: ignore[arg-type]
            else:
                with temp_path.open(mode, encoding="utf-8") as f:
                    f.write(content)  # type: ignore[arg-type]
            temp_path.replace(path)
        except Exception:
            if temp_path.exists():
                temp_path.unlink()
            raise

    def _build_row(self, b: Business) -> list[str]:
        """Build one sanitized row of cell values for export."""
        return [
            self._sanitize_cell(b.display_name),
            self._sanitize_cell(b.website),
            self._sanitize_cell(", ".join([c.name for c in b.categories])),
            self._sanitize_cell(b.primary_location.address if b.primary_location else ""),
            self._sanitize_cell(b.phones[0].normalized_value if b.phones else ""),
            self._sanitize_cell(b.emails[0].normalized_value if b.emails else ""),
        ]

    def export_csv(self, businesses: list[Business], filename: str) -> Path:
        """Export businesses to UTF-8 CSV (D.07)."""
        timestamp = int(time.time())
        path = self._get_safe_path(filename, timestamp)
        output = io.StringIO()

        writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(HEADERS)
        for b in businesses:
            writer.writerow(self._build_row(b))

        # Write bytes explicitly: text mode would translate csv's \r\n to
        # \r\r\n on Windows.
        self._atomic_write(path, output.getvalue().encode("utf-8"), mode="wb")
        logger.info("Exported %d leads to CSV: %s", len(businesses), path)
        return path

    def export_excel(self, businesses: list[Business], filename: str) -> Path:
        """Export businesses to Excel (XLSX) with text-safe phone column (D.06)."""
        timestamp = int(time.time())
        path = self._get_safe_path(filename, timestamp)
        wb = Workbook()
        ws = wb.active
        ws.title = "Leads"

        ws.append(HEADERS)
        for b in businesses:
            # All cells are explicit strings (D.06: "explicit string cells")
            ws.append([str(v) for v in self._build_row(b)])

        # Phone-as-text: force text format so phones keep leading zeros /
        # E.164 formatting and are never parsed as numbers (D.06).
        phone_col_idx = HEADERS.index("Phone") + 1
        for row in ws.iter_rows(min_row=2, min_col=phone_col_idx, max_col=phone_col_idx):
            for cell in row:
                cell.data_type = "s"
                cell.number_format = "@"

        # Sensible column widths: cap at 60, min 12, so wide text stays usable
        # without absurdly long columns.
        for idx, col_cells in enumerate(ws.columns, start=1):
            if not col_cells:
                continue
            letter = get_column_letter(idx)
            width = max(
                (len(str(c.value)) for c in col_cells if c.value), default=0
            )
            ws.column_dimensions[letter].width = min(max(width + 2, 12), 60)

        # Use an in-memory buffer to atomic write
        buf = io.BytesIO()
        wb.save(buf)
        self._atomic_write(path, buf.getvalue(), mode="wb")

        logger.info("Exported %d leads to Excel: %s", len(businesses), path)
        return path
