"""Compile director records into tela render specs.

Three builders: an Ideogram text-to-image asset spec, the RelayVSR upscale
spec for that asset, and the per-shot Ref2VA spec.  They follow
``mvspec.build_shot_spec``: ``build_minimal_spec`` supplies the fixed quality
profile, project render settings override the exposed knobs.
"""

from __future__ import annotations

import math
from typing import Any

from .director import DIRECTOR_MODES, DirectorError, max_duration_for
from .minimal import build_minimal_spec
from .models import engine_model_value, find_model
from .spec import frames_for_duration, prepare_spec

_MODE_TO_SPEC = {
    "Ref2VA": "ref2va-multi",
    "T2VA": "t2v",
    "I2VA": "i2v",
    "L2VA": "i2v",
    "FL2VA": "fl2va-keyframes",
}


def render_frames(duration_s: Any, *, model_tier: str = "H3") -> int:
    """Frames to ask the engine for, derived from the actual segment duration.

    Director segments do not reuse MV's ``floor(duration) + 1`` padding or its
    separate keep-frame rule.  The requested duration × 24 fps is snapped up to
    H3's ``5 + 17k`` grid and that grid frame count is authoritative for both
    the render and the final clip (no trim back to a second target).  H3 and
    H3-Lite cap at 15 s; H3-Highspeed extends to 30 s.
    """
    try:
        duration = float(duration_s)
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("分镜时长不合法", "DIRECTOR_SHOT_DURATION_INVALID") from None
    if not math.isfinite(duration) or duration <= 0:
        raise DirectorError("分镜时长必须大于 0", "DIRECTOR_SHOT_DURATION_INVALID")
    max_seconds = float(max_duration_for(model_tier))
    if duration > max_seconds:
        raise DirectorError(
            f"分镜时长 {duration:g}s 超过当前模型档上限 {max_seconds:g}s",
            "DIRECTOR_SHOT_DURATION_INVALID",
        )
    return frames_for_duration(duration, max_seconds=max_seconds)


def build_asset_spec(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    raw_dir: str,
    catalog: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Ideogram text-to-image spec for one asset (no reference pictures)."""
    prompt = str(asset.get("prompt") or "").strip()
    if not prompt:
        raise DirectorError("资产出图提示词为空", "DIRECTOR_ASSET_PROMPT_EMPTY")
    slot = int(asset.get("slot") or 0)
    role = str(asset.get("role") or "character")
    output = {
        "dir": raw_dir,
        "name": f"{slot:02d}_{role}",
        "aspect": str(asset.get("aspect") or ("4:3" if role == "character" else "16:9" if role == "group" else "9:16")),
        "megapixels": float(asset.get("megapixels") or (1.0 if role == "prop" else 2.0)),
        "seed": int(asset.get("seed") or -1) if asset.get("seed") not in (None, "") else -1,
        "format": "png",
    }
    # The ideogram mode has no implicit checkpoint: without one the engine would
    # fall back to its default H3 model. Pick the Ideogram 4.6 entry from the
    # scanned catalog, exactly like the workbench's model card does.
    checkpoint = ""
    text_encoder = ""
    if catalog:
        roles = (catalog or {}).get("roles") or {}
        diffusion = roles.get("diffusion") or []
        entry = next(
            (
                item
                for item in diffusion
                if isinstance(item, dict)
                and item.get("modelFamily") == "ideogram4"
                and item.get("engineLoadable") is not False
            ),
            None,
        )
        if entry is not None:
            checkpoint = engine_model_value(entry)
        # Ideogram 4.6 needs the Qwen3-VL-8B text encoder; the engine only looks
        # in the main root's text_encoders top level, so pass the catalog's
        # absolute path explicitly when the file lives in a ComfyUI subdir.
        encoders = [
            item
            for item in (roles.get("text_encoder") or [])
            if isinstance(item, dict) and "qwen3vl_8b" in str(item.get("name") or "").lower()
        ]
        if encoders:
            text_encoder = engine_model_value(encoders[0])
    spec = {
        "mode": "ideogram",
        "model": {"checkpoint": checkpoint, "textEncoder": text_encoder},
        "refs": [],
        "prompt": {"text": prompt, "negative": "", "fileMode": True},
        "sampling": {"sampler": "euler", "steps": 12, "cfg": 1.0},
        "quant": {"dit": "int8", "text": "int8"},
        "ideogram": {"snapback": "auto", "followRefSize": True},
        "audio": {"mode": "none", "path": ""},
        "output": output,
    }
    prepared, issues = prepare_spec(spec)
    return prepared, issues


def build_asset_upscale_spec(
    source: str,
    model: str,
    vae: str,
    *,
    name: str,
    out_dir: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Upscale spec for one freshly generated asset (RelayVSR x2)."""
    spec = {
        "mode": "upscale",
        "upscale": {
            "source": source,
            "model": model,
            "vae": vae,
            "scale": 2.0,
            "quant": "",
            "detail": None,
            "colorFix": "off",
        },
        "output": {"dir": out_dir, "name": name, "metadata": "none"},
    }
    prepared, issues = prepare_spec(spec)
    return prepared, issues


def build_shot_spec(
    project: dict[str, Any],
    shot: dict[str, Any],
    *,
    refs: list[dict[str, str]],
    out_dir: str,
    catalog: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the per-mode render spec for one director shot.

Ref2VA attaches every image slot and asks for the six-field prompt; T2VA sends
no images; I2VA / L2VA / FL2VA send only the selected first / last frame
anchors (``refs`` entries carry ``kind: "first" | "last"``).
"""
    prompt = str((shot.get("prompt") or {}).get("text") or "").strip()
    if not prompt:
        raise DirectorError("分镜提示词为空", "DIRECTOR_SHOT_PROMPT_EMPTY")
    render = project.get("render") if isinstance(project.get("render"), dict) else {}
    g0 = project.get("g0") if isinstance(project.get("g0"), dict) else {}
    mode = str(g0.get("mode") or "Ref2VA")
    if mode not in DIRECTOR_MODES:
        raise DirectorError(f"不支持的 G0 模式：{mode}", "DIRECTOR_G0_INVALID")
    model_tier = str(g0.get("modelTier") or "H3")
    duration = float(shot.get("durationS") or 0)
    frames = render_frames(duration, model_tier=model_tier)
    spec = build_minimal_spec(_MODE_TO_SPEC[mode], catalog or {})
    model = spec.setdefault("model", {})
    checkpoint = str(render.get("checkpoint") or "").strip()
    if checkpoint:
        entry = find_model(catalog, checkpoint, "diffusion") if catalog else None
        if entry:
            checkpoint = engine_model_value(entry)
        model["checkpoint"] = checkpoint
    lora = str(render.get("lora") or "").strip()
    if lora:
        model["loras"] = [{"path": lora, "strength": 1.0, "mode": "branch"}]
    sampling = spec.setdefault("sampling", {})
    sampling["sampler"] = str(render.get("sampler") or "euler")
    sampling["steps"] = int(render.get("steps") or 8)
    sampling["cfg"] = 1.0
    sampling["guidance"] = ""
    sampling["slg"] = ""
    sampling["knots"] = ""
    spec["quant"] = {"dit": str(render.get("quantDit") or "int8")}
    self_lift = render.get("selfLift") if isinstance(render.get("selfLift"), dict) else {}
    latent = spec.setdefault("latentUpscale", {})
    latent["enabled"] = bool(self_lift.get("enabled", True))
    latent["stage1Steps"] = int(self_lift.get("stage1Steps") or 5)
    latent["scale"] = float(self_lift.get("scale") or 2.0)
    if mode == "Ref2VA":
        image_refs = [item for item in refs if str(item.get("kind") or "image") in ("image", "")]
        spec["refs"] = [
            {"kind": "image", "path": str(item["path"]), "sizeExpr": "max"}
            for item in image_refs
            if str(item.get("path") or "")
        ]
    elif mode == "T2VA":
        spec["refs"] = []
        spec["firstFrame"] = ""
        spec["lastFrame"] = ""
    else:
        first = next((item for item in refs if str(item.get("kind") or "") == "first"), None)
        last = next((item for item in refs if str(item.get("kind") or "") == "last"), None)
        first_path = str((first or {}).get("path") or "")
        last_path = str((last or {}).get("path") or "")
        if mode == "I2VA" and not first_path:
            raise DirectorError("I2VA 渲染缺少首帧锚点图片", "DIRECTOR_FRAME_ANCHOR_MISSING")
        if mode == "L2VA" and not last_path:
            raise DirectorError("L2VA 渲染缺少尾帧锚点图片", "DIRECTOR_FRAME_ANCHOR_MISSING")
        if mode == "FL2VA" and (not first_path or not last_path):
            raise DirectorError("FL2VA 渲染需要首帧和尾帧两张锚点图片", "DIRECTOR_FRAME_ANCHOR_MISSING")
        spec["refs"] = []
        spec["firstFrame"] = first_path if mode in ("I2VA", "FL2VA") else ""
        spec["lastFrame"] = last_path if mode in ("L2VA", "FL2VA") else ""
    spec["audio"] = {"mode": "generate", "path": ""}
    spec["prompt"] = {"text": prompt, "negative": "", "fileMode": True}
    output = spec.setdefault("output", {})
    output.pop("durationS", None)
    output.pop("size", None)
    output["frames"] = frames
    output["aspect"] = str(g0.get("aspect") or "9:16")
    output["megapixels"] = float(render.get("megapixels") or 0.5)
    output["dir"] = out_dir
    output["name"] = f"shot_{int(shot.get('index') or 1):03d}"
    output["metadata"] = "none"
    prepared, issues = prepare_spec(spec)
    return prepared, issues
