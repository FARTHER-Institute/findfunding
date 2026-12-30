"""CLI and desktop entry point for FindFunding."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from findfunding.ui.main_window import MainWindow
from findfunding.ui.theme import APP_STYLESHEET


def main() -> int:
    """Launch the FindFunding PySide6 desktop application."""
    app = QApplication(sys.argv)
    app.setApplicationName("FindFunding")
    app.setOrganizationName("FARTHER-Institute")
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
