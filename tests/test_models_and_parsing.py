"""Tests for parsing helpers and persistent settings storage."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from findfunding.config import AppSettings, SettingsStore
from findfunding.services.base import (
    format_currency,
    html_to_plain_text,
    parse_flexible_date,
)


def test_html_to_plain_text_cleans_tags_and_entities() -> None:
    raw = (
        "<p>Federal <strong>RFP</strong> &amp; Grant&nbsp;Notice</p>"
        "<ul><li>Item one</li><li>Item two</li></ul>"
    )
    cleaned = html_to_plain_text(raw)
    assert "Federal RFP & Grant Notice" in cleaned
    assert "• Item one" in cleaned
    assert "• Item two" in cleaned
    assert "<p>" not in cleaned


def test_parse_flexible_date_supports_federal_formats() -> None:
    assert parse_flexible_date("10/27/2026") == date(2026, 10, 27)
    assert parse_flexible_date("2026-05-29T18:00:00-04:00") == date(2026, 5, 29)
    assert parse_flexible_date("2026-12-01") == date(2026, 12, 1)
    assert parse_flexible_date("Feb 09, 2027 12:00:00 AM EST") == date(2027, 2, 9)
    assert parse_flexible_date("") is None
    assert parse_flexible_date(None) is None


def test_format_currency_normalizes_numbers() -> None:
    assert format_currency("750000") == "$750,000"
    assert format_currency("750,000") == "$750,000"
    assert format_currency(125000.5) == "$125,000.50"
    assert format_currency("0") == ""
    assert format_currency(None) == ""


def test_settings_store_roundtrip_and_env_fallback(tmp_path: Path, monkeypatch) -> None:
    config_file = tmp_path / "settings.json"
    store = SettingsStore(config_path=config_file)

    monkeypatch.delenv("SAM_API_KEY", raising=False)
    monkeypatch.delenv("SAM_GOV_API_KEY", raising=False)
    defaults = store.load()
    assert defaults.sam_api_key == ""
    assert defaults.has_sam_api_key() is False

    monkeypatch.setenv("SAM_API_KEY", "env-secret-key")
    assert defaults.effective_sam_api_key() == "env-secret-key"
    assert defaults.has_sam_api_key() is True

    updated = AppSettings(
        sam_api_key="saved-key-123",
        sam_lookback_days=90,
        enable_grants_gov=True,
        enable_sam_gov=True,
        max_results_per_source=100,
    )
    store.save(updated)

    loaded = store.load()
    assert loaded.sam_api_key == "saved-key-123"
    assert loaded.effective_sam_api_key() == "saved-key-123"
    assert loaded.sam_lookback_days == 90
    assert loaded.enable_sam_gov is True
    assert loaded.max_results_per_source == 100
