"""Multi-source federal funding search aggregator."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from findfunding.models import (
    AggregatedSearchResult,
    Opportunity,
    OpportunityDetails,
    SearchQuery,
    SourceId,
    SourceSearchSummary,
)
from findfunding.services.base import (
    ApiKeyRequiredError,
    FundingSourceClient,
    FundingSourceError,
)
from findfunding.services.grants_gov import GrantsGovClient
from findfunding.services.sam_gov import SamGovClient


class FundingSearchAggregator:
    """Dispatches keyword searches concurrently across selected federal funding APIs."""

    def __init__(
        self,
        sam_api_key: str = "",
        clients: dict[SourceId, FundingSourceClient] | None = None,
    ) -> None:
        if clients is not None:
            self._clients = dict(clients)
        else:
            self._clients = {
                SourceId.GRANTS_GOV: GrantsGovClient(),
                SourceId.SAM_GOV: SamGovClient(api_key=sam_api_key),
            }

    def search(self, query: SearchQuery) -> AggregatedSearchResult:
        """Run the search query against every selected source and merge results."""
        keyword = query.keyword.strip()
        result = AggregatedSearchResult(keyword=keyword)
        if not keyword or not query.sources:
            return result

        active_sources = [s for s in query.sources if s in self._clients]
        if not active_sources:
            return result

        by_source_opps: dict[SourceId, list[Opportunity]] = {}
        by_source_summary: dict[SourceId, SourceSearchSummary] = {}

        def _run_source(source_id: SourceId) -> tuple[SourceId, list[Opportunity], SourceSearchSummary]:
            client = self._clients[source_id]
            try:
                opps, total = client.search(query)
                return (
                    source_id,
                    opps,
                    SourceSearchSummary(
                        source=source_id,
                        returned_count=len(opps),
                        total_available=total,
                    ),
                )
            except ApiKeyRequiredError as exc:
                return (
                    source_id,
                    [],
                    SourceSearchSummary(
                        source=source_id,
                        error=str(exc),
                        needs_api_key=True,
                    ),
                )
            except FundingSourceError as exc:
                return (
                    source_id,
                    [],
                    SourceSearchSummary(
                        source=source_id,
                        error=str(exc),
                    ),
                )
            except Exception as exc:  # pragma: no cover - defensive fallback
                return (
                    source_id,
                    [],
                    SourceSearchSummary(
                        source=source_id,
                        error=f"Unexpected error from {source_id.display_name}: {exc}",
                    ),
                )

        if len(active_sources) == 1:
            sid, opps, summary = _run_source(active_sources[0])
            by_source_opps[sid] = opps
            by_source_summary[sid] = summary
        else:
            with ThreadPoolExecutor(max_workers=len(active_sources)) as executor:
                futures = [executor.submit(_run_source, sid) for sid in active_sources]
                for future in as_completed(futures):
                    sid, opps, summary = future.result()
                    by_source_opps[sid] = opps
                    by_source_summary[sid] = summary

        seen_keys: set[str] = set()
        for source_id in active_sources:
            result.summaries.append(by_source_summary[source_id])
            for opp in by_source_opps.get(source_id, []):
                if opp.unique_key not in seen_keys:
                    seen_keys.add(opp.unique_key)
                    result.opportunities.append(opp)

        return result

    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        """Fetch full details for an opportunity using its originating source client."""
        client = self._clients.get(opportunity.source)
        if client is None:
            raise FundingSourceError(
                f"No client available for source {opportunity.source.display_name}."
            )
        return client.fetch_details(opportunity)
