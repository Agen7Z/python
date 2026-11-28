"""
URL normalization and safety for Lead Intelligence.

Provides safe URL normalization, scheme/port restrictions, credential rejection,
canonical URL rules, and SSRF defense before any arbitrary website fetch.
"""

import ipaddress
import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse, urlunparse

from lead_intelligence.models import NormalizedUrl


class UrlScheme(StrEnum):
    """Allowed URL schemes for fetching."""
    HTTP = "http"
    HTTPS = "https"


class UrlNormalizationError(Exception):
    """Raised when URL normalization fails safety checks."""
    pass


# Default allowed ports for each scheme
ALLOWED_PORTS = {
    UrlScheme.HTTP: {80, 8080, 8000, 8888},
    UrlScheme.HTTPS: {443, 8443, 9443},
}

# Schemes that are explicitly forbidden
FORBIDDEN_SCHEMES = frozenset({
    "file", "ftp", "ftps", "sftp", "ssh", "telnet", "ldap", "ldaps",
    "dict", "gopher", "imap", "imaps", "pop3", "pop3s", "nntp", "nntps",
    "redis", "mongodb", "mysql", "postgresql", "sqlite", "vnc", "rtsp",
    "rtmps", "rtmpt", "smb", "smbs", "svn", "svn+ssh", "ws", "wss",
})

# Private/reserved IP ranges that must be blocked (SSRF defense)
BLOCKED_IP_NETWORKS = [
    # IPv4 private ranges
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
    # IPv4 loopback
    ipaddress.IPv4Network("127.0.0.0/8"),
    # IPv4 link-local
    ipaddress.IPv4Network("169.254.0.0/16"),
    # IPv4 reserved (future use, benchmarking, etc.)
    ipaddress.IPv4Network("0.0.0.0/8"),
    ipaddress.IPv4Network("224.0.0.0/4"),  # multicast
    ipaddress.IPv4Network("240.0.0.0/4"),  # reserved
    # IPv6 loopback
    ipaddress.IPv6Network("::1/128"),
    # IPv6 unique local addresses (ULA)
    ipaddress.IPv6Network("fc00::/7"),
    # IPv6 link-local
    ipaddress.IPv6Network("fe80::/10"),
    # IPv6 multicast
    ipaddress.IPv6Network("ff00::/8"),
    # IPv6 documentation
    ipaddress.IPv6Network("2001:db8::/32"),
]


@dataclass(frozen=True)
class NormalizationResult:
    """Result of URL normalization."""
    normalized_url: NormalizedUrl
    warnings: list[str]


def is_ip_address(host: str) -> bool:
    """Check if host is an IP address (IPv4 or IPv6)."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def is_blocked_ip(host: str) -> bool:
    """Check if host IP is in blocked ranges (private, loopback, link-local, reserved)."""
    try:
        ip = ipaddress.ip_address(host)
        return any(ip in network for network in BLOCKED_IP_NETWORKS)
    except ValueError:
        return False


def resolve_and_validate_host(host: str) -> str | None:
    """
    Resolve hostname and validate the resolved IP is not blocked.
    Returns the resolved IP if safe, None if blocked or unresolvable.
    """
    import socket
    try:
        # Get all resolved IPs
        addrs = socket.getaddrinfo(host, None)
        resolved_ips = {addr[4][0] for addr in addrs}

        # Check if ANY resolved IP is blocked
        for ip in resolved_ips:
            if is_blocked_ip(ip):
                return None  # Blocked - SSRF defense

        # Return first resolved IP (for connection target validation)
        return next(iter(resolved_ips)) if resolved_ips else None
    except (socket.gaierror, OSError):
        return None


def strip_credentials(url: str) -> tuple[str, bool]:
    """
    Strip credentials from URL if present.
    Returns (cleaned_url, had_credentials).
    """
    parsed = urlparse(url)
    if parsed.username or parsed.password:
        # Rebuild netloc without credentials
        netloc = parsed.hostname or ""
        if parsed.port:
            netloc += f":{parsed.port}"
        cleaned = parsed._replace(netloc=netloc)
        return urlunparse(cleaned), True
    return url, False


def validate_scheme(scheme: str) -> UrlScheme | None:
    """Validate and return allowed scheme, or None if forbidden."""
    scheme_lower = scheme.lower()
    if scheme_lower in FORBIDDEN_SCHEMES:
        return None
    try:
        return UrlScheme(scheme_lower)
    except ValueError:
        return None


def validate_port(scheme: UrlScheme, port: int | None) -> bool:
    """Check if port is allowed for the given scheme."""
    if port is None:
        return True  # Default port is fine
    return port in ALLOWED_PORTS.get(scheme, set())


def normalize_path(path: str) -> str:
    """
    Normalize URL path:
    - Collapse multiple slashes
    - Remove dot segments (./, ../) where safe
    - Ensure path starts with /
    """
    if not path:
        return "/"

    # Collapse multiple slashes
    path = re.sub(r"/+", "/", path)

    # Ensure leading slash
    if not path.startswith("/"):
        path = "/" + path

    # Remove dot segments (RFC 3986)
    parts = []
    for part in path.split("/"):
        if part == "" or part == ".":
            continue
        elif part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)

    return "/" + "/".join(parts) if parts else "/"


def canonicalize_url(url: str) -> str:
    """
    Create canonical form of URL for deduplication.
    - Lowercase scheme and host
    - Remove default ports
    - Normalize path
    - Sort query parameters
    - Remove fragment
    """
    parsed = urlparse(url)

    # Lowercase scheme and host
    scheme = parsed.scheme.lower()
    host = parsed.hostname.lower() if parsed.hostname else ""

    # Remove default ports
    port = parsed.port
    if port:
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            port = None

    # Normalize path
    path = normalize_path(parsed.path)

    # Sort query parameters for consistency
    query = ""
    if parsed.query:
        params = parsed.query.split("&")
        params = [p for p in params if p]  # Remove empty
        params.sort()
        query = "&".join(params)

    # No fragment in canonical form
    fragment = ""

    netloc = host
    if port:
        netloc += f":{port}"

    return urlunparse((scheme, netloc, path, "", query, fragment))


def normalize_url(
    url: str,
    require_https: bool = False,
    allow_credentials: bool = False,
    resolve_host: bool = True,
) -> NormalizationResult:
    """
    Normalize and validate a URL for safe fetching.

    Args:
        url: The URL to normalize
        require_https: If True, reject HTTP URLs
        allow_credentials: If False, strip and warn about credentials
        resolve_host: If True, resolve hostname and check for blocked IPs

    Returns:
        NormalizationResult with normalized URL and any warnings

    Raises:
        UrlNormalizationError: If URL fails safety checks
    """
    warnings = []

    if not url or not url.strip():
        raise UrlNormalizationError("URL is empty")

    url = url.strip()

    # Parse URL
    try:
        parsed = urlparse(url)
    except Exception as e:
        raise UrlNormalizationError(f"Invalid URL format: {e}") from e

    # Validate scheme
    scheme = validate_scheme(parsed.scheme)
    if scheme is None:
        raise UrlNormalizationError(f"Forbidden or unsupported scheme: {parsed.scheme}")

    if require_https and scheme != UrlScheme.HTTPS:
        raise UrlNormalizationError("HTTPS required but HTTP URL provided")

    # Check for credentials
    if parsed.username or parsed.password:
        if not allow_credentials:
            url, _ = strip_credentials(url)
            parsed = urlparse(url)
            warnings.append("Credentials stripped from URL")
        else:
            warnings.append("URL contains credentials")

    # Validate host
    if not parsed.hostname:
        raise UrlNormalizationError("URL missing hostname")

    host = parsed.hostname.lower()

    # Check for IP address in host (potential SSRF)
    if is_ip_address(host):
        if is_blocked_ip(host):
            raise UrlNormalizationError(f"Blocked IP address: {host}")
        warnings.append(f"Direct IP address used: {host}")

    # Validate port
    if parsed.port is not None:
        if not validate_port(scheme, parsed.port):
            raise UrlNormalizationError(f"Port {parsed.port} not allowed for {scheme.value}")

    # Resolve and validate host (SSRF defense - DNS rebinding protection)
    if resolve_host and not is_ip_address(host):
        resolved_ip = resolve_and_validate_host(host)
        if resolved_ip is None:
            raise UrlNormalizationError(f"Hostname resolves to blocked IP range: {host}")

    # Normalize path
    normalized_path = normalize_path(parsed.path)

    # Rebuild normalized URL
    netloc = host
    if parsed.port:
        netloc += f":{parsed.port}"

    normalized = urlunparse((
        scheme.value,
        netloc,
        normalized_path,
        parsed.params,
        parsed.query,
        parsed.fragment,
    ))

    # Create canonical form for deduplication
    canonical = canonicalize_url(normalized)

    return NormalizationResult(
        normalized_url=NormalizedUrl(
            original=url,
            normalized=normalized,
            canonical=canonical,
            scheme=scheme,
            host=host,
            port=parsed.port,
            path=normalized_path,
            query=parsed.query,
            fragment=parsed.fragment,
        ),
        warnings=warnings,
    )


def is_same_origin(url1: str, url2: str) -> bool:
    """Check if two URLs have the same origin (scheme, host, port)."""
    try:
        n1 = normalize_url(url1, resolve_host=False)
        n2 = normalize_url(url2, resolve_host=False)
        return (
            n1.normalized_url.scheme == n2.normalized_url.scheme
            and n1.normalized_url.host == n2.normalized_url.host
            and n1.normalized_url.port == n2.normalized_url.port
        )
    except UrlNormalizationError:
        return False


def is_safe_redirect(source_url: str, target_url: str, _max_redirects: int = 10) -> bool:
    """
    Check if a redirect target is safe (same origin or allowed cross-origin).
    For now, only same-origin redirects are allowed.
    """
    # Reject redirects to different origins
    return is_same_origin(source_url, target_url)