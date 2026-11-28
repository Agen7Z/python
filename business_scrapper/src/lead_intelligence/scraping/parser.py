"""
Safe HTML parsing for Lead Intelligence.

Removes irrelevant script/style content, handles encoding and malformed documents.
Uses BeautifulSoup for robust parsing of real-world HTML.
"""

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup


@dataclass
class ParsedPage:
    """Parsed HTML page content."""
    title: str = ""
    text: str = ""
    links: list[dict] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    phone_numbers: list[str] = field(default_factory=list)
    meta_description: str = ""
    meta_keywords: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)


# Tags whose content should be removed before text extraction
REMOVE_TAGS = frozenset({
    "script", "style", "noscript", "template", "iframe", "svg",
    "canvas", "video", "audio", "object", "embed", "applet",
})

# Tags that should be skipped for text extraction
SKIP_TAGS = frozenset({
    "head", "meta", "link", "base",
})


def parse_html(html: str, base_url: str = "") -> ParsedPage:
    """
    Parse HTML content safely.

    Args:
        html: Raw HTML string
        base_url: Base URL for resolving relative links

    Returns:
        ParsedPage with extracted content
    """
    soup = BeautifulSoup(html, "html.parser")

    # Remove irrelevant tags
    for tag in soup.find_all(list(REMOVE_TAGS)):
        tag.decompose()

    page = ParsedPage()

    # Extract title
    if soup.title:
        page.title = soup.title.get_text(strip=True)

    # Extract meta description
    meta_desc = soup.find("meta", attrs={"name": re.compile("description", re.I)})
    if meta_desc:
        page.meta_description = meta_desc.get("content", "").strip()

    # Extract meta keywords
    meta_keywords = soup.find("meta", attrs={"name": re.compile("keywords", re.I)})
    if meta_keywords:
        keywords = meta_keywords.get("content", "")
        page.meta_keywords = [k.strip() for k in keywords.split(",") if k.strip()]

    # Extract headings
    for heading in soup.find_all(["h1", "h2", "h3"]):
        text = heading.get_text(strip=True)
        if text:
            page.headings.append(text)

    # Extract all links
    for link in soup.find_all("a", href=True):
        href = link["href"].strip()
        text = link.get_text(strip=True)
        if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        page.links.append({
            "href": href,
            "text": text,
            "url": _resolve_url(base_url, href),
        })

    # Extract visible text
    text = soup.get_text(separator=" ", strip=True)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text)
    page.text = text.strip()

    return page


def _resolve_url(base_url: str, href: str) -> str:
    """Resolve relative URL against base URL."""
    from urllib.parse import urljoin
    return urljoin(base_url, href)


def extract_text_from_html(html: str) -> str:
    """Extract visible text from HTML, removing script/style content."""
    page = parse_html(html)
    return page.text


def extract_links_from_html(html: str, base_url: str = "") -> list[dict]:
    """Extract all links from HTML."""
    page = parse_html(html, base_url)
    return page.links