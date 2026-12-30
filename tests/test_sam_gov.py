"""Unit tests for the SAM.gov Contract Opportunities Public API v2 client."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from findfunding.models import Opportunity, SearchQuery, SourceId, StatusFilter
from findfunding.services.base import ApiKeyRequiredError, FundingSourceError
from findfunding.services.sam_gov import SamGovClient


def test_sam_gov_requires_api_key() -> None:
    service = SamGovClient(api_key="")
    with pytest.raises(ApiKeyRequiredError, match="free public API key"):
        service.search(SearchQuery(keyword="cybersecurity", sources=(SourceId.SAM_GOV,)))


def test_sam_gov_search_parses_opportunities_and_date_window() -> None:
    captured_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_params
        captured_params = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "totalRecords": 1,
                "opportunitiesData": [
                    {
                        "noticeId": "abc123notice",
                        "title": "Zero Trust Cybersecurity Architecture RFP",
                        "solicitationNumber": "FA8721-26-R-0042",
                        "fullParentPathName": "DEPT OF DEFENSE.DEPT OF THE AIR FORCE.AFLCMC",
                        "postedDate": "2026-11-15",
                        "responseDeadLine": "2027-01-20T17:00:00-05:00",
                        "type": "Solicitation",
                        "active": "Yes",
                        "naicsCode": "541512",
                        "typeOfSetAsideDescription": "Total Small Business Set-Aside",
                        "uiLink": "https://sam.gov/opp/abc123notice/view",
                        "description": "https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid=abc123notice",
                        "pointOfContact": [
                            {
                                "type": "primary",
                                "fullName": "Alex Rivera",
                                "title": "Contracting Officer",
                                "email": "alex.rivera@us.af.mil",
                                "phone": "781-555-0199",
                            }
                        ],
                    }
                ],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = SamGovClient(
        api_key="test-key-xyz",
        http_client=client,
        today=date(2026, 12, 29),
    )

    opps, total = service.search(
        SearchQuery(
            keyword="cybersecurity",
            sources=(SourceId.SAM_GOV,),
            status_filter=StatusFilter.OPEN_AND_FORECASTED,
            max_results_per_source=50,
            sam_lookback_days=90,
        )
    )

    assert captured_params["api_key"] == "test-key-xyz"
    assert captured_params["title"] == "cybersecurity"
    assert captured_params["postedFrom"] == "09/30/2026"
    assert captured_params["postedTo"] == "12/29/2026"
    assert captured_params["limit"] == "50"
    assert total == 1
    assert len(opps) == 1

    opp = opps[0]
    assert opp.source is SourceId.SAM_GOV
    assert opp.number == "FA8721-26-R-0042"
    assert opp.agency == "DEPT OF DEFENSE / DEPT OF THE AIR FORCE"
    assert opp.posted_date == date(2026, 11, 15)
    assert opp.close_date == date(2027, 1, 20)
    assert opp.category_codes == ("NAICS 541512",)
    assert opp.contact_email == "alex.rivera@us.af.mil"
    assert opp.url == "https://sam.gov/opp/abc123notice/view"


def test_sam_gov_handles_rejected_key_and_rate_limit() -> None:
    empty_404_client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(404, text=""))
    )
    with pytest.raises(FundingSourceError, match="rejected the API key"):
        SamGovClient(api_key="bad-key", http_client=empty_404_client).search(
            SearchQuery(keyword="radar", sources=(SourceId.SAM_GOV,))
        )

    rate_limit_client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(429, text="Too Many Requests"))
    )
    with pytest.raises(FundingSourceError, match="rate limit"):
        SamGovClient(api_key="valid-key", http_client=rate_limit_client).search(
            SearchQuery(keyword="radar", sources=(SourceId.SAM_GOV,))
        )


def test_sam_gov_fetch_details_loads_description_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["api_key"] == "secret-key"
        return httpx.Response(
            200,
            json={"description": "<p>Detailed SOW for federal cybersecurity RFP.</p>"},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = SamGovClient(api_key="secret-key", http_client=client)
    opp = Opportunity(
        source=SourceId.SAM_GOV,
        opportunity_id="abc123notice",
        number="FA8721-26-R-0042",
        title="Cybersecurity RFP",
        agency="DEPT OF DEFENSE",
        status="Active",
        set_aside="Small Business",
        description_url="https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid=abc123notice",
    )

    details = service.fetch_details(opp)
    assert "Detailed SOW for federal cybersecurity RFP." in details.description
    assert "Small Business" in details.eligibility
