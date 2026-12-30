from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import SettingsStore
from app.engine import EngineManager
from app.events import EventBus
from app.server import AppContext, create_app
from app.services import EngineService
from tests.conftest import LOOPBACK_CLIENT, session_cookie

TOKEN = "test-token"


@pytest.fixture()
def api(tmp_path, monkeypatch, fake_probe):
    monkeypatch.setenv("TELA_DATA_DIR", str(tmp_path / "data"))
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    engine = EngineManager(root=tmp_path / "engines" / "tela")
    bus = EventBus()
    ctx = AppContext(
        settings=settings,
        engine=engine,
        bus=bus,
        service=EngineService(engine, bus),
        token=TOKEN,
        port=8794,
        jobs_root=tmp_path / "data" / "jobs",
        library_root=tmp_path / "data" / "library",
    )
    with TestClient(create_app(ctx), client=LOOPBACK_CLIENT) as client:
        client.cookies.set("tela_session", session_cookie(TOKEN))
        yield client, ctx, tmp_path


def test_director_patch_assets_only_marks_later_stages(api) -> None:
    client, ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={
            "entry": "idea",
            "title": "凶宅",
            "idea": "一句话",
            "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
        },
    )
    project_id = created.json()["project"]["id"]
    project = ctx.director.load(project_id)
    project["stages"].update(
        {"g0": "confirmed", "script": "confirmed", "assets": "done", "shots": "confirmed", "compile": "confirmed"}
    )
    ctx.director.save(project)
    response = client.patch(
        f"/api/director/projects/{project_id}",
        json={
            "assets": {
                "items": [
                    {"role": "character", "name": "顾深", "seed": 1, "prompt": "p", "definition": "d"}
                ],
                "budget": 9,
                "warnings": [],
            }
        },
    )
    assert response.status_code == 200, response.text
    stages = response.json()["project"]["stages"]
    assert stages["script"] == "confirmed"
    assert stages["assets"] == "ready"
    assert stages["shots"] == "stale"
    assert stages["compile"] == "stale"


def test_director_patch_thinking_persists_without_touching_stages(api) -> None:
    client, ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={"entry": "idea", "title": "凶宅", "idea": "一句话", "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"}},
    )
    project_id = created.json()["project"]["id"]
    assert created.json()["project"]["llm"]["thinking"] == "off"
    project = ctx.director.load(project_id)
    project["stages"].update({"g0": "confirmed", "outline": "done"})
    ctx.director.save(project)
    response = client.patch(
        f"/api/director/projects/{project_id}",
        json={"llm": {"thinking": "high"}},
    )
    assert response.status_code == 200, response.text
    payload = response.json()["project"]
    assert payload["llm"]["thinking"] == "high"
    assert payload["stages"]["outline"] == "done"
    assert ctx.director.load(project_id)["llm"]["thinking"] == "high"


def test_director_service_readiness_comes_from_the_model_catalog(api, monkeypatch) -> None:
    _client, ctx, _tmp = api
    monkeypatch.setattr(
        ctx.models,
        "scan",
        lambda: {
            "roles": {
                "diffusion": [{"name": "ideogram_4.6_bf16.safetensors", "modelFamily": "ideogram4"}],
                "upscale": [
                    {
                        "name": "relayvsr_x2_lightx2v_int8_convrot.safetensors",
                        "path": "F:/models/upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
                    }
                ],
                "vae": [
                    {
                        "name": "relayvsr_flash_vae_x2_fp32.safetensors",
                        "path": "F:/models/vae/relayvsr_flash_vae_x2_fp32.safetensors",
                    }
                ],
            }
        },
    )
    assert ctx.directorservice._ideogram_ready() is True
    model, vae = ctx.directorservice._upscaler_provider()
    assert model.endswith("relayvsr_x2_lightx2v_int8_convrot.safetensors")
    assert vae.endswith("relayvsr_flash_vae_x2_fp32.safetensors")


def test_director_options_returns_readiness(api) -> None:
    client, _ctx, _tmp = api
    response = client.get("/api/director/options")
    assert response.status_code == 200, response.text
    body = response.json()
    assert "aspects" in body and "resolutions" in body and "dimensions" in body
    assert "ideogram" in body and "upscale" in body
    g0 = body["g0"]
    assert g0["modes"] == ["T2VA", "I2VA", "L2VA", "FL2VA", "Ref2VA"]
    assert [tier["id"] for tier in g0["modelTiers"]] == ["H3", "H3-Highspeed", "H3-Lite"]
    highspeed = next(tier for tier in g0["modelTiers"] if tier["id"] == "H3-Highspeed")
    assert highspeed["maxSeconds"] == 30 and 30 in highspeed["durationTiers"]
    assert [mode["id"] for mode in g0["assetModes"]] == ["M1", "M2"]
    assert len(g0["styleCards"]) == 24
    assert g0["styleCards"][0]["id"] == "01" and g0["styleCards"][0]["name"]


def test_director_project_crud(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={
            "entry": "idea",
            "title": "凶宅",
            "idea": "一句话",
            "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
        },
    )
    assert created.status_code == 200, created.text
    project = created.json()["project"]
    project_id = project["id"]
    assert project["entry"] == "idea"
    listed = client.get("/api/director/projects").json()["projects"]
    assert listed[0]["id"] == project_id
    patched = client.patch(f"/api/director/projects/{project_id}", json={"title": "改名"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["project"]["title"] == "改名"
    deleted = client.delete(f"/api/director/projects/{project_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/director/projects/{project_id}").status_code == 404


def test_director_render_settings_patch_normalizes(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={
            "entry": "idea",
            "title": "render settings",
            "idea": "one line",
            "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
        },
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["project"]["id"]
    response = client.patch(
        f"/api/director/projects/{project_id}/render-settings",
        json={"megapixels": 0.8, "selfLift": {"enabled": False}},
    )
    assert response.status_code == 200, response.text
    render = response.json()["project"]["render"]
    assert render["megapixels"] == 0.8
    assert render["selfLift"]["enabled"] is False
    assert render["checkpoint"] == ""


def test_director_unknown_project_maps_to_404(api) -> None:
    client, _ctx, _tmp = api
    response = client.get("/api/director/projects/dr-missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DIRECTOR_NOT_FOUND"


def test_director_skip_script_check_route(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={
            "entry": "script",
            "title": "凶宅",
            "script": "顾深：你早就知道了。",
            "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
        },
    )
    project_id = created.json()["project"]["id"]
    response = client.post(f"/api/director/projects/{project_id}/script/skip")
    assert response.status_code == 200, response.text
    assert response.json()["project"]["scriptCheck"]["status"] == "skipped"


def test_director_render_requires_confirmed_compile(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={
            "entry": "idea",
            "title": "凶宅",
            "idea": "一句话",
            "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"},
        },
    )
    project_id = created.json()["project"]["id"]
    response = client.post(f"/api/director/projects/{project_id}/render")
    assert response.status_code == 400
    assert response.json()["error"]["code"] in {"DIRECTOR_G0_REQUIRED", "DIRECTOR_SHOTS_NOT_CONFIRMED"}
