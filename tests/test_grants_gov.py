"""Unit tests for the Grants.gov REST API client."""

from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from findfunding.models import Opportunity, SearchQuery, SourceId, StatusFilter
from findfunding.services.base import FundingSourceError
from findfunding.services.grants_gov import GrantsGovClient


def test_grants_gov_search_parses_opportunities() -> None:
    captured_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "errorcode": 0,
                "msg": "Webservice Succeeds",
                "data": {
                    "hitCount": 2,
                    "oppHits": [
                        {
                            "id": "364160",
                            "number": "NOAA-OAR-CPO-2027-33392",
                            "title": "Climate Program Office FY 2027",
                            "agencyCode": "DOC-DOCNOAAERA",
                            "agency": "DOC NOAA - ERA Production",
                            "openDate": "10/27/2026",
                            "closeDate": "02/09/2027",
                            "oppStatus": "posted",
                            "docType": "synopsis",
                            "cfdaList": ["11.431"],
                        },
                        {
                            "id": "351231",
                            "number": "PDSITALYFY24",
                            "title": "Climate Resilience Forecast",
                            "agencyCode": "DOS-ITA",
                            "agency": "Department of State",
                            "openDate": "11/30/2026",
                            "closeDate": "",
                            "oppStatus": "forecasted",
                            "docType": "forecast",
                            "cfdaList": ["19.040"],
                        },
                    ],
                },
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GrantsGovClient(http_client=client)

    opps, total = service.search(
        SearchQuery(
            keyword="climate",
            status_filter=StatusFilter.OPEN_AND_FORECASTED,
            max_results_per_source=25,
        )
    )

    assert captured_payload == {
        "keyword": "climate",
        "oppStatuses": "posted|forecasted",
        "rows": 25,
        "startRecordNum": 0,
    }
    assert total == 2
    assert len(opps) == 2

    first = opps[0]
    assert first.source is SourceId.GRANTS_GOV
    assert first.opportunity_id == "364160"
    assert first.number == "NOAA-OAR-CPO-2027-33392"
    assert first.posted_date == date(2026, 10, 27)
    assert first.close_date == date(2027, 2, 9)
    assert first.url == "https://www.grants.gov/search-results-detail/364160"
    assert first.category_codes == ("11.431",)

    second = opps[1]
    assert second.status == "Forecasted"
    assert second.close_date is None
    assert second.opportunity_type == "Grant Forecast"


def test_grants_gov_fetch_details_supports_synopsis_and_forecast() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body["opportunityId"] == 364160:
            return httpx.Response(
                200,
                json={
                    "errorcode": 0,
                    "data": {
                        "synopsis": {
                            "synopsisDesc": "<p>Soliciting <b>ML</b> proposals.</p>",
                            "awardFloor": "10000",
                            "awardCeiling": "750000",
                            "costSharing": False,
                            "applicantEligibilityDesc": "Universities and nonprofits.",
                            "applicantTypes": [{"id": "12", "description": "Nonprofits"}],
                            "fundingInstruments": [{"id": "G", "description": "Grant"}],
                            "fundingActivityCategories": [
                                {"id": "ST", "description": "Science and Technology"}
                            ],
                            "agencyContactDesc": "Jane Doe",
                            "agencyContactEmail": "jane.doe@noaa.gov",
                            "agencyContactPhone": "301-555-0100",
                        }
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "errorcode": 0,
                "data": {
                    "forecast": {
                        "forecastDesc": "<p>Upcoming forecast summary.</p>",
                        "estimatedFunding": "500000",
                    }
                },
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GrantsGovClient(http_client=client)

    posted_opp = Opportunity(
        source=SourceId.GRANTS_GOV,
        opportunity_id="364160",
        number="NOAA-1",
        title="Climate",
        agency="NOAA",
        status="Posted",
    )
    details = service.fetch_details(posted_opp)
    assert "Soliciting ML proposals." in details.description
    assert details.award_floor == "$10,000"
    assert details.award_ceiling == "$750,000"
    assert details.cost_sharing is False
    assert "Nonprofits" in details.eligibility
    assert details.contact_email == "jane.doe@noaa.gov"

    forecast_opp = Opportunity(
        source=SourceId.GRANTS_GOV,
        opportunity_id="351231",
        number="DOS-1",
        title="Forecast",
        agency="DOS",
        status="Forecasted",
    )
    f_details = service.fetch_details(forecast_opp)
    assert "Upcoming forecast summary." in f_details.description
    assert f_details.estimated_funding == "$500,000"


def test_grants_gov_raises_on_api_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GrantsGovClient(http_client=client)

    with pytest.raises(FundingSourceError, match="HTTP 503"):
        service.search(SearchQuery(keyword="robotics"))
