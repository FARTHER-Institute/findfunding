"""Persistent user configuration for FindFunding."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


DEFAULT_SAM_LOOKBACK_DAYS = 180
MIN_SAM_LOOKBACK_DAYS = 7
MAX_SAM_LOOKBACK_DAYS = 365


def default_config_dir() -> Path:
    """Return a platform-appropriate configuration directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "findfunding"


@dataclass
class AppSettings:
    """Persisted desktop application settings."""

    sam_api_key: str = ""
    sam_lookback_days: int = DEFAULT_SAM_LOOKBACK_DAYS
    enable_grants_gov: bool = True
    enable_sam_gov: bool = False
    max_results_per_source: int = 50

    def effective_sam_api_key(self) -> str:
        """Return configured SAM.gov API key, falling back to environment variables."""
        saved = self.sam_api_key.strip()
        if saved:
            return saved
        return (
            os.environ.get("SAM_API_KEY", "").strip()
            or os.environ.get("SAM_GOV_API_KEY", "").strip()
        )

    def has_sam_api_key(self) -> bool:
        return bool(self.effective_sam_api_key())


class SettingsStore:
    """Reads and writes AppSettings to a JSON file in the user config directory."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or (default_config_dir() / "settings.json")

    def load(self) -> AppSettings:
        """Load persisted settings, returning defaults if absent or malformed."""
        if not self.config_path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return AppSettings()
        except (OSError, json.JSONDecodeError):
            return AppSettings()

        lookback = raw.get("sam_lookback_days", DEFAULT_SAM_LOOKBACK_DAYS)
        try:
            lookback_int = max(
                MIN_SAM_LOOKBACK_DAYS, min(MAX_SAM_LOOKBACK_DAYS, int(lookback))
            )
        except (TypeError, ValueError):
            lookback_int = DEFAULT_SAM_LOOKBACK_DAYS

        max_results = raw.get("max_results_per_source", 50)
        try:
            max_results_int = max(10, min(200, int(max_results)))
        except (TypeError, ValueError):
            max_results_int = 50

        return AppSettings(
            sam_api_key=str(raw.get("sam_api_key", "")).strip(),
            sam_lookback_days=lookback_int,
            enable_grants_gov=bool(raw.get("enable_grants_gov", True)),
            enable_sam_gov=bool(raw.get("enable_sam_gov", False)),
            max_results_per_source=max_results_int,
        )

    def save(self, settings: AppSettings) -> None:
        """Persist settings to disk with restricted permissions where supported."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(settings)
        self.config_path.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        try:
            os.chmod(self.config_path, 0o600)
        except OSError:
            pass
