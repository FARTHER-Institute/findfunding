"""Main desktop application window for FindFunding."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QItemSelection, QThreadPool, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from findfunding.config import AppSettings, SettingsStore
from findfunding.models import (
    AggregatedSearchResult,
    Opportunity,
    OpportunityDetails,
    SearchQuery,
    SourceId,
    StatusFilter,
)
from findfunding.services.aggregator import FundingSearchAggregator
from findfunding.ui.detail_panel import OpportunityDetailPanel
from findfunding.ui.results_model import (
    OPPORTUNITY_ROLE,
    OpportunityFilterProxyModel,
    OpportunityTableModel,
)
from findfunding.ui.settings_dialog import SettingsDialog
from findfunding.ui.workers import DetailTask, SearchTask

AggregatorFactory = Callable[[AppSettings], FundingSearchAggregator]


class MainWindow(QMainWindow):
    """Primary FindFunding desktop window with keyword search, filters, table, and detail viewer."""

    def __init__(
        self,
        settings_store: SettingsStore | None = None,
        aggregator_factory: AggregatorFactory | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._settings_store = settings_store or SettingsStore()
        self._settings = self._settings_store.load()
        self._aggregator_factory: AggregatorFactory = aggregator_factory or (
            lambda cfg: FundingSearchAggregator(sam_api_key=cfg.effective_sam_api_key())
        )
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(4)
        self._search_generation = 0
        self._active_search_task: SearchTask | None = None
        self._active_detail_task: DetailTask | None = None
        self._active_tasks: set[SearchTask | DetailTask] = set()
        self._details_cache: dict[str, OpportunityDetails] = {}
        self._selected_key: str | None = None
        self._last_result: AggregatedSearchResult | None = None

        self.setWindowTitle("FindFunding — Federal RFP & Grant Search")
        self.resize(1280, 800)
        self.setMinimumSize(940, 620)

        self._build_ui()
        self._wire_shortcuts()
        self._sync_settings_ui()
        self.keyword_input.setFocus()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header + Search Card
        header_card = QWidget()
        header_card.setObjectName("HeaderCard")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(20, 14, 20, 14)
        header_layout.setSpacing(12)

        # Top branding & settings row
        top_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_label = QLabel("FindFunding")
        title_label.setObjectName("AppTitle")
        subtitle_label = QLabel(
            "Search live U.S. federal RFPs, contract solicitations, and grant opportunities"
        )
        subtitle_label.setObjectName("AppSubtitle")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        top_row.addLayout(title_box)
        top_row.addStretch(1)

        self.settings_btn = QPushButton("Settings")
        self.settings_btn.setObjectName("SecondaryButton")
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self.open_settings_dialog)
        top_row.addWidget(self.settings_btn)
        header_layout.addLayout(top_row)

        # Primary search bar
        search_row = QHBoxLayout()
        search_row.setSpacing(10)

        self.keyword_input = QLineEdit()
        self.keyword_input.setObjectName("KeywordInput")
        self.keyword_input.setPlaceholderText(
            "Enter a keyword (e.g., cybersecurity, climate, robotics, solar, healthcare)..."
        )
        self.keyword_input.setClearButtonEnabled(True)
        self.keyword_input.returnPressed.connect(self.start_search)
        search_row.addWidget(self.keyword_input, 1)

        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("SearchButton")
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.setMinimumWidth(120)
        self.search_btn.clicked.connect(self.start_search)
        search_row.addWidget(self.search_btn)

        header_layout.addLayout(search_row)

        # Filter & action toolbar row
        filter_row = QHBoxLayout()
        filter_row.setSpacing(14)

        sources_label = QLabel("Sources:")
        sources_label.setStyleSheet("font-weight: 600; color: #334155;")
        filter_row.addWidget(sources_label)

        self.grants_checkbox = QCheckBox("Grants.gov")
        self.grants_checkbox.setToolTip(
            "Federal grants & cooperative agreements across all agencies (no API key needed)."
        )
        self.grants_checkbox.setChecked(self._settings.enable_grants_gov)
        self.grants_checkbox.toggled.connect(self._persist_quick_preferences)
        filter_row.addWidget(self.grants_checkbox)

        self.sam_checkbox = QCheckBox("SAM.gov")
        self.sam_checkbox.setToolTip(
            "Federal contract RFPs & solicitations (requires free SAM.gov API key in Settings)."
        )
        self.sam_checkbox.setChecked(
            self._settings.enable_sam_gov and self._settings.has_sam_api_key()
        )
        self.sam_checkbox.toggled.connect(self._persist_quick_preferences)
        filter_row.addWidget(self.sam_checkbox)

        status_label = QLabel("Status:")
        status_label.setStyleSheet("font-weight: 600; color: #334155;")
        filter_row.addWidget(status_label)

        self.status_combo = QComboBox()
        for status_opt in StatusFilter:
            self.status_combo.addItem(status_opt.label, status_opt)
        filter_row.addWidget(self.status_combo)

        limit_label = QLabel("Max / source:")
        limit_label.setStyleSheet("font-weight: 600; color: #334155;")
        filter_row.addWidget(limit_label)

        self.limit_combo = QComboBox()
        for count in (25, 50, 100):
            self.limit_combo.addItem(str(count), count)
        idx = self.limit_combo.findData(self._settings.max_results_per_source)
        self.limit_combo.setCurrentIndex(idx if idx >= 0 else 1)
        self.limit_combo.currentIndexChanged.connect(self._persist_quick_preferences)
        filter_row.addWidget(self.limit_combo)

        filter_row.addStretch(1)

        self.results_filter_input = QLineEdit()
        self.results_filter_input.setObjectName("FilterInput")
        self.results_filter_input.setPlaceholderText("Filter listed results...")
        self.results_filter_input.setClearButtonEnabled(True)
        self.results_filter_input.setFixedWidth(210)
        self.results_filter_input.textChanged.connect(self._on_filter_text_changed)
        filter_row.addWidget(self.results_filter_input)

        self.export_btn = QPushButton("Export CSV")
        self.export_btn.setObjectName("SecondaryButton")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_results_csv)
        filter_row.addWidget(self.export_btn)

        header_layout.addLayout(filter_row)
        main_layout.addWidget(header_card)

        # Workspace body
        body_widget = QWidget()
        body_layout = QVBoxLayout(body_widget)
        body_layout.setContentsMargins(16, 12, 16, 12)
        body_layout.setSpacing(10)

        # Dismissible notice / warning banner
        self.notice_banner = QFrame()
        self.notice_banner.setObjectName("NoticeBanner")
        banner_layout = QHBoxLayout(self.notice_banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        banner_layout.setSpacing(10)

        self.notice_label = QLabel()
        self.notice_label.setObjectName("NoticeText")
        self.notice_label.setWordWrap(True)
        banner_layout.addWidget(self.notice_label, 1)

        self.notice_settings_btn = QPushButton("Configure SAM.gov Key")
        self.notice_settings_btn.setObjectName("SecondaryButton")
        self.notice_settings_btn.clicked.connect(self.open_settings_dialog)
        banner_layout.addWidget(self.notice_settings_btn)

        self.notice_dismiss_btn = QPushButton("Dismiss")
        self.notice_dismiss_btn.setObjectName("SecondaryButton")
        self.notice_dismiss_btn.clicked.connect(self.notice_banner.hide)
        banner_layout.addWidget(self.notice_dismiss_btn)

        self.notice_banner.hide()
        body_layout.addWidget(self.notice_banner)

        # Main splitter: Results Table + Detail Panel
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)

        self.table_model = OpportunityTableModel(self)
        self.proxy_model = OpportunityFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.table_model)

        self.results_table = QTableView()
        self.results_table.setObjectName("ResultsTable")
        self.results_table.setModel(self.proxy_model)
        self.results_table.setSortingEnabled(True)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.results_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setWordWrap(False)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.verticalHeader().setDefaultSectionSize(34)
        self.results_table.setShowGrid(False)

        header = self.results_table.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(68)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)

        self.results_table.setColumnWidth(OpportunityTableModel.COL_SOURCE, 102)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_TITLE, 300)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_AGENCY, 165)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_STATUS, 102)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_CLOSE, 98)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_POSTED, 96)
        self.results_table.setColumnWidth(OpportunityTableModel.COL_NUMBER, 145)

        self.results_table.selectionModel().selectionChanged.connect(
            self._on_selection_changed
        )
        self.results_table.doubleClicked.connect(self._on_row_double_clicked)

        splitter.addWidget(self.results_table)

        self.detail_panel = OpportunityDetailPanel(self)
        self.detail_panel.url_copied.connect(self._on_url_copied)
        splitter.addWidget(self.detail_panel)

        splitter.setSizes([800, 440])
        body_layout.addWidget(splitter, 1)

        main_layout.addWidget(body_widget, 1)

        # Status bar
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_label = QLabel(
            "Ready — enter a keyword and click Search to find federal RFPs."
        )
        status_bar.addWidget(self.status_label, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate while active
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        status_bar.addPermanentWidget(self.progress_bar)

    def _wire_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._focus_search_box)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self._focus_search_box)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.export_results_csv)

    def _focus_search_box(self) -> None:
        self.keyword_input.setFocus()
        self.keyword_input.selectAll()

    def _sync_settings_ui(self) -> None:
        if self._settings.has_sam_api_key():
            self.settings_btn.setText("Settings (SAM.gov Ready)")
        else:
            self.settings_btn.setText("Settings")

    def _persist_quick_preferences(self) -> None:
        self._settings.enable_grants_gov = self.grants_checkbox.isChecked()
        self._settings.enable_sam_gov = self.sam_checkbox.isChecked()
        limit_val = self.limit_combo.currentData()
        if isinstance(limit_val, int):
            self._settings.max_results_per_source = limit_val
        self._settings_store.save(self._settings)

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(self._settings, parent=self)
        if dialog.exec():
            self._settings = dialog.updated_settings()
            self._settings_store.save(self._settings)
            self._sync_settings_ui()
            if self._settings.has_sam_api_key():
                self.sam_checkbox.setChecked(True)
                self.notice_banner.hide()
            self.status_label.setText("Settings saved.")

    def _selected_sources(self) -> tuple[SourceId, ...]:
        sources: list[SourceId] = []
        if self.grants_checkbox.isChecked():
            sources.append(SourceId.GRANTS_GOV)
        if self.sam_checkbox.isChecked():
            sources.append(SourceId.SAM_GOV)
        return tuple(sources)

    def start_search(self) -> None:
        """Validate inputs and execute a background search across selected federal sources."""
        keyword = self.keyword_input.text().strip()
        if not keyword:
            self.status_label.setText("Please enter a keyword to search.")
            self.keyword_input.setFocus()
            return

        sources = self._selected_sources()
        if not sources:
            self.status_label.setText(
                "Please select at least one federal funding source (Grants.gov or SAM.gov)."
            )
            return

        self._cancel_active_workers()
        self.notice_banner.hide()
        self._selected_key = None
        self.detail_panel.clear()
        self.table_model.clear()
        self.export_btn.setEnabled(False)

        status_filter = self.status_combo.currentData()
        if not isinstance(status_filter, StatusFilter):
            status_filter = StatusFilter.OPEN_AND_FORECASTED

        max_results = self.limit_combo.currentData()
        if not isinstance(max_results, int):
            max_results = 50

        query = SearchQuery(
            keyword=keyword,
            sources=sources,
            status_filter=status_filter,
            max_results_per_source=max_results,
            sam_lookback_days=self._settings.sam_lookback_days,
        )

        self._search_generation += 1
        generation = self._search_generation
        self._set_searching_state(True, keyword, sources)
        aggregator = self._aggregator_factory(self._settings)
        task = SearchTask(
            generation=generation, aggregator=aggregator, query=query
        )
        task.signals.completed.connect(self._on_search_completed)
        task.signals.failed.connect(self._on_search_failed)
        task.signals.finished.connect(
            lambda gen, t=task: self._on_search_task_finished(gen, t)
        )
        self._active_search_task = task
        self._active_tasks.add(task)
        self._thread_pool.start(task)

    def _set_searching_state(
        self, searching: bool, keyword: str = "", sources: tuple[SourceId, ...] = ()
    ) -> None:
        self.search_btn.setEnabled(not searching)
        self.search_btn.setText("Searching…" if searching else "Search")
        self.keyword_input.setEnabled(not searching)
        self.progress_bar.setVisible(searching)
        if searching:
            src_names = ", ".join(s.display_name for s in sources)
            self.status_label.setText(f"Searching {src_names} for “{keyword}”…")

    def _on_search_completed(
        self, generation: int, result: AggregatedSearchResult
    ) -> None:
        if generation != self._search_generation:
            return
        self._last_result = result
        self.table_model.set_opportunities(result.opportunities)
        self.results_filter_input.clear()
        self.export_btn.setEnabled(bool(result.opportunities))

        # Show banner if any source reported an error or needed an API key
        if result.errors:
            messages = [f"{s.source.display_name}: {s.error}" for s in result.errors]
            self.notice_label.setText("  |  ".join(messages))
            needs_key = any(s.needs_api_key for s in result.errors)
            self.notice_settings_btn.setVisible(needs_key)
            self.notice_banner.show()
        else:
            self.notice_banner.hide()

        self._update_results_status_text()

        # Select the first visible row so details display right away
        if self.proxy_model.rowCount() > 0:
            self.results_table.selectRow(0)
        else:
            self.detail_panel.clear()

    def _on_search_failed(self, generation: int, error_message: str) -> None:
        if generation != self._search_generation:
            return
        self.notice_label.setText(f"Search failed: {error_message}")
        self.notice_settings_btn.setVisible(False)
        self.notice_banner.show()
        self.status_label.setText("Search failed. See notice above for details.")

    def _on_search_task_finished(self, generation: int, task: SearchTask) -> None:
        self._active_tasks.discard(task)
        if self._active_search_task is task:
            self._active_search_task = None
        if generation == self._search_generation:
            self._set_searching_state(False)

    def _on_filter_text_changed(self, text: str) -> None:
        self.proxy_model.set_filter_text(text)
        self._update_results_status_text()
        self.export_btn.setEnabled(self.proxy_model.rowCount() > 0)

    def _update_results_status_text(self) -> None:
        if self._last_result is None:
            return
        shown = self.proxy_model.rowCount()
        total_loaded = self._last_result.total_returned
        per_source_parts = []
        for summary in self._last_result.summaries:
            if not summary.error:
                per_source_parts.append(
                    f"{summary.source.display_name}: {summary.returned_count} of {summary.total_available:,}"
                )
        breakdown = f" ({'; '.join(per_source_parts)})" if per_source_parts else ""
        if shown == total_loaded:
            self.status_label.setText(
                f"Showing {shown} opportunities for “{self._last_result.keyword}”{breakdown}"
            )
        else:
            self.status_label.setText(
                f"Showing {shown} of {total_loaded} loaded opportunities for “{self._last_result.keyword}”{breakdown}"
            )

    def _on_selection_changed(
        self, selected: QItemSelection, _deselected: QItemSelection
    ) -> None:
        indexes = selected.indexes()
        if not indexes:
            self._selected_key = None
            self.detail_panel.clear()
            return

        proxy_index = indexes[0]
        opp = proxy_index.data(OPPORTUNITY_ROLE)
        if not isinstance(opp, Opportunity):
            return

        self._selected_key = opp.unique_key
        cached = self._details_cache.get(opp.unique_key)
        if cached is not None:
            opp.details = cached
            self.detail_panel.show_opportunity(opp, loading_details=False)
            return

        self.detail_panel.show_opportunity(opp, loading_details=True)
        self._start_detail_fetch(opp)

    def _start_detail_fetch(self, opportunity: Opportunity) -> None:
        if self._active_detail_task is not None:
            self._active_detail_task.cancel()

        aggregator = self._aggregator_factory(self._settings)
        task = DetailTask(aggregator=aggregator, opportunity=opportunity)
        task.signals.loaded.connect(self._on_details_loaded)
        task.signals.failed.connect(self._on_details_failed)
        task.signals.finished.connect(
            lambda _key, t=task: self._cleanup_detail_task(t)
        )
        self._active_detail_task = task
        self._active_tasks.add(task)
        self._thread_pool.start(task)

    def _cleanup_detail_task(self, task: DetailTask) -> None:
        self._active_tasks.discard(task)
        if self._active_detail_task is task:
            self._active_detail_task = None

    def _on_details_loaded(self, key: str, details: OpportunityDetails) -> None:
        self._details_cache[key] = details
        if key != self._selected_key:
            return
        opp = self._current_selected_opportunity()
        if opp is not None and opp.unique_key == key:
            opp.details = details
            self.detail_panel.show_opportunity(opp, loading_details=False)

    def _on_details_failed(self, key: str, error_message: str) -> None:
        if key != self._selected_key:
            return
        opp = self._current_selected_opportunity()
        if opp is not None and opp.unique_key == key:
            self.detail_panel.show_opportunity(
                opp, loading_details=False, detail_error=error_message
            )

    def _current_selected_opportunity(self) -> Opportunity | None:
        indexes = self.results_table.selectionModel().selectedRows()
        if not indexes:
            return None
        opp = indexes[0].data(OPPORTUNITY_ROLE)
        return opp if isinstance(opp, Opportunity) else None

    def _on_row_double_clicked(self, index) -> None:
        opp = index.data(OPPORTUNITY_ROLE)
        if isinstance(opp, Opportunity) and opp.url:
            QDesktopServices.openUrl(QUrl(opp.url))

    def _on_url_copied(self, url: str) -> None:
        self.status_label.setText(f"Copied official URL to clipboard: {url}")

    def visible_opportunities(self) -> list[Opportunity]:
        """Return opportunities currently visible in the table (respecting filter & sort)."""
        items: list[Opportunity] = []
        for row in range(self.proxy_model.rowCount()):
            idx = self.proxy_model.index(row, 0)
            opp = idx.data(OPPORTUNITY_ROLE)
            if isinstance(opp, Opportunity):
                items.append(opp)
        return items

    def export_results_csv(self, output_path: Path | None = None) -> Path | None:
        """Export currently visible results to a CSV file."""
        opportunities = self.visible_opportunities()
        if not opportunities:
            return None

        target: Path
        if output_path is not None:
            target = Path(output_path)
        else:
            default_name = "federal_rfps.csv"
            if self._last_result and self._last_result.keyword:
                slug = "".join(
                    ch if ch.isalnum() else "_"
                    for ch in self._last_result.keyword.lower()
                ).strip("_")
                if slug:
                    default_name = f"rfps_{slug}.csv"
            selected_file, _ = QFileDialog.getSaveFileName(
                self,
                "Export Opportunities to CSV",
                default_name,
                "CSV Files (*.csv);;All Files (*)",
            )
            if not selected_file:
                return None
            target = Path(selected_file)

        try:
            with target.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "Source",
                        "Title",
                        "Agency",
                        "Number",
                        "Status",
                        "Posted Date",
                        "Close / Due Date",
                        "Type",
                        "Codes (ALN/NAICS)",
                        "Official URL",
                    ]
                )
                for opp in opportunities:
                    writer.writerow(
                        [
                            opp.source_label,
                            opp.title,
                            opp.agency,
                            opp.number,
                            opp.status,
                            opp.posted_date_display,
                            opp.close_date_display,
                            opp.opportunity_type,
                            "; ".join(opp.category_codes),
                            opp.url,
                        ]
                    )
        except OSError as exc:
            QMessageBox.warning(
                self, "Export Failed", f"Could not write CSV file:\n{exc}"
            )
            return None

        self.status_label.setText(
            f"Exported {len(opportunities)} opportunities to {target.name}."
        )
        return target

    def _cancel_active_workers(self) -> None:
        for task in list(self._active_tasks):
            task.cancel()
        self._thread_pool.clear()
        self._thread_pool.waitForDone(2000)
        self._active_tasks.clear()
        self._active_search_task = None
        self._active_detail_task = None

    def closeEvent(self, event) -> None:
        self._cancel_active_workers()
        super().closeEvent(event)
