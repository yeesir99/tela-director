"""Director workbench storage and project normalization.

One JSON document per project under ``<data_root>/director/<id>/project.json``;
asset images and per-shot media live beside it.  The store mirrors ``MvStore``:
validated ASCII ids, atomic writes, a 4 MiB ceiling, corrupt files skipped by
``list()``, and both the data tree and the user-facing output tree removed on
delete.
"""

from __future__ import annotations

import itertools
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .director_styles import STYLE_CARD_IDS
from .paths import director_dir
from .llm_common import normalize_thinking_level
from .util import atomic_write_text, now_iso, read_json

DIRECTOR_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
RESERVED_IDS = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
    "options",
    "projects",
    "preview",
    "render",
    "stop",
    "merge",
    "export",
}
MAX_PROJECT_BYTES = 4 * 1024 * 1024
DIRECTOR_STAGES = ("g0", "outline", "script", "assets", "shots", "compile", "render")
STAGE_STATUSES = {"idle", "ready", "running", "done", "confirmed", "failed", "stale"}
ASSET_ROLES = {"character", "scene", "prop", "frame", "group"}
ASSET_STATUSES = {"pending", "rendering", "rendered", "failed", "text-only"}
SHOT_STATUSES = {"pending", "queued", "rendering", "succeeded", "failed", "cancelled", "interrupted"}
BUDGET_SLOTS = 9

DEFAULT_LLM: dict[str, Any] = {"thinking": "off"}
DEFAULT_RENDER: dict[str, Any] = {
    "checkpoint": "",
    "quantDit": "int8",
    "aspect": "9:16",
    "megapixels": 0.5,
    "lora": "",
    "sampler": "euler",
    "steps": 8,
    "selfLift": {"enabled": True, "stage1Steps": 5, "scale": 2.0},
    "locked": False,
}

DEFAULT_G0: dict[str, Any] = {
    "mode": "Ref2VA",
    "modelTier": "H3",
    "aspect": "9:16",
    "durationTier": 8,
    "styleBase": "",
    "styleCard": "",
    "assetMode": "M2",
    "seam": "hard-cut",
    "language": "zh",
}

DIRECTOR_MODES = ("T2VA", "I2VA", "L2VA", "FL2VA", "Ref2VA")
MODEL_TIERS = ("H3", "H3-Highspeed", "H3-Lite")
DURATION_TIERS_BY_MODEL: dict[str, tuple[int, ...]] = {
    "H3": (4, 5, 8, 10, 12, 15),
    "H3-Highspeed": (4, 5, 8, 10, 12, 15, 20, 25, 30),
    "H3-Lite": (4, 5, 8, 10, 12, 15),
}
MODEL_MAX_SECONDS = {tier: max(tiers) for tier, tiers in DURATION_TIERS_BY_MODEL.items()}
# h3_lint.py's ``--model`` vocabulary.
MODEL_LINT_KEYS = {"H3": "h3", "H3-Highspeed": "h3-highspeed", "H3-Lite": "h3-lite"}
ASSET_MODES = ("M1", "M2")
_ASPECTS = ("9:16", "16:9")
_DURATION_TIERS = DURATION_TIERS_BY_MODEL["H3"]
_SEAMS = ("hard-cut", "tail-anchor", "empty-transition")
_STYLE_BASES = ("BASE_LIVE", "BASE_ANIME", "BASE_2D", "BASE_INK")
_ROLE_DEFAULTS = {
    "character": {"aspect": "4:3", "megapixels": 2.0},
    "scene": {"aspect": "9:16", "megapixels": 2.0},
    "prop": {"aspect": "1:1", "megapixels": 1.0},
    "frame": {"aspect": "9:16", "megapixels": 2.0},
    "group": {"aspect": "16:9", "megapixels": 2.0},
}

_ID_COUNTER = itertools.count(1)
_ID_LOCK = threading.Lock()


class DirectorError(ValueError):
    """A user-correctable director problem; the API maps ``code`` to a status."""

    def __init__(self, message: str, code: str = "DIRECTOR_INVALID", detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail


def valid_director_id(value: Any) -> bool:
    text = str(value or "")
    if not DIRECTOR_ID_RE.match(text):
        return False
    return text.split(".")[0].lower() not in RESERVED_IDS


def _sanitize_id(value: Any) -> str:
    if not valid_director_id(value):
        raise DirectorError(f"导演项目标识不合法：{value}", "DIRECTOR_ID_INVALID")
    return str(value)


def new_director_id() -> str:
    with _ID_LOCK:
        seq = next(_ID_COUNTER)
    now = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return f"dr-{stamp}-{int(now * 1000) % 1000:03d}-{seq % 1000:03d}"


def normalize_g0(raw: Any, *, aspect: str = "") -> dict[str, Any]:
    """Merge and validate the six G0 locks (模式 / 模型档 / 画幅 / 时长 / 画风 / 素材形态)."""
    out = dict(DEFAULT_G0)
    if isinstance(raw, dict):
        out.update({key: raw[key] for key in DEFAULT_G0 if key in raw})
    if aspect:
        out["aspect"] = aspect
    if out["aspect"] not in _ASPECTS:
        raise DirectorError(f"不支持的画幅：{out['aspect']}", "DIRECTOR_G0_INVALID")
    if out["mode"] not in DIRECTOR_MODES:
        raise DirectorError(f"不支持的模式：{out['mode']}（只能 T2VA / I2VA / L2VA / FL2VA / Ref2VA）", "DIRECTOR_G0_INVALID")
    if out["modelTier"] not in MODEL_TIERS:
        raise DirectorError(f"不支持的模型档：{out['modelTier']}（只能 H3 / H3-Highspeed / H3-Lite）", "DIRECTOR_G0_INVALID")
    try:
        tier = int(out["durationTier"])
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("时长档不合法", "DIRECTOR_G0_INVALID") from None
    allowed = DURATION_TIERS_BY_MODEL[str(out["modelTier"])]
    if tier not in allowed:
        raise DirectorError(
            f"{out['modelTier']} 的时长档只能是 {'/'.join(str(x) for x in allowed)}",
            "DIRECTOR_G0_INVALID",
        )
    out["durationTier"] = tier
    if str(out.get("styleBase") or "") not in _STYLE_BASES:
        raise DirectorError("请选择画风基底", "DIRECTOR_G0_INVALID")
    style_card = str(out.get("styleCard") or "").strip()
    if style_card and style_card not in STYLE_CARD_IDS:
        raise DirectorError("影调美术卡只能是 01–24 或留空", "DIRECTOR_G0_INVALID")
    out["styleCard"] = style_card
    if out["assetMode"] not in ASSET_MODES:
        raise DirectorError("素材形态只能是 M1（纯文字档）或 M2（参考图档）", "DIRECTOR_G0_INVALID")
    if out["seam"] not in _SEAMS:
        raise DirectorError("段缝策略不合法", "DIRECTOR_G0_INVALID")
    if out["language"] not in {"zh", "en"}:
        raise DirectorError("剧本语言只能是 zh 或 en", "DIRECTOR_G0_INVALID")
    return out


def max_duration_for(model_tier: Any) -> int:
    """Longest single generation allowed for the selected H3 model tier."""
    return int(MODEL_MAX_SECONDS.get(str(model_tier or "H3"), 15))


def lint_model_for(model_tier: Any) -> str:
    return MODEL_LINT_KEYS.get(str(model_tier or "H3"), "h3")


def normalize_llm(raw: Any) -> dict[str, Any]:
    out = dict(DEFAULT_LLM)
    if isinstance(raw, dict):
        out["thinking"] = normalize_thinking_level(raw.get("thinking"))
    return out


def normalize_render(raw: Any) -> dict[str, Any]:
    out = dict(DEFAULT_RENDER)
    out["selfLift"] = dict(DEFAULT_RENDER["selfLift"])
    if isinstance(raw, dict):
        for key in DEFAULT_RENDER:
            if key == "selfLift":
                continue
            if key in raw:
                out[key] = raw[key]
        if isinstance(raw.get("selfLift"), dict):
            out["selfLift"].update(
                {key: raw["selfLift"][key] for key in DEFAULT_RENDER["selfLift"] if key in raw["selfLift"]}
            )
    try:
        megapixels = float(out.get("megapixels") or 0.5)
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("分辨率不合法", "DIRECTOR_G0_INVALID") from None
    if not 0.2 <= megapixels <= 1.0:
        raise DirectorError("分辨率必须在 0.2–1.0 MP 之间", "DIRECTOR_G0_INVALID")
    out["megapixels"] = megapixels
    try:
        steps = int(out.get("steps") or 8)
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("步数不合法", "DIRECTOR_G0_INVALID") from None
    out["steps"] = max(1, min(100, steps))
    out["locked"] = bool(out.get("locked"))
    return out


def asset_is_text_only(raw: dict[str, Any]) -> bool:
    """Treat a prompt-less, slot-less asset as a text-only fallback.

    Models often follow the text-only contract semantically (``prompt: null``,
    ``slot: null`` and ``usage: "文字档兜底"``) but forget the explicit
    ``textOnly`` flag. Rejecting those entries as missing prompts sends the
    stage into a repair loop that can exhaust the local context.
    """
    if bool(raw.get("textOnly")):
        return True
    if str(raw.get("prompt") or "").strip():
        return False
    usage = str(raw.get("usage") or "").lower()
    if "文字" in usage or "text" in usage:
        return True
    return raw.get("slot") in (None, "")


def normalize_assets(items: Any, *, aspect: str = "9:16", start_index: int = 0) -> dict[str, Any]:
    """Compact slots to ``1..9`` (in list order) and downgrade overflow entries."""
    source = [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    result: list[dict[str, Any]] = []
    slot = 0
    for offset, raw in enumerate(source, start=start_index + 1):
        role = str(raw.get("role") or "")
        if role not in ASSET_ROLES:
            raise DirectorError(f"第 {offset} 个资产的角色不合法：{role}", "DIRECTOR_ASSET_ROLE_INVALID")
        defaults = _ROLE_DEFAULTS[role]
        explicit_text_only = asset_is_text_only(raw)
        try:
            megapixels = float(raw.get("megapixels") or defaults["megapixels"])
        except (TypeError, ValueError, OverflowError):
            megapixels = float(defaults["megapixels"])
        entry = {
            "id": str(raw.get("id") or f"a{offset}"),
            "slot": None,
            "role": role,
            "name": str(raw.get("name") or "").strip(),
            "seed": raw.get("seed"),
            "aspect": str(raw.get("aspect") or (aspect if role in {"scene", "frame"} else defaults["aspect"])),
            "megapixels": megapixels,
            "prompt": str(raw.get("prompt") or ""),
            "definition": str(raw.get("definition") or ""),
            "usage": str(raw.get("usage") or ""),
            "anchor": str(raw.get("anchor") or "") if role == "frame" else "",
            "textOnly": explicit_text_only,
            "status": "text-only" if explicit_text_only else str(raw.get("status") or "pending"),
            "error": "",
            "image": {"raw": "", "path": "", "width": 0, "height": 0, "scale": 2},
        }
        existing_image = raw.get("image") if isinstance(raw.get("image"), dict) else {}
        if existing_image:
            entry["image"].update(
                {
                    "raw": str(existing_image.get("raw") or ""),
                    "path": str(existing_image.get("path") or ""),
                    "width": int(existing_image.get("width") or 0),
                    "height": int(existing_image.get("height") or 0),
                    "scale": int(existing_image.get("scale") or 2),
                }
            )
        if not explicit_text_only and slot < BUDGET_SLOTS:
            slot += 1
            entry["slot"] = slot
        else:
            entry["textOnly"] = True
            entry["status"] = "text-only"
        result.append(entry)
    return {"items": result, "budget": BUDGET_SLOTS, "warnings": []}


def empty_project(
    project_id: str,
    *,
    title: str,
    entry: str,
    idea: str,
    script: str,
    g0: dict[str, Any],
) -> dict[str, Any]:
    now = now_iso()
    return {
        "schema": 1,
        "id": project_id,
        "title": title,
        "entry": entry,
        "g0": g0,
        "space": {"furniture": [], "positions": [], "directions": [], "doors": []},
        "inputs": {"idea": idea, "script": script},
        "outline": None,
        "script": None,
        "scriptCheck": {"status": "idle", "at": "", "by": "", "issues": []},
        "assets": {"items": [], "budget": BUDGET_SLOTS, "warnings": []},
        "shots": [],
        "render": dict(DEFAULT_RENDER),
        "llm": dict(DEFAULT_LLM),
        "final": {"status": "", "path": "", "concatPath": ""},
        "feed": {"status": "", "dir": "", "files": []},
        "stages": {stage: "idle" for stage in ("g0", "outline", "script", "assets", "shots", "compile", "render")},
        "createdAt": now,
        "updatedAt": now,
        "savedAtEpoch": 0,
    }


class DirectorStore:
    """JSON-per-project store; media lives beside the document."""

    def __init__(
        self,
        root: Path | None = None,
        *,
        output_dir_provider: Callable[[], str | Path] | None = None,
    ) -> None:
        self.root = Path(root) if root is not None else director_dir()
        self._output_dir_provider = output_dir_provider or (lambda: self.root.parent / "output")
        self._lock = threading.RLock()

    def project_dir(self, project_id: str) -> Path:
        return self.root / _sanitize_id(project_id)

    def project_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "project.json"

    def media_dir(self, project_id: str, *parts: str) -> Path:
        path = self.project_dir(project_id).joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def output_dir(self, project_id: str) -> Path:
        base = Path(self._output_dir_provider()).expanduser()
        return base / "director" / _sanitize_id(project_id)

    def output_media_dir(self, project_id: str, *parts: str) -> Path:
        path = self.output_dir(project_id).joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def list(self) -> list[dict[str, Any]]:
        # Use the same instance lock as load/save so a transient Windows file
        # sharing violation cannot make a live project disappear from the list.
        with self._lock:
            if not self.root.is_dir():
                return []
            items: list[dict[str, Any]] = []
            for path in self.root.glob("*/project.json"):
                if not valid_director_id(path.parent.name):
                    continue
                raw = read_json(path, None)
                if not isinstance(raw, dict) or not isinstance(raw.get("g0"), dict):
                    continue
                assets = raw.get("assets") if isinstance(raw.get("assets"), dict) else {}
                shots = raw.get("shots") if isinstance(raw.get("shots"), list) else []
                items.append(
                    {
                        "id": path.parent.name,
                        "title": str(raw.get("title") or path.parent.name),
                        "entry": str(raw.get("entry") or ""),
                        "shotCount": len(shots),
                        "assetCount": len(assets.get("items") or []),
                        "updatedAt": str(raw.get("updatedAt") or ""),
                        "createdAt": str(raw.get("createdAt") or ""),
                        "_sort": float(raw.get("savedAtEpoch") or 0.0),
                    }
                )
            items.sort(key=lambda item: item["_sort"], reverse=True)
            for item in items:
                item.pop("_sort", None)
            return items

    def load(self, project_id: str) -> dict[str, Any]:
        path = self.project_path(project_id)
        raw = None
        with self._lock:
            # Windows can briefly deny the read while a background stage is
            # replacing project.json; retry before reporting the project as
            # missing/corrupt (the file is still there).
            for attempt in range(4):
                raw = read_json(path, None)
                if isinstance(raw, dict) and isinstance(raw.get("g0"), dict):
                    break
                if not path.exists() or attempt == 3:
                    break
                time.sleep(0.01 * (attempt + 1))
        if not isinstance(raw, dict) or not isinstance(raw.get("g0"), dict):
            raise DirectorError(f"导演项目不存在或已损坏：{project_id}", "DIRECTOR_NOT_FOUND")
        raw["llm"] = normalize_llm(raw.get("llm"))
        return raw

    def save(self, project: dict[str, Any]) -> dict[str, Any]:
        project_id = _sanitize_id(project.get("id"))
        project["updatedAt"] = now_iso()
        project["savedAtEpoch"] = time.time()
        data = json.dumps(project, ensure_ascii=False, indent=2)
        if len(data.encode("utf-8")) > MAX_PROJECT_BYTES:
            raise DirectorError("项目数据过大", "DIRECTOR_TOO_LARGE")
        with self._lock:
            atomic_write_text(self.project_path(project_id), data)
        return project

    def create(
        self,
        *,
        title: str,
        entry: str,
        idea: str = "",
        script: str = "",
        g0: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if entry not in {"idea", "script"}:
            raise DirectorError("入口只能是 idea 或 script", "DIRECTOR_ENTRY_INVALID")
        if entry == "idea" and not str(idea or "").strip():
            raise DirectorError("请输入一句话创意", "DIRECTOR_IDEA_REQUIRED")
        if entry == "script" and not str(script or "").strip():
            raise DirectorError("请粘贴剧本", "DIRECTOR_SCRIPT_REQUIRED")
        with self._lock:
            project_id = new_director_id()
            while self.project_dir(project_id).exists():
                project_id = new_director_id()
            project = empty_project(
                project_id,
                title=str(title or "").strip() or "未命名导演项目",
                entry=entry,
                idea=idea,
                script=script,
                g0=normalize_g0(g0 or {}),
            )
            self.project_dir(project_id).mkdir(parents=True, exist_ok=True)
            return self.save(project)

    def update(self, project_id: str, mutate: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            project = self.load(project_id)
            result = mutate(project)
            return self.save(result if isinstance(result, dict) else project)

    def delete(self, project_id: str) -> bool:
        import shutil

        with self._lock:
            target = self.project_dir(project_id)
            if not target.exists():
                raise DirectorError(f"导演项目不存在：{project_id}", "DIRECTOR_NOT_FOUND")
            shutil.rmtree(target, ignore_errors=True)
        output = self.output_dir(project_id)
        if output.exists():
            shutil.rmtree(output, ignore_errors=True)
        return True
