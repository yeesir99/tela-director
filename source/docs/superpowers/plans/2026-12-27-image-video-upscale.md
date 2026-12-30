# 图像 / 视频超分（upscale）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 TelaDesktop 新增独立工具页 `#/tools/upscale`（图像 / 视频超分）与隐藏模式 `upscale`，并在任务详情产物和作品库详情提供「超分」入口，把产物路径带进超分页。

**Architecture:** 后端新增隐藏模式 `upscale`：`prepare_spec` 用独立早退分支归一化（清掉 H3 冲突字段），`command.build_upscale_args()` 只按白名单拼 `render -i <source> --upscaler <token> -o <out>`，`validate._rule_upscale()`（规则 37）做专属校验，其余 H3 专属规则对 upscale 跳过。模型走新清单角色 `upscale`（`upscale_models/` + `vae/` 的 7 个权重）。引擎能力按版本门 `0.5.19`。前端新增 `Upscale.tsx`、`#/tools/upscale?source=` 深链解析、「超分」按钮与工具卡。

**Tech Stack:** Python 3.12+（FastAPI / pytest）、React 18 + TypeScript 5.7 strict + Vite 6 + Tailwind v4、tela 子进程（`render -i … --upscaler … -o …`）。

**依据设计文档：** `docs/superpowers/specs/2026-12-27-image-video-upscale-design.md`（已确认方案，D1–D10）。本计划是 P1。

---

## 状态

- 计划日期：2026-12-27；基线 `0.19.1`，交付版本 `0.20.0`。
- 只做设计文档 §2.1 的 P1；P2（并排对比页、批量、`:interval/:batch/:overlap` UI 细调、回放映射、下载包）不做。
- 本机有 tela 0.6.1 与 RelayVSR x2/x4 + VAE（`E:\Workspace\ComfyUI\models`），可做真机验收；**SeedVR2 无权重**，只按 CLI/文档实现。
- 每个 Task 的提交只包含该 Task 的文件；不要重写历史。

## 0. 已确认决策（来自设计文档，不再讨论）

| 编号 | 决策 |
|---|---|
| D1 | 独立工具页 `#/tools/upscale`；后端隐藏模式 `upscale`（`hidden: true`，不进 `ModePicker`） |
| D2 | argv 白名单 `build_upscale_args`：只发 `render -i <source> --upscaler <token> -o <out>` 与可选 `--seed/--crf/--pix-fmt/--metadata none/--name`；绝不发 checkpoint/prompt/ref/audio/宽高/frames/采样 |
| D3 | `--upscaler` 自 tela 0.5.19；`UPSCALE_MIN_ENGINE=(0,5,19)`；`CAPABILITY_PROBE_VERSION` 5→6 |
| D4 | Spec 新增 `upscale` 段；`prepare_spec` 独立归一化；图像源 `frames=1`，视频源 `frames=0`；不吸附几何 |
| D5 | 模型角色 `upscale` + 7 条 `optional: true`、`packs: []` 清单；应用传绝对路径；`_spec_asset_paths`/`pathalias` 覆盖 `upscale.source` |
| D6 | 规则 37（`V37_*`）；H3 专属规则对 upscale 跳过；`PROMPTLESS_MODES` 加 `upscale` |
| D7 | Runner 分派 `build_upscale_args`；不追 `--preview` 与预览解码器 |
| D8 | `Upscale.tsx` 三卡（源 / 模型 / 输出与校验），接收 `initialSource` 预填、不自动提交 |
| D9 | 入口：`ArtifactList` / `JobDetail` / `Queue` / `Library` 详情加「超分」；哈希 `?source=` 深链 |
| D10 | `_spec_asset_paths`、`pathalias.engine_paths`、`estimate` 同步 |

---

### Task 0: 基线确认

**Files:**
- Read: `app/spec.py:56-82`、`app/command.py:247-300,392-410,659-690,1065-1126`、`app/runner.py:221-413`、`app/validate.py:262-316,977`、`app/engine.py:415-484`

- [ ] **Step 1: 跑一次后端全量测试**

Run: `python -m pytest -q`
Expected: 全部通过（`.pytest-tmp` 权限 / `git status` 噪音可忽略）。

- [ ] **Step 2: 确认工作树干净且 HEAD 是设计文档提交**

Run: `git status --porcelain`; `git log --oneline -1`
Expected: 只有计划文件未跟踪；HEAD 是 `docs: 图像/视频超分设计文档`。

- [ ] **Step 3: 确认真机资源（只读）**

Run: `Get-ChildItem E:\Workspace\ComfyUI\models\diffusion_models\relayvsr, E:\Workspace\ComfyUI\models\vae\relayvsr | Select-Object Name`
Expected: 能看到 `relayvsr_x2_lightx2v_int8_convrot.safetensors`、`relayvsr_x4_int8_convrot.safetensors`、两个 RelayVSR VAE；无 SeedVR2。

---

### Task 1: `app/spec.py` — 模式注册、默认值、归一化

**Files:**
- Modify: `app/spec.py`（常量、`MODE_IDS`、`VIDEO_MODES`、`MODE_META`、`_base_spec`、`default_spec`、`prepare_spec`、新增 `upscale_kind` / `_normalize_upscale`）
- Test: `tests/test_spec.py`

- [ ] **Step 1: 写失败测试**

在 `tests/test_spec.py` 末尾追加：

```python
def test_default_spec_upscale_is_hidden_and_single_owner() -> None:
    from app.spec import upscale_kind

    spec = default_spec("upscale")
    assert spec["mode"] == "upscale"
    assert spec["upscale"] == {
        "source": "",
        "model": "",
        "vae": "",
        "scale": 2,
        "quant": "",
        "detail": None,
        "colorFix": "off",
        "noise": None,
        "seed": None,
        "tile": 0,
        "tileOverlap": 0,
        "batch": 0,
        "overlap": 0,
        "interval": 0,
    }
    assert spec["output"]["frames"] == 0
    assert spec["prompt"]["text"] == ""
    assert spec["audio"] == {"mode": "none", "path": ""}
    assert MODE_META["upscale"]["hidden"] is True
    assert MODE_META["upscale"]["inputs"] == ["upscaleSource"]
    assert "upscale" not in VIDEO_MODES
    assert "upscale" not in IMAGE_MODES
    assert upscale_kind("a.png") == "image"
    assert upscale_kind("a.MP4") == "video"
    assert upscale_kind("a.mp3") == "audio"
    assert upscale_kind("a.txt") == ""


def test_prepare_upscale_drops_h3_fields_and_keeps_geometry() -> None:
    spec, _issues = prepare_spec(
        {
            "mode": "upscale",
            "upscale": {"source": "D:/media/clip.mp4", "model": "D:/m/up.safetensors", "scale": 3},
            "model": {"checkpoint": "h3.safetensors", "preset": "default.txt", "loras": [{"path": "a"}]},
            "refs": [{"kind": "image", "path": "D:/refs/a.png"}],
            "firstFrame": "D:/frames/a.png",
            "lastFrame": "D:/frames/b.png",
            "sampling": {"sampler": "euler", "steps": 25, "cfg": 3.0},
            "latentUpscale": {"enabled": True, "model": "up.safetensors"},
            "audio": {"mode": "generate", "path": ""},
            "output": {"frames": 73, "durationS": 5, "width": 1920, "height": 1080, "dir": "D:/out", "name": "x.mp4"},
        }
    )
    assert spec["upscale"]["source"] == "D:/media/clip.mp4"
    assert spec["upscale"]["scale"] == 3
    assert spec["output"]["frames"] == 0
    assert "durationS" not in spec["output"]
    assert spec["output"].get("width") is None and spec["output"].get("height") is None
    assert spec["output"]["dir"] == "D:/out"
    assert spec["output"]["name"] == "x.mp4"
    assert spec["model"]["checkpoint"] == ""
    assert spec["model"]["loras"] == []
    assert spec["refs"] == []
    assert spec["firstFrame"] == "" and spec["lastFrame"] == ""
    assert spec["sampling"] == {"sampler": "", "steps": 0, "cfg": 1.0, "shift": "", "knots": "", "guidance": "", "slg": ""}
    assert spec["latentUpscale"]["enabled"] is False
    assert spec["audio"] == {"mode": "none", "path": ""}


def test_prepare_upscale_image_source_forces_one_frame() -> None:
    spec, _issues = prepare_spec(
        {"mode": "upscale", "upscale": {"source": "D:/media/a.png"}, "output": {"frames": 73}}
    )
    assert spec["output"]["frames"] == 1


def test_prepare_upscale_clears_a_stale_prompt() -> None:
    spec, _issues = prepare_spec(
        {"mode": "upscale", "upscale": {"source": "D:/media/a.png"}, "prompt": {"text": "hello", "negative": "x"}}
    )
    assert spec["prompt"]["text"] == ""
    assert spec["prompt"]["negative"] == ""
```

并把 `test_every_mode_declares_which_material_slots_it_uses` 的 `allowed` 改为：

```python
    allowed = {"refs", "frames", "dubSource", "upscaleSource"}
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_spec.py -q -k "upscale or material_slots"`
Expected: FAIL（`ImportError: cannot import name 'upscale_kind'` / `KeyError`）。

- [ ] **Step 3: 实现常量、模式与元数据**

在 `app/spec.py` 的 `IDEOGRAM_MODE = "ideogram"` 之后加：

```python
UPSCALE_MODE = "upscale"
```

`MODE_IDS` 末尾（`"dub",` 之后）加：

```python
    "upscale",
```

`VIDEO_MODES` 改为：

```python
VIDEO_MODES = frozenset(MODE_IDS) - IMAGE_MODES - {"refmod", "quantize", "dub", IDEOGRAM_MODE, UPSCALE_MODE}
```

`MODE_META` 末尾（`"dub"` 条目之后、`}` 之前）加：

```python
    "upscale": {
        "label": "图像/视频超分",
        "description": "用超分模型放大图像或视频；视频保留帧率与音轨。",
        "output": "png/mp4",
        "p0": False,
        "requires": ["upscaleSource"],
        "inputs": ["upscaleSource"],
        "hidden": True,
    },
```

在 `infer_kind()` 之后加：

```python
#: Suffix-only classification for the independent upscale source. Unlike
#: ``infer_kind`` (which treats anything unknown as an image for render
#: defaults), upscale must tell "audio / unknown" apart so rule 37 can block it.
def upscale_kind(path: Any) -> str:
    suffix = Path(str(path or "")).suffix.lower()
    if suffix in _IMAGE_EXTS:
        return "image"
    if suffix in _VIDEO_EXTS:
        return "video"
    if suffix in _AUDIO_EXTS:
        return "audio"
    return ""
```

- [ ] **Step 4: `_base_spec()` 与 `default_spec()`**

在 `_base_spec()` 的 `"dub": {"source": ""},` 之前加：

```python
        "upscale": {
            "source": "",
            "model": "",
            "vae": "",
            "scale": 2,
            "quant": "",
            "detail": None,
            "colorFix": "off",
            "noise": None,
            "seed": None,
            "tile": 0,
            "tileOverlap": 0,
            "batch": 0,
            "overlap": 0,
            "interval": 0,
        },
```

在 `default_spec()` 的 `elif mode == "refmod":` 分支之前加：

```python
    elif mode == UPSCALE_MODE:
        # Independent super-resolution: no sampler, no prompt, no geometry. The
        # source kind decides frames (1 for stills, 0 placeholder for video) in
        # ``prepare_spec``; drop geometry so the 32-snap logic never invents a
        # ``--width`` / ``--height`` the engine would treat as an override.
        out = spec["output"]
        for key in ("durationS", "aspect", "megapixels", "size", "width", "height"):
            out.pop(key, None)
        out.update({"frames": 0, "metadata": "none"})
        spec["audio"] = {"mode": "none", "path": ""}
```

- [ ] **Step 5: 归一化分支**

在 `prepare_spec()` 的 `is_ideogram = mode == IDEOGRAM_MODE` 之后加：

```python
    if mode == UPSCALE_MODE:
        spec = _base_spec()
        spec["specVersion"] = SPEC_VERSION
        spec["mode"] = mode
        spec["upscale"] = _normalize_upscale(raw.get("upscale"))
        out_raw = _as_dict(raw.get("output"))
        out = spec["output"]
        out.update(
            {
                "dir": _as_str(out_raw.get("dir"), ""),
                "name": _as_str(out_raw.get("name"), ""),
                "nameTemplate": _as_str(out_raw.get("nameTemplate"), "")[:120],
                "seed": min(max(_as_int(out_raw.get("seed"), -1), -MAX_SEED), MAX_SEED),
                "crf": min(max(_as_int(out_raw.get("crf"), 16), 0), MAX_CRF),
                "pixFmt": _as_str(out_raw.get("pixFmt"), "yuv420p"),
                # Upscale writes a fresh PNG/MP4; embedding RenderSpec would make
                # "载入内嵌参数" land on a mode the engine cannot replay yet.
                "metadata": "none",
            }
        )
        out["frames"] = 1 if upscale_kind(spec["upscale"]["source"]) == "image" else 0
        # No geometry: the engine derives the output size from the source and
        # the upscale factor. Leaving base defaults here would make the preview
        # look like a size override.
        for key in ("aspect", "megapixels", "size", "width", "height", "durationS"):
            out.pop(key, None)
        # The independent upscaler never loads the sampler; clearing these keeps a
        # stray H3 value from leaking into future rule checks.
        spec["sampling"] = {
            "sampler": "",
            "steps": 0,
            "cfg": 1.0,
            "shift": "",
            "knots": "",
            "guidance": "",
            "slg": "",
        }
        return _json_safe(spec), issues
```

在 `_normalize_inpaint` 之前加：

```python
def _normalize_upscale(raw: Any) -> dict[str, Any]:
    data = _as_dict(raw)
    # Keep scale / quant as given (only type-coerced): rule 37 must be able to
    # report an out-of-range scale or unsupported quant instead of silently
    # accepting a value the engine would reject. ``_upscale_token`` filters
    # invalid modifiers out of argv so a bad draft still previews safely.
    scale = _as_float(data.get("scale"), 2.0)
    quant = _as_str(data.get("quant"), "").strip().lower()
    color_fix = _as_str(data.get("colorFix"), "off").strip().lower()
    if color_fix not in {"off", "lab", "wavelet", "adain"}:
        color_fix = "off"

    def optional_float(key: str) -> float | None:
        value = data.get(key)
        if value is None or value == "":
            return None
        return _as_float(value, 0.0)

    def optional_int(key: str) -> int | None:
        value = data.get(key)
        if value is None or value == "":
            return None
        return _as_int(value, 0)

    def non_negative(key: str) -> int:
        return max(0, _as_int(data.get(key), 0))

    return {
        "source": _as_str(data.get("source"), "").strip(),
        "model": _as_str(data.get("model"), "").strip(),
        "vae": _as_str(data.get("vae"), "").strip(),
        "scale": scale,
        "quant": quant,
        "detail": optional_float("detail"),
        "colorFix": color_fix,
        "noise": optional_float("noise"),
        "seed": optional_int("seed"),
        "tile": non_negative("tile"),
        "tileOverlap": non_negative("tileOverlap"),
        "batch": non_negative("batch"),
        "overlap": non_negative("overlap"),
        "interval": non_negative("interval"),
    }
```

- [ ] **Step 6: 跑测试确认通过**

Run: `python -m pytest tests/test_spec.py -q`
Expected: PASS（含新增 4 条）。

- [ ] **Step 7: 提交**

Run: `git add app/spec.py tests/test_spec.py; git commit -m "feat(spec): 新增隐藏 upscale 超分模式"`

---

### Task 2: `app/command.py` — 白名单 argv、分派、输出路径与预览

**Files:**
- Modify: `app/command.py`（`default_output_path`、新增 `build_upscale_args`、`_render_argv`、`build_spec_args`、`preview_command`）
- Test: `tests/test_command.py`

- [ ] **Step 1: 写失败测试**

在 `tests/test_command.py` 的 import 里加 `build_upscale_args`（加在 `build_spec_args,` 之后）。末尾追加：

```python
def _upscale(**overrides):
    raw = {
        "mode": "upscale",
        "upscale": {
            "source": "D:/media/clip.mp4",
            "model": "D:/models/upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
            "vae": "D:/models/vae/relayvsr/relayvsr_flash_vae_x2_fp32.safetensors",
            "scale": 2,
        },
        "output": {"dir": "D:/out", "name": "clip-up.mp4"},
    }
    raw.update(overrides)
    return prepare_spec(raw)[0]


def test_upscale_golden_argv_has_only_upscale_flags() -> None:
    spec = _upscale()
    argv = build_upscale_args(spec, output_path="D:/out/clip-up.mp4")
    assert argv == [
        "render",
        "-i",
        "D:/media/clip.mp4",
        "--upscaler",
        "D:/models/upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors:x2:vae=D:/models/vae/relayvsr/relayvsr_flash_vae_x2_fp32.safetensors",
        "--seed",
        "-1",
        "--crf",
        "16",
        "--pix-fmt",
        "yuv420p",
        "--metadata",
        "none",
        "--name",
        "clip-up.mp4",
        "-o",
        "D:/out/clip-up.mp4",
    ]
    for forbidden in (
        "--checkpoint", "--prompt", "--prompt-neg", "--ref", "--first-frame", "--last-frame",
        "--audio", "--width", "--height", "--size", "--frames", "--sampler", "--steps",
        "--cfg", "--shift", "--knots", "--guidance", "--slg", "--dial", "--lora",
        "--text-encoder", "--dwd-adapter", "--image-vae", "--latent-upscaler", "--shots",
        "--refmod", "--dub", "--canvas", "--mask", "--extend",
    ):
        assert forbidden not in argv, forbidden


def test_upscale_argv_is_image_and_video_safe() -> None:
    spec = _upscale(upscale={"source": "D:/media/a.png", "model": "D:/m/relayvsr_x4_int8_convrot.safetensors", "scale": 4})
    argv = build_upscale_args(spec, output_path="D:/out/a-up.png")
    assert argv[0] == "render"
    assert argv[argv.index("-i") + 1] == "D:/media/a.png"
    assert "--upscaler" in argv
    assert ":x4" in argv[argv.index("--upscaler") + 1]
    assert "--frames" not in argv
    assert "--audio" not in argv


def test_upscale_argv_carries_optional_flags_and_advanced_modifiers() -> None:
    spec = _upscale(
        upscale={
            "source": "D:/media/a.png",
            "model": "D:/m/seedvr2_3b_int8_convrot.safetensors",
            "scale": 2,
            "quant": "int8",
            "detail": 0.5,
            "colorFix": "lab",
            "noise": 0.25,
            "seed": 7,
            "tile": 512,
            "tileOverlap": 64,
        },
        output={"dir": "D:/out", "seed": 42, "crf": 18, "pixFmt": "yuv444p", "metadata": "embed"},
    )
    argv = build_upscale_args(spec, output_path="D:/out/a.png")
    token = argv[argv.index("--upscaler") + 1]
    assert token.startswith("D:/m/seedvr2_3b_int8_convrot.safetensors")
    for part in (":x2", ":quant=int8", ":detail=0.5", ":color-fix=lab", ":noise=0.25", ":seed=7", ":tile=512", ":tile-overlap=64"):
        assert part in token, part
    assert argv[argv.index("--seed") + 1] == "42"
    assert argv[argv.index("--crf") + 1] == "18"
    assert argv[argv.index("--pix-fmt") + 1] == "yuv444p"
    # ``prepare_spec`` forces ``metadata: none`` for upscale: the engine would
    # otherwise embed a RenderSpec the app cannot replay back into this mode.
    assert argv[argv.index("--metadata") + 1] == "none"


def test_upscale_empty_source_and_model_do_not_raise() -> None:
    spec = prepare_spec({"mode": "upscale"})[0]
    argv = build_upscale_args(spec, output_path="D:/out/x.png")
    assert argv[0] == "render"
    assert "-i" not in argv
    assert "--upscaler" not in argv


def test_default_output_path_uses_upscale_source_kind(tmp_path) -> None:
    image = _upscale(upscale={"source": "D:/media/a.png", "model": "D:/m/up.safetensors"}, output={"dir": str(tmp_path)})
    video = _upscale(upscale={"source": "D:/media/a.mp4", "model": "D:/m/up.safetensors"}, output={"dir": str(tmp_path)})
    assert default_output_path(image).endswith(".png")
    assert default_output_path(video).endswith(".mp4")


def test_preview_for_upscale_has_no_prompt_path() -> None:
    spec = _upscale()
    preview = preview_command(spec)
    assert preview["argv"][1] == "render"
    assert preview["argv"][2] == "-i"
    assert preview["promptPath"] == ""
    assert preview["outputPath"].endswith(".mp4")


def test_build_spec_args_dispatches_upscale() -> None:
    spec = _upscale()
    assert build_spec_args(spec, prompt_path="p.txt", output_path="D:/out/x.mp4")[1] == "-i"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_command.py -q -k upscale`
Expected: FAIL（`ImportError: cannot import name 'build_upscale_args'`）。

- [ ] **Step 3: 实现 `build_upscale_args` 与输出后缀**

在 `app/command.py` 的 import 行把 `from .spec import MAX_SEED, infer_kind, is_valid_frames, make_issue` 改为：

```python
from .spec import MAX_SEED, infer_kind, is_valid_frames, make_issue, upscale_kind
```

在 `build_replay_args` 之后加：

```python
def _upscale_token(block: dict[str, Any]) -> str:
    """Build the ``--upscaler`` token: absolute path plus supported modifiers.

    Whitelisted modifiers only. The engine rejects unknown ones by failing the
    whole render, so anything the tool page does not surface stays out.
    """
    model = str(block.get("model") or "").strip()
    if not model:
        return ""
    parts = [model]
    scale = _safe_float(block.get("scale"))
    if scale is not None and 0 < scale <= 8:
        parts.append(f"x{_number(scale)}")
    vae = str(block.get("vae") or "").strip()
    if vae:
        parts.append(f"vae={vae}")
    quant = str(block.get("quant") or "").strip().lower()
    if quant in {"int8", "bf16"}:
        parts.append(f"quant={quant}")
    detail = _safe_float(block.get("detail"))
    if detail is not None and 0 <= detail <= 1:
        parts.append(f"detail={_number(detail)}")
    color_fix = str(block.get("colorFix") or "off").strip().lower()
    if color_fix in {"lab", "wavelet", "adain"}:
        parts.append(f"color-fix={color_fix}")
    for key, flag in (
        ("tile", "tile"),
        ("tileOverlap", "tile-overlap"),
        ("batch", "batch"),
        ("overlap", "overlap"),
        ("interval", "interval"),
    ):
        value = _safe_int(block.get(key), 0) or 0
        if value > 0:
            parts.append(f"{flag}={value}")
    noise = _safe_float(block.get("noise"))
    if noise is not None and 0 <= noise <= 2:
        parts.append(f"noise={_number(noise)}")
    upscale_seed = _safe_int(block.get("seed"))
    if upscale_seed is not None:
        parts.append(f"seed={upscale_seed}")
    return ":".join(parts)


def build_upscale_args(spec: dict[str, Any], *, output_path: str | None = None) -> list[str]:
    """Render argv for standalone super-resolution.

    Only ``-i`` / ``--upscaler`` / ``-o`` and the few generic output flags are
    emitted. A checkpoint, prompt, ref, size or frame count would turn this into
    a sampler render the engine rejects together with ``--upscaler``.
    """
    block = spec.get("upscale") or {}
    argv: list[str] = ["render"]
    source = str(block.get("source") or "").strip()
    if source:
        argv.extend(["-i", source])
    token = _upscale_token(block)
    if token:
        argv.extend(["--upscaler", token])
    out = spec.get("output") or {}
    _add(argv, "--seed", out.get("seed"))
    _add(argv, "--crf", out.get("crf"))
    _add(argv, "--pix-fmt", out.get("pixFmt"))
    if str(out.get("metadata") or "embed") == "none":
        argv.extend(["--metadata", "none"])
    _add(argv, "--name", out.get("name"))
    if output_path:
        argv.extend(["-o", output_path])
    return argv
```

`default_output_path` 在 `suffix = ".png" if ...` 之后加：

```python
    if str(spec.get("mode") or "") == "upscale":
        kind = upscale_kind((spec.get("upscale") or {}).get("source"))
        suffix = ".mp4" if kind == "video" else ".png"
```

- [ ] **Step 4: 分派与预览**

`_render_argv` 的最开头（`if str(spec.get("mode") or "") == "ideogram":` 之前）加：

```python
    if str(spec.get("mode") or "") == "upscale":
        return build_upscale_args(spec, output_path=output_path)
```

`build_spec_args` 的 `if ... == "storyboard"` 之前加：

```python
    if str(spec.get("mode") or "") == "upscale":
        return build_upscale_args(spec, output_path=output_path)
```

`preview_command` 的 replay 分支之后加：

```python
    if str(spec.get("mode") or "") == "upscale":
        out_path = default_output_path(spec)
        argv = [engine_exe, *build_upscale_args(spec, output_path=out_path)]
        return {
            "argv": argv,
            "display": format_command_line(argv),
            "ps1": format_ps1(argv),
            "bat": format_bat(argv),
            "promptPath": "",
            "outputPath": out_path or "",
        }
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python -m pytest tests/test_command.py -q`
Expected: PASS。

- [ ] **Step 6: 提交**

Run: `git add app/command.py tests/test_command.py; git commit -m "feat(command): 超分白名单 argv 与分派"`

---

### Task 3: `app/runner.py` — 提交分派与预览抑制

**Files:**
- Modify: `app/runner.py`（import、`submit`、`_run_one`）
- Test: `tests/test_runner.py`

- [ ] **Step 1: 写失败测试**

在 `tests/test_runner.py` 末尾追加：

```python
def _upscale_runner_context():
    from app.validate import ValidationContext

    return ValidationContext(
        engine_version="0.6.1",
        capabilities={"version": "0.6.1", "flags": ["--seed", "--crf", "--pix-fmt", "--metadata", "--name"], "upscaler": True},
    )


def test_upscale_submit_builds_upscale_argv_and_collects_artifact(
    tmp_path: Path, fake_engine: Path
) -> None:
    source = tmp_path / "src.png"
    source.write_bytes(b"png")
    model = tmp_path / "models" / "upscale_models" / "up.safetensors"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"w")
    runner, store, _events, _out = _runner(
        tmp_path,
        fake_engine,
        validation_context=_upscale_runner_context(),
    )
    spec = {
        "mode": "upscale",
        "upscale": {"source": str(source), "model": str(model), "scale": 2},
        "output": {"dir": str(tmp_path / "out"), "name": "src-up.png"},
    }
    job = runner.submit(spec, title="超分 · src.png")
    argv = job["argv"]
    assert argv[1] == "render", argv
    assert argv[argv.index("-i") + 1] == str(source)
    assert argv[argv.index("--upscaler") + 1] == f"{model}:x2"
    assert "--checkpoint" not in argv
    assert "--prompt" not in argv
    assert "--frames" not in argv
    finished = _wait(store, job["id"])
    assert finished["status"] == "succeeded", finished
    assert any(item["path"].endswith("src-up.png") for item in finished["artifacts"])


def test_upscale_job_does_not_append_preview_args(
    tmp_path: Path, fake_engine: Path, monkeypatch
) -> None:
    import subprocess as sp

    captured: dict = {}
    real_popen = sp.Popen

    def spy(argv, **kwargs):
        captured.setdefault("argv", list(argv))
        return real_popen(argv, **kwargs)

    monkeypatch.setattr(sp, "Popen", spy)

    source = tmp_path / "src.png"
    source.write_bytes(b"png")
    model = tmp_path / "models" / "upscale_models" / "up.safetensors"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"w")
    runner, store, _events, out_dir = _runner(
        tmp_path,
        fake_engine,
        validation_context=_upscale_runner_context(),
        preview_args=["--preview", "on"],
        preview_meta={"source": "linear", "transport": "ansi", "fps": 0},
    )
    job = runner.submit(
        {
            "mode": "upscale",
            "upscale": {"source": str(source), "model": str(model), "scale": 2},
            "output": {"dir": str(out_dir), "name": "src-up.png"},
        }
    )
    finished = _wait(store, job["id"])
    assert finished["status"] == "succeeded", finished
    spawned = captured["argv"]
    assert "--preview" not in spawned, spawned
    assert "--upscaler" in spawned, spawned
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_runner.py -q -k upscale`
Expected: FAIL（提交被 `V27_FLAG_UNSUPPORTED`/`JOB_SPEC_BLOCKED` 或 argv 形状不符）。

- [ ] **Step 3: 实现 import 与分派**

`app/runner.py` 的 command import 加 `build_upscale_args,`（放在 `build_storyboard_args,` 之后）。

`submit()` 中 `is_replay` 之后加：

```python
        is_upscale = str(runtime_spec.get("mode") or "") == "upscale"
```

argv 分派（`elif is_replay:` 分支之后、`else:` 之前）加：

```python
            elif is_upscale:
                argv = ["tela.exe", *build_upscale_args(
                    runtime_spec,
                    output_path=run_output or output_path,
                )]
```

shown 分派（`elif is_replay:` 之后、`else:` 之前）加：

```python
            elif is_upscale:
                shown = ["tela.exe", *build_upscale_args(prepared, output_path=output_path)]
```

异常文案处（`elif is_refmod: ... else: message = "无法准备渲染命令"`）改为：

```python
            elif is_upscale:
                message = "无法准备超分命令"
```

- [ ] **Step 4: `_run_one` 抑制预览**

在 `body = self._preview_body(body)` 之后加：

```python
        is_upscale_job = str(job_spec.get("mode") or "") == "upscale"
```

把 `extra = list(engine.get("previewArgs") or []) if body[:1] == ["render"] else []` 改为：

```python
        extra = (
            list(engine.get("previewArgs") or [])
            if body[:1] == ["render"] and not is_upscale_job
            else []
        )
```

把 `preview_decoder = (PreviewDecoder() if body[:1] == ["render"] and preview_enabled else None)` 改为：

```python
        preview_decoder = (
            PreviewDecoder()
            if body[:1] == ["render"] and preview_enabled and not is_upscale_job
            else None
        )
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python -m pytest tests/test_runner.py -q`
Expected: PASS。

- [ ] **Step 6: 提交**

Run: `git add app/runner.py tests/test_runner.py; git commit -m "feat(runner): 超分任务提交与预览抑制"`

---

### Task 4: `app/validate.py` — 规则 37 与 H3 规则跳过

**Files:**
- Modify: `app/validate.py`（常量、`HIDDEN_FLAGS`、`PROMPTLESS_MODES`、dispatch、新增 `_rule_upscale`）
- Test: `tests/test_validate.py`

- [ ] **Step 1: 写失败测试**

在 `tests/test_validate.py` 末尾追加：

```python
def _upscale(**overrides):
    raw = {
        "mode": "upscale",
        "upscale": {
            "source": "D:/media/a.png",
            "model": "D:/models/upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
            "vae": "D:/models/vae/relayvsr/relayvsr_flash_vae_x2_fp32.safetensors",
            "scale": 2,
        },
    }
    raw.update(overrides)
    return prepare_spec(raw)[0]


def _upscale_ctx(version: str = "0.6.1"):
    return ValidationContext(
        engine_version=version,
        capabilities={
            "version": version,
            "flags": ["--seed", "--crf", "--pix-fmt", "--metadata", "--name"],
            "upscaler": version in {"0.5.19", "0.5.20", "0.5.22", "0.6.1"},
        },
    )


def test_upscale_missing_source_and_model_block() -> None:
    spec = prepare_spec({"mode": "upscale"})[0]
    codes = _codes(validate_spec(spec, _upscale_ctx()))
    assert {"V37_SOURCE_REQUIRED", "V37_MODEL_REQUIRED"} <= codes


def test_upscale_source_and_model_must_exist_and_be_media(tmp_path: Path) -> None:
    source = tmp_path / "a.png"
    source.write_bytes(b"png")
    model = tmp_path / "up.safetensors"
    model.write_bytes(b"w")
    ok = prepare_spec(
        {
            "mode": "upscale",
            "upscale": {"source": str(source), "model": str(model), "scale": 2},
        }
    )[0]
    assert not [code for code in _codes(validate_spec(ok, _upscale_ctx())) if code.startswith("V37_")]

    bad = prepare_spec(
        {
            "mode": "upscale",
            "upscale": {"source": str(tmp_path / "nope.png"), "model": str(tmp_path / "nope.safetensors")},
        }
    )[0]
    codes = _codes(validate_spec(bad, _upscale_ctx()))
    assert {"V37_SOURCE_MISSING", "V37_MODEL_MISSING"} <= codes

    audio = prepare_spec(
        {"mode": "upscale", "upscale": {"source": str(tmp_path / "a.mp3"), "model": str(model)}}
    )[0]
    assert "V37_SOURCE_KIND" in _codes(validate_spec(audio, _upscale_ctx()))


def test_upscale_scale_must_match_relayvsr_checkpoint(tmp_path: Path) -> None:
    source = tmp_path / "a.png"
    source.write_bytes(b"png")
    model = tmp_path / "relayvsr_x4_int8_convrot.safetensors"
    model.write_bytes(b"w")
    spec = prepare_spec(
        {"mode": "upscale", "upscale": {"source": str(source), "model": str(model), "scale": 2}}
    )[0]
    assert "V37_SCALE" in _codes(validate_spec(spec, _upscale_ctx()))


def test_upscale_quant_noise_and_video_output(tmp_path: Path) -> None:
    source = tmp_path / "a.mp4"
    source.write_bytes(b"mp4")
    model = tmp_path / "seedvr2_3b_int8_convrot.safetensors"
    model.write_bytes(b"w")
    spec = prepare_spec(
        {
            "mode": "upscale",
            "upscale": {"source": str(source), "model": str(model), "scale": 2, "noise": 3, "quant": "w4a8"},
            "output": {"name": "out.png"},
        }
    )[0]
    codes = _codes(validate_spec(spec, _upscale_ctx()))
    assert {"V37_QUANT", "V37_NOISE", "V37_VIDEO_OUTPUT"} <= codes


def test_upscale_engine_gate_and_flag_allowlist(tmp_path: Path) -> None:
    source = tmp_path / "a.png"
    source.write_bytes(b"png")
    model = tmp_path / "up.safetensors"
    model.write_bytes(b"w")
    spec = prepare_spec(
        {"mode": "upscale", "upscale": {"source": str(source), "model": str(model), "scale": 2}}
    )[0]
    assert "V37_ENGINE" in _codes(validate_spec(spec, _upscale_ctx("0.5.18")))
    assert "V37_ENGINE" not in _codes(validate_spec(spec, _upscale_ctx("0.5.19")))
    assert "V27_FLAG_UNSUPPORTED" not in _codes(validate_spec(spec, _upscale_ctx("0.6.1")))


def test_upscale_skips_h3_only_rules() -> None:
    spec = prepare_spec({"mode": "upscale"})[0]
    codes = _codes(validate_spec(spec, _upscale_ctx()))
    for code in ("V03_FRAMES_GRID", "V04_DIM_MULTIPLE", "V05_OUTPUT_KIND", "V17_LOW_VRAM_INT4", "V14_LCM_NO_LORA"):
        assert code not in codes, code
    assert "V35_PROMPT_REQUIRED" not in codes
```

并在 `test_blank_prompt_is_ignored_by_promptless_modes` 的 `@pytest.mark.parametrize("mode", [...])` 里加 `"upscale"`，并在 `_spec(...)` 的字典里加 `"upscale": {"source": "a.mp4"}`。

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_validate.py -q -k upscale`
Expected: FAIL（未知 code `V37_*`）。

- [ ] **Step 3: 常量、跳过清单与 dispatch**

`app/validate.py` 的 import 里 `from .spec import (` 块加 `UPSCALE_MODE,` 与 `upscale_kind,`。

在 `IDEOGRAM_MIN_ENGINE = (0, 5, 21)` 之后加：

```python
UPSCALE_MIN_ENGINE = (0, 5, 19)
```

`HIDDEN_FLAGS` 加 `"--upscaler",`。

`PROMPTLESS_MODES` 改为：

```python
PROMPTLESS_MODES = frozenset({"storyboard", "refmod", "replay", "dub", "upscale"})
```

`validate_spec` 的 dispatch 里：

```python
    skip_h3 = family == FAMILY_IDEOGRAM
    try:
        _rule_gpu(spec, ctx, issues)
        _rule_frames(spec, ctx, issues)
        _rule_dimensions(spec, ctx, issues)
        if not skip_h3:
            ...
```

改为：

```python
    skip_h3 = family == FAMILY_IDEOGRAM
    is_upscale = str(spec.get("mode") or "") == UPSCALE_MODE
    try:
        _rule_gpu(spec, ctx, issues)
        if not is_upscale:
            _rule_frames(spec, ctx, issues)
            _rule_dimensions(spec, ctx, issues)
        if not skip_h3 and not is_upscale:
            _rule_output_kind(spec, ctx, issues)
            ...
```

同文件后面**每一处** `if not skip_h3:`（`_rule_dialogue`、`_rule_window` 块、`_rule_extend`、`_rule_advanced_refs`/`_rule_advanced_sampling`/`_rule_latent_upscale` 四段）都改成 `if not skip_h3 and not is_upscale:`。`_rule_prompt_required`、`_rule_models`、`_rule_output_dir`、`_rule_output_name`、`_rule_storyboard`、`_rule_refmod`、`_rule_replay`、`_rule_dub`、`_rule_serve`、`_rule_flags` 保持无条件调用（它们对非本模式是 no-op）。在 `_rule_flags` 调用之后加：

```python
        _rule_upscale(spec, ctx, issues)
```

- [ ] **Step 4: 实现 `_rule_upscale`**

在 `_rule_ideogram` 之前加：

```python
_UPSCALE_MODEL_EXTS = {".safetensors", ".gguf", ".bin", ".pt", ".ckpt"}
_UPSCALE_SCALE_IN_NAME = re.compile(r"(?:^|[_-])x([248])(?:[_.]|$)", re.I)


def _upscale_model_problem(spec: dict[str, Any], ctx: ValidationContext, model: str) -> tuple[str, str] | None:
    """Return (code, message) when the selected upscaler model is unusable."""
    suffix = Path(model).suffix.lower()
    if suffix not in _UPSCALE_MODEL_EXTS:
        return ("V37_MODEL_KIND", "超分模型必须是 .safetensors 等模型文件")
    if ctx.models:
        item = find_model(ctx.models, model, "upscale") or find_model(ctx.models, model, None)
        if item is not None and item.get("role") and item.get("role") != "upscale":
            return ("V37_MODEL_KIND", f"选中的是 {item.get('role')} 角色文件，不是超分模型")
    if not Path(model).is_file():
        return ("V37_MODEL_MISSING", "超分模型文件不存在")
    return None


def _rule_upscale(spec: dict[str, Any], ctx: ValidationContext, issues: list[dict[str, Any]]) -> None:
    """Rule 37: standalone image/video super-resolution constraints."""
    if str(spec.get("mode") or "") != UPSCALE_MODE:
        return
    block = spec.get("upscale") or {}
    source = str(block.get("source") or "").strip()
    if not source:
        _add(
            issues,
            "V37_SOURCE_REQUIRED",
            37,
            "block",
            "缺少要超分的源图像 / 视频",
            field="upscale.source",
            hint="选择一张图片或一段视频，或从任务产物 / 作品库点「超分」。",
        )
    else:
        kind = upscale_kind(source)
        if kind not in {"image", "video"}:
            _add(
                issues,
                "V37_SOURCE_KIND",
                37,
                "block",
                "超分只接受图像或视频源",
                field="upscale.source",
                hint="支持 png / jpg / webp / bmp / tif 与 mp4 / mov / mkv / webm / avi / m4v。",
            )
        elif not Path(source).is_file():
            _add(
                issues,
                "V37_SOURCE_MISSING",
                37,
                "block",
                "源图像 / 视频文件不存在",
                field="upscale.source",
                hint=source,
            )

    model = str(block.get("model") or "").strip()
    if not model:
        _add(
            issues,
            "V37_MODEL_REQUIRED",
            37,
            "block",
            "缺少超分模型",
            field="upscale.model",
            hint="到模型资产页扫描，或在下载中心下载 RelayVSR / SeedVR2 权重。",
            fix={"kind": "download", "label": "去下载", "route": "#/assets/downloads"},
        )
    else:
        problem = _upscale_model_problem(spec, ctx, model)
        if problem is not None:
            code, message = problem
            _add(issues, code, 37, "block", message, field="upscale.model", hint=model)

    try:
        scale = float(block.get("scale") or 0)
    except (TypeError, ValueError, OverflowError):
        scale = 0.0
    if not (0 < scale <= 8):
        _add(
            issues,
            "V37_SCALE",
            37,
            "block",
            f"超分倍率 {block.get('scale')} 不在 (0, 8] 内",
            field="upscale.scale",
            hint="RelayVSR x2 / x4 模型必须用对应倍率；SeedVR2 可用 1–4。",
        )
    match = _UPSCALE_SCALE_IN_NAME.search(Path(model).name)
    if match and "relayvsr" in Path(model).name.lower():
        expected = float(match.group(1))
        if scale != expected:
            _add(
                issues,
                "V37_SCALE",
                37,
                "block",
                f"RelayVSR 模型需要 :x{int(expected)} 倍率（当前 {block.get('scale')}）",
                field="upscale.scale",
                hint="x2 模型只能 :x2，x4 模型只能 :x4，否则引擎拒绝。",
            )

    vae = str(block.get("vae") or "").strip()
    if vae and not Path(vae).is_file():
        _add(
            issues,
            "V37_VAE",
            37,
            "block",
            "超分 VAE 文件不存在",
            field="upscale.vae",
            hint=vae,
        )

    quant = str(block.get("quant") or "").strip().lower()
    if quant not in {"", "int8", "bf16"}:
        _add(
            issues,
            "V37_QUANT",
            37,
            "block",
            f"超分量化的取值 {block.get('quant')} 不受支持",
            field="upscale.quant",
            hint="只有 auto / int8 / bf16 可用。",
        )

    noise = block.get("noise")
    if noise is not None:
        try:
            value = float(noise)
        except (TypeError, ValueError, OverflowError):
            value = -1
        if not (0 <= value <= 2):
            _add(
                issues,
                "V37_NOISE",
                37,
                "block",
                "超分 noise 必须在 0–2 之间",
                field="upscale.noise",
            )
        elif "relayvsr" in Path(model).name.lower():
            _add(
                issues,
                "V37_NOISE",
                37,
                "block",
                "RelayVSR 不支持 noise 修饰符",
                field="upscale.noise",
                hint="noise 只用于 SeedVR2；清空这个字段。",
            )

    source_kind = upscale_kind(source) if source else ""
    out = spec.get("output") or {}
    name = str(out.get("name") or "").strip().lower()
    image_name = name.endswith((".png", ".jpg", ".jpeg", ".webp"))
    video_name = name.endswith((".mp4", ".mov", ".mkv", ".webm"))
    if (source_kind == "video" and image_name) or (source_kind == "image" and video_name):
        _add(
            issues,
            "V37_VIDEO_OUTPUT",
            37,
            "block",
            "输出扩展名必须与源类型一致",
            field="output.name",
            hint="图像源输出 .png；视频源输出 .mp4（音轨自动保留）。",
        )

    caps = ctx.capabilities or {}
    version = _engine_version_text(ctx)
    if (version and version_key(version) < UPSCALE_MIN_ENGINE) or caps.get("upscaler") is False:
        _add(
            issues,
            "V37_ENGINE",
            37,
            "block",
            f"当前引擎 {version or '（未知）'} 不支持 --upscaler（需要 0.5.19+）",
            field="upscale.model",
            hint="在「设置 → 引擎」升级 tela 到 0.6.1（推荐）或 0.5.19+。",
            fix={"kind": "openSettings", "label": "打开引擎设置", "route": "#/settings/engine"},
        )

    conflicts = []
    if (spec.get("latentUpscale") or {}).get("enabled"):
        conflicts.append("latentUpscale")
    if str((spec.get("model") or {}).get("checkpoint") or "").strip():
        conflicts.append("model.checkpoint")
    if str((spec.get("dub") or {}).get("source") or "").strip():
        conflicts.append("dub")
    if str((spec.get("audio") or {}).get("mode") or "none") not in {"", "none"}:
        conflicts.append("audio")
    if conflicts:
        _add(
            issues,
            "V37_CONFLICT",
            37,
            "block",
            f"超分不能与这些字段同时使用：{', '.join(conflicts)}",
            field="upscale",
            hint="独立超分不加载采样栈；移除这些残留字段后再试。",
        )
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python -m pytest tests/test_validate.py -q`
Expected: PASS（既有 H3/ Ideogram / 局部重绘等测试不回归）。

- [ ] **Step 6: 提交**

Run: `git add app/validate.py tests/test_validate.py; git commit -m "feat(validate): 规则 37 超分校验"`

---

### Task 5: `app/engine.py` — `capabilities.upscaler`

**Files:**
- Modify: `app/engine.py`
- Test: `tests/test_engine.py`

- [ ] **Step 1: 写失败测试**

在 `tests/test_engine.py` 末尾追加：

```python
def test_capabilities_upscaler_is_version_gated(
    manager: EngineManager, tmp_path: Path, monkeypatch, fake_probe
) -> None:
    monkeypatch.setattr(engine_module.paths, "capabilities_dir", lambda: tmp_path / "capabilities")
    help_text = "Usage: tela render --prompt <text> --steps <n>\n"

    manager.install_zip(make_engine_zip(tmp_path / "0.5.18.zip", "0.5.18"))
    monkeypatch.setattr(engine_module, "run_capture", lambda *a, **k: (0, help_text))
    assert manager.capabilities(refresh=True)["upscaler"] is False

    monkeypatch.setattr(engine_module, "run_capture", fake_probe)
    manager.install_zip(make_engine_zip(tmp_path / "0.5.19.zip", "0.5.19"))
    monkeypatch.setattr(engine_module, "run_capture", lambda *a, **k: (0, help_text))
    capped = manager.capabilities(refresh=True)
    assert capped["upscaler"] is True
    assert capped["probeVersion"] == engine_module.CAPABILITY_PROBE_VERSION
```

并在 `test_cached_capabilities_backfills_the_derived_fields` 的断言里加：

```python
    assert cached["upscaler"] is True
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_engine.py -q -k upscaler`
Expected: FAIL（`KeyError: 'upscaler'`）。

- [ ] **Step 3: 实现**

`CAPABILITY_PROBE_VERSION = 5` 改为 `6`。

缓存回填块（`cached.setdefault("ideogram", ...)` 之后）加：

```python
            cached.setdefault("upscaler", version_key(version) >= (0, 5, 19))
```

`data` 字典里（`"ideogram"` 之后）加：

```python
            # Standalone super-resolution (`--upscaler`) arrived in 0.5.19.
            "upscaler": version_key(version) >= (0, 5, 19),
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_engine.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/engine.py tests/test_engine.py; git commit -m "feat(engine): 能力探测 upscaler（0.5.19+）"`

---

### Task 6: 模型角色、清单与费用计划（models / manifest / modelplan / estimate）

**Files:**
- Modify: `app/models.py`（`ROLE_DIRS` / `ROLE_LABELS`）、`app/manifest.py`（`VALID_ROLES`）、`resources/models/manifest.json`（追加 7 条）、`app/modelplan.py`（upscale 分支）、`app/estimate.py`（upscale 分支）
- Test: `tests/test_models.py`、`tests/test_manifest.py`、`tests/test_modelplan.py`、`tests/test_estimate.py`

- [ ] **Step 1: 写失败测试**

`tests/test_models.py` 末尾追加：

```python
def test_scan_groups_upscale_models(tmp_path: Path) -> None:
    root = tmp_path / "models"
    name = "relayvsr_x2_lightx2v_int8_convrot.safetensors"
    path = root / "upscale_models" / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"w")
    catalog = scan_models(root)
    assert catalog["roles"]["upscale"][0]["name"] == name
    assert catalog["roles"]["upscale"][0]["role"] == "upscale"
    assert catalog["roleLabels"]["upscale"] == "超分模型"
```

`tests/test_manifest.py` 的 `test_bundled_manifest_targets_are_role_dirs` 的 `allowed` 加 `"upscale_models"`，并在该测试后追加：

```python
def test_bundled_manifest_upscale_entries() -> None:
    data = load_manifest(paths.models_manifest_path())
    entries = [item for item in data["models"] if item["role"] == "upscale"]
    assert len(entries) == 7
    assert {item["id"] for item in entries} == {
        "upscale-relayvsr-x2",
        "upscale-relayvsr-x4",
        "upscale-relayvsr-vae-x2",
        "upscale-relayvsr-vae-x4",
        "upscale-seedvr2-3b",
        "upscale-seedvr2-7b-sharp",
        "upscale-seedvr2-vae",
    }
    for item in entries:
        assert item["optional"] is True
        assert item["packs"] == []
```

`tests/test_modelplan.py` 末尾追加：

```python
def test_upscale_mode_requires_only_upscaler_models(tmp_path: Path) -> None:
    manifest = load_manifest(Path(__file__).resolve().parent.parent / "resources" / "models" / "manifest.json")
    default = default_spec("upscale")
    needed = required_model_ids(default, manifest)
    assert "upscale-relayvsr-x2" in needed
    assert "upscale-relayvsr-vae-x2" in needed
    assert all(mid.startswith("upscale-") for mid in needed)
    assert "text-qwen3vl-32b-int4" not in needed
```

`tests/test_estimate.py` 末尾追加：

```python
def test_estimate_upscale_is_seedvr2_or_relayvsr_based() -> None:
    relay = {"mode": "upscale", "upscale": {"source": "D:/a.png", "model": "D:/m/relayvsr_x2_int8.safetensors"}}
    seed = {"mode": "upscale", "upscale": {"source": "D:/a.png", "model": "D:/m/seedvr2_3b_int8.safetensors"}}
    low = estimate_job(relay)
    high = estimate_job(seed)
    assert low["vramPeakMb"] > 0 and low["seconds"] > 0
    assert high["vramPeakMb"] > low["vramPeakMb"]
    assert any("超分" in note for note in low["notes"])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_models.py tests/test_manifest.py tests/test_modelplan.py tests/test_estimate.py -q -k "upscale"`
Expected: FAIL。

- [ ] **Step 3: models / manifest**

`app/models.py` 的 `ROLE_DIRS` 加：

```python
    "upscale": ("upscale_models",),
```

`ROLE_LABELS` 加：

```python
    "upscale": "超分模型",
```

`app/manifest.py` 的 `VALID_ROLES` 改为：

```python
VALID_ROLES = {"diffusion", "text_encoder", "vae", "lora", "refmod", "upscale"}
```

`resources/models/manifest.json` 的 `vae-taeh3-preview` 条目之后（`]` 之前）追加：

```json
    {
      "id": "upscale-relayvsr-x2",
      "role": "upscale",
      "label": "RelayVSR x2（5.16 GB，可选）",
      "optional": true,
      "repo": "Comfy-Org/RelayVSR",
      "file": "diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
      "target": "upscale_models",
      "sizeBytes": 5163295248,
      "sha256": "240e75e0c17cf2845d559b25254a230ff7458f81449d7a8c5e7e3fb8275c7b3c",
      "precision": "int8",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/RelayVSR"
    },
    {
      "id": "upscale-relayvsr-x4",
      "role": "upscale",
      "label": "RelayVSR x4（5.16 GB，可选）",
      "optional": true,
      "repo": "Comfy-Org/RelayVSR",
      "file": "diffusion_models/relayvsr_x4_int8_convrot.safetensors",
      "target": "upscale_models",
      "sizeBytes": 5164179952,
      "sha256": "21303b3c5f9ab4e1fd3fe00df5dd2e0b343f0cf2e3d269e03a9872000a313a2e",
      "precision": "int8",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/RelayVSR"
    },
    {
      "id": "upscale-relayvsr-vae-x2",
      "role": "upscale",
      "label": "RelayVSR VAE x2（122 MB，可选）",
      "optional": true,
      "repo": "Comfy-Org/RelayVSR",
      "file": "vae/relayvsr_flash_vae_x2_fp32.safetensors",
      "target": "vae",
      "sizeBytes": 127759464,
      "sha256": "b5bb0339acb5b52545911ea29a51b4c5b805776a779222b5a14591571f42e21c",
      "precision": "fp32",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/RelayVSR"
    },
    {
      "id": "upscale-relayvsr-vae-x4",
      "role": "upscale",
      "label": "RelayVSR VAE x4（122 MB，可选）",
      "optional": true,
      "repo": "Comfy-Org/RelayVSR",
      "file": "vae/relayvsr_flash_vae_x4_fp32.safetensors",
      "target": "vae",
      "sizeBytes": 127759784,
      "sha256": "7b8b8c99275fd5c4501b0589cc7b4c4506456a5df83160ef4e207e147b30f714",
      "precision": "fp32",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/RelayVSR"
    },
    {
      "id": "upscale-seedvr2-3b",
      "role": "upscale",
      "label": "SeedVR2 3B（3.46 GB，可选）",
      "optional": true,
      "repo": "Comfy-Org/SeedVR2",
      "file": "diffusion_models/seedvr2_3b_int8_convrot.safetensors",
      "target": "upscale_models",
      "sizeBytes": 3458259704,
      "sha256": "c3dec8bcc5916843a8a858572970597462e1f2dc598d6dfd818f6cd40f53a157",
      "precision": "int8",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/SeedVR2"
    },
    {
      "id": "upscale-seedvr2-7b-sharp",
      "role": "upscale",
      "label": "SeedVR2 7B sharp（16.5 GB，可选）",
      "optional": true,
      "repo": "Comfy-Org/SeedVR2",
      "file": "diffusion_models/seedvr2_7b_sharp_fp16.safetensors",
      "target": "upscale_models",
      "sizeBytes": 16480583960,
      "sha256": "70823bca54b9c24eeb56e1c452697c7c2a430867e58db0e376c6e260f3a4489d",
      "precision": "fp16",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/SeedVR2"
    },
    {
      "id": "upscale-seedvr2-vae",
      "role": "upscale",
      "label": "SeedVR2 VAE（478 MB，可选）",
      "optional": true,
      "repo": "Comfy-Org/SeedVR2",
      "file": "vae/seedvr2_ema_vae_fp16.safetensors",
      "target": "vae",
      "sizeBytes": 501324814,
      "sha256": "20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1",
      "precision": "fp16",
      "packs": [],
      "license": "Apache-2.0",
      "homepage": "https://huggingface.co/Comfy-Org/SeedVR2"
    }
```

- [ ] **Step 4: modelplan 与 estimate**

`app/modelplan.py` 的 `required_model_ids` 在 `if mode == "ideogram": return []` 之后加：

```python
    if mode == "upscale":
        block = spec.get("upscale") or {}
        chosen = str(block.get("model") or "").strip()
        chosen_vae = str(block.get("vae") or "").strip()
        by_name: dict[str, str] = {}
        for item in models:
            if item.get("role") != "upscale":
                continue
            by_name[item["id"]] = item["id"]
            by_name[str(item.get("fileName") or "")] = item["id"]
            by_name[str(item.get("file") or "")] = item["id"]
        needed_upscale: list[str] = []

        def _upscale_id(value: str) -> str | None:
            key = value.replace("\\", "/").rsplit("/", 1)[-1]
            return by_name.get(value) or by_name.get(key)

        if chosen:
            mid = _upscale_id(chosen)
            if mid:
                needed_upscale.append(mid)
        else:
            for fallback in ("upscale-relayvsr-x2", "upscale-relayvsr-vae-x2"):
                if fallback in by_name:
                    needed_upscale.append(fallback)
        if chosen_vae:
            mid = _upscale_id(chosen_vae)
            if mid:
                needed_upscale.append(mid)
        order = {item["id"]: index for index, item in enumerate(models)}
        return sorted(set(needed_upscale), key=lambda mid: order.get(mid, 10**6))
```

`app/estimate.py` 的 `estimate_job` 在 docstring 之后、`out = spec.get("output") or {}` 之前加：

```python
    if str(spec.get("mode") or "") == "upscale":
        return _estimate_upscale(spec, vram_limit_mb=vram_limit_mb, gpu_supported=gpu_supported)
```

并在 `estimate_job` 之后加：

```python
#: Measured peaks (RTX 5090, tela 0.6.1): RelayVSR ~6.5 GiB, SeedVR2 3B ~18 GiB.
_UPSCALE_WEIGHT_GB = {"relayvsr": 6.5, "seedvr2-3b": 18.4, "seedvr2-7b": 40.0}


def _estimate_upscale(
    spec: dict[str, Any], *, vram_limit_mb: int | None, gpu_supported: bool | None
) -> dict[str, Any]:
    block = spec.get("upscale") or {}
    model = str(block.get("model") or "").lower()
    if "seedvr2" in model:
        vram_gb = _UPSCALE_WEIGHT_GB["seedvr2-7b"] if "7b" in model else _UPSCALE_WEIGHT_GB["seedvr2-3b"]
        seconds = 70
    else:
        vram_gb = _UPSCALE_WEIGHT_GB["relayvsr"]
        seconds = 3
    notes = [
        "超分估算基于实测区间：RelayVSR 约 6.5 GiB / 数秒，SeedVR2 3B 约 18 GiB / 一分钟级",
        "估算值，实际取决于引擎实现、分辨率与显存碎片",
    ]
    level = "ok"
    if vram_limit_mb and vram_limit_mb > 0:
        limit_gb = vram_limit_mb / 1024
        ratio = vram_gb / limit_gb
        level = "block" if ratio > 1 else ("tight" if ratio > 0.85 else "ok")
        if ratio > 1:
            notes.append(f"估算峰值 {vram_gb:.1f} GB 超过显存 {limit_gb:.0f} GB，可能 OOM")
    if gpu_supported is False:
        level = "block"
        notes.append("当前 GPU 架构不在 tela 支持范围，显存估算仅供参考，无法出片")
    return {
        "vramPeakMb": int(math.ceil(vram_gb * 1024)),
        "seconds": seconds,
        "level": level,
        "notes": notes,
        "basis": {"model": model or "relayvsr", "scale": block.get("scale")},
    }
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python -m pytest tests/test_models.py tests/test_manifest.py tests/test_modelplan.py tests/test_estimate.py -q`
Expected: PASS。

- [ ] **Step 6: 提交**

Run: `git add app/models.py app/manifest.py app/modelplan.py app/estimate.py resources/models/manifest.json tests/test_models.py tests/test_manifest.py tests/test_modelplan.py tests/test_estimate.py; git commit -m "feat(models): 超分模型角色、清单与模型计划"`

---

### Task 7: `app/server.py` + `app/pathalias.py` — 源路径白名单与别名

**Files:**
- Modify: `app/server.py`（`_spec_asset_paths`）、`app/pathalias.py`（`engine_paths`、rewrite 循环）
- Test: `tests/test_pathalias.py`（若存在，否则 `tests/test_runner.py` 追加）

- [ ] **Step 1: 写失败测试**

`tests/test_pathalias.py` 顶部已有 `from app import pathalias` 与 `from app.command import default_output_path`；在文件末尾追加（并在文件顶部补 `from app.spec import prepare_spec`）：

```python
def test_engine_paths_includes_upscale_source(tmp_path: Path) -> None:
    source = _media(tmp_path / "素材" / "源 视频.mp4")
    spec = {"mode": "upscale", "upscale": {"source": str(source), "model": "D:/m/up.safetensors"}}
    assert str(source) in pathalias.engine_paths(spec)


def test_plan_aliases_upscale_source(tmp_path: Path) -> None:
    source = _media(tmp_path / "素材" / "源 图.png")
    spec = prepare_spec(
        {
            "mode": "upscale",
            "upscale": {"source": str(source), "model": str(tmp_path / "up.safetensors")},
            "output": {"dir": str(tmp_path / "out"), "name": "a.png"},
        }
    )[0]
    alias = pathalias.plan(spec, job_id="job1", destination=str(tmp_path / "out" / "a.png"), root=tmp_path / "alias")
    assert alias is not None
    assert alias.spec["upscale"]["source"] != str(source)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_pathalias.py -q -k upscale`
Expected: FAIL。

- [ ] **Step 3: 实现**

`app/pathalias.py` 的 `engine_paths` 在 `inpaint` 两行之后加：

```python
    upscale = spec.get("upscale") or {}
    paths.append(str(upscale.get("source") or ""))
```

rewrite 循环（`inpaint` 循环之后）加：

```python
        upscale = rewritten.get("upscale") or {}
        if upscale.get("source"):
            upscale["source"] = alias.alias(str(upscale["source"]))
```

`app/server.py` 的 `_spec_asset_paths` 在 `inpaint` 两行之后加：

```python
    upscale = spec.get("upscale") or {}
    values.extend([upscale.get("source"), upscale.get("model"), upscale.get("vae")])
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_pathalias.py tests/test_server.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/server.py app/pathalias.py tests/test_pathalias.py; git commit -m "feat: 超分源路径白名单与别名"`

---

### Task 8: 前端基础 — 类型、路由、工具卡与侧栏

**Files:**
- Modify: `web/src/lib/types.ts`、`web/src/lib/router.ts`、`web/src/pages/Tools.tsx`、`web/src/components/Sidebar.tsx`、`web/src/components/workbench/ModePicker.tsx`
- Test: `pnpm exec tsc --noEmit`（无 vitest）

> `App.tsx` 对 `UpscalePage` 的 import 与路由分支放在 Task 9（页面创建之后），否则本 Task 结束时 `tsc` 会因找不到模块而失败。

- [ ] **Step 1: 类型**

`web/src/lib/types.ts`：

- `Spec` 的 `dub?: { source: string };` 之后加：

```ts
  /** Hidden upscale mode: image/video super-resolution source and model. */
  upscale?: {
    source: string;
    model: string;
    vae: string;
    scale: number;
    quant: string;
    detail: number | null;
    colorFix: string;
    noise: number | null;
    seed: number | null;
    tile: number;
    tileOverlap: number;
    batch: number;
    overlap: number;
    interval: number;
  };
```

- `SpecModeMeta` 末尾 `inputs: string[];` 之后加：

```ts
  /** Hidden modes (replay / dub / upscale) are not offered in the mode picker. */
  hidden?: boolean;
```

- `Capabilities` 的 `ideogram?: boolean;` 之后加：

```ts
  /** 0.5.19+: standalone `--upscaler` super-resolution. */
  upscaler?: boolean;
```

- [ ] **Step 2: 路由**

`web/src/lib/router.ts`：

`Route` 的 `| { name: "inpaint" }` 之后加：

```ts
  | { name: "upscale"; source?: string }
```

`parseHash` 开头改为：

```ts
export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#/, "") || "/";
  const queryIndex = raw.indexOf("?");
  const query = queryIndex >= 0 ? new URLSearchParams(raw.slice(queryIndex + 1)) : null;
  const clean = queryIndex >= 0 ? raw.slice(0, queryIndex) || "/" : raw;
  const parts = clean.split("/").filter(Boolean);
```

`if (parts[1] === "inpaint") return { name: "inpaint" };` 之后加：

```ts
    if (parts[1] === "upscale") return { name: "upscale", source: query?.get("source") ?? "" };
```

`inpaintHash()` 之后加：

```ts
/** Image / video super-resolution tool. `source` pre-fills the source field. */
export function upscaleHash(source?: string): string {
  const path = (source ?? "").trim();
  return path ? `#/tools/upscale?source=${encodeURIComponent(path)}` : "#/tools/upscale";
}
```

- [ ] **Step 3: 工具卡、侧栏与 ModePicker**

`web/src/pages/Tools.tsx`：

- import 改为：

```ts
import { Clapperboard, Layers, Maximize2, Mic, Paintbrush, Wand2, Wrench } from "lucide-react";
import { STORYBOARD_HOME_HASH, upscaleHash } from "../lib/router";
```

- `usePageMeta` 改为：

```ts
  usePageMeta("创作工具", "故事板、提示词助手、RefMod、配音、局部重绘与超分");
```

- 最后一个工具卡（局部重绘）之后加：

```tsx
        <Card className="tool-card">
          <CardBody>
            <div className="row gap-2">
              <Maximize2 size={18} />
              <h3>图像 / 视频超分</h3>
              <Badge tone="success">可用</Badge>
            </div>
            <p className="muted small">
              用 RelayVSR / SeedVR2 放大图像或视频；视频保留帧率与音轨。可从任务产物或作品库直接带入。
            </p>
            <Button variant="secondary" size="sm" onClick={() => onNavigate(upscaleHash())}>
              打开工具
            </Button>
          </CardBody>
        </Card>
```

`web/src/components/Sidebar.tsx` 的 tools active 分支改为：

```ts
      (item.key === "tools" &&
        (route.name === "tools" ||
          route.name === "storyboard" ||
          route.name === "storyboard-home" ||
          route.name === "storyboard-recent" ||
          route.name === "prompt-assistant" ||
          route.name === "refmod" ||
          route.name === "dub" ||
          route.name === "inpaint" ||
          route.name === "upscale")) ||
```

`web/src/components/workbench/ModePicker.tsx` 的注释块末尾（`// \`inpaint\` is absent...` 段落之后）加：

```ts
//
// `upscale` is absent for the same reason: standalone super-resolution is its
// own tool page (`#/tools/upscale`) with a source preview and model card the
// workbench has no fields for.
```

- [ ] **Step 4: 类型检查**

Run: `cd web; pnpm exec tsc --noEmit`
Expected: 0 error。

- [ ] **Step 5: 提交**

Run: `git add web/src/lib/types.ts web/src/lib/router.ts web/src/pages/Tools.tsx web/src/components/Sidebar.tsx web/src/components/workbench/ModePicker.tsx; git commit -m "feat(web): 超分页路由、类型与工具入口"`

---

### Task 9: `web/src/pages/Upscale.tsx` — 超分页与 App 分派

**Files:**
- Create: `web/src/pages/Upscale.tsx`
- Modify: `web/src/App.tsx`、`web/src/styles.css`（少量布局类）

- [ ] **Step 1: 创建页面**

新建 `web/src/pages/Upscale.tsx`：

```tsx
import { useMutation } from "@tanstack/react-query";
import { Film, Image as ImageIcon, Maximize2, Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../lib/api";
import { bytes } from "../lib/format";
import { roleOptions } from "../lib/modelOptions";
import { useCommandPreview, useModels, useValidation } from "../lib/queries";
import { queueHash } from "../lib/router";
import type { AssetProbe, Spec } from "../lib/types";
import { toast } from "../stores/toasts";
import { PathPicker } from "../components/PathPicker";
import { LibraryPickerDialog } from "../components/library/LibraryPickerDialog";
import { CommandBlock } from "../components/queue/LogPanel";
import { IssueList } from "../components/workbench/IssueList";
import {
  Badge,
  Button,
  Card,
  CardBody,
  Input,
  Select,
  Spinner,
  usePageMeta,
} from "../components/ui";

const PREVIEW_DEBOUNCE_MS = 300;

type UpscaleBlock = NonNullable<Spec["upscale"]>;

const EMPTY_UPSCALE: UpscaleBlock = {
  source: "",
  model: "",
  vae: "",
  scale: 2,
  quant: "",
  detail: null,
  colorFix: "off",
  noise: null,
  seed: null,
  tile: 0,
  tileOverlap: 0,
  batch: 0,
  overlap: 0,
  interval: 0,
};

function basename(path: string): string {
  return path.split(/[\\/]/).pop() ?? "";
}

/**
 * `#/tools/upscale` — standalone image / video super-resolution.
 *
 * The engine runs `render -i <source> --upscaler <model> -o <out>`: there is no
 * prompt, sampler or size. The page therefore has three cards only: source,
 * model, and output/validation. `initialSource` comes from the `?source=` hash
 * when opened from a job artifact or the library; it pre-fills the field but
 * never auto-submits.
 */
export function UpscalePage({
  initialSource = "",
  onNavigate,
}: {
  initialSource?: string;
  onNavigate: (hash: string) => void;
}) {
  usePageMeta("图像 / 视频超分", "放大图像或视频；视频保留帧率与音轨");
  const [spec, setSpec] = useState<Spec | null>(null);
  const [error, setError] = useState("");
  const [probe, setProbe] = useState<AssetProbe | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const modelsQuery = useModels();
  const [debounced, setDebounced] = useState<Spec | null>(null);
  const validation = useValidation(debounced, { keepPrevious: true });
  const preview = useCommandPreview(debounced, Boolean(debounced), { keepPrevious: true });

  useEffect(() => {
    if (!spec) {
      setDebounced(null);
      return;
    }
    const timer = window.setTimeout(() => setDebounced(spec), PREVIEW_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [spec]);

  useEffect(() => {
    let cancelled = false;
    api
      .defaults("upscale")
      .then((result) => {
        if (cancelled) return;
        const next = result.spec;
        if (initialSource && next.upscale) next.upscale.source = initialSource;
        setSpec(next);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [initialSource]);

  const sourcePath = spec?.upscale?.source?.trim() ?? "";
  useEffect(() => {
    if (!sourcePath) {
      setProbe(null);
      return;
    }
    let cancelled = false;
    api
      .probeAssets([sourcePath])
      .then((result) => {
        if (!cancelled) setProbe(result.assets[0] ?? null);
      })
      .catch(() => {
        if (!cancelled) setProbe(null);
      });
    return () => {
      cancelled = true;
    };
  }, [sourcePath]);

  const modelOptions = useMemo(
    () => roleOptions(modelsQuery.data?.models, "upscale"),
    [modelsQuery.data],
  );
  const vaeOptions = useMemo(
    () =>
      roleOptions(modelsQuery.data?.models, "vae").filter((option) =>
        /relayvsr|seedvr/i.test(option.value),
      ),
    [modelsQuery.data],
  );
  const block = spec?.upscale ?? EMPTY_UPSCALE;
  const issues = validation.data?.issues ?? [];
  const blocks = validation.data?.summary.block ?? 0;

  const patch = (fn: (draft: Spec) => void) => {
    if (!spec) return;
    setSpec((current) => {
      if (!current) return current;
      const draft = structuredClone(current);
      fn(draft);
      return draft;
    });
  };

  const pickSource = async () => {
    try {
      const result = await api.pick({
        kind: "file",
        title: "选择要超分的图像或视频",
        filters: [
          { label: "图像", pattern: "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff" },
          { label: "视频", pattern: "*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v" },
        ],
      });
      const path = result.paths[0];
      if (!path) return;
      patch((draft) => {
        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: path };
      });
    } catch (err) {
      toast.error("无法选择源文件", err instanceof ApiError ? err.message : String(err));
    }
  };

  const submit = useMutation({
    mutationFn: () => api.createJob(spec!, `超分 · ${basename(sourcePath) || "source"}`),
    onSuccess: (result) => {
      toast.success("超分任务已入队", "视频会保留帧率与音轨。");
      onNavigate(queueHash(result.job.id));
    },
    onError: (err) => toast.error("无法开始超分", err instanceof ApiError ? err.message : String(err)),
  });

  if (error) {
    return (
      <div className="page">
        <Card>
          <CardBody>
            <p className="warn-text">{error}</p>
          </CardBody>
        </Card>
      </div>
    );
  }
  if (!spec) {
    return (
      <div className="page page-loading">
        <Spinner />
        <span className="muted">正在准备超分任务…</span>
      </div>
    );
  }

  return (
    <div className="page dub-page">
      <div className="dub-head">
        <div className="dub-head-title">
          <h2>
            <Maximize2 size={18} /> 图像 / 视频超分
          </h2>
          <p className="muted small">
            用超分模型放大图像或视频；视频保留帧率与音轨，不需要提示词、采样器或尺寸。
          </p>
        </div>
        <div className="dub-head-actions">
          <Button variant="ghost" onClick={() => onNavigate("#/tools")}>
            返回工具
          </Button>
          <Button
            variant="primary"
            icon={<Play size={14} />}
            loading={submit.isPending}
            disabled={blocks > 0 || !sourcePath}
            onClick={() => submit.mutate()}
          >
            开始超分
          </Button>
        </div>
      </div>

      <div className="dub-grid">
        <Card>
          <CardBody>
            <div className="field" data-field="upscale.source">
              <span className="field-label">源图像 / 视频</span>
              <div className="row gap-2">
                <Input
                  value={block.source}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: event.target.value };
                    })
                  }
                  placeholder="选择一张图片或一段视频"
                  spellCheck={false}
                />
                <Button variant="secondary" icon={<ImageIcon size={13} />} onClick={() => void pickSource()}>
                  选择
                </Button>
                <Button variant="ghost" onClick={() => setPickerOpen(true)}>
                  从作品库选
                </Button>
              </div>
              {probe?.exists && (
                <span className="field-hint">
                  {probe.kind === "video" ? "视频" : "图像"}
                  {probe.width && probe.height ? ` · ${probe.width}×${probe.height}` : ""}
                  {probe.durationS ? ` · ${probe.durationS.toFixed(1)}s` : ""}
                  {probe.sizeBytes ? ` · ${bytes(probe.sizeBytes)}` : ""}
                  {probe.kind === "video" && probe.hasAudio ? " · 含音轨" : ""}
                </span>
              )}
              {probe && !probe.exists && <span className="field-hint warn-text">文件不存在：{probe.error || block.source}</span>}
            </div>

            {probe?.exists && (
              <div className="upscale-preview">
                {probe.kind === "video" ? (
                  <video src={api.mediaUrl(block.source)} controls controlsList="nodownload" preload="metadata" />
                ) : (
                  <img src={api.mediaUrl(block.source)} alt={block.source} />
                )}
              </div>
            )}

            <label className="field" data-field="upscale.model">
              <span className="field-label">超分模型</span>
              <Select
                value={block.model}
                onChange={(event) =>
                  patch((draft) => {
                    draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), model: event.target.value };
                  })
                }
              >
                <option value="">选择超分模型…</option>
                {modelOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
                {block.model && !modelOptions.some((option) => option.value === block.model) && (
                  <option value={block.model}>{block.model}（未在模型目录中）</option>
                )}
              </Select>
              <span className="field-hint">
                {modelOptions.length === 0
                  ? "upscale_models/ 里没有超分权重，去「模型资产 → 下载中心」按需下载 RelayVSR / SeedVR2。"
                  : "应用以绝对路径传 --upscaler；RelayVSR x2 / x4 的倍率必须与文件名一致。"}
              </span>
            </label>

            <div className="form-grid-2">
              <label className="field" data-field="upscale.scale">
                <span className="field-label">放大倍率</span>
                <Input
                  type="number"
                  min={0.5}
                  max={8}
                  step={0.5}
                  value={block.scale}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), scale: Number(event.target.value) };
                    })
                  }
                />
              </label>
              <label className="field" data-field="upscale.vae">
                <span className="field-label">VAE（可留空自动发现）</span>
                <Select
                  value={block.vae}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), vae: event.target.value };
                    })
                  }
                >
                  <option value="">（留空由引擎自动发现）</option>
                  {vaeOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                  {block.vae && !vaeOptions.some((option) => option.value === block.vae) && (
                    <option value={block.vae}>{block.vae}</option>
                  )}
                </Select>
              </label>
            </div>

            <div className="form-grid-2">
              <label className="field" data-field="upscale.quant">
                <span className="field-label">量化</span>
                <Select
                  value={block.quant}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), quant: event.target.value };
                    })
                  }
                >
                  <option value="">自动</option>
                  <option value="int8">int8</option>
                  <option value="bf16">bf16</option>
                </Select>
              </label>
              <label className="field" data-field="output.name">
                <span className="field-label">输出文件名</span>
                <Input
                  value={spec.output.name}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.output.name = event.target.value;
                    })
                  }
                  placeholder="留空自动命名"
                  spellCheck={false}
                />
              </label>
            </div>

            <div className="field">
              <span className="field-label">输出目录</span>
              <PathPicker
                value={spec.output.dir}
                onChange={(value) =>
                  patch((draft) => {
                    draft.output.dir = value;
                  })
                }
                hint="留空使用设置里的默认输出目录"
              />
            </div>

            <details
              className="upscale-advanced"
              open={advanced}
              onToggle={(event) => setAdvanced((event.currentTarget as HTMLDetailsElement).open)}
            >
              <summary className="field-label">高级参数</summary>
              <div className="form-grid-2">
                <label className="field" data-field="upscale.detail">
                  <span className="field-label">detail (0–1)</span>
                  <Input
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={block.detail ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          detail: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.colorFix">
                  <span className="field-label">色彩修复</span>
                  <Select
                    value={block.colorFix}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), colorFix: event.target.value };
                      })
                    }
                  >
                    <option value="off">关闭</option>
                    <option value="lab">lab</option>
                    <option value="wavelet">wavelet</option>
                    <option value="adain">adain</option>
                  </Select>
                </label>
                <label className="field" data-field="upscale.noise">
                  <span className="field-label">noise（仅 SeedVR2，0–2）</span>
                  <Input
                    type="number"
                    min={0}
                    max={2}
                    step={0.05}
                    value={block.noise ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          noise: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.seed">
                  <span className="field-label">超分 seed</span>
                  <Input
                    type="number"
                    value={block.seed ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          seed: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.tile">
                  <span className="field-label">tile (px)</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.tile}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), tile: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.tileOverlap">
                  <span className="field-label">tile-overlap (px)</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.tileOverlap}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          tileOverlap: Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.batch">
                  <span className="field-label">batch（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.batch}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), batch: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.overlap">
                  <span className="field-label">overlap（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.overlap}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), overlap: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.interval">
                  <span className="field-label">interval（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.interval}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), interval: Number(event.target.value) };
                      })
                    }
                  />
                </label>
              </div>
            </details>
          </CardBody>
        </Card>

        <Card>
          <CardBody>
            <div className="row gap-2 wrap">
              <Badge tone="neutral">
                <Film size={11} /> 独立超分
              </Badge>
              <Badge tone={blocks > 0 ? "danger" : "success"}>
                {blocks > 0 ? `${blocks} 个阻断` : "可以开始"}
              </Badge>
            </div>
            <p className="muted small">
              引擎使用 <code className="mono">render -i</code> 与{' '}
              <code className="mono">--upscaler</code>，不会发送 checkpoint、提示词、采样器、宽高或帧数。
            </p>

            <IssueList issues={issues} onNavigate={onNavigate} compact />

            <span className="field-label">命令预览</span>
            {preview.data?.preview ? (
              <CommandBlock argv={preview.data.preview.argv} display={preview.data.preview.display} />
            ) : (
              <pre className="command-preview mono small">（准备中）</pre>
            )}
          </CardBody>
        </Card>
      </div>

      <LibraryPickerDialog
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        existingPaths={sourcePath ? [sourcePath] : []}
        onPick={(items) => {
          const picked = items.find((item) => item.kind === "image" || item.kind === "video");
          if (!picked) return;
          patch((draft) => {
            draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: picked.path };
          });
          setPickerOpen(false);
        }}
      />
    </div>
  );
}
```

> 注意：`Trash2` 与 `IconButton` 未使用，若 `tsc` 报未使用变量错误则从 import 删掉（tsconfig 若开 `noUnusedLocals`）。先按上面写，跑 `tsc` 后删多余 import。

- [ ] **Step 2: App 分派**

`web/src/App.tsx` 的 import 列表在 `import { InpaintPage } from "./pages/Inpaint";` 之后加：

```ts
import { UpscalePage } from "./pages/Upscale";
```

`switch (route.name)` 的 `case "inpaint":` 之后加：

```ts
      case "upscale":
        return (
          <UpscalePage key={route.source ?? ""} initialSource={route.source ?? ""} onNavigate={navigate} />
        );
```

- [ ] **Step 3: 样式**

`web/src/styles.css` 的 `.dub-issues li` 之后加：

```css
.upscale-preview {
  margin: 10px 0 12px;
  max-width: 100%;
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--surface-2);
}

.upscale-preview img,
.upscale-preview video {
  display: block;
  max-width: 100%;
  max-height: 360px;
  object-fit: contain;
}

.upscale-advanced {
  margin-top: 10px;
}

.upscale-advanced summary {
  cursor: pointer;
  margin-bottom: 8px;
}
```

- [ ] **Step 4: 类型检查与提交**

Run: `cd web; pnpm exec tsc --noEmit`
Expected: 0 error（如报未使用 import，删除后复跑）。

Run: `git add web/src/pages/Upscale.tsx web/src/App.tsx web/src/styles.css; git commit -m "feat(web): 图像/视频超分页"`

---

### Task 10: 入口按钮 — 任务产物与作品库

**Files:**
- Modify: `web/src/components/queue/LogPanel.tsx`、`web/src/components/queue/JobDetail.tsx`、`web/src/pages/Queue.tsx`、`web/src/pages/Library.tsx`
- [ ] **Step 1: `ArtifactList` 增加 `onUpscale`**

`web/src/components/queue/LogPanel.tsx` 的 `ArtifactList` 签名改为：

```tsx
export function ArtifactList({
  artifacts,
  onReveal,
  onUpscale,
}: {
  artifacts: { path: string; sizeBytes: number; kind: string }[];
  onReveal?: () => void;
  onUpscale?: (path: string) => void;
}) {
```

在「定位」按钮之后加：

```tsx
            {onUpscale && (isImage || isVideo) && (
              <Button variant="ghost" size="sm" onClick={() => onUpscale(item.path)}>
                超分
              </Button>
            )}
```

- [ ] **Step 2: `JobDetail` 透传**

`web/src/components/queue/JobDetail.tsx` 的 `JobDetail` props 加 `onUpscale?: (path: string) => void;`，解构加 `onUpscale,`，并把 `<ArtifactList artifacts={job.artifacts} onReveal={onReveal} />` 改为：

```tsx
          <ArtifactList artifacts={job.artifacts} onReveal={onReveal} onUpscale={onUpscale} />
```

- [ ] **Step 3: `Queue` 与 `Library`**

`web/src/pages/Queue.tsx` 的 import 加：

```ts
import { upscaleHash } from "../lib/router";
```

`<JobDetail ... />` 的 `onOpenLibrary` 之后加：

```tsx
              onUpscale={(path) => {
                window.location.hash = upscaleHash(path);
              }}
```

`web/src/pages/Library.tsx` 的 import 加 `upscaleHash`（从 `../lib/router`）。在「一键复现」按钮之后加：

```tsx
                  {(detail.kind === "image" || detail.kind === "video") && (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={<Wand2 size={13} />}
                      disabled={!detail.exists}
                      onClick={() => onNavigate(upscaleHash(detail.path))}
                    >
                      超分
                    </Button>
                  )}
```

- [ ] **Step 4: 类型检查与提交**

Run: `cd web; pnpm exec tsc --noEmit`
Expected: 0 error。

Run: `git add web/src/components/queue/LogPanel.tsx web/src/components/queue/JobDetail.tsx web/src/pages/Queue.tsx web/src/pages/Library.tsx; git commit -m "feat(web): 产物与作品库超分入口"`

---

### Task 11: 资产页角色标签

**Files:**
- Modify: `web/src/components/assets/DownloadCenter.tsx`、`web/src/components/assets/ModelFiles.tsx`、`web/src/pages/Assets.tsx`

- [ ] **Step 1: 三个 `ROLE_ORDER` / 标签表**

`DownloadCenter.tsx`：

```ts
const ROLE_ORDER = ["diffusion", "text_encoder", "vae", "lora", "refmod", "upscale"];
const ROLE_LABELS: Record<string, string> = {
  diffusion: "DiT / Checkpoint",
  text_encoder: "文本编码器",
  vae: "VAE",
  lora: "LoRA",
  refmod: "RefMod",
  upscale: "超分模型",
};
```

`web/src/components/assets/ModelFiles.tsx`：

```ts
const ROLE_ORDER = ["diffusion", "text_encoder", "vae", "lora", "refmod", "upscale"];
const ROLE_LABELS: Record<string, string> = {
  diffusion: "DiT / Checkpoint",
  text_encoder: "文本编码器",
  vae: "VAE",
  lora: "LoRA",
  refmod: "RefMod",
  upscale: "超分模型",
};
```

`FIXED_NAME_ROLES` 不加 `upscale`（超分模型不按固定文件名查找）。

`Assets.tsx` 的 `ROLE_ORDER` 加 `"upscale"`（`CRITICAL_ROLES` 不动）。

- [ ] **Step 2: 类型检查与提交**

Run: `cd web; pnpm exec tsc --noEmit`
Expected: 0 error。

Run: `git add web/src/components/assets/DownloadCenter.tsx web/src/components/assets/ModelFiles.tsx web/src/pages/Assets.tsx; git commit -m "feat(web): 资产页超分模型角色"`

---

### Task 12: 文档同步与版本号 0.20.0

**Files:**
- Modify: `AGENTS.md`、`docs/usage.md`、`docs/api.md`、`docs/feature-list.md`、`features.md`、`design.md`、`docs/directory.md`、`README.md`、`docs/history.md`
- Modify（版本四处）：`app/__init__.py`、`web/package.json`、`build.ps1`、`installer/installer.nsi`

- [ ] **Step 1: 版本四处**

```powershell
# app/__init__.py
(Get-Content app\__init__.py -Raw).Replace('__version__ = "0.19.1"', '__version__ = "0.20.0"') | Set-Content app\__init__.py -NoNewline -Encoding UTF8
# web/package.json
(Get-Content web\package.json -Raw).Replace('"version": "0.19.1"', '"version": "0.20.0"') | Set-Content web\package.json -NoNewline -Encoding UTF8
# build.ps1
(Get-Content build.ps1 -Raw).Replace('[string]$Version = "0.19.1"', '[string]$Version = "0.20.0"') | Set-Content build.ps1 -Encoding UTF8
# installer/installer.nsi
(Get-Content installer\installer.nsi -Raw).Replace('!define APP_VERSION "0.19.1"', '!define APP_VERSION "0.20.0"').Replace('!define APP_VERSION4 "0.19.1.0"', '!define APP_VERSION4 "0.20.0.0"') | Set-Content installer\installer.nsi -Encoding UTF8
```

**必须检查 BOM**（`build.ps1` / `installer.nsi`）：

```powershell
$bom = [System.IO.File]::ReadAllBytes('build.ps1')[0..2]
"{0:X2} {1:X2} {2:X2}" -f $bom[0],$bom[1],$bom[2]
# 必须输出 EF BB BF
```

若被去掉，恢复：

```powershell
$t = Get-Content build.ps1 -Raw -Encoding UTF8
Set-Content build.ps1 -Value ("`u{FEFF}" + $t) -NoNewline -Encoding UTF8
```

（对 `installer\installer.nsi` 同样检查。）

- [ ] **Step 2: 规则数与模式数**

- `docs/api.md`：模式数 17 → 18（`GET /api/spec/modes` 说明里补 `upscale`）；`POST /api/validate` 的「36 条」→「37 条硬约束校验（… / 超分 V37）」；补 `V37_*` 代码清单与 `upscale` 模式说明（`prepare_spec` 只发 `render -i … --upscaler … -o …`）。
- `docs/usage.md`：`36 条硬约束` → `37 条`；新增「图像 / 视频超分」一节（`#/tools/upscale`、默认 RelayVSR x2、视频保帧率/音轨、入口来自产物/作品库、0.5.19+、模型在下载中心按需下载）。
- `docs/feature-list.md`：加一行超分工具（含入口）；「Spec 共 17 种模式」→ 18；「36 组 125 条」→「37 组 …」（按当前实际计数改，若不确定就写「37 组」）。
- `features.md`：规则表 §6 加第 37 行（超分：缺源/模型、源类型、倍率、VAE、输出扩展名、引擎门、量化、noise、冲突）；模式矩阵 §7 加 `upscale` 一行；可加一条 backlog 已交付记录。
- `design.md`：模式列表补 `upscale`；规则数同步。
- `docs/directory.md`：路由加 `#/tools/upscale`；`web/src/pages/` 加 `Upscale.tsx`；`app/` 的 `command.py`/`validate.py` 描述加超分。
- `README.md`：模式数 / 规则数 / 功能表加超分（`17 种` → `18 种`，若原文有）。
- `AGENTS.md`：顶部状态段加一条「图像/视频超分已交付（0.20.0）」；§1 版本改 `0.20.0`；`app/validate.py` 描述 36 → 37 条（含超分 V37）；§3 路由表加 `#/tools/upscale`；`web/src/pages/` 加 `Upscale.tsx`。
- `docs/history.md`：加一条 0.20.0 交付记录（含验证结果）。

- [ ] **Step 3: 搜索残留**

Run: `Select-String -Path AGENTS.md,docs\usage.md,docs\api.md,README.md,docs\feature-list.md,features.md,design.md,docs\directory.md -Pattern '36 条硬约束|36 条硬约束校验|36 组|17 种模式|共 \*\*17\*\* 个模式|0\.19\.1' | ForEach-Object { "{0}:{1}: {2}" -f $_.Filename,$_.LineNumber,$_.Line.Trim() }`
Expected: 没有任何旧规则数/模式数残留；`0.19.1` 只出现在历史记录章节（允许）。

- [ ] **Step 4: 提交**

Run: `git add AGENTS.md docs/usage.md docs/api.md docs/feature-list.md features.md design.md docs/directory.md README.md docs/history.md app/__init__.py web/package.json build.ps1 installer/installer.nsi; git commit -m "docs(0.20.0): 图像/视频超分文档与版本号"`

---

### Task 13: 全量回归与真机验收

**Files:** 无（验证）

- [ ] **Step 1: 后端全量**

Run: `python -m pytest -q`
Expected: 全部通过。

- [ ] **Step 2: 前端类型与构建**

Run: `cd web; pnpm exec tsc --noEmit; pnpm build`
Expected: 0 error，构建成功；记录 bundle 文件名与大小。

- [ ] **Step 3: 冒烟**

Run: `python -m app.main --smoke-test`
Expected: 通过，健康检查版本 `0.20.0`。

- [ ] **Step 4: 真机验收（tela 0.6.1 + RelayVSR x2/x4 + VAE；本机已有）**

1. 设 `TELA_MODELS=E:\Workspace\ComfyUI\models`（或其模型根配置），启动应用。打开 `#/tools/upscale`：源为空时校验给 `V37_SOURCE_REQUIRED`；模型下拉能列出 `upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors` 等。
2. 选一张 1400×400 的 PNG（或直接命令行复核 `render -i ... --upscaler <abs model>:x2:vae=<abs vae> -o out.png`），提交后队列出现「超分 · <文件名>」任务，`argv` 只含 `render -i … --upscaler … -o …`，产物 2800×800 PNG。
3. 选一段 320×180 / 24fps / 6 帧、含 AAC 音轨的 mp4：产物 640×360 / 24fps / 6 帧且音轨保留；`ffprobe` 核对帧数与音轨。
4. 从队列任务详情「产物」点「超分」：跳到 `#/tools/upscale?source=<编码路径>`，源字段已预填、不自动提交、命令预览正确；点「开始超分」能入队。
5. 从作品库详情点「超分」：同样带入源；文件缺失时按钮禁用。
6. 把源文件改成中文名与含空格路径：确认 `pathalias` 绕道后仍成功（若失败，记录为缺陷并回看 Task 7）。
7. 记录到 `.tmp/`（不入库）；在 `docs/history.md` 写入验证结果。SeedVR2 无权重，注明「未真机验收」。

- [ ] **Step 5: 提交验收记录（如有改动）**

Run: `git add docs/history.md AGENTS.md; git commit -m "docs: 0.20.0 超分验证记录"`

---

## 风险与回退

- 若真机发现 `--seed` / `--crf` / `--pix-fmt` 与 `--upscaler` 组合有版本差异（0.6.1 实测可共存），把 `build_upscale_args` 的可选参数按 `capabilities.version` 收窄，测试同步。
- 若 `_rule_flags` 在旧引擎假 capabilities 下对 `--seed` 等报 V27：确认测试上下文提供 flags；真实引擎 `--help` 有这些 flag，不改白名单逻辑。
- 若 `prepare_spec` 的 upscale 早退让前端 `setSpec` 后 `spec.upscale` 缺失（旧草稿）：`prepare_spec` 总返回 `_base_spec` 的完整 `upscale` 段，页面用 `EMPTY_UPSCALE` 兜底。
- 回退：本计划是纯新增分支 + 一个新页面，H3/Ideogram 路径不动；如需回退，revert 对应 commit 即可，注意 `MODE_IDS`/`MODE_META` 与 `test_spec` 的 `allowed` 同步回退。

## 自审

- 规格覆盖：D1–D10 分别由 Task 1（模式/归一化）、Task 2（argv/输出路径/预览）、Task 3（runner/预览抑制）、Task 4（规则 37）、Task 5（引擎能力）、Task 6（模型/清单/计划/估算）、Task 7（路径白名单/别名）、Task 8–11（前端类型/路由/页面/入口/资产角色）、Task 12（文档/版本）覆盖。
- 无占位符：每个改动的代码块都给出了完整实现或完整替换片段。
- 命名一致：`build_upscale_args`、`_upscale_token`、`upscale_kind`、`_normalize_upscale`、`_rule_upscale`、`UPSCALE_MODE`、`UPSCALE_MIN_ENGINE`、`upscaleHash` / `UpscalePage` / `initialSource` 前后一致。
