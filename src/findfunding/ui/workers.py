"""Background QRunnable workers for non-blocking federal API searches and detail loads."""

from __future__ import annotations

from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal

from findfunding.models import Opportunity, SearchQuery
from findfunding.services.aggregator import FundingSearchAggregator


class SearchWorkerSignals(QObject):
    """Qt signals emitted by SearchTask on completion or failure."""

    completed = Signal(int, object)  # generation_id, AggregatedSearchResult
    failed = Signal(int, str)  # generation_id, error_message
    finished = Signal(int)  # generation_id


class SearchTask(QRunnable):
    """Runs a multi-source federal RFP search on a QThreadPool worker thread."""

    def __init__(
        self,
        generation: int,
        aggregator: FundingSearchAggregator,
        query: SearchQuery,
        cancel_event: Event | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self.generation = generation
        self._aggregator = aggregator
        self._query = query
        self._cancel_event = cancel_event or Event()
        self.signals = SearchWorkerSignals()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            if self._cancel_event.is_set():
                return
            result = self._aggregator.search(self._query)
            if not self._cancel_event.is_set():
                self.signals.completed.emit(self.generation, result)
        except Exception as exc:  # pragma: no cover - defensive guard
            if not self._cancel_event.is_set():
                self.signals.failed.emit(self.generation, str(exc))
        finally:
            self.signals.finished.emit(self.generation)


class DetailWorkerSignals(QObject):
    """Qt signals emitted by DetailTask on completion or failure."""

    loaded = Signal(str, object)  # unique_key, OpportunityDetails
    failed = Signal(str, str)  # unique_key, error_message
    finished = Signal(str)  # unique_key


class DetailTask(QRunnable):
    """Fetches extended RFP details for a selected opportunity on a worker thread."""

    def __init__(
        self,
        aggregator: FundingSearchAggregator,
        opportunity: Opportunity,
        cancel_event: Event | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self._aggregator = aggregator
        self._opportunity = opportunity
        self._cancel_event = cancel_event or Event()
        self.signals = DetailWorkerSignals()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        key = self._opportunity.unique_key
        try:
            if self._cancel_event.is_set():
                return
            details = self._aggregator.fetch_details(self._opportunity)
            if not self._cancel_event.is_set():
                self.signals.loaded.emit(key, details)
        except Exception as exc:
            if not self._cancel_event.is_set():
                self.signals.failed.emit(key, str(exc))
        finally:
            self.signals.finished.emit(key)
