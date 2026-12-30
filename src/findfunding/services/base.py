"""Shared base utilities, HTML cleaning, and date parsing for funding source clients."""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from datetime import date, datetime
from html.parser import HTMLParser
from typing import Optional

from findfunding.models import Opportunity, OpportunityDetails, SearchQuery, SourceId


class FundingSourceError(RuntimeError):
    """Raised when a federal funding API returns an error or cannot be reached."""


class ApiKeyRequiredError(FundingSourceError):
    """Raised when a funding source requires an API key that is not configured."""


class _HTMLTextExtractor(HTMLParser):
    """Minimal HTML-to-readable-text converter using only Python's standard library."""

    _BLOCK_TAGS = frozenset({"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower == "li":
            self._parts.append("\n• ")
        elif tag_lower in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"p", "div", "ul", "ol", "table", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        raw = raw.replace("\xa0", " ").replace("\u202f", " ")
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        collapsed: list[str] = []
        blank_run = 0
        for line in lines:
            if not line:
                blank_run += 1
                if blank_run <= 1 and collapsed:
                    collapsed.append("")
            else:
                blank_run = 0
                collapsed.append(line)
        return "\n".join(collapsed).strip()


def html_to_plain_text(raw_html: str | None) -> str:
    """Convert an HTML fragment or entity-encoded text into clean, readable plain text."""
    if not raw_html:
        return ""
    text = str(raw_html).strip()
    if not text:
        return ""
    # Some federal feeds double-encode HTML entities.
    unescaped = html.unescape(text)
    if "<" in unescaped and ">" in unescaped:
        parser = _HTMLTextExtractor()
        parser.feed(unescaped)
        parser.close()
        return parser.get_text()
    cleaned = unescaped.replace("\xa0", " ").replace("\u202f", " ")
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def parse_flexible_date(value: str | None) -> Optional[date]:
    """Parse common federal API date formats into a datetime.date object."""
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None

    # ISO-8601 datetime or date (e.g. "2026-05-29T18:00:00-04:00", "2026-10-27", "2026-05-09 23:45:22+00")
    iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if iso_match:
        try:
            return date(int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3)))
        except ValueError:
            pass

    # US MM/DD/YYYY (Grants.gov search2 format)
    us_match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if us_match:
        try:
            return date(int(us_match.group(3)), int(us_match.group(1)), int(us_match.group(2)))
        except ValueError:
            pass

    # Human-readable month formats (e.g. "Feb 09, 2027 12:00:00 AM EST")
    month_match = re.match(r"^([A-Za-z]{3,9})\s+(\d{1,2}),\s+(\d{4})", text)
    if month_match:
        month_str, day_str, year_str = month_match.groups()
        for fmt in ("%b %d %Y", "%B %d %Y"):
            try:
                return datetime.strptime(f"{month_str} {day_str} {year_str}", fmt).date()
            except ValueError:
                continue

    return None


def format_display_date(parsed: Optional[date], fallback: str = "") -> str:
    """Format a parsed date consistently as YYYY-MM-DD, falling back to raw text."""
    if parsed is not None:
        return parsed.strftime("%Y-%m-%d")
    return fallback.strip()


def format_currency(raw_value: str | int | float | None) -> str:
    """Format a numeric or pre-formatted dollar string cleanly."""
    if raw_value is None:
        return ""
    text = str(raw_value).strip()
    if not text or text.lower() in {"none", "null", "n/a"}:
        return ""
    numeric_candidate = text.replace(",", "").replace("$", "")
    try:
        amount = float(numeric_candidate)
        if amount <= 0:
            return ""
        if amount.is_integer():
            return f"${int(amount):,}"
        return f"${amount:,.2f}"
    except ValueError:
        return text


class FundingSourceClient(ABC):
    """Abstract interface for a federal RFP/funding source API client."""

    source_id: SourceId

    @abstractmethod
    def search(self, query: SearchQuery) -> tuple[list[Opportunity], int]:
        """Search for opportunities matching query.

        Returns (opportunities, total_available_count).
        """

    @abstractmethod
    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        """Fetch full description and metadata for a single opportunity."""
