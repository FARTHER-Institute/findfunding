"""Data models for federal funding opportunities and search queries."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


class SourceId(str, Enum):
    """Supported federal funding data sources."""

    GRANTS_GOV = "grants_gov"
    SAM_GOV = "sam_gov"

    @property
    def display_name(self) -> str:
        if self is SourceId.GRANTS_GOV:
            return "Grants.gov"
        return "SAM.gov"


class StatusFilter(str, Enum):
    """Unified opportunity status filter across federal sources."""

    OPEN_AND_FORECASTED = "open_and_forecasted"
    POSTED = "posted"
    FORECASTED = "forecasted"
    CLOSED = "closed"
    ALL = "all"

    @property
    def label(self) -> str:
        labels = {
            StatusFilter.OPEN_AND_FORECASTED: "Open & Forecasted",
            StatusFilter.POSTED: "Open / Posted Only",
            StatusFilter.FORECASTED: "Forecasted Only",
            StatusFilter.CLOSED: "Closed",
            StatusFilter.ALL: "All Statuses",
        }
        return labels[self]


@dataclass(frozen=True)
class SearchQuery:
    """Parameters for a federal funding keyword search."""

    keyword: str
    sources: tuple[SourceId, ...] = (SourceId.GRANTS_GOV,)
    status_filter: StatusFilter = StatusFilter.OPEN_AND_FORECASTED
    max_results_per_source: int = 50
    sam_lookback_days: int = 180


@dataclass
class OpportunityDetails:
    """Extended details fetched on demand for a selected opportunity."""

    description: str = ""
    eligibility: str = ""
    award_floor: str = ""
    award_ceiling: str = ""
    estimated_funding: str = ""
    cost_sharing: Optional[bool] = None
    funding_instruments: tuple[str, ...] = ()
    funding_categories: tuple[str, ...] = ()
    contact_name: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    additional_info_url: str = ""
    additional_info_label: str = ""


@dataclass
class Opportunity:
    """Normalized federal RFP / grant funding opportunity."""

    source: SourceId
    opportunity_id: str
    number: str
    title: str
    agency: str
    status: str
    posted_date: Optional[date] = None
    close_date: Optional[date] = None
    posted_date_display: str = ""
    close_date_display: str = ""
    url: str = ""
    opportunity_type: str = ""
    category_codes: tuple[str, ...] = ()
    set_aside: str = ""
    description_url: str = ""
    contact_name: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    details: Optional[OpportunityDetails] = None

    @property
    def unique_key(self) -> str:
        """Stable key combining source and provider opportunity ID."""
        return f"{self.source.value}:{self.opportunity_id}"

    @property
    def source_label(self) -> str:
        return self.source.display_name


@dataclass
class SourceSearchSummary:
    """Per-source metadata and error/notice info from a search execution."""

    source: SourceId
    returned_count: int = 0
    total_available: int = 0
    error: Optional[str] = None
    needs_api_key: bool = False


@dataclass
class AggregatedSearchResult:
    """Combined results and per-source diagnostics for a search run."""

    keyword: str
    opportunities: list[Opportunity] = field(default_factory=list)
    summaries: list[SourceSearchSummary] = field(default_factory=list)

    @property
    def total_returned(self) -> int:
        return len(self.opportunities)

    @property
    def errors(self) -> list[SourceSearchSummary]:
        return [s for s in self.summaries if s.error]
