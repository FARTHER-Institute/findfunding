"""Qt table model and proxy filter/sorter for federal funding opportunities."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QBrush, QColor, QFont

from findfunding.models import Opportunity, SourceId

SORT_ROLE = Qt.ItemDataRole.UserRole + 1
OPPORTUNITY_ROLE = Qt.ItemDataRole.UserRole + 2


class OpportunityTableModel(QAbstractTableModel):
    """Table model displaying normalized federal funding opportunities."""

    COLUMNS = (
        "Source",
        "Title",
        "Agency",
        "Status",
        "Close / Due",
        "Posted",
        "Number",
    )

    COL_SOURCE = 0
    COL_TITLE = 1
    COL_AGENCY = 2
    COL_STATUS = 3
    COL_CLOSE = 4
    COL_POSTED = 5
    COL_NUMBER = 6

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: list[Opportunity] = []

    def set_opportunities(self, opportunities: list[Opportunity]) -> None:
        self.beginResetModel()
        self._items = list(opportunities)
        self.endResetModel()

    def clear(self) -> None:
        self.set_opportunities([])

    def opportunity_at(self, row: int) -> Opportunity | None:
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def all_opportunities(self) -> list[Opportunity]:
        return list(self._items)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.COLUMNS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
            and 0 <= section < len(self.COLUMNS)
        ):
            return self.COLUMNS[section]
        return None

    def data(
        self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if row < 0 or row >= len(self._items):
            return None
        opp = self._items[row]

        if role == OPPORTUNITY_ROLE:
            return opp

        if role == Qt.ItemDataRole.DisplayRole:
            if col == self.COL_SOURCE:
                return opp.source_label
            if col == self.COL_TITLE:
                return opp.title
            if col == self.COL_AGENCY:
                return opp.agency
            if col == self.COL_NUMBER:
                return opp.number or "—"
            if col == self.COL_STATUS:
                return opp.status
            if col == self.COL_POSTED:
                return opp.posted_date_display or "—"
            if col == self.COL_CLOSE:
                return opp.close_date_display or "Open / TBD"

        if role == SORT_ROLE:
            if col == self.COL_SOURCE:
                return opp.source_label.lower()
            if col == self.COL_TITLE:
                return opp.title.lower()
            if col == self.COL_AGENCY:
                return opp.agency.lower()
            if col == self.COL_NUMBER:
                return opp.number.lower()
            if col == self.COL_STATUS:
                return opp.status.lower()
            if col == self.COL_POSTED:
                return opp.posted_date.isoformat() if opp.posted_date else ""
            if col == self.COL_CLOSE:
                # Place opportunities without a close date after dated deadlines
                return opp.close_date.isoformat() if opp.close_date else "9999-12-31"

        if role == Qt.ItemDataRole.ToolTipRole:
            if col == self.COL_TITLE:
                return opp.title
            if col == self.COL_AGENCY:
                return opp.agency
            if col == self.COL_NUMBER:
                return opp.number

        if role == Qt.ItemDataRole.ForegroundRole:
            if col == self.COL_SOURCE:
                color = (
                    "#1d4ed8" if opp.source is SourceId.GRANTS_GOV else "#4338ca"
                )
                return QBrush(QColor(color))
            if col == self.COL_STATUS:
                status_lower = opp.status.lower()
                if status_lower in {"posted", "active"}:
                    return QBrush(QColor("#047857"))
                if status_lower == "forecasted":
                    return QBrush(QColor("#b45309"))
                return QBrush(QColor("#64748b"))

        if role == Qt.ItemDataRole.FontRole:
            if col in (self.COL_SOURCE, self.COL_STATUS):
                font = QFont()
                font.setBold(True)
                return font

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (self.COL_SOURCE, self.COL_STATUS, self.COL_POSTED, self.COL_CLOSE):
                return int(Qt.AlignmentFlag.AlignCenter)
            return int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

        return None


class OpportunityFilterProxyModel(QSortFilterProxyModel):
    """Proxy model providing multi-column text filtering and chronological sorting."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filter_text = ""
        self.setSortRole(SORT_ROLE)
        self.setDynamicSortFilter(True)

    def set_filter_text(self, text: str) -> None:
        normalized = text.strip().lower()
        if normalized != self._filter_text:
            if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
                self.beginFilterChange()
                self._filter_text = normalized
                self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
            else:
                self._filter_text = normalized
                self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        if not self._filter_text:
            return True
        model = self.sourceModel()
        if not isinstance(model, OpportunityTableModel):
            return True
        opp = model.opportunity_at(source_row)
        if opp is None:
            return False
        haystack = " ".join(
            [
                opp.title,
                opp.agency,
                opp.number,
                opp.status,
                opp.source_label,
                " ".join(opp.category_codes),
            ]
        ).lower()
        return all(token in haystack for token in self._filter_text.split())
