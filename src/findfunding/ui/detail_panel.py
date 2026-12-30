"""Detail inspector pane for viewing a selected federal RFP / funding opportunity."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from findfunding.models import Opportunity, OpportunityDetails, SourceId


class OpportunityDetailPanel(QWidget):
    """Displays metadata, synopsis, eligibility, and actions for a selected RFP."""

    url_copied = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DetailContainer")
        self._current: Opportunity | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self._stack = QStackedWidget()
        root_layout.addWidget(self._stack)

        # Page 0: Empty placeholder
        empty_page = QWidget()
        empty_layout = QVBoxLayout(empty_page)
        empty_layout.setContentsMargins(28, 40, 28, 40)
        empty_layout.addStretch(1)

        placeholder_title = QLabel("No Opportunity Selected")
        placeholder_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder_title.setStyleSheet(
            "font-size: 16px; font-weight: 700; color: #334155;"
        )
        empty_layout.addWidget(placeholder_title)

        placeholder_body = QLabel(
            "Enter a keyword above and click Search to find federal RFPs "
            "and grant opportunities.\n\n"
            "Select any result from the table to view its full synopsis, "
            "funding limits, eligibility, and official link."
        )
        placeholder_body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder_body.setWordWrap(True)
        placeholder_body.setStyleSheet("color: #64748b; margin-top: 6px;")
        empty_layout.addWidget(placeholder_body)
        empty_layout.addStretch(1)

        self._stack.addWidget(empty_page)

        # Page 1: Opportunity details
        detail_page = QWidget()
        detail_layout = QVBoxLayout(detail_page)
        detail_layout.setContentsMargins(16, 16, 16, 16)
        detail_layout.setSpacing(10)

        # Pills row
        pills_row = QHBoxLayout()
        pills_row.setSpacing(8)
        self.source_pill = QLabel()
        self.status_pill = QLabel()
        self.status_pill.setObjectName("StatusPill")
        self.loading_label = QLabel("Loading full details…")
        self.loading_label.setStyleSheet("color: #64748b; font-size: 12px;")
        self.loading_label.hide()

        pills_row.addWidget(self.source_pill)
        pills_row.addWidget(self.status_pill)
        pills_row.addStretch(1)
        pills_row.addWidget(self.loading_label)
        detail_layout.addLayout(pills_row)

        # Title
        self.title_label = QLabel()
        self.title_label.setObjectName("DetailTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        detail_layout.addWidget(self.title_label)

        # Metadata subtitle
        self.meta_label = QLabel()
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet("color: #475569; font-size: 12.5px;")
        self.meta_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        detail_layout.addWidget(self.meta_label)

        # Action buttons
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.open_btn = QPushButton("Open Official Listing")
        self.open_btn.setObjectName("PrimaryActionButton")
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(self._open_url)
        action_row.addWidget(self.open_btn)

        self.copy_btn = QPushButton("Copy Link")
        self.copy_btn.setObjectName("SecondaryButton")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_url)
        action_row.addWidget(self.copy_btn)
        action_row.addStretch(1)
        detail_layout.addLayout(action_row)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("color: #e2e8f0;")
        detail_layout.addWidget(divider)

        # Scrollable rich body
        self.body_browser = QTextBrowser()
        self.body_browser.setObjectName("DetailText")
        self.body_browser.setOpenExternalLinks(True)
        detail_layout.addWidget(self.body_browser, 1)

        self._stack.addWidget(detail_page)
        self._stack.setCurrentIndex(0)

    def clear(self) -> None:
        self._current = None
        self.loading_label.hide()
        self._stack.setCurrentIndex(0)

    def show_opportunity(
        self,
        opportunity: Opportunity,
        loading_details: bool = False,
        detail_error: str | None = None,
    ) -> None:
        """Render the selected opportunity and any loaded details."""
        self._current = opportunity
        self._stack.setCurrentIndex(1)

        self.source_pill.setText(opportunity.source_label)
        if opportunity.source is SourceId.GRANTS_GOV:
            self.source_pill.setObjectName("SourcePillGrants")
        else:
            self.source_pill.setObjectName("SourcePillSam")
        # Force Qt style re-evaluation after objectName change
        self.source_pill.style().unpolish(self.source_pill)
        self.source_pill.style().polish(self.source_pill)

        self.status_pill.setText(opportunity.status or "Posted")
        self.title_label.setText(opportunity.title)

        meta_parts = [f"<b>Agency:</b> {html.escape(opportunity.agency)}"]
        if opportunity.number:
            meta_parts.append(f"<b>Number:</b> {html.escape(opportunity.number)}")
        if opportunity.opportunity_type:
            meta_parts.append(f"<b>Type:</b> {html.escape(opportunity.opportunity_type)}")
        if opportunity.posted_date_display:
            meta_parts.append(
                f"<b>Posted:</b> {html.escape(opportunity.posted_date_display)}"
            )
        close_text = opportunity.close_date_display or "Open / Not specified"
        meta_parts.append(f"<b>Close / Due:</b> {html.escape(close_text)}")
        if opportunity.category_codes:
            label = (
                "Assistance Listing (ALN)"
                if opportunity.source is SourceId.GRANTS_GOV
                else "Classification"
            )
            meta_parts.append(
                f"<b>{label}:</b> {html.escape(', '.join(opportunity.category_codes))}"
            )
        if opportunity.set_aside:
            meta_parts.append(
                f"<b>Set-Aside:</b> {html.escape(opportunity.set_aside)}"
            )
        self.meta_label.setText(" &nbsp;•&nbsp; ".join(meta_parts))

        has_url = bool(opportunity.url)
        self.open_btn.setEnabled(has_url)
        self.copy_btn.setEnabled(has_url)
        self.loading_label.setVisible(loading_details)

        self.body_browser.setHtml(
            self._render_body_html(
                opportunity,
                opportunity.details,
                loading_details=loading_details,
                detail_error=detail_error,
            )
        )

    def _render_body_html(
        self,
        opp: Opportunity,
        details: OpportunityDetails | None,
        loading_details: bool,
        detail_error: str | None,
    ) -> str:
        sections: list[str] = []

        if detail_error:
            sections.append(
                f"<div style='background:#fef2f2;border:1px solid #fecaca;"
                f"border-radius:6px;padding:8px 10px;color:#991b1b;margin-bottom:12px;'>"
                f"<b>Could not load extended details:</b> {html.escape(detail_error)}"
                f"</div>"
            )

        if details is None:
            if loading_details:
                sections.append(
                    "<p style='color:#64748b;'>Fetching full synopsis and funding details…</p>"
                )
            elif not detail_error:
                sections.append(
                    "<p style='color:#64748b;'>Click <b>Open Official Listing</b> to view the complete solicitation package.</p>"
                )
            return "".join(sections)

        # Funding summary box
        funding_rows: list[str] = []
        if details.estimated_funding:
            funding_rows.append(
                f"<b>Estimated Total Funding:</b> {html.escape(details.estimated_funding)}"
            )
        if details.award_floor or details.award_ceiling:
            floor = html.escape(details.award_floor or "Unspecified")
            ceiling = html.escape(details.award_ceiling or "Unspecified")
            funding_rows.append(f"<b>Award Range:</b> {floor} – {ceiling}")
        if details.cost_sharing is not None:
            funding_rows.append(
                f"<b>Cost Sharing Required:</b> {'Yes' if details.cost_sharing else 'No'}"
            )
        if details.funding_instruments:
            funding_rows.append(
                f"<b>Funding Instrument:</b> {html.escape(', '.join(details.funding_instruments))}"
            )
        if details.funding_categories:
            funding_rows.append(
                f"<b>Categories:</b> {html.escape(', '.join(details.funding_categories))}"
            )
        if funding_rows:
            sections.append(
                "<div style='background:#f8fafc;border:1px solid #e2e8f0;"
                "border-radius:6px;padding:10px 12px;margin-bottom:14px;line-height:1.5;'>"
                + "<br>".join(funding_rows)
                + "</div>"
            )

        if details.description:
            desc_html = html.escape(details.description).replace("\n", "<br>")
            sections.append(
                "<h4 style='color:#334155;margin:10px 0 6px 0;text-transform:uppercase;font-size:11.5px;'>"
                "Description / Synopsis</h4>"
                f"<div style='line-height:1.55;color:#1e293b;'>{desc_html}</div>"
            )

        if details.eligibility:
            elig_html = html.escape(details.eligibility).replace("\n", "<br>")
            sections.append(
                "<h4 style='color:#334155;margin:14px 0 6px 0;text-transform:uppercase;font-size:11.5px;'>"
                "Eligibility</h4>"
                f"<div style='line-height:1.5;color:#1e293b;'>{elig_html}</div>"
            )

        contact_parts: list[str] = []
        name = details.contact_name or opp.contact_name
        email = details.contact_email or opp.contact_email
        phone = details.contact_phone or opp.contact_phone
        if name:
            contact_parts.append(f"<b>Contact:</b> {html.escape(name)}")
        if email:
            safe_email = html.escape(email)
            contact_parts.append(
                f"<b>Email:</b> <a href='mailto:{safe_email}'>{safe_email}</a>"
            )
        if phone:
            contact_parts.append(f"<b>Phone:</b> {html.escape(phone)}")
        if details.additional_info_url:
            safe_url = html.escape(details.additional_info_url)
            label = html.escape(details.additional_info_label or details.additional_info_url)
            contact_parts.append(
                f"<b>Additional Info:</b> <a href='{safe_url}'>{label}</a>"
            )

        if contact_parts:
            sections.append(
                "<h4 style='color:#334155;margin:14px 0 6px 0;text-transform:uppercase;font-size:11.5px;'>"
                "Agency Contact & Links</h4>"
                "<div style='line-height:1.5;color:#1e293b;'>"
                + "<br>".join(contact_parts)
                + "</div>"
            )

        if not sections:
            sections.append(
                "<p style='color:#64748b;'>No additional summary text provided by the source API.</p>"
            )

        return "".join(sections)

    def _open_url(self) -> None:
        if self._current and self._current.url:
            QDesktopServices.openUrl(QUrl(self._current.url))

    def _copy_url(self) -> None:
        if self._current and self._current.url:
            clipboard = QGuiApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(self._current.url)
            self.url_copied.emit(self._current.url)
