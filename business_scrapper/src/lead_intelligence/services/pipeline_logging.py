"""
Structured redacted logging and processing metrics for the lead pipeline.

Provides:
- Redaction helpers so secrets (API keys, emails, phones, hex secrets) never reach logs
- A PipelineStats counter object for processing runs
- A redacting logger wrapper emitting JSON-ish structured log lines
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("lead_intelligence.pipeline")

# Redaction patterns (order matters: most specific first)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_API_KEY_RE = re.compile(r"(?i)\b(api[_-]?key|x-api-key)\b\s*[:=]\s*\S+")
_SECRET_VALUE_RE = re.compile(r"(?i)\b[0-9a-f]{32,}\b")
# E.164-style international numbers (the format our extractor emits).
_PHONE_RE = re.compile(r"\+\d{7,15}")


def redact(text: str, extra_secrets: set[str] | None = None) -> str:
    """Remove sensitive values from a log message."""
    if not text:
        return text
    result = _API_KEY_RE.sub(r"\1: [REDACTED]", text)
    result = _EMAIL_RE.sub("[EMAIL]", result)
    result = _SECRET_VALUE_RE.sub("[SECRET]", result)
    result = _PHONE_RE.sub("[PHONE]", result)
    for secret in extra_secrets or set():
        if secret:
            result = result.replace(secret, "[REDACTED]")
    return result


@dataclass
class PipelineStats:
    """Counters for a single pipeline run (search → extract → score → export)."""

    started_at: float = field(default_factory=time.time)
    leads_searched: int = 0
    leads_merged: int = 0
    leads_discarded_duplicates: int = 0
    emails_extracted: int = 0
    phones_extracted: int = 0
    fetch_errors: int = 0
    extraction_errors: int = 0
    provider_credits_used: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return time.time() - self.started_at

    @property
    def error_count(self) -> int:
        """Number of errors recorded during this run."""
        return len(self.errors)

    def record_error(self, message: str, extra_secrets: set[str] | None = None) -> None:
        """Record a redacted error summary (first 200 chars retained)."""
        self.errors.append(redact(message, extra_secrets)[:200])

    def record_errors(self, messages: list[str], extra_secrets: set[str] | None = None) -> None:
        """Record several errors at once, each redacted independently."""
        for message in messages:
            self.record_error(message, extra_secrets)

    def summary(self) -> dict[str, Any]:
        return {
            "leads_searched": self.leads_searched,
            "leads_merged": self.leads_merged,
            "leads_discarded_duplicates": self.leads_discarded_duplicates,
            "emails_extracted": self.emails_extracted,
            "phones_extracted": self.phones_extracted,
            "fetch_errors": self.fetch_errors,
            "extraction_errors": self.extraction_errors,
            "provider_credits_used": self.provider_credits_used,
            "duration_seconds": round(self.duration_seconds, 3),
            "error_count": len(self.errors),
        }

    def log_summary(self) -> None:
        """Emit a structured, redacted run summary as a log record.

        The record carries machine-readable fields (``event``, the full
        ``stats`` mapping, and the redacted ``errors`` list) so structured
        log handlers can parse it, while the human-readable message line
        stays compact.
        """
        summary = self.summary()
        logger.info(
            "pipeline_run_summary leads_merged=%s fetch_errors=%s extraction_errors=%s",
            summary["leads_merged"],
            summary["fetch_errors"],
            summary["extraction_errors"],
            extra={
                "event": "pipeline_run_summary",
                "stats": summary,
                "errors": list(self.errors),
            },
        )


class RedactingLogger:
    """Logger wrapper that redacts secrets before emitting log lines."""

    def __init__(self, name: str = "lead_intelligence", extra_secrets: set[str] | None = None):
        self._logger = logging.getLogger(name)
        self._extra_secrets = extra_secrets or set()

    def _emit(self, level: int, event: str, data: dict[str, Any]) -> None:
        redacted = {k: redact(str(v), self._extra_secrets) for k, v in data.items()}
        self._logger.log(level, "%s %s", event, redacted)

    def info(self, event: str, **data: Any) -> None:
        self._emit(logging.INFO, event, data)

    def warning(self, event: str, **data: Any) -> None:
        self._emit(logging.WARNING, event, data)

    def error(self, event: str, **data: Any) -> None:
        self._emit(logging.ERROR, event, data)
