"""Settings dialog for configuring SAM.gov API access and search defaults."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from findfunding.config import (
    AppSettings,
    MAX_SAM_LOOKBACK_DAYS,
    MIN_SAM_LOOKBACK_DAYS,
)


class SettingsDialog(QDialog):
    """Modal dialog for managing SAM.gov API key and lookback window."""

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("FindFunding Settings")
        self.setMinimumWidth(500)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("SAM.gov Contract Opportunities API")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0f172a;")
        layout.addWidget(title)

        help_text = QLabel(
            "Grants.gov works out of the box with no API key. "
            "To also search federal contract RFPs on SAM.gov, enter your free SAM.gov Public API Key:\n"
            "1. Sign in at <a href='https://sam.gov/'>sam.gov</a> (using Login.gov).\n"
            "2. Open <b>Profile → Account Details</b>.\n"
            "3. Under <b>Public API Key</b>, request and copy your key."
        )
        help_text.setWordWrap(True)
        help_text.setOpenExternalLinks(True)
        help_text.setTextFormat(Qt.TextFormat.RichText)
        help_text.setStyleSheet("color: #475569; line-height: 1.4;")
        layout.addWidget(help_text)

        form = QFormLayout()
        form.setSpacing(10)

        key_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setObjectName("ApiKeyInput")
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("Paste your SAM.gov Public API key...")
        self.api_key_input.setText(self._settings.sam_api_key)
        key_row.addWidget(self.api_key_input, 1)

        self.show_key_checkbox = QCheckBox("Show")
        self.show_key_checkbox.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.show_key_checkbox)

        form.addRow("SAM.gov API Key:", key_row)

        self.lookback_spin = QSpinBox()
        self.lookback_spin.setRange(MIN_SAM_LOOKBACK_DAYS, MAX_SAM_LOOKBACK_DAYS)
        self.lookback_spin.setValue(self._settings.sam_lookback_days)
        self.lookback_spin.setSuffix(" days")
        self.lookback_spin.setToolTip(
            "SAM.gov requires a posted date range of at most 365 days."
        )
        form.addRow("SAM.gov Search Window:", self.lookback_spin)

        layout.addLayout(form)

        env_key = os.environ.get("SAM_API_KEY") or os.environ.get("SAM_GOV_API_KEY")
        if env_key and not self._settings.sam_api_key:
            env_note = QLabel(
                "Note: A SAM.gov API key is currently detected from your environment variable."
            )
            env_note.setStyleSheet("color: #047857; font-size: 12px;")
            env_note.setWordWrap(True)
            layout.addWidget(env_note)

        button_row = QHBoxLayout()
        self.clear_btn = QPushButton("Clear Key")
        self.clear_btn.setObjectName("SecondaryButton")
        self.clear_btn.clicked.connect(self.api_key_input.clear)
        button_row.addWidget(self.clear_btn)

        button_row.addStretch(1)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("SecondaryButton")
        self.cancel_btn.clicked.connect(self.reject)
        button_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("SearchButton")
        self.save_btn.clicked.connect(self.accept)
        button_row.addWidget(self.save_btn)

        layout.addLayout(button_row)

    def _toggle_key_visibility(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.api_key_input.setEchoMode(mode)

    def updated_settings(self) -> AppSettings:
        """Return a new AppSettings reflecting dialog inputs."""
        new_key = self.api_key_input.text().strip()
        enable_sam = self._settings.enable_sam_gov or bool(new_key)
        return AppSettings(
            sam_api_key=new_key,
            sam_lookback_days=self.lookback_spin.value(),
            enable_grants_gov=self._settings.enable_grants_gov,
            enable_sam_gov=enable_sam,
            max_results_per_source=self._settings.max_results_per_source,
        )
