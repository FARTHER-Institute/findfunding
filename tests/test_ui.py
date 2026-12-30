"""Headless PySide6 UI tests for FindFunding desktop window."""

from __future__ import annotations

import csv
import os
import time
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from findfunding.config import AppSettings, SettingsStore
from findfunding.models import Opportunity, OpportunityDetails, SearchQuery, SourceId
from findfunding.services.aggregator import FundingSearchAggregator
from findfunding.services.base import ApiKeyRequiredError, FundingSourceClient
from findfunding.ui.main_window import MainWindow
from findfunding.ui.results_model import OpportunityTableModel
from findfunding.ui.settings_dialog import SettingsDialog


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _wait_until(predicate, timeout_sec: float = 3.0) -> None:
    app = _ensure_qapp()
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.02)
    app.processEvents()
    assert predicate(), "Timed out waiting for UI condition"


class _FakeSourceClient(FundingSourceClient):
    def __init__(
        self,
        source_id: SourceId,
        opportunities: list[Opportunity] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.source_id = source_id
        self._opportunities = opportunities or []
        self._error = error

    def search(self, query: SearchQuery) -> tuple[list[Opportunity], int]:
        if self._error is not None:
            raise self._error
        return list(self._opportunities), len(self._opportunities)

    def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
        return OpportunityDetails(
            description=f"Full synopsis for {opportunity.title}",
            award_floor="$50,000",
            award_ceiling="$500,000",
            eligibility="Universities and small businesses.",
            contact_email="program@agency.gov",
        )


def test_keyword_search_lists_rfps_loads_details_filters_sorts_and_exports(
    tmp_path: Path,
) -> None:
    _ensure_qapp()
    store = SettingsStore(config_path=tmp_path / "settings.json")

    sample_opps = [
        Opportunity(
            source=SourceId.GRANTS_GOV,
            opportunity_id="1001",
            number="DOE-SOLAR-2027",
            title="Solar Microgrid Resilience RFP",
            agency="Department of Energy",
            status="Posted",
            posted_date=date(2026, 11, 1),
            close_date=date(2027, 2, 15),
            posted_date_display="2026-11-01",
            close_date_display="2027-02-15",
            url="https://www.grants.gov/search-results-detail/1001",
            opportunity_type="Grant",
            category_codes=("81.087",),
        ),
        Opportunity(
            source=SourceId.GRANTS_GOV,
            opportunity_id="1002",
            number="NSF-SOLAR-2026",
            title="Solar Photovoltaic Materials Program",
            agency="National Science Foundation",
            status="Posted",
            posted_date=date(2026, 10, 15),
            close_date=date(2026, 12, 31),
            posted_date_display="2026-10-15",
            close_date_display="2026-12-31",
            url="https://www.grants.gov/search-results-detail/1002",
            opportunity_type="Grant",
            category_codes=("47.041",),
        ),
    ]

    def factory(_cfg: AppSettings) -> FundingSearchAggregator:
        return FundingSearchAggregator(
            clients={
                SourceId.GRANTS_GOV: _FakeSourceClient(SourceId.GRANTS_GOV, sample_opps),
                SourceId.SAM_GOV: _FakeSourceClient(
                    SourceId.SAM_GOV, error=ApiKeyRequiredError("Needs SAM API key")
                ),
            }
        )

    window = MainWindow(settings_store=store, aggregator_factory=factory)
    try:
        window.keyword_input.setText("solar")
        window.sam_checkbox.setChecked(True)
        window.search_btn.click()

        _wait_until(
            lambda: window.search_btn.isEnabled() and window.table_model.rowCount() == 2
        )

        # Notice banner prompts user for SAM.gov key while Grants.gov results appear
        assert not window.notice_banner.isHidden()
        assert not window.notice_settings_btn.isHidden()
        assert window.proxy_model.rowCount() == 2

        # Detail panel automatically loads synopsis for the selected first row
        _wait_until(
            lambda: "Full synopsis for" in window.detail_panel.body_browser.toPlainText()
        )
        detail_text = window.detail_panel.body_browser.toPlainText()
        assert "$50,000" in detail_text
        assert "$500,000" in detail_text

        # Sorting chronologically by Close Date places 2026-12-31 before 2027-02-15
        window.results_table.sortByColumn(
            OpportunityTableModel.COL_CLOSE, Qt.SortOrder.AscendingOrder
        )
        first_visible = window.visible_opportunities()[0]
        assert first_visible.number == "NSF-SOLAR-2026"

        # Client-side filter narrows listed results
        window.results_filter_input.setText("microgrid")
        assert window.proxy_model.rowCount() == 1
        assert window.visible_opportunities()[0].number == "DOE-SOLAR-2027"

        # Export CSV writes filtered results accurately
        csv_file = tmp_path / "exported.csv"
        saved = window.export_results_csv(output_path=csv_file)
        assert saved == csv_file
        with csv_file.open(encoding="utf-8") as handle:
            rows = list(csv.reader(handle))
        assert len(rows) == 2
        assert rows[0][0] == "Source"
        assert rows[1][3] == "DOE-SOLAR-2027"
    finally:
        window.close()


def test_settings_dialog_updates_key_and_lookback() -> None:
    _ensure_qapp()
    dialog = SettingsDialog(AppSettings(sam_api_key="", sam_lookback_days=180))
    dialog.api_key_input.setText("my-sam-key-999")
    dialog.lookback_spin.setValue(120)
    updated = dialog.updated_settings()
    assert updated.sam_api_key == "my-sam-key-999"
    assert updated.sam_lookback_days == 120
    assert updated.enable_sam_gov is True
    dialog.close()


def test_rapid_row_selection_switches_details_cleanly(tmp_path: Path) -> None:
    _ensure_qapp()
    store = SettingsStore(config_path=tmp_path / "settings.json")

    class _SlowDetailClient(_FakeSourceClient):
        def fetch_details(self, opportunity: Opportunity) -> OpportunityDetails:
            time.sleep(0.08)
            return super().fetch_details(opportunity)

    opps = [
        Opportunity(
            source=SourceId.GRANTS_GOV,
            opportunity_id="2001",
            number="NUM-1",
            title="First Federal RFP",
            agency="Agency A",
            status="Posted",
        ),
        Opportunity(
            source=SourceId.GRANTS_GOV,
            opportunity_id="2002",
            number="NUM-2",
            title="Second Federal RFP",
            agency="Agency B",
            status="Posted",
        ),
    ]

    window = MainWindow(
        settings_store=store,
        aggregator_factory=lambda _cfg: FundingSearchAggregator(
            clients={SourceId.GRANTS_GOV: _SlowDetailClient(SourceId.GRANTS_GOV, opps)}
        ),
    )
    try:
        window.keyword_input.setText("rfp")
        window.search_btn.click()
        _wait_until(
            lambda: window.search_btn.isEnabled() and window.table_model.rowCount() == 2
        )
        # Immediately switch to row 1 while row 0 detail worker is still running
        window.results_table.selectRow(1)
        _wait_until(
            lambda: "Full synopsis for Second Federal RFP"
            in window.detail_panel.body_browser.toPlainText()
        )
    finally:
        window.close()

