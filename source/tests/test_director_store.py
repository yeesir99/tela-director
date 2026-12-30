from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Thread

import pytest

from app.director import (
    DEFAULT_RENDER,
    DirectorError,
    DirectorStore,
    new_director_id,
    normalize_assets,
    normalize_g0,
    normalize_render,
)


def _project() -> dict:
    return {
        "title": "凶宅",
        "entry": "idea",
        "idea": "一句话",
        "script": "",
        "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
    }


def test_new_director_id_shape() -> None:
    value = new_director_id()
    assert value.startswith("dr-")
    assert len(value) == len("dr-20261228-183512-041-001")


def test_store_create_load_list_delete(tmp_path: Path) -> None:
    store = DirectorStore(tmp_path / "director", output_dir_provider=lambda: tmp_path / "output")
    project = store.create(**_project())
    project_id = project["id"]
    assert project["schema"] == 1
    assert project["render"] == DEFAULT_RENDER
    assert project["stages"]["g0"] == "idle"
    assert (tmp_path / "director" / project_id / "project.json").is_file()
    assert [item["id"] for item in store.list()] == [project_id]
    media = store.media_dir(project_id, "raw", "assets")
    assert media.is_dir()
    store.delete(project_id)
    assert store.list() == []
    with pytest.raises(DirectorError) as caught:
        store.load(project_id)
    assert caught.value.code == "DIRECTOR_NOT_FOUND"


def test_store_skips_corrupt_projects(tmp_path: Path) -> None:
    store = DirectorStore(tmp_path / "director")
    project = store.create(**_project())
    broken = tmp_path / "director" / "dr-broken" / "project.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("{not json", encoding="utf-8")
    assert [item["id"] for item in store.list()] == [project["id"]]


def test_store_rejects_bad_id(tmp_path: Path) -> None:
    store = DirectorStore(tmp_path / "director")
    with pytest.raises(DirectorError) as caught:
        store.load("../escape")
    assert caught.value.code == "DIRECTOR_ID_INVALID"


def test_normalize_g0_defaults() -> None:
    g0 = normalize_g0({"aspect": "9:16", "styleBase": "BASE_ANIME"})
    assert g0["mode"] == "Ref2VA"
    assert g0["modelTier"] == "H3"
    assert g0["durationTier"] == 8
    assert g0["assetMode"] == "M2"
    assert g0["seam"] == "hard-cut"
    assert g0["language"] == "zh"


def test_normalize_g0_rejects_bad_values() -> None:
    with pytest.raises(DirectorError) as caught:
        normalize_g0({"aspect": "auto", "styleBase": "BASE_ANIME"})
    assert caught.value.code == "DIRECTOR_G0_INVALID"
    with pytest.raises(DirectorError):
        normalize_g0({"aspect": "9:16", "styleBase": "BASE_ANIME", "durationTier": 30})
    with pytest.raises(DirectorError):
        normalize_g0({"aspect": "9:16", "styleBase": ""})


def test_normalize_assets_compacts_slots_and_marks_overflow() -> None:
    items = [
        {"role": "character", "name": "顾深", "seed": 1, "prompt": "p", "definition": "d"},
        {"role": "scene", "name": "书房", "prompt": "p", "definition": "d"},
        {"role": "prop", "name": "冥币", "prompt": "p", "definition": "d"},
        {"role": "frame", "name": "开场构图", "anchor": "first", "prompt": "p", "definition": "d"},
    ]
    normalized = normalize_assets(items)
    assert [item["id"] for item in normalized["items"]] == ["a1", "a2", "a3", "a4"]
    assert [item["slot"] for item in normalized["items"]] == [1, 2, 3, 4]
    assert normalized["items"][3]["anchor"] == "first"
    assert normalized["items"][0]["aspect"] == "4:3"
    assert normalized["items"][1]["aspect"] == "9:16"
    assert normalized["items"][2]["aspect"] == "1:1"


def test_normalize_assets_overflow_to_text_only() -> None:
    items = [
        {"role": "prop", "name": f"道具{i}", "prompt": "p", "definition": "d"}
        for i in range(1, 12)
    ]
    normalized = normalize_assets(items)
    assert sum(1 for item in normalized["items"] if item["slot"]) == 9
    assert all(item["slot"] is None and item["textOnly"] for item in normalized["items"][9:])


def test_normalize_assets_preserves_explicit_text_only_without_consuming_a_slot() -> None:
    items = [
        {"role": "prop", "name": "Letter", "textOnly": True, "definition": "A wet letter"},
        {"role": "character", "name": "Hero", "seed": 1, "prompt": "p", "definition": "d"},
    ]
    normalized = normalize_assets(items)
    letter, hero = normalized["items"]
    assert letter["slot"] is None
    assert letter["textOnly"] is True
    assert letter["status"] == "text-only"
    assert hero["slot"] == 1


def test_normalize_render_defaults_and_clamps() -> None:
    render = normalize_render({"megapixels": 0.3, "selfLift": {"enabled": False}})
    assert render["megapixels"] == 0.3
    assert render["selfLift"]["enabled"] is False
    assert render["selfLift"]["scale"] == 2.0
    with pytest.raises(DirectorError):
        normalize_render({"megapixels": 4.0})


def test_store_update_serializes_concurrent_mutations(tmp_path: Path) -> None:
    store = DirectorStore(tmp_path / "director")
    project = store.create(**_project())
    store.update(project["id"], lambda current: {**current, "counter": 0})

    def increment_many(_worker: int) -> None:
        for _ in range(25):
            def increment(current: dict) -> dict:
                current["counter"] = int(current.get("counter") or 0) + 1
                return current

            store.update(project["id"], increment)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(increment_many, range(8)))

    assert store.load(project["id"])["counter"] == 200


def test_store_list_uses_the_same_lock_as_project_writes(tmp_path: Path) -> None:
    store = DirectorStore(tmp_path / "director")
    store.create(**_project())
    started = Event()
    finished = Event()

    def list_projects() -> None:
        started.set()
        store.list()
        finished.set()

    store._lock.acquire()
    worker = Thread(target=list_projects, daemon=True)
    worker.start()
    try:
        assert started.wait(1)
        assert not finished.wait(0.05)
    finally:
        store._lock.release()

    assert finished.wait(2)
    worker.join(timeout=2)
    assert not worker.is_alive()
