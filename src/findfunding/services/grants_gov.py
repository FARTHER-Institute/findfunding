"""Grants.gov public REST API client (no API key required)."""

from __future__ import annotations

from typing import Any

import httpx

from findfunding.models import (
    Opportunity,
    OpportunityDetails,
    SearchQuery,
    SourceId,
    StatusFilter,
)
from findfunding.services.base import (
    FundingSourceClient,
    FundingSourceError,
    format_currency,
    format_display_date,
    html_to_plain_text,
    parse_flexible_date,
)

GRANTS_SEARCH2_URL = "https://api.grants.gov/v1/api/search2"
GRANTS_FETCH_OPP_URL = "https://api.grants.gov/v1/api/fetchOpportunity"
GRANTS_WEB_DETAIL_BASE = "https://www.grants.gov/search-results-detail"

_STATUS_MAP = {
    StatusFilter.OPEN_AND_FORECASTED: "posted|forecasted",
    StatusFilter.POSTED: "posted",
    StatusFilter.FORECASTED: "forecasted",
    StatusFilter.CLOSED: "closed",
    StatusFilter.ALL: "posted|forecasted|closed|archived",
}


class GrantsGovClient(FundingSourceClient):
    """Client for the official Grants.gov Search2 and FetchOpportunity REST APIs."""

    source_id = SourceId.GRANTS_GOV

    def __init__(
        self,
        http_client: httpx.Client | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._external_client = http_client
        self._timeout = timeout

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._external_client is not None:
            return self._external_client, False
        client = httpx.Client(
            timeout=self._timeout,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "FindFunding/0.1 (Desktop Federal RFP Search)",
            },
            follow_redirects=True,
        )
        return client, True

    def search(self, query: SearchQuery) -> tuple[list[Opportunity], int]:
        keyword = query.keyword.strip()
        if not keyword:
            return [], 0

        payload: dict[str, Any] = {
            "keyword": keyword,
            "oppStatuses": _STATUS_MAP.get(query.status_filter, "posted|forecasted"),
            "rows": max(1, min(100, int(query.max_results_per_source))),
            "startRecordNum": 0,
        }

        client, should_close = self._get_client()
        try:
            response = client.post(GRANTS_SEARCH2_URL, json=payload)
            response.raise_for_status()
            body = response.json()
        except httpx.TimeoutException as exc:
            raise FundingSourceError(
                "Grants.gov timed out while searching. Please try again."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise FundingSourceError(
                f"Grants.gov returned HTTP {exc.response.status_code}."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise FundingSourceError(f"Could not reach Grants.gov: {exc}") from exc
        finally:
            if should_close:
                client.close()

        error_code = body.get("errorcode", 0)
        if error_code not in (0, None, "0"):
            msg = body.get("msg") or "Unknown Grants.gov API error."
            raise FundingSourceError(f"Grants.gov error: {msg}")

        data = body.get("data") or {}
        hit_count = int(data.get("hitCount") or 0)
        raw_hits = data.get("oppHits") or []

        opportunities: list[Opportunity] = []
        for hit in raw_hits:
            if not isinstance(hit, dict):
                continue
            opp_id = str(hit.get("id") or "").strip()
            if not opp_id:
                continue

            open_raw = str(hit.get("openDate") or "").strip()
            close_raw = str(hit.get("closeDate") or "").strip()
            open_dt = parse_flexible_date(open_raw)
            close_dt = parse_flexible_date(close_raw)

            raw_status = str(hit.get("oppStatus") or "").strip()
            status_display = raw_status.capitalize() if raw_status else "Posted"

            cfdas = hit.get("cfdaList") or []
            if isinstance(cfdas, str):
                cfda_tuple = (cfdas.strip(),) if cfdas.strip() else ()
            else:
                cfda_tuple = tuple(str(c).strip() for c in cfdas if str(c).strip())

            agency = (
                str(hit.get("agency") or "").strip()
                or str(hit.get("agencyCode") or "").strip()
                or "Federal Agency"
            )
            doc_type = str(hit.get("docType") or "").strip()
            opp_type = "Grant Forecast" if doc_type == "forecast" else "Grant / Cooperative Agreement"

            opportunities.append(
                Opportunity(
                    source=SourceId.GRANTS_GOV,
                    opportunity_id=opp_id,
                    number=str(hit.get("number") or "").strip(),
                    title=html_to_plain_text(str(hit.get("title") or "Untitled Opportunity")),
                    agency=agency,
                    status=status_display,
                    posted_date=open_dt,
                    close_date=close_dt,
                    posted_date_display=format_display_date(open_dt, open_raw),
                    close_date_display=format_display_date(close_dt, close_raw),
                    url=f"{GRANTS_WEB_DETAIL_BASE}/{opp_id}",
                    opportunity_type=opp_type,
                    category_codes=cfda_tuple,
                )
            )

        return opportunities, hit_count

    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        try:
            opp_id_param: int | str = int(opportunity.opportunity_id)
        except ValueError:
            opp_id_param = opportunity.opportunity_id

        client, should_close = self._get_client()
        try:
            response = client.post(
                GRANTS_FETCH_OPP_URL, json={"opportunityId": opp_id_param}
            )
            response.raise_for_status()
            body = response.json()
        except httpx.TimeoutException as exc:
            raise FundingSourceError(
                "Timed out fetching opportunity details from Grants.gov."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise FundingSourceError(
                f"Grants.gov detail request failed (HTTP {exc.response.status_code})."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise FundingSourceError(
                f"Could not fetch Grants.gov details: {exc}"
            ) from exc
        finally:
            if should_close:
                client.close()

        data = body.get("data") or {}
        synopsis = data.get("synopsis") or {}
        forecast = data.get("forecast") or {}
        record = synopsis if synopsis else forecast

        raw_desc = record.get("synopsisDesc") or record.get("forecastDesc") or ""
        description = html_to_plain_text(raw_desc)

        applicant_types = [
            str(item.get("description") or "").strip()
            for item in (record.get("applicantTypes") or [])
            if isinstance(item, dict) and str(item.get("description") or "").strip()
        ]
        elig_desc = html_to_plain_text(record.get("applicantEligibilityDesc") or "")
        eligibility_parts: list[str] = []
        if applicant_types:
            eligibility_parts.append("Eligible Applicant Types: " + "; ".join(applicant_types))
        if elig_desc:
            eligibility_parts.append(elig_desc)
        eligibility = "\n\n".join(eligibility_parts)

        instruments = tuple(
            str(item.get("description") or "").strip()
            for item in (record.get("fundingInstruments") or [])
            if isinstance(item, dict) and str(item.get("description") or "").strip()
        )
        categories = tuple(
            str(item.get("description") or "").strip()
            for item in (record.get("fundingActivityCategories") or [])
            if isinstance(item, dict) and str(item.get("description") or "").strip()
        )

        award_floor = format_currency(
            record.get("awardFloorFormatted") or record.get("awardFloor")
        )
        award_ceiling = format_currency(
            record.get("awardCeilingFormatted") or record.get("awardCeiling")
        )
        estimated_funding = format_currency(
            record.get("estimatedFundingFormatted") or record.get("estimatedFunding")
        )

        cost_sharing_raw = record.get("costSharing")
        cost_sharing = cost_sharing_raw if isinstance(cost_sharing_raw, bool) else None

        contact_name = (
            str(record.get("agencyContactDesc") or "").strip()
            or str(record.get("agencyContactName") or "").strip()
        ).replace("\n", " — ")
        contact_email = str(record.get("agencyContactEmail") or "").strip()
        contact_phone = str(
            record.get("agencyContactPhone") or record.get("agencyPhone") or ""
        ).strip()

        extra_url = str(record.get("fundingDescLinkUrl") or "").strip()
        extra_label = str(record.get("fundingDescLinkDesc") or "").strip()

        return OpportunityDetails(
            description=description,
            eligibility=eligibility,
            award_floor=award_floor,
            award_ceiling=award_ceiling,
            estimated_funding=estimated_funding,
            cost_sharing=cost_sharing,
            funding_instruments=instruments,
            funding_categories=categories,
            contact_name=contact_name,
            contact_email=contact_email,
            contact_phone=contact_phone,
            additional_info_url=extra_url,
            additional_info_label=extra_label,
        )
