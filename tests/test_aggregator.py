"""Unit tests for the multi-source FundingSearchAggregator."""

from __future__ import annotations

from findfunding.models import Opportunity, OpportunityDetails, SearchQuery, SourceId
from findfunding.services.aggregator import FundingSearchAggregator
from findfunding.services.base import ApiKeyRequiredError, FundingSourceClient


class _StubClient(FundingSourceClient):
    def __init__(
        self,
        source_id: SourceId,
        results: list[Opportunity] | None = None,
        total: int = 0,
        error: Exception | None = None,
    ) -> None:
        self.source_id = source_id
        self._results = results or []
        self._total = total
        self._error = error

    def search(self, query: SearchQuery) -> tuple[list[Opportunity], int]:
        if self._error is not None:
            raise self._error
        return list(self._results), self._total

    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        return OpportunityDetails(description=f"Details for {opportunity.opportunity_id}")


def test_aggregator_combines_results_and_isolates_missing_key() -> None:
    grant_opp = Opportunity(
        source=SourceId.GRANTS_GOV,
        opportunity_id="101",
        number="NSF-26-001",
        title="Quantum Computing Research",
        agency="National Science Foundation",
        status="Posted",
    )
    aggregator = FundingSearchAggregator(
        clients={
            SourceId.GRANTS_GOV: _StubClient(SourceId.GRANTS_GOV, [grant_opp], total=12),
            SourceId.SAM_GOV: _StubClient(
                SourceId.SAM_GOV, error=ApiKeyRequiredError("Missing SAM key")
            ),
        }
    )

    result = aggregator.search(
        SearchQuery(
            keyword="quantum",
            sources=(SourceId.GRANTS_GOV, SourceId.SAM_GOV),
        )
    )

    assert result.total_returned == 1
    assert result.opportunities[0].title == "Quantum Computing Research"
    assert len(result.summaries) == 2
    assert len(result.errors) == 1
    assert result.errors[0].source is SourceId.SAM_GOV
    assert result.errors[0].needs_api_key is True

    details = aggregator.fetch_details(grant_opp)
    assert details.description == "Details for 101"
