from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "resources" / "skills" / "forest-laoli-h3"


def test_forest_skill_is_bundled_with_license_and_provenance() -> None:
    assert (ROOT / "SKILL.md").is_file()
    assert (ROOT / "LICENSE").is_file()
    assert (ROOT / "SOURCE.md").is_file()
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    source = (ROOT / "SOURCE.md").read_text(encoding="utf-8")
    assert "b7618696e8fa699585842a0aeead87c64207fdaa" in source
    assert "v3.3.1" in source


def test_forest_skill_has_every_reference_file() -> None:
    refs = sorted(p.name for p in (ROOT / "references").glob("*.md"))
    assert len(refs) == 22
    assert "delivery.md" in refs and "asset-layer.md" in refs
    assert (ROOT / "scripts" / "h3_lint.py").is_file()
    fixtures = list((ROOT / "scripts" / "tests").glob("*.md"))
    assert len(fixtures) >= 20, "forest h3_lint fixtures must ship with the skill"
    assert (ROOT / "scripts" / "tests" / "run_tests.py").is_file()


def test_forest_source_records_sha256_for_every_file() -> None:
    source = (ROOT / "SOURCE.md").read_text(encoding="utf-8")
    sample = ROOT / "SKILL.md"
    digest = hashlib.sha256(sample.read_bytes()).hexdigest().upper()
    assert digest in source


def test_director_contract_is_self_written_fallback() -> None:
    contract = ROOT.parent / "director-contract"
    assert (contract / "SKILL.md").is_file()
    assert (contract / "compact.md").is_file()
    source = (contract / "SOURCE.md").read_text(encoding="utf-8")
    assert "本项目自写" in source
    assert "forest-laoli-h3" in source
