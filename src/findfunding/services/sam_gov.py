"""SAM.gov Contract Opportunities Public API v2 client."""

from __future__ import annotations

from datetime import date, timedelta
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
    ApiKeyRequiredError,
    FundingSourceClient,
    FundingSourceError,
    format_display_date,
    html_to_plain_text,
    parse_flexible_date,
)

SAM_OPPORTUNITIES_SEARCH_URL = "https://api.sam.gov/opportunities/v2/search"
SAM_WEB_DETAIL_BASE = "https://sam.gov/opp"


class SamGovClient(FundingSourceClient):
    """Client for GSA's SAM.gov Contract Opportunities Public API v2."""

    source_id = SourceId.SAM_GOV

    def __init__(
        self,
        api_key: str,
        http_client: httpx.Client | None = None,
        timeout: float = 25.0,
        today: date | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._external_client = http_client
        self._timeout = timeout
        self._today = today

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._external_client is not None:
            return self._external_client, False
        client = httpx.Client(
            timeout=self._timeout,
            headers={
                "Accept": "application/json",
                "User-Agent": "FindFunding/0.1 (Desktop Federal RFP Search)",
            },
            follow_redirects=True,
        )
        return client, True

    def search(self, query: SearchQuery) -> tuple[list[Opportunity], int]:
        keyword = query.keyword.strip()
        if not keyword:
            return [], 0

        if not self._api_key:
            raise ApiKeyRequiredError(
                "SAM.gov requires a free public API key. Add yours in Settings to search federal contract RFPs."
            )

        if query.status_filter is StatusFilter.CLOSED:
            # SAM.gov's v2 public opportunities endpoint returns active notices only.
            return [], 0

        end_date = self._today or date.today()
        lookback = max(1, min(364, int(query.sam_lookback_days)))
        start_date = end_date - timedelta(days=lookback)

        params: dict[str, Any] = {
            "api_key": self._api_key,
            "title": keyword,
            "postedFrom": start_date.strftime("%m/%d/%Y"),
            "postedTo": end_date.strftime("%m/%d/%Y"),
            "limit": max(1, min(1000, int(query.max_results_per_source))),
            "offset": 0,
        }

        if query.status_filter is StatusFilter.FORECASTED:
            # Presolicitations & Sources Sought represent upcoming contract RFPs.
            params["ptype"] = "p"
        elif query.status_filter is StatusFilter.POSTED:
            params["ptype"] = "o"

        client, should_close = self._get_client()
        try:
            response = client.get(SAM_OPPORTUNITIES_SEARCH_URL, params=params)
            if response.status_code in (401, 403) or (
                response.status_code == 404 and not response.text.strip()
            ):
                raise FundingSourceError(
                    "SAM.gov rejected the API key. Check or regenerate your key in Settings."
                )
            if response.status_code == 429:
                raise FundingSourceError(
                    "SAM.gov daily API rate limit reached. Try again tomorrow or use a registered entity key."
                )
            response.raise_for_status()
            body = response.json()
        except FundingSourceError:
            raise
        except httpx.TimeoutException as exc:
            raise FundingSourceError(
                "SAM.gov timed out while searching. Please try again."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise FundingSourceError(
                f"SAM.gov returned HTTP {exc.response.status_code}."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise FundingSourceError(f"Could not reach SAM.gov: {exc}") from exc
        finally:
            if should_close:
                client.close()

        total_records = int(body.get("totalRecords") or 0)
        raw_items = body.get("opportunitiesData") or []

        opportunities: list[Opportunity] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            notice_id = str(item.get("noticeId") or "").strip()
            if not notice_id:
                continue

            posted_raw = str(item.get("postedDate") or "").strip()
            deadline_raw = str(item.get("responseDeadLine") or "").strip()
            posted_dt = parse_flexible_date(posted_raw)
            close_dt = parse_flexible_date(deadline_raw)

            agency = self._extract_agency(item)
            active_raw = str(item.get("active") or "").strip().lower()
            status = "Active" if active_raw in ("yes", "true", "") else "Inactive"

            ui_link = str(item.get("uiLink") or "").strip()
            if not ui_link:
                ui_link = f"{SAM_WEB_DETAIL_BASE}/{notice_id}/view"

            naics = str(item.get("naicsCode") or "").strip()
            category_codes = (f"NAICS {naics}",) if naics else ()

            set_aside = (
                str(item.get("typeOfSetAsideDescription") or "").strip()
                or str(item.get("typeOfSetAside") or "").strip()
            )
            opp_type = (
                str(item.get("type") or "").strip()
                or str(item.get("baseType") or "").strip()
                or "Contract Solicitation"
            )
            description_url = str(item.get("description") or "").strip()

            c_name, c_email, c_phone = self._extract_contact(item.get("pointOfContact"))

            opportunities.append(
                Opportunity(
                    source=SourceId.SAM_GOV,
                    opportunity_id=notice_id,
                    number=str(item.get("solicitationNumber") or notice_id).strip(),
                    title=html_to_plain_text(str(item.get("title") or "Untitled Notice")),
                    agency=agency,
                    status=status,
                    posted_date=posted_dt,
                    close_date=close_dt,
                    posted_date_display=format_display_date(posted_dt, posted_raw),
                    close_date_display=format_display_date(close_dt, deadline_raw),
                    url=ui_link,
                    opportunity_type=opp_type,
                    category_codes=category_codes,
                    set_aside=set_aside,
                    description_url=description_url,
                    contact_name=c_name,
                    contact_email=c_email,
                    contact_phone=c_phone,
                )
            )

        return opportunities, total_records

    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        description = ""
        if opportunity.description_url and self._api_key:
            client, should_close = self._get_client()
            try:
                url = httpx.URL(opportunity.description_url).copy_merge_params(
                    {"api_key": self._api_key}
                )
                response = client.get(url)
                if response.status_code == 200:
                    content_type = response.headers.get("content-type", "").lower()
                    if "json" in content_type:
                        payload = response.json()
                        raw_desc = (
                            payload.get("description")
                            if isinstance(payload, dict)
                            else str(payload)
                        )
                        description = html_to_plain_text(raw_desc)
                    else:
                        description = html_to_plain_text(response.text)
            except (httpx.HTTPError, ValueError):
                description = ""
            finally:
                if should_close:
                    client.close()

        if not description:
            description = (
                "Full solicitation text and attachments are available on SAM.gov. "
                "Click 'Open Official Listing' to view the complete RFP package."
            )

        eligibility = (
            f"Set-Aside: {opportunity.set_aside}" if opportunity.set_aside else ""
        )

        return OpportunityDetails(
            description=description,
            eligibility=eligibility,
            funding_instruments=(opportunity.opportunity_type,)
            if opportunity.opportunity_type
            else (),
            funding_categories=opportunity.category_codes,
            contact_name=opportunity.contact_name,
            contact_email=opportunity.contact_email,
            contact_phone=opportunity.contact_phone,
        )

    @staticmethod
    def _extract_agency(item: dict[str, Any]) -> str:
        full_path = str(item.get("fullParentPathName") or "").strip()
        if full_path:
            parts = [p.strip() for p in full_path.split(".") if p.strip()]
            if parts:
                return " / ".join(parts[:2])
        fallback_parts = [
            str(item.get(key) or "").strip()
            for key in ("department", "subTier", "office")
            if str(item.get(key) or "").strip()
        ]
        return " / ".join(fallback_parts) if fallback_parts else "Federal Agency"

    @staticmethod
    def _extract_contact(contacts: Any) -> tuple[str, str, str]:
        if not isinstance(contacts, list) or not contacts:
            return "", "", ""
        primary = next(
            (
                c
                for c in contacts
                if isinstance(c, dict)
                and str(c.get("type") or "").strip().lower() == "primary"
            ),
            contacts[0] if isinstance(contacts[0], dict) else None,
        )
        if not isinstance(primary, dict):
            return "", "", ""
        name = str(primary.get("fullName") or primary.get("fullname") or "").strip()
        title = str(primary.get("title") or "").strip()
        full_name = f"{name} ({title})" if name and title else name
        email = str(primary.get("email") or "").strip()
        phone = str(primary.get("phone") or "").strip()
        return full_name, email, phone
