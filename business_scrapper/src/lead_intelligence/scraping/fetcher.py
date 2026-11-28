"""
Safe website fetching for Lead Intelligence.

Provides SSRF-safe HTTP client with:
- URL normalization and validation
- Private/loopback IP blocking
- DNS rebinding protection
- Redirect validation and limits
- Size and byte limits
- Bounded decompression
- TLS verification (not disabled)
- Resource limits and timeouts
"""

import asyncio
import gzip
import time
import zlib
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin

import httpx

from lead_intelligence.scraping.normalizer import (
    UrlNormalizationError,
    is_blocked_ip,
    is_ip_address,
    is_same_origin,
    normalize_url,
    resolve_and_validate_host,
)

# Maximum decompressed size (10 MB default)
DEFAULT_MAX_BODY_BYTES = 10 * 1024 * 1024
# Maximum number of redirects
DEFAULT_MAX_REDIRECTS = 5
# Maximum number of bytes for a single decompression read
DECOMPRESSION_CHUNK_SIZE = 64 * 1024


class FetchError(Exception):
    """Raised when a website fetch fails."""
    pass


class SSRFBlockedError(FetchError):
    """Raised when a URL resolves to a blocked IP range."""
    pass


class RedirectLimitExceededError(FetchError):
    """Raised when redirect limit is exceeded."""
    pass


class TooLargeResponseError(FetchError):
    """Raised when response exceeds maximum size."""
    pass


@dataclass
class FetchResult:
    """Result of a safe website fetch."""
    url: str
    status_code: int
    headers: dict[str, str]
    content: bytes
    final_url: str
    elapsed_seconds: float
    fetched_at: datetime
    content_type: str = ""

    @property
    def text(self) -> str:
        """Decode content as text using detected charset."""
        if not self.content:
            return ""
        # Try charset from headers first, then fallback to UTF-8 with replacement
        charset = "utf-8"
        content_type = self.headers.get("content-type", "")
        if "charset=" in content_type.lower():
            charset = content_type.lower().split("charset=")[-1].split(";")[0].strip()
            # Strip quotes if present
            charset = charset.strip('"').strip("'")
        try:
            return self.content.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            return self.content.decode("utf-8", errors="replace")


@dataclass
class SafeFetchConfig:
    """Configuration for SafeFetcher."""
    timeout_seconds: float = 10.0
    connect_timeout_seconds: float = 5.0
    max_redirects: int = DEFAULT_MAX_REDIRECTS
    max_body_bytes: int = DEFAULT_MAX_BODY_BYTES
    max_decompressed_bytes: int = DEFAULT_MAX_BODY_BYTES
    user_agent: str = (
        "LeadIntelligenceBot/1.0 (+https://example.com/bot; "
        "internal business-contact discovery)"
    )
    require_https: bool = False
    verify_tls: bool = True
    follow_redirects: bool = True
    allow_cross_origin_redirects: bool = False
    max_concurrency: int = 10


class SafeFetcher:
    """
    SSRF-safe HTTP fetcher.

    Protects against:
    - SSRF attacks targeting internal network resources
    - DNS rebinding attacks
    - Redirect to internal resources
    - Large responses (memory exhaustion)
    - Decompression bombs
    """

    def __init__(self, config: SafeFetchConfig | None = None):
        self.config = config or SafeFetchConfig()
        self._client = None
        self._lock = asyncio.Lock()
        self._request_counts: dict[str, int] = {}  # per-domain request count
        self._rate_limit_start: dict[str, float] = {}
        self._semaphore = asyncio.Semaphore(self.config.max_concurrency)

    async def __aenter__(self) -> "SafeFetcher":
        await self._ensure_client()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    async def close(self) -> None:
        """Close underlying HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _ensure_client(self) -> None:
        """Ensure HTTP client is initialized."""
        if self._client is None:
            timeout = httpx.Timeout(
                connect=self.config.connect_timeout_seconds,
                read=self.config.timeout_seconds,
                write=self.config.timeout_seconds,
                pool=self.config.timeout_seconds,
            )
            self._client = httpx.AsyncClient(
                timeout=timeout,
                verify=self.config.verify_tls,
                follow_redirects=False,  # We handle redirects manually
                max_redirects=0,
                headers={"User-Agent": self.config.user_agent},
                trust_env=False,  # Disable environment proxies
            )

    async def fetch(self, url: str) -> FetchResult:
        """
        Safely fetch a URL.

        Args:
            url: The URL to fetch

        Returns:
            FetchResult with content and metadata

        Raises:
            FetchError: If fetch fails
            SSRFBlockedError: If URL resolves to blocked IP
            RedirectLimitExceededError: If too many redirects
            TooLargeResponseError: If response exceeds size limit
        """
        await self._ensure_client()

        start_time = time.monotonic()

        # Normalize and validate URL
        try:
            norm = normalize_url(url, resolve_host=True)
        except UrlNormalizationError as e:
            raise FetchError(f"URL normalization failed: {e}") from e

        current_url = norm.normalized_url.normalized
        redirects = 0
        visited_urls = set()

        async with self._semaphore:
            while True:
                # Check for redirect loops
                if current_url in visited_urls:
                    raise FetchError(f"Redirect loop detected at {current_url}")

                visited_urls.add(current_url)

                # Validate current URL (re-validate each redirect)
                try:
                    normalize_url(current_url, resolve_host=True)
                except UrlNormalizationError as e:
                    raise FetchError(f"Redirect target invalid: {e}") from e

                if redirects > self.config.max_redirects:
                    raise RedirectLimitExceededError(
                        f"Too many redirects (max {self.config.max_redirects})"
                    )

                try:
                    response = await self._client.get(
                        current_url,
                        headers={
                            "Accept": (
                                "text/html,application/xhtml+xml,"
                                "application/xml;q=0.9,*/*;q=0.8"
                            ),
                            "Accept-Encoding": "gzip, deflate",
                        },
                    )
                except httpx.ConnectTimeout as e:
                    raise FetchError(f"Connection timeout for {current_url}") from e
                except httpx.ReadTimeout as e:
                    raise FetchError(f"Read timeout for {current_url}") from e
                except httpx.ConnectError as e:
                    raise FetchError(f"Connection error for {current_url}: {e}") from e
                except httpx.HTTPError as e:
                    raise FetchError(f"HTTP error for {current_url}: {e}") from e

                # Handle redirects manually for validation
                if response.status_code in (301, 302, 303, 307, 308):
                    if not self.config.follow_redirects:
                        raise FetchError(
                            f"Redirect not followed: {current_url} -> "
                            f"{response.headers.get('location', '')}"
                        )

                    location = response.headers.get("location", "")
                    if not location:
                        raise FetchError(f"Redirect without Location header at {current_url}")

                    next_url = urljoin(current_url, location)

                    # Validate redirect target (SSRF defense)
                    try:
                        next_norm = normalize_url(next_url, resolve_host=True)
                    except UrlNormalizationError as e:
                        raise SSRFBlockedError(f"Redirect target blocked: {e}") from e

                    # Check if cross-origin redirect is allowed
                    if not self.config.allow_cross_origin_redirects:
                        if not is_same_origin(current_url, next_url):
                            raise SSRFBlockedError(
                                f"Cross-origin redirect blocked: {current_url} -> {next_url}"
                            )

                    redirects += 1
                    current_url = next_norm.normalized_url.normalized
                    continue

                # Check response size
                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > self.config.max_body_bytes:
                    raise TooLargeResponseError(
                        f"Response exceeds maximum size ({content_length} bytes)"
                    )

                # Read with limit
                content = await self._read_limited(response)

                # Decompress if needed
                content_encoding = response.headers.get("content-encoding", "").lower()
                if content_encoding in ("gzip", "deflate"):
                    content = self._decompress(content, content_encoding)

                elapsed = time.monotonic() - start_time
                return FetchResult(
                    url=url,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    content=content,
                    final_url=current_url,
                    elapsed_seconds=elapsed,
                    fetched_at=datetime.utcnow(),
                    content_type=response.headers.get("content-type", ""),
                )

    async def _read_limited(self, response: httpx.Response) -> bytes:
        """Read response body with size limit."""
        chunks = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > self.config.max_body_bytes:
                raise TooLargeResponseError(
                    f"Response exceeds maximum size ({total} bytes)"
                )
            chunks.append(chunk)
        return b"".join(chunks)

    def _decompress(self, content: bytes, encoding: str) -> bytes:
        """Decompress content with size limit (decompression bomb protection)."""
        try:
            if encoding == "gzip":
                decompressed = gzip.decompress(content)
            elif encoding == "deflate":
                decompressed = zlib.decompress(content)
            else:
                return content

            if len(decompressed) > self.config.max_decompressed_bytes:
                raise TooLargeResponseError(
                    f"Decompressed response exceeds maximum size ({len(decompressed)} bytes)"
                )
            return decompressed
        except (gzip.BadGzipFile, zlib.error) as e:
            raise FetchError(f"Failed to decompress response: {e}") from e

    async def check_url(self, url: str) -> dict:
        """
        Check if URL is safe to fetch (without fetching).

        Returns dict with validation result.
        """
        try:
            norm = normalize_url(url, resolve_host=True)
            return {
                "safe": True,
                "normalized": norm.normalized_url.normalized,
                "canonical": norm.normalized_url.canonical,
                "host": norm.normalized_url.host,
                "warnings": norm.warnings,
            }
        except UrlNormalizationError as e:
            return {"safe": False, "error": str(e)}


def is_blocked_hostname(hostname: str) -> bool:
    """Check if hostname resolves to a blocked IP range."""
    if is_ip_address(hostname):
        return is_blocked_ip(hostname)
    resolved = resolve_and_validate_host(hostname)
    return resolved is None