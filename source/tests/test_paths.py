from __future__ import annotations

from pathlib import Path

from app import paths


def test_director_dir_lives_under_data_root(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TELA_DATA_DIR", str(tmp_path / "data"))
    assert paths.director_dir() == tmp_path / "data" / "director"


def test_director_skill_dir_prefers_bundled(tmp_path: Path, monkeypatch) -> None:
    bundled = tmp_path / "resources" / "skills" / "forest-laoli-h3"
    (bundled / "references").mkdir(parents=True)
    (bundled / "SKILL.md").write_text("skill", encoding="utf-8")
    monkeypatch.setattr(paths, "resource_root", lambda: tmp_path)
    assert paths.director_skill_dir() == bundled


def test_director_skill_dir_falls_back_to_app_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(paths, "resource_root", lambda: tmp_path / "nope")
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path / "app")
    expected = tmp_path / "app" / "resources" / "skills" / "forest-laoli-h3"
    expected.mkdir(parents=True)
    assert paths.director_skill_dir() == expected


def test_brand_is_renamed_without_changing_upgrade_identity() -> None:
    assert paths.APP_NAME == "TelaDirector"
    assert paths.APP_TITLE == "TelaDirector"
    assert paths.APP_EXE == "TelaDirector.exe"
    assert paths.PREVIOUS_EXE == "TelaDesktop.exe"
    # The NSIS registry identity is intentionally stable for in-place upgrades.
    assert paths.APP_ID == "TelaStudio"
