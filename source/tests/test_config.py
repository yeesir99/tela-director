from __future__ import annotations

from pathlib import Path

from app.config import DEFAULT_SETTINGS, SettingsStore


def test_default_settings_has_director_section() -> None:
    section = DEFAULT_SETTINGS["director"]
    assert section == {"skillDir": "", "refsPerStage": 12, "charBudget": 12000}


def test_settings_round_trip_director(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    store.update({"director": {"charBudget": 4000, "refsPerStage": 3}})
    assert SettingsStore(tmp_path / "settings.json").section("director") == {
        "skillDir": "",
        "refsPerStage": 3,
        "charBudget": 4000,
    }
