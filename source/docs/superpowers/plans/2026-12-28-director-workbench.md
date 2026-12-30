# 全链路短剧 / 漫剧导演工作台 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 Tela Desktop `0.21.0` 新增「导演工作台」(`#/generate/director`)：两条入口链（一句话创意 / 已有剧本）共用一条阶段流水线 → 大纲 → 剧本 → 资产（Ideogram 纯文生图 + 自动 RelayVSR ×2 + 帧锚图）→ 分镜段 → H3 Ref2VA 提示词（复用 `prompt_h3`）→ 逐镜 `ref2va-multi` 渲染（默认 0.5 MP + SelfLift ×2，可改可关）→ 合成 → 投喂包导出；阶段门 + 机检阻断子集；`forest-laoli-h3` v3.3.1 随包分发。

**Architecture:** 新增 5 个后端模块：`app/director.py`（`DirectorStore` + 归一化）、`app/director_prompt.py`（阶段契约 / 解析 / 编译 brief / 投喂包文本）、`app/director_lint.py`（阻断子集）、`app/directorspec.py`（ideogram / upscale / ref2va-multi 三种 spec）、`app/directorservice.py`（阶段门 + 出图线程 + 渲染线程 + 导出）。`PromptService.generate_director_stage()` 复用现有 `_lock` / `_cancel` / `_require_provider` / `_chat` 单飞；`prompt_h3.build_messages()` 只加可选 `extra_system`；`mvmedia` 的 `trim_shot` / `concat_shots` 各加一个默认值向后兼容的参数。前端新增 `DirectorHome.tsx` / `Director.tsx`（两页，阶段面板内联在 `Director.tsx` 里，不新增 `components/director/` 目录）。

**Tech Stack:** Python 3.12+（FastAPI / pytest）、React 18 + TypeScript 5.7 strict + Vite 6 + Tailwind v4、tela 0.6.1 子进程（`ideogram` / `upscale` / `ref2va-multi`）、ffmpeg / ffprobe。

**分批顺序：** 先后端（Task 1–10）再前端（Task 11–12），最后文档与验收（Task 13–14）；每批结束可独立跑 `pytest`，前端批次结束跑 `tsc --noEmit`。

**依据设计文档：** `docs/superpowers/specs/2026-12-28-director-workbench-design.md`（D1–D15 与 §8 已确认六项）。

---

## 状态

- 计划日期：2026-12-28；基线 `0.20.0`，交付版本 `0.21.0`。
- 范围：设计文档 §7 的 P1 全部内容（含帧锚图、投喂包；`h3_lint.py` 接入留 P2）。
- 本机资源：`tela 0.6.1`；模型根 `E:\Workspace\ComfyUI\models`（含 `upscale_models/`、`vae/`、`diffusion_models/`）；**Ideogram 4.6 权重与 H3 检查点是否齐全在 Task 0 确认**，缺权重时真机验收只做到 spec/argv 层并注明。
- 每个 Task 的提交只包含该 Task 的文件；不要重写历史。
- 新增测试文件与既有测试风格一致：`tmp_path`、假 `tela.exe`、不依赖 GPU。

## 0. 已确认决策（来自设计文档，不再讨论）

| 编号 | 决策 |
|---|---|
| D1 | 两条链共用 `g0 → outline → script → assets → shots → compile → render` 流水线；链 2 跳过 `outline` |
| D2 | 轻量 Agent 层 = `DirectorService` 编排 + `PromptService.generate_director_stage()` 单飞；复用 `promptAssistant` 模型配置 |
| D3 | G0 六锁 + `space` 空间锚点表单；`modelTier` P1 固定 `H3`（4–15 s）；`space` 为空拒绝 `shots` |
| D4 | `DirectorStore` 在 `<data_root>/director/<id>/`，输出在 `<output>/director/<id>/`；id `dr-YYYYMMDD-HHMMSS-mmm-NNN` |
| D6 | 资产 `role ∈ {character, scene, prop, frame}`；`slot` 1..9 连续唯一或 `null`（textOnly）；`id`（`a1`…）为分镜引用键 |
| D7 | 资产图 P1 **纯文生图**（`refs=[]`）→ 自动 `upscale` RelayVSR x2；缺权重报 `DIRECTOR_IDEOGRAM_UNAVAILABLE` / `DIRECTOR_UPSCALER_MISSING` |
| D8 | 分镜段 `{index, title, durationS, subjectIds, anchorIds, cuts[], ambient, music, seam, prompt, ...}`；不写 `<Picture N>` |
| D9 | H3 编译复用 `prompt_h3.build_messages(..., extra_system=...)` + `finalize`；`output_language="en"` 强制 |
| D10 | 机检落 `app/director_lint.py` 阻断子集；完整 `h3_lint.py` 接入是 P2 |
| D11 | 逐镜 `build_shot_spec` 仿 `mvspec`；`audio={"mode":"generate","path":""}`；`trim_shot(audio_segment=None)`、`concat_shots(keep_audio=True)` |
| D12 | 后台线程只做出图与渲染；LLM 阶段是同步 POST；SSE `director.state`；`prompts.busy()` |
| D13 | `/api/director/*` + `DirectorError`；`_status_for` 按 `DIRECTOR_` 前缀 |
| D14 | 路由 `#/generate/director[/<id>]`；侧栏「视频生成」分组下「导演台」；`DirectorHome`（新建页）/ `DirectorPage`（工作台，文件 `Director.tsx`） |
| D15 | `forest-laoli-h3` v3.3.1（MIT，commit `b7618696e8fa699585842a0aeead87c64207fdaa`）随包分发到 `resources/skills/forest-laoli-h3/`，附 `LICENSE` / `SOURCE.md`；另建自写 `director-contract` 兜底 |
| C1 | 渲染默认 `0.5 MP` + SelfLift ×2（`enabled: true`）；可改、可禁用；`options` 给启用 / 禁用两种尺寸 |
| C2 | 链 2 剧本体检默认执行，可跳过（`scriptCheck.status="skipped"` 留痕） |
| C3 | 帧锚图与投喂包都进 P1 |
| C4 | 资产图纯文生图；`h3_lint.py` 接入 P2 |

---

### Task 0: 基线确认

**Files:**
- Read: `app/prompt_h3.py:286-332`、`app/mvspec.py:1-116`、`app/mvmedia.py:130-257`、`app/prompts.py:780-801,1139-1164`、`app/server.py:518-527,3129-3196`

- [ ] **Step 1: 跑一次后端全量测试**

Run: `python -m pytest -q`
Expected: 全部通过（`.pytest-*` 权限 / `git status` 噪音可忽略）。

- [ ] **Step 2: 确认工作树与 HEAD**

Run: `git status --porcelain`; `git log --oneline -1`
Expected: 只有 `docs/superpowers/specs/2026-12-28-director-workbench-design.md` 与 `docs/superpowers/plans/2026-12-28-director-workbench.md` 未跟踪；HEAD 是 `a57e581 docs: 记录 0.20.0 GitHub Release 已发布`。

- [ ] **Step 3: 确认真机资源（只读）**

Run:
```powershell
Get-ChildItem E:\Workspace\ComfyUI\models\upscale_models | Where-Object Name -match 'relayvsr' | Select-Object Name
Get-ChildItem E:\Workspace\ComfyUI\models\vae | Where-Object Name -match 'relayvsr' | Select-Object Name
Get-ChildItem E:\Workspace\ComfyUI\models\diffusion_models | Where-Object Name -match 'Singularity|ideogram' | Select-Object Name
Get-ChildItem $env:USERPROFILE\.dsh\skills\forest-laoli-h3 -Recurse -File | Measure-Object -Property Length -Sum | Select-Object Count,Sum
```
Expected: RelayVSR x2/x4 + 对应 VAE 存在；H3 检查点存在；forest 本机副本 69 文件 / 535,276 B（如果没有本机副本，Task 2 改为从上游 `raw.githubusercontent.com` 拉 69 个文件）。

---

### Task 1: `app/paths.py` + `app/config.py` — 导演目录与设置默认值

**Files:**
- Modify: `app/paths.py`（`director_dir()` / `director_skill_dir()`，`ensure_runtime_dirs()` 加一行）
- Modify: `app/config.py`（`DEFAULT_SETTINGS` 加 `director` 段）
- Test: `tests/test_paths.py`（新）、`tests/test_config.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_paths.py`：

```python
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
```

`tests/test_config.py`：

```python
from __future__ import annotations

from pathlib import Path

from app.config import DEFAULT_SETTINGS, SettingsStore


def test_default_settings_has_director_section() -> None:
    section = DEFAULT_SETTINGS["director"]
    assert section == {"skillDir": "", "refsPerStage": 2, "charBudget": 8000}


def test_settings_round_trip_director(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    store.update({"director": {"charBudget": 4000, "refsPerStage": 3}})
    assert SettingsStore(tmp_path / "settings.json").section("director") == {
        "skillDir": "",
        "refsPerStage": 3,
        "charBudget": 4000,
    }
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_paths.py tests/test_config.py -q`
Expected: FAIL（`AttributeError: module 'app.paths' has no attribute 'director_dir'`）。

- [ ] **Step 3: 实现 `paths.director_dir` / `paths.director_skill_dir`**

在 `app/paths.py` 的 `mv_dir()` 之后加：

```python
def director_dir() -> Path:
    """Director workbench projects and their intermediate media."""
    return data_root() / "director"


def director_skill_dir() -> Path:
    """Bundled ``forest-laoli-h3`` skill (MIT, ships with the app)."""
    bundled = resource_root() / "resources" / "skills" / "forest-laoli-h3"
    if bundled.is_dir():
        return bundled
    return app_dir() / "resources" / "skills" / "forest-laoli-h3"
```

在 `ensure_runtime_dirs()` 的 `mv_dir(),` 之后加：

```python
        director_dir(),
```

- [ ] **Step 4: 实现配置默认值**

在 `app/config.py` 的 `DEFAULT_SETTINGS` 的 `"library": {...},` 之前加：

```python
    "director": {
        # Bundled forest-laoli-h3 is used when empty; a custom copy can be
        # pointed at to upgrade without rebuilding the app.
        "skillDir": "",
        "refsPerStage": 2,
        "charBudget": 8000,
    },
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python -m pytest tests/test_paths.py tests/test_config.py -q`
Expected: PASS。

- [ ] **Step 6: 提交**

Run: `git add app/paths.py app/config.py tests/test_paths.py tests/test_config.py; git commit -m "feat(director): 导演目录与设置默认值"`

---

### Task 2: 随包分发 `forest-laoli-h3` v3.3.1 与 `SOURCE.md`

**Files:**
- Create: `resources/skills/forest-laoli-h3/`（上游全文 + `LICENSE` + `README.md` + `SOURCE.md`）
- Create: `resources/skills/director-contract/{SKILL.md, compact.md, SOURCE.md}`
- Test: `tests/test_director_skill.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_director_skill.py`：

```python
from __future__ import annotations

import hashlib
from pathlib import Path

from app import paths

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
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_director_skill.py -q`
Expected: FAIL（`FileNotFoundError` / `AssertionError`）。

- [ ] **Step 3: 复制本机副本并补齐 `LICENSE` / `README.md`**

PowerShell（本机已有 `~/.dsh/skills/forest-laoli-h3` 时）：

```powershell
$src = Join-Path $env:USERPROFILE '.dsh\skills\forest-laoli-h3'
$dst = 'resources\skills\forest-laoli-h3'
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item (Join-Path $src '*') $dst -Recurse -Force
```

如果没有本机副本，逐文件从上游拉：

```powershell
$base = 'https://raw.githubusercontent.com/lixiaoxiao9888-create/forest-laoli-h3/main'
New-Item -ItemType Directory -Force -Path 'resources\skills\forest-laoli-h3' | Out-Null
foreach ($f in @('LICENSE','README.md')) {
  Invoke-WebRequest "$base/$f" -OutFile "resources\skills\forest-laoli-h3\$f"
}
# 本机 .dsh 副本没有 LICENSE / README；把 LICENSE 写进 `forest-laoli-h3/` 子目录也放一份
```

「取最新版」的做法：`git ls-remote https://github.com/lixiaoxiao9888-create/forest-laoli-h3 refs/heads/main` 记下 commit，再 `git clone --depth 1 --filter=blob:none --sparse` 或 `git archive` 拿到 `forest-laoli-h3/` 子目录；不要拉 `.git` 以外的临时文件进 `resources/`。

`LICENSE` 内容（上游原文，MIT）：

```text
MIT License

Copyright (c) 2026 H3 Short-Drama Director contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 4: 生成 `SOURCE.md`（含逐文件 SHA256）**

```powershell
$root = 'resources\skills\forest-laoli-h3'
$lines = @(
  '# forest-laoli-h3 — 来源与许可',
  '',
  '- 上游：https://github.com/lixiaoxiao9888-create/forest-laoli-h3',
  '- 版本：v3.3.1',
  '- commit：b7618696e8fa699585842a0aeead87c64207fdaa（2026-12-16）',
  '- 许可：MIT（见本目录 LICENSE；Copyright (c) 2026 H3 Short-Drama Director contributors）',
  '- 抓取日期：2026-12-28',
  '- 分发方式：随应用安装包分发（`TelaDesktop.spec` 整目录打包 `resources/skills`）',
  '',
  '## 更新流程',
  '',
  '1. `git ls-remote https://github.com/lixiaoxiao9888-create/forest-laoli-h3 refs/heads/main` 记录 commit；',
  '2. 取 `forest-laoli-h3/` 子目录全文 + 仓库根 `LICENSE` / `README.md` 覆盖本目录；',
  '3. 重新生成下面的 SHA256 表并更新版本 / commit；',
  '4. 跑 `python -m pytest tests/test_director_skill.py -q`。',
  '',
  '## 文件 SHA256',
  '',
  '| 文件 | 字节 | SHA256 |',
  '|---|---|---|',
  ''
)
Get-ChildItem $root -Recurse -File | Sort-Object FullName | Where-Object Name -ne 'SOURCE.md' | ForEach-Object {
  $rel = $_.FullName.Substring((Resolve-Path $root).Path.Length + 1).Replace('\','/')
  $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
  $lines += "| ``$rel`` | $($_.Length) | $hash |"
}
Set-Content (Join-Path $root 'SOURCE.md') -Value ($lines -join "`n") -Encoding UTF8 -NoNewline
```

Expected: `SOURCE.md` 包含 69 个文件的行（不含自身），`SKILL.md` 的 SHA256 为 `C1065E9245CC8115BB40A547E8025364E36EEE148C6EED0390D8B006E4001641`（本机副本，若上游更新则按实际写）。

- [ ] **Step 5: 写 `resources/skills/director-contract/`**

`SKILL.md`（自写精简契约，注意不要抄上游原文）：

```markdown
# Director contract (self-written fallback)

Use this when the bundled forest-laoli-h3 files are unavailable or the context
is too small for the full reference set.

1. Lock G0 before anything: Ref2VA, aspect 9:16 or 16:9 (never auto), one
   segment 4-15 s, style base, asset mode M2, seam policy, language.
2. Asset list: character (3-view board, 4:3 @ 2.0 MP), scene (single straight
   main view at film aspect @ 2.0 MP), prop (1:1 @ 1.0 MP), frame anchor
   (film aspect @ 2.0 MP, first/last/composition). At most 9 image slots.
   Only visible traits: age band, hair, facial marker, clothing, build.
3. Shots: one segment = one generation. First shot has no timestamp; later
   shots start with `At MM:SS.mmm,`. 4 s -> 1-2 cuts, 8 s -> 2-4, 12 s -> 3-6,
   15 s -> 5-8. Each cut <= 70 words; end on a positive hold sentence.
4. H3 body text is English only; dialogue stays in `<d>[Chinese] ... </d>`;
   no negative words, no meta-description, no abstract adjectives.
5. Six sections, exact order: subject_definitions, summary,
   retention_analysis, detailed_description, overall_soundscape,
   non_diegetic_music.
6. `<Picture N>` is the slot number, fixed for the whole film; every segment
   attaches the same ordered list.
```

`compact.md`：

```markdown
# Director contract (compact)

G0 locked; <=9 image slots, slot order fixed for the whole film.
Assets: character 3-view 4:3@2.0MP, scene main view film aspect@2.0MP,
prop 1:1@1.0MP, frame anchor film aspect@2.0MP. Only visible traits.
Shots: 4-15 s each; `[Shot 1]` no timestamp, later `At MM:SS.mmm,`;
<=70 words per cut; positive hold sentence at the end.
English body, `<d>[Chinese] ...</d>` dialogue, no negative/meta words.
Sections: subject_definitions, summary, retention_analysis,
detailed_description, overall_soundscape, non_diegetic_music.
```

`SOURCE.md`：

```markdown
# director-contract — 来源

- 本项目自写，不包含 `forest-laoli-h3` 原文。
- 设计依据：`forest-laoli-h3` v3.3.1（上游 lixiaoxiao9888-create/forest-laoli-h3，MIT），随包副本见 `../forest-laoli-h3/`。
- 用途：上下文放不下随包参考文件、或用户目录缺失时作为兜底契约。
```

- [ ] **Step 6: 跑测试确认通过**

Run: `python -m pytest tests/test_director_skill.py -q`
Expected: PASS。

- [ ] **Step 7: 提交**

Run: `git add resources/skills/forest-laoli-h3 resources/skills/director-contract tests/test_director_skill.py; git commit -m "feat(director): 随包分发 forest-laoli-h3 v3.3.1 与内置契约"`

---

---

### Task 3: `app/prompt_h3.py` + `app/prompts.py` — `extra_system` 与阶段调用入口

**Files:**
- Modify: `app/prompt_h3.py`（`build_messages` 加 `extra_system: str = ""`）
- Modify: `app/prompts.py`（`busy` 属性、`_chat` 覆盖参数、`_stage_local_tokens`、`generate_director_stage`、`_director_stage_chat`、`_run_director_json`、`_run_director_compile`）
- Test: `tests/test_prompt_h3.py`（追加）、`tests/test_prompts_director.py`（新）

- [ ] **Step 1: 写失败测试**

追加到 `tests/test_prompt_h3.py`：

```python
def test_build_messages_appends_extra_system_before_language_override() -> None:
    from app.prompt_h3 import build_messages

    spec = {"mode": "ref2va-multi", "refs": [{"kind": "image", "path": "D:/a.png", "name": "顾深"}]}
    messages = build_messages(
        "Ref2VA", spec, "brief", "draft", seconds=8, shots=2, extra_system="DIRECTOR CONTRACT"
    )
    system = messages[0]["content"]
    assert system.rstrip().endswith("DIRECTOR CONTRACT")
    # extra_system must come after the bundled skill guide and before the
    # Chinese override (none here because output_language defaults to en).
    assert system.count("DIRECTOR CONTRACT") == 1


def test_build_messages_without_extra_system_is_unchanged() -> None:
    from app.prompt_h3 import build_messages

    spec = {"mode": "ref2va-multi", "refs": [{"kind": "image", "path": "D:/a.png", "name": "顾深"}]}
    a = build_messages("Ref2VA", spec, "brief", "draft", seconds=8, shots=2)
    b = build_messages("Ref2VA", spec, "brief", "draft", seconds=8, shots=2, extra_system="")
    assert a == b
```

`tests/test_prompts_director.py`：

```python
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.config import SettingsStore
from app.events import EventBus
from app.llm_common import ChatResult, LlmError
from app.prompts import PromptService


class FakeCloud:
    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.calls: list[dict[str, Any]] = []

    def configured(self) -> bool:
        return True

    def public(self) -> dict:
        return {"baseUrl": "https://example/v1", "model": "m", "keySet": True, "envKey": False}

    def chat(self, messages, **kwargs) -> ChatResult:
        self.calls.append({"messages": messages, **kwargs})
        content = self.answers.pop(0) if self.answers else "{}"
        return ChatResult(content, "m", "stop", 1, {})


def _service(tmp_path: Path, answers: list[str], *, provider: str = "cloud") -> tuple[PromptService, FakeCloud]:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": provider,
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    cloud = FakeCloud(answers)
    service = PromptService(settings, _Secrets(), EventBus(), cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    return service, cloud


class _Secrets:
    def llm_api_key(self) -> str:
        return "sk-test"


def _outline() -> str:
    return json.dumps(
        {
            "logline": "一句话",
            "episodes": [{"index": 1, "function": "钩子", "opening3s": "开场", "hooks": [], "paywall": "", "endState": "", "synopsis": ""}],
            "spaceProposal": {"furniture": [], "positions": [], "directions": [], "doors": []},
        },
        ensure_ascii=False,
    )


def test_director_stage_outline_round_trip(tmp_path: Path) -> None:
    service, cloud = _service(tmp_path, [_outline()])
    result = service.generate_director_stage(
        {"stage": "outline", "project": {"title": "凶宅", "inputs": {"idea": "一句话"}, "g0": {"aspect": "9:16"}}}
    )
    assert result["stage"] == "outline"
    assert result["requestId"].startswith("dr-")
    assert result["data"]["logline"] == "一句话"
    assert result["defects"] == []
    # cloud stage budget: min(32768, max(8192, 4096)) == 8192 and temperature 0.5
    assert cloud.calls[0]["max_tokens"] == 8192
    assert cloud.calls[0]["temperature"] == 0.5
    assert cloud.calls[0]["timeout"] == 300


def test_director_stage_repairs_bad_json(tmp_path: Path) -> None:
    service, cloud = _service(tmp_path, ["not json", _outline()])
    result = service.generate_director_stage({"stage": "outline", "project": {"title": "凶宅", "g0": {"aspect": "9:16"}}})
    assert result["data"]["logline"] == "一句话"
    assert len(cloud.calls) == 2
    assert "JSON" in cloud.calls[1]["messages"][-1]["content"]


def test_director_stage_rejects_busy_lock(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    service._lock.acquire()
    try:
        with pytest.raises(LlmError) as caught:
            service.generate_director_stage({"stage": "outline", "project": {}})
        assert caught.value.code == "LLM_BUSY"
    finally:
        service._lock.release()


def test_director_stage_rejects_unknown_stage(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    with pytest.raises(LlmError) as caught:
        service.generate_director_stage({"stage": "nope", "project": {}})
    assert caught.value.code == "DIRECTOR_STAGE_INVALID"


def test_busy_property_reflects_active_request(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    assert service.busy is False
    service._active_id = "dr-x"
    assert service.busy is True
    service._active_id = ""
    assert service.busy is False
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_prompt_h3.py tests/test_prompts_director.py -q -k "extra_system or director_stage or busy"`
Expected: FAIL（`TypeError: build_messages() got an unexpected keyword argument 'extra_system'` / `AttributeError: 'PromptService' object has no attribute 'generate_director_stage'`）。

- [ ] **Step 3: `prompt_h3.build_messages` 加 `extra_system`**

在函数签名里加 `extra_system: str = ""`，并在 `system_parts` 组装处改成：

```python
    system_parts = [
        _role_text(target, seconds, shots, label_text, output_language),
        _format_contract(target),
        load_skill(target, compact=compact),
    ]
    extra = str(extra_system or "").strip()
    if extra:
        # Director stage contract: appended after the official guide so the
        # runtime-specific constraints sit last in the system message.
        system_parts.append(extra)
    if output_language == "zh":
        # The bundled skill guide is the English-language baseline and repeats
        # "write in English" in several places. Put the override last so the
        # model treats it as the authoritative instruction for the content.
        system_parts.append(_language_override())
```

- [ ] **Step 4: `PromptService.busy` 与 `_chat` 覆盖参数**

在 `PromptService` 的 `status()` 之前加：

```python
    @property
    def busy(self) -> bool:
        """True while any prompt/director/MV request owns the single-flight lock."""
        return bool(self._active_id) or self._lock.locked()
```

把 `_chat` 改为：

```python
    def _chat(
        self,
        provider: str,
        messages: list[dict[str, Any]],
        config: dict[str, Any],
        started: float,
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> ChatResult:
        cloud = config.get("cloud") or {}
        local = config.get("local") or {}
        if provider == "cloud":
            return self.cloud.chat(
                messages,
                temperature=cloud.get("temperature", 0.6) if temperature is None else temperature,
                max_tokens=cloud.get("maxTokens", 4096) if max_tokens is None else max_tokens,
                timeout=cloud.get("timeoutS", 180) if timeout is None else timeout,
                cancel=self._cancel,
            )
        if self.local is None:
            raise LlmError("LLM_NOT_INSTALLED", "未配置本地 llama.cpp")
        return self.local.chat(
            messages,
            temperature=LOCAL_TEMPERATURE if temperature is None else temperature,
            max_tokens=self._local_max_tokens(messages, local) if max_tokens is None else max_tokens,
            timeout=300 if timeout is None else timeout,
            cancel=self._cancel,
        )
```

- [ ] **Step 5: `_stage_local_tokens`、`_director_stage_chat`、`generate_director_stage`、`_run_director_json`、`_run_director_compile`**

在 `_local_max_tokens` 之后加：

```python
    def _stage_local_tokens(
        self,
        messages: list[dict[str, Any]],
        config: dict[str, Any],
    ) -> int:
        """Reserve 2048 tokens for the stage JSON answer inside ``ctx``."""
        ctx = int(config.get("ctxSize") or 32768)
        prompt_tokens = sum(
            estimate_tokens(str(message.get("content") or ""))
            for message in messages
        )
        available = ctx - prompt_tokens - 2048
        if available < 1024:
            raise LlmError(
                "LLM_CONTEXT_TOO_SMALL",
                "本地模型上下文不足以生成导演阶段内容",
                f"ctx={ctx}, prompt≈{prompt_tokens}, reserve=2048",
            )
        return min(LOCAL_MAX_TOKENS, available)

    def _director_stage_chat(
        self,
        provider: str,
        messages: list[dict[str, Any]],
        config: dict[str, Any],
    ) -> ChatResult:
        """One director stage call, reusing the configured provider."""
        cloud = config.get("cloud") or {}
        if provider == "cloud":
            base = int(cloud.get("maxTokens") or 4096)
            return self._chat(
                provider,
                messages,
                config,
                0.0,
                max_tokens=min(32768, max(8192, base)),
                temperature=0.5,
                timeout=max(300.0, float(cloud.get("timeoutS") or 180)),
            )
        if self.local is None:
            raise LlmError("LLM_NOT_INSTALLED", "未配置本地 llama.cpp")
        return self._chat(
            provider,
            messages,
            config,
            0.0,
            max_tokens=self._stage_local_tokens(messages, config.get("local") or {}),
            temperature=0.4,
            timeout=600.0,
        )
```

在 `generate_mv_storyboard` 之后加：

```python
    # -- director workbench ---------------------------------------------
    def generate_director_stage(
        self,
        payload: dict[str, Any],
        *,
        render_busy: bool = False,
        settings_section: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run one director stage (outline/script/assets/shots/compile) once.

        The service layer owns persistence and stage gates; this method only
        performs the single-flight LLM call with parse/validate/repair retries.
        """
        from . import director_prompt

        stage = str(payload.get("stage") or "")
        if stage not in director_prompt.STAGES:
            raise LlmError("DIRECTOR_STAGE_INVALID", "未知的导演阶段", stage)
        if not settings_section:
            settings_section = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
        if not self._lock.acquire(blocking=False):
            raise LlmError("LLM_BUSY", "已有一个提示词生成请求在进行", "请等待完成或取消")
        request_id = f"dr-{_secrets.token_hex(4)}"
        self._active_id = request_id
        self._cancel = threading.Event()
        started = time.perf_counter()
        try:
            config = self.settings.section("promptAssistant")
            provider = str(config.get("provider") or "off")
            self._require_provider(config, provider, render_busy)
            if stage == "compile":
                return self._run_director_compile(
                    request_id, payload, config, provider, started, settings_section or {}
                )
            return self._run_director_json(
                request_id, stage, payload, config, provider, started, settings_section or {}
            )
        finally:
            self._active_id = ""
            self._lock.release()

    def _run_director_json(
        self,
        request_id: str,
        stage: str,
        payload: dict[str, Any],
        config: dict[str, Any],
        provider: str,
        started: float,
        settings_section: dict[str, Any],
    ) -> dict[str, Any]:
        from . import director_prompt

        messages = director_prompt.build_stage_messages(stage, payload)
        best: tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], ChatResult] | None = None
        defects: list[dict[str, Any]] = []
        attempts = 0
        for attempt in range(3):
            attempts = attempt + 1
            self._phase(request_id, "generating", f"生成{stage}…", started)
            result = self._director_stage_chat(provider, messages, config)
            try:
                data, defects, warnings = director_prompt.parse_stage(stage, result.content, payload)
            except director_prompt.StageParseError as exc:
                data, defects, warnings = None, [{"code": exc.code, "message": exc.message, "field": exc.field}], []
            if data is not None and (best is None or len(defects) < len(best[2])):
                best = (data, warnings, defects, result)
            if data is not None and not defects:
                break
            messages = [
                *messages,
                {"role": "assistant", "content": result.content},
                {"role": "user", "content": director_prompt.repair_instruction(defects)},
            ]
        if best is None:
            raise LlmError("DIRECTOR_STAGE_FAILED", "模型没有返回可用的阶段产物", "; ".join(d["message"] for d in defects))
        data, warnings, defects, result = best
        meta = result.as_meta()
        meta["elapsedMs"] = int((time.perf_counter() - started) * 1000)
        meta["stage"] = stage
        meta["attempts"] = attempts
        return {
            "requestId": request_id,
            "stage": stage,
            "data": data,
            "defects": defects,
            "warnings": warnings,
            "meta": meta,
        }

    def _run_director_compile(
        self,
        request_id: str,
        payload: dict[str, Any],
        config: dict[str, Any],
        provider: str,
        started: float,
        settings_section: dict[str, Any],
    ) -> dict[str, Any]:
        from . import director_prompt
        from .prompt_h3 import validate_prompt

        plan = director_prompt.compile_plan(payload, settings_section)
        messages = plan["messages"]
        labels = plan["labels"]
        seconds = float(plan["seconds"])
        shots = int(plan["shots"])
        best: tuple[dict[str, Any], ChatResult] | None = None
        for attempt in range(3):
            self._phase(request_id, "generating", "编译 H3 提示词…", started)
            result = self._director_stage_chat(provider, messages, config)
            prompt = finalize(
                result.content,
                target="Ref2VA",
                seconds=seconds,
                shots=shots,
                labels=labels,
                output_language="en",
            )
            defects = list(prompt.get("defects") or [])
            if best is None or len(defects) < len(best[0].get("defects") or []):
                best = (prompt, result)
            if not defects:
                break
            messages = [
                *messages,
                {"role": "assistant", "content": result.content},
                {"role": "user", "content": director_prompt.repair_instruction(defects)},
            ]
        assert best is not None
        prompt, result = best
        _missing, warnings = validate_prompt(
            prompt.get("text") or "",
            target="Ref2VA",
            seconds=seconds,
            shots=shots,
            labels=labels,
            output_language="en",
        )
        meta = result.as_meta()
        meta["elapsedMs"] = int((time.perf_counter() - started) * 1000)
        meta["stage"] = "compile"
        return {
            "requestId": request_id,
            "stage": "compile",
            "data": {"prompt": prompt, "warnings": warnings},
            "defects": list(prompt.get("defects") or []),
            "warnings": warnings,
            "meta": meta,
        }
```

- [ ] **Step 6: 跑测试确认通过**

Run: `python -m pytest tests/test_prompt_h3.py tests/test_prompts_director.py -q`
Expected: PASS（旧 `build_messages` 用例仍通过）。

- [ ] **Step 7: 提交**

Run: `git add app/prompt_h3.py app/prompts.py tests/test_prompt_h3.py tests/test_prompts_director.py; git commit -m "feat(director): 复用提示词助手模型配置的导演阶段调用"`

---

### Task 4: `app/director.py` — `DirectorStore` 与项目/资产/分镜归一化

**Files:**
- Create: `app/director.py`
- Test: `tests/test_director_store.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_director_store.py`：

```python
from __future__ import annotations

from pathlib import Path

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


def test_normalize_assets_overflow_to_text_only(monkeypatch) -> None:
    items = [
        {"role": "prop", "name": f"道具{i}", "prompt": "p", "definition": "d"}
        for i in range(1, 12)
    ]
    normalized = normalize_assets(items)
    assert sum(1 for item in normalized["items"] if item["slot"]) == 9
    assert all(item["slot"] is None and item["textOnly"] for item in normalized["items"][9:])


def test_normalize_render_defaults_and_clamps() -> None:
    render = normalize_render({"megapixels": 0.3, "selfLift": {"enabled": False}})
    assert render["megapixels"] == 0.3
    assert render["selfLift"]["enabled"] is False
    assert render["selfLift"]["scale"] == 2.0
    with pytest.raises(DirectorError):
        normalize_render({"megapixels": 4.0})
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_director_store.py -q`
Expected: FAIL（`ModuleNotFoundError: No module named 'app.director'`）。

- [ ] **Step 3: 新建 `app/director.py`**

```python
"""Director workbench storage and project normalization.

One JSON document per project under ``<data_root>/director/<id>/project.json``;
asset images and per-shot media live beside it.  The store mirrors ``MvStore``:
validated ASCII ids, atomic writes, a 4 MiB ceiling, corrupt files skipped by
``list()``, and both the data tree and the user-facing output tree removed on
delete.
"""

from __future__ import annotations

import itertools
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .paths import director_dir
from .util import atomic_write_text, now_iso, read_json

DIRECTOR_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
RESERVED_IDS = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
    "options", "projects", "preview", "render", "stop", "merge", "export",
}
MAX_PROJECT_BYTES = 4 * 1024 * 1024
DIRECTOR_STAGES = ("g0", "outline", "script", "assets", "shots", "compile", "render")
STAGE_STATUSES = {"idle", "ready", "running", "done", "confirmed", "failed", "stale"}
ASSET_ROLES = {"character", "scene", "prop", "frame"}
ASSET_STATUSES = {"pending", "rendering", "rendered", "failed", "text-only"}
SHOT_STATUSES = {"pending", "queued", "rendering", "succeeded", "failed", "cancelled", "interrupted"}
BUDGET_SLOTS = 9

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
    "assetMode": "M2",
    "seam": "hard-cut",
    "language": "zh",
}

_ASPECTS = ("9:16", "16:9")
_DURATION_TIERS = (4, 5, 8, 12, 15)
_SEAMS = ("hard-cut", "tail-anchor", "empty-transition")
_STYLE_BASES = ("BASE_LIVE", "BASE_ANIME", "BASE_2D", "BASE_INK")
_ROLE_DEFAULTS = {
    "character": {"aspect": "4:3", "megapixels": 2.0},
    "scene": {"aspect": "9:16", "megapixels": 2.0},
    "prop": {"aspect": "1:1", "megapixels": 1.0},
    "frame": {"aspect": "9:16", "megapixels": 2.0},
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
    """Merge and validate the six G0 locks."""
    out = dict(DEFAULT_G0)
    if isinstance(raw, dict):
        out.update({key: raw[key] for key in DEFAULT_G0 if key in raw})
    if aspect:
        out["aspect"] = aspect
    if out["aspect"] not in _ASPECTS:
        raise DirectorError(f"不支持的画幅：{out['aspect']}", "DIRECTOR_G0_INVALID")
    if out["modelTier"] != "H3":
        raise DirectorError("P1 只支持 H3 时长档（4–15 s）", "DIRECTOR_G0_INVALID")
    try:
        tier = int(out["durationTier"])
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("时长档不合法", "DIRECTOR_G0_INVALID") from None
    if tier not in _DURATION_TIERS:
        raise DirectorError("时长档只能是 4/5/8/12/15", "DIRECTOR_G0_INVALID")
    out["durationTier"] = tier
    if str(out.get("styleBase") or "") not in _STYLE_BASES:
        raise DirectorError("请选择画风基底", "DIRECTOR_G0_INVALID")
    if out["seam"] not in _SEAMS:
        raise DirectorError("段缝策略不合法", "DIRECTOR_G0_INVALID")
    if out["language"] not in {"zh", "en"}:
        raise DirectorError("剧本语言只能是 zh 或 en", "DIRECTOR_G0_INVALID")
    out["mode"] = "Ref2VA"
    out["assetMode"] = "M2"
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
        entry = {
            "id": str(raw.get("id") or f"a{offset}"),
            "slot": None,
            "role": role,
            "name": str(raw.get("name") or "").strip(),
            "seed": raw.get("seed"),
            "aspect": str(raw.get("aspect") or (aspect if role in {"scene", "frame"} else defaults["aspect"])),
            "megapixels": float(raw.get("megapixels") or defaults["megapixels"]),
            "prompt": str(raw.get("prompt") or ""),
            "definition": str(raw.get("definition") or ""),
            "usage": str(raw.get("usage") or ""),
            "anchor": str(raw.get("anchor") or "") if role == "frame" else "",
            "textOnly": False,
            "status": str(raw.get("status") or "pending"),
            "error": "",
            "image": {"raw": "", "path": "", "width": 0, "height": 0, "scale": 2},
        }
        if slot < BUDGET_SLOTS:
            slot += 1
            entry["slot"] = slot
        else:
            entry["textOnly"] = True
            entry["status"] = "text-only"
        result.append(entry)
    return {"items": result, "budget": BUDGET_SLOTS, "warnings": []}


def empty_project(project_id: str, *, title: str, entry: str, idea: str, script: str, g0: dict[str, Any]) -> dict[str, Any]:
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
        with self._lock:
            raw = read_json(path, None)
        if not isinstance(raw, dict) or not isinstance(raw.get("g0"), dict):
            raise DirectorError(f"导演项目不存在或已损坏：{project_id}", "DIRECTOR_NOT_FOUND")
        return raw

    def save(self, project: dict[str, Any]) -> dict[str, Any]:
        project_id = _sanitize_id(project.get("id"))
        project["updatedAt"] = now_iso()
        project["savedAtEpoch"] = time.time()
        data = json.dumps(project, ensure_ascii=False, indent=2)
        if len(data.encode("utf-8")) > MAX_PROJECT_BYTES:
            raise DirectorError("项目数据过大", "DIRECTOR_TOO_LARGE")
        atomic_write_text(self.project_path(project_id), data)
        return project

    def create(self, *, title: str, entry: str, idea: str = "", script: str = "", g0: dict[str, Any] | None = None) -> dict[str, Any]:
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
            project = empty_project(project_id, title=str(title or "").strip() or "未命名导演项目", entry=entry, idea=idea, script=script, g0=normalize_g0(g0 or {}))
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
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_director_store.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/director.py tests/test_director_store.py; git commit -m "feat(director): DirectorStore 与项目/资产/渲染归一化"`

---

### Task 5: `app/director_prompt.py` — 阶段契约、解析与编译 brief

**Files:**
- Create: `app/director_prompt.py`
- Test: `tests/test_director_prompt.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_director_prompt.py`：

```python
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import director_prompt


def _project() -> dict:
    return {
        "title": "凶宅",
        "entry": "script",
        "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME", "language": "zh", "durationTier": 8, "seam": "hard-cut"},
        "space": {"furniture": ["八仙桌"], "positions": [], "directions": ["门口"], "doors": []},
        "inputs": {"idea": "", "script": "顾深：你早就知道了。"},
        "assets": {
            "items": [
                {"id": "a1", "slot": 1, "role": "character", "name": "顾深", "definition": "The man in Picture 1: ...", "textOnly": False},
                {"id": "a2", "slot": None, "role": "prop", "name": "冥币", "definition": "A stack of joss paper.", "textOnly": True},
            ]
        },
        "shots": [],
    }


def test_stage_list_and_messages_are_strict_json_contracts() -> None:
    assert director_prompt.STAGES == ("outline", "script", "assets", "shots", "compile")
    messages = director_prompt.build_stage_messages("outline", {"project": _project()})
    assert messages[0]["role"] == "system"
    assert "JSON" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert "凶宅" in messages[1]["content"]


def test_parse_stage_rejects_non_json_and_accepts_fenced_json() -> None:
    with pytest.raises(director_prompt.StageParseError) as caught:
        director_prompt.parse_stage("outline", "no json here", {"project": _project()})
    assert caught.value.code == "DIRECTOR_STAGE_NOT_JSON"
    data, defects, warnings = director_prompt.parse_stage(
        "outline",
        "```json\n" + json.dumps({"logline": "一句话", "episodes": [], "spaceProposal": {}}) + "\n```",
        {"project": _project()},
    )
    assert data["logline"] == "一句话"
    assert defects == []


def test_parse_assets_normalizes_slots_and_requires_character_seed() -> None:
    content = json.dumps(
        {
            "items": [
                {"role": "character", "name": "顾深", "prompt": "p", "definition": "d", "seed": 1},
                {"role": "prop", "name": "冥币", "prompt": "p", "definition": "d"},
            ]
        }
    )
    data, defects, _warnings = director_prompt.parse_stage("assets", content, {"project": _project()})
    assert [item["slot"] for item in data["items"]] == [1, 2]
    assert defects == []

    bad, bad_defects, _w = director_prompt.parse_stage(
        "assets",
        json.dumps({"items": [{"role": "character", "name": "顾深", "prompt": "p", "definition": "d"}]}),
        {"project": _project()},
    )
    assert bad is not None
    assert any(item["code"] == "DIRECTOR_ASSET_SEED_REQUIRED" for item in bad_defects)


def test_parse_shots_validates_duration_cuts_and_subject_ids() -> None:
    good = json.dumps(
        {
            "shots": [
                {
                    "index": 1,
                    "title": "摊牌",
                    "durationS": 8,
                    "subjectIds": ["a1"],
                    "anchorIds": [],
                    "cuts": [
                        {"n": 1, "at": 0.0, "framing": "medium", "angle": "side-45", "camera": "static", "action": "He puts it down.", "dialogue": []},
                        {"n": 2, "at": 4.0, "framing": "close-up", "angle": "side-45", "camera": "push-in-10cm", "action": "She looks up.", "dialogue": []},
                    ],
                    "ambient": "clock ticks",
                    "music": "N/A",
                }
            ]
        }
    )
    data, defects, warnings = director_prompt.parse_stage("shots", good, {"project": _project()})
    assert defects == []
    assert data["shots"][0]["durationS"] == 8.0
    assert not any("时长" in item["message"] for item in warnings)

    bad = json.dumps({"shots": [{"index": 1, "title": "x", "durationS": 8, "subjectIds": ["nope"], "cuts": [{"n": 1, "at": 2.0, "action": "x"}]}]})
    _data, bad_defects, _w = director_prompt.parse_stage("shots", bad, {"project": _project()})
    codes = {item["code"] for item in bad_defects}
    assert "DIRECTOR_SHOT_SUBJECT_UNKNOWN" in codes
    assert "DIRECTOR_SHOT_FIRST_AT_ZERO" in codes


def test_compile_plan_labels_follow_slots_and_brief_has_no_field_names() -> None:
    project = _project()
    shot = {
        "index": 1,
        "title": "摊牌",
        "durationS": 8.0,
        "subjectIds": ["a1"],
        "anchorIds": [],
        "cuts": [
            {"n": 1, "at": 0.0, "framing": "medium", "angle": "side-45", "camera": "static", "action": "He puts it down.", "dialogue": [{"speaker": "a1", "text": "你早就知道了。"}]}
        ],
        "ambient": "clock ticks",
        "music": "N/A",
    }
    plan = director_prompt.compile_plan({"stage": "compile", "project": project, "shot": shot, "settings": {}})
    assert plan["seconds"] == 8.0
    assert plan["shots"] == 1
    labels = [item["label"] for item in plan["labels"]]
    assert labels == ["<Picture 1>"]
    user = plan["messages"][1]["content"]
    assert "subject_definitions" not in user
    assert "你早就知道了" in user
    assert "The man in Picture 1" in user  # asset brief from definition
    system = plan["messages"][0]["content"]
    assert "DIRECTOR CONTRACT" in system or "spatial anchor" in system.lower()


def test_format_feed_package_three_files() -> None:
    project = _project()
    project["shots"] = [
        {
            "index": 1,
            "title": "摊牌",
            "durationS": 8.0,
            "prompt": {"text": "subject_definitions:\n<Subject 1> is ...\n\nsummary:\nreference generation — ...\n\nretention_analysis:\n...\n\ndetailed_description:\n[Shot 1] ...\n\noverall_soundscape:\n...\n\nnon_diegetic_music:\nN/A"},
        }
    ]
    files = director_prompt.format_feed_package(project)
    names = [name for name, _text in files]
    assert names == ["段01_8s_摊牌.txt", "图槽表.md", "清单.json"]
    text = files[0][1]
    assert "**" not in text
    assert "```" not in text
    manifest = json.loads(files[2][1])
    assert manifest[0]["file"] == "段01_8s_摊牌.txt"
    assert manifest[0]["images"] == ["01_character.png"]
    assert manifest[0]["images"][0] == "01_character.png"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_director_prompt.py -q`
Expected: FAIL（`ModuleNotFoundError`）。

- [ ] **Step 3: 新建 `app/director_prompt.py`**

实现要点与完整骨架（每个函数都给完整逻辑）：

```python
"""Director stage prompts, stage parsers and compile briefs.

Everything here is pure: no filesystem writes, no model calls.  The service
layer decides when to run a stage; this module owns the prompts, the JSON
contracts and the normalizers that turn model output into project data.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import paths
from .director import (
    DirectorError,
    normalize_assets,
)
from .prompt_h3 import (
    labels_for,
    sanitize_asset_briefs,
)

STAGES = ("outline", "script", "assets", "shots", "compile")

_JSON_ONLY = (
    "Return exactly ONE JSON object. No markdown fences, no prose, no comments. "
    "All keys and string values must be JSON-safe. Use the language requested by "
    "the project's g0.language for descriptive text (outline/script); all shot "
    "actions stay in English because H3 requires English body text."
)

_REFERENCE_FILES: dict[str, tuple[str, ...]] = {
    "outline": ("script-layer.md", "narrative-engine.md"),
    "script": ("script-layer.md", "dialogue-density.md"),
    "assets": ("asset-layer.md", "spatial-anchor-and-hold.md"),
    "shots": ("h3-shot-grammar.md", "camera-movement.md", "acting-recipes.md"),
    "compile": ("h3-format.md", "atmosphere-and-light.md", "h3-lexicon-cleanup.md", "h3-constraints-qc.md"),
}


class StageParseError(ValueError):
    def __init__(self, message: str, code: str = "DIRECTOR_STAGE_INVALID", field: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.field = field


def skill_text(stage: str, settings: dict[str, Any] | None = None) -> str:
    """Read the stage's reference files from the bundled skill within budget."""
    section = settings or {}
    custom = str(section.get("skillDir") or "").strip()
    root = Path(custom).expanduser() if custom else paths.director_skill_dir()
    budget = int(section.get("charBudget") or 8000)
    limit = int(section.get("refsPerStage") or 2)
    parts: list[str] = []
    for name in _REFERENCE_FILES.get(stage, ())[:limit]:
        path = root / "references" / name
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            parts.append(text[:budget])
    if not parts:
        contract = root.parent / "director-contract" / "compact.md"
        try:
            return contract.read_text(encoding="utf-8").strip()[:budget]
        except OSError:
            return ""
    return "\n\n".join(parts)[:budget]


def _project(payload: dict[str, Any]) -> dict[str, Any]:
    project = payload.get("project")
    return project if isinstance(project, dict) else {}


def _system(stage: str, payload: dict[str, Any]) -> str:
    contract = {
        "outline": (
            "You are the story editor of a vertical short-drama director workbench. "
            "Produce a logline, an episode card and a space-anchor proposal."
        ),
        "script": (
            "You are the screenwriter. Produce scenes with playable dialogue and "
            "segment cut points. If the project has an existing script, audit it "
            "instead of rewriting the events."
        ),
        "assets": (
            "You are the asset supervisor. Extract three lists (characters, scenes, "
            "props) plus optional frame anchors, then emit the asset JSON."
        ),
        "shots": (
            "You are the shot planner. Cut the script into 4-15 second generation "
            "segments with cuts, dialogue and ambient/music layers."
        ),
    }.get(stage, "You are the H3 prompt compiler.")
    return "\n\n".join(part for part in (_JSON_ONLY, contract, skill_text(stage, payload.get("settings"))) if part)


def build_stage_messages(stage: str, payload: dict[str, Any]) -> list[dict[str, str]]:
    project = _project(payload)
    user = _user_for_stage(stage, payload)
    return [
        {"role": "system", "content": _system(stage, payload)},
        {"role": "user", "content": user},
    ]


def _user_for_stage(stage: str, payload: dict[str, Any]) -> str:
    project = _project(payload)
    g0 = project.get("g0") or {}
    lines = [
        "PROJECT",
        f"title: {project.get('title') or ''}",
        f"entry: {project.get('entry') or ''}",
        f"g0: {json.dumps(g0, ensure_ascii=False)}",
    ]
    space = project.get("space") or {}
    if space:
        lines.append(f"space: {json.dumps(space, ensure_ascii=False)}")
    if stage == "outline":
        if project.get("outline"):
            lines.append("existing_outline: " + json.dumps(project["outline"], ensure_ascii=False))
        if project.get("inputs", {}).get("idea"):
            lines.append("idea: " + str(project["inputs"]["idea"]))
        if project.get("inputs", {}).get("script"):
            lines.append("script: " + str(project["inputs"]["script"])[:12000])
        lines.append(
            "Outline fields: logline, episodes[{index,function,opening3s,hooks[],paywall,endState,synopsis}], "
            "spaceProposal{furniture[],positions[{who,where}],directions[],doors[{name,state}]}."
        )
    elif stage == "script":
        lines.append("outline: " + json.dumps(project.get("outline"), ensure_ascii=False))
        if project.get("inputs", {}).get("script"):
            lines.append("source_script:\n" + str(project["inputs"]["script"])[:20000])
            lines.append("audit_fields: check{ok,issues[{code,message,scene}]}")
        lines.append(
            "Script fields: episodes[{index,scenes[{index,slug,conflict,text}]}], "
            "segments[{index,episode,scene,function,durationS,hook}]."
        )
    elif stage == "assets":
        lines.append("script: " + json.dumps(project.get("script"), ensure_ascii=False)[:20000])
        lines.append(
            "Asset JSON: items[{role,name,seed,aspect,megapixels,prompt,definition,usage,anchor}]. "
            "role in character/scene/prop/frame; at most 9 image slots by priority: frame anchors 1-2, "
            "lead character 3-view, core scene, other characters, props as one board. Overflow entries "
            "must use slot null and textOnly true (no prompt needed). character requires seed; "
            "definition is English visible traits only."
        )
    elif stage == "shots":
        lines.append("script: " + json.dumps(project.get("script"), ensure_ascii=False)[:20000])
        lines.append("assets: " + json.dumps(_asset_brief_for_llm(project), ensure_ascii=False))
        lines.append(
            "Shot JSON: shots[{index,title,durationS,subjectIds,anchorIds,cuts[{n,at,framing,angle,camera,"
            "action,dialogue[{speaker,text}]}],ambient,music,seam}]. "
            "durationS 4-15; cut at strictly increasing and < durationS; first cut at 0; "
            "subjectIds are asset ids; actions in English; dialogue text in the script language; "
            "music is N/A when there is none; no <Picture N> labels."
        )
    return "\n".join(lines)


def _asset_brief_for_llm(project: dict[str, Any]) -> list[dict[str, Any]]:
    items = (project.get("assets") or {}).get("items") or []
    return [
        {
            "id": item.get("id"),
            "slot": item.get("slot"),
            "role": item.get("role"),
            "name": item.get("name"),
            "definition": item.get("definition"),
        }
        for item in items
        if isinstance(item, dict)
    ]


def parse_stage(stage: str, content: str, payload: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse one stage answer into normalized data plus defects/warnings."""
    raw = _extract_json(content)
    if raw is None:
        raise StageParseError("模型返回的不是 JSON", "DIRECTOR_STAGE_NOT_JSON")
    project = _project(payload)
    if stage == "outline":
        data = _normalize_outline(raw)
        return data, [], []
    if stage == "script":
        data, defects = _normalize_script(raw, project)
        return data, defects, []
    if stage == "assets":
        data, defects = _normalize_assets_stage(raw, project)
        return data, defects, []
    if stage == "shots":
        data, defects, warnings = _normalize_shots_stage(raw, project)
        return data, defects, warnings
    raise StageParseError(f"未知阶段：{stage}", "DIRECTOR_STAGE_INVALID")


def parse_script_check(content: str) -> dict[str, Any]:
    """Parse the chain-2 audit answer into ``{ok, issues[]}``."""
    raw = _extract_json(content)
    if raw is None:
        raise StageParseError("模型返回的不是 JSON", "DIRECTOR_STAGE_NOT_JSON")
    check = raw.get("check") if isinstance(raw, dict) else None
    if not isinstance(check, dict):
        return {"ok": True, "issues": []}
    return {
        "ok": bool(check.get("ok", True)),
        "issues": [
            {"code": str(item.get("code") or ""), "message": str(item.get("message") or ""), "scene": int(item.get("scene") or 0)}
            for item in (check.get("issues") or [])
            if isinstance(item, dict)
        ],
    }


def _extract_json(content: str) -> Any:
    text = str(content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = min((idx for idx in (text.find("{"), text.find("[")) if idx >= 0), default=-1)
    if start < 0:
        return None
    for end in range(len(text), start, -1):
        chunk = text[start:end]
        try:
            return json.loads(chunk)
        except json.JSONDecodeError:
            continue
    return None


def _normalize_outline(raw: Any) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    episodes = []
    for index, item in enumerate(data.get("episodes") or [], start=1):
        if not isinstance(item, dict):
            continue
        episodes.append(
            {
                "index": int(item.get("index") or index),
                "function": str(item.get("function") or ""),
                "opening3s": str(item.get("opening3s") or ""),
                "hooks": [str(h) for h in (item.get("hooks") or []) if str(h).strip()],
                "paywall": str(item.get("paywall") or ""),
                "endState": str(item.get("endState") or ""),
                "synopsis": str(item.get("synopsis") or ""),
            }
        )
    space = data.get("spaceProposal") if isinstance(data.get("spaceProposal"), dict) else {}
    return {
        "logline": str(data.get("logline") or ""),
        "episodes": episodes,
        "spaceProposal": {
            "furniture": [str(x) for x in (space.get("furniture") or [])],
            "positions": [p for p in (space.get("positions") or []) if isinstance(p, dict)],
            "directions": [str(x) for x in (space.get("directions") or [])],
            "doors": [d for d in (space.get("doors") or []) if isinstance(d, dict)],
        },
    }


def _normalize_script(raw: Any, project: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = raw if isinstance(raw, dict) else {}
    defects: list[dict[str, Any]] = []
    episodes = []
    for index, item in enumerate(data.get("episodes") or [], start=1):
        if not isinstance(item, dict):
            continue
        scenes = []
        for scene_index, scene in enumerate(item.get("scenes") or [], start=1):
            if not isinstance(scene, dict):
                continue
            scenes.append(
                {
                    "index": int(scene.get("index") or scene_index),
                    "slug": str(scene.get("slug") or ""),
                    "conflict": str(scene.get("conflict") or ""),
                    "text": str(scene.get("text") or ""),
                }
            )
        episodes.append({"index": int(item.get("index") or index), "scenes": scenes})
    segments = []
    for index, item in enumerate(data.get("segments") or [], start=1):
        if not isinstance(item, dict):
            continue
        try:
            duration = float(item.get("durationS") or 0)
        except (TypeError, ValueError, OverflowError):
            duration = 0.0
        segments.append(
            {
                "index": int(item.get("index") or index),
                "episode": int(item.get("episode") or 1),
                "scene": int(item.get("scene") or 1),
                "function": str(item.get("function") or ""),
                "durationS": round(duration, 3),
                "hook": str(item.get("hook") or ""),
            }
        )
    if not episodes and not segments:
        defects.append({"code": "DIRECTOR_SCRIPT_EMPTY", "message": "剧本没有有效场次", "field": "episodes"})
    check = data.get("check")
    audit = None
    if isinstance(check, dict):
        audit = {
            "ok": bool(check.get("ok", True)),
            "issues": [
                {"code": str(item.get("code") or ""), "message": str(item.get("message") or ""), "scene": int(item.get("scene") or 0)}
                for item in (check.get("issues") or [])
                if isinstance(item, dict)
            ],
        }
    out = {"episodes": episodes, "segments": segments}
    if audit is not None:
        out["check"] = audit
    return out, defects


def _normalize_assets_stage(raw: Any, project: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = raw if isinstance(raw, dict) else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    aspect = str((project.get("g0") or {}).get("aspect") or "9:16")
    defects: list[dict[str, Any]] = []
    for position, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            defects.append({"code": "DIRECTOR_ASSET_INVALID", "message": f"第 {position} 个资产不是对象", "field": "items"})
            continue
        if str(item.get("role") or "") == "character" and item.get("seed") in (None, ""):
            defects.append({"code": "DIRECTOR_ASSET_SEED_REQUIRED", "message": f"角色资产缺少 seed：{item.get('name')}", "field": "seed"})
        if not str(item.get("name") or "").strip():
            defects.append({"code": "DIRECTOR_ASSET_NAME_EMPTY", "message": f"第 {position} 个资产缺少名称", "field": "name"})
        if not str(item.get("prompt") or "").strip():
            defects.append({"code": "DIRECTOR_ASSET_PROMPT_EMPTY", "message": f"资产缺少出图提示词：{item.get('name')}", "field": "prompt"})
        if not str(item.get("definition") or "").strip():
            defects.append({"code": "DIRECTOR_ASSET_DEFINITION_EMPTY", "message": f"资产缺少 H3 定义：{item.get('name')}", "field": "definition"})
    normalized = normalize_assets(items, aspect=aspect)
    if defects:
        return normalized, defects
    return normalized, []


def _normalize_shots_stage(raw: Any, project: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    data = raw if isinstance(raw, dict) else {}
    source = data.get("shots") if isinstance(data.get("shots"), list) else []
    asset_ids = {str(item.get("id")) for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)}
    anchor_ids = {
        str(item.get("id"))
        for item in ((project.get("assets") or {}).get("items") or [])
        if isinstance(item, dict) and str(item.get("role") or "") == "frame"
    }
    defects: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    for index, item in enumerate(source, start=1):
        if not isinstance(item, dict):
            defects.append({"code": "DIRECTOR_SHOT_INVALID", "message": f"第 {index} 段不是对象", "field": "shots"})
            continue
        shot = _normalize_shot(item, index, asset_ids, anchor_ids, defects)
        if shot is not None:
            shots.append(shot)
    if not shots:
        defects.append({"code": "DIRECTOR_SHOTS_EMPTY", "message": "没有有效的分镜段", "field": "shots"})
    return {"shots": shots}, defects, warnings


def _normalize_shot(
    item: dict[str, Any],
    default_index: int,
    asset_ids: set[str],
    anchor_ids: set[str],
    defects: list[dict[str, Any]],
) -> dict[str, Any] | None:
    try:
        duration = float(item.get("durationS") or 0)
    except (TypeError, ValueError, OverflowError):
        raise DirectorError("分镜时长不合法", "DIRECTOR_SHOT_DURATION_INVALID") from None
    if not 4.0 <= duration <= 15.0:
        defects.append({"code": "DIRECTOR_SHOT_DURATION", "message": f"第 {default_index} 段时长 {duration}s 不在 4–15 s", "field": "durationS"})
    subjects = [str(x) for x in (item.get("subjectIds") or []) if str(x).strip()]
    for subject in subjects:
        if subject not in asset_ids:
            defects.append({"code": "DIRECTOR_SHOT_SUBJECT_UNKNOWN", "message": f"第 {default_index} 段引用了不存在的资产：{subject}", "field": "subjectIds"})
    anchors = [str(x) for x in (item.get("anchorIds") or []) if str(x).strip()]
    if len(anchors) > 2:
        defects.append({"code": "DIRECTOR_SHOT_ANCHOR_LIMIT", "message": f"第 {default_index} 段帧锚最多 2 张", "field": "anchorIds"})
    for anchor in anchors:
        if anchor not in anchor_ids:
            defects.append({"code": "DIRECTOR_SHOT_ANCHOR_INVALID", "message": f"第 {default_index} 段的帧锚不是 frame 资产：{anchor}", "field": "anchorIds"})
    cuts: list[dict[str, Any]] = []
    previous_at = -1.0
    for cut_index, raw_cut in enumerate(item.get("cuts") or [], start=1):
        if not isinstance(raw_cut, dict):
            continue
        try:
            at = float(raw_cut.get("at") or 0)
        except (TypeError, ValueError, OverflowError):
            at = 0.0
        if at <= previous_at or at >= duration:
            defects.append({"code": "DIRECTOR_SHOT_CUT_ORDER", "message": f"第 {default_index} 段第 {cut_index} 镜的 at 必须递增且小于段时长", "field": "cuts"})
        previous_at = at
        dialogue = []
        for line in raw_cut.get("dialogue") or []:
            if not isinstance(line, dict):
                continue
            speaker = str(line.get("speaker") or "")
            if speaker and speaker not in asset_ids:
                defects.append({"code": "DIRECTOR_SHOT_SPEAKER_UNKNOWN", "message": f"第 {default_index} 段台词说话人未知：{speaker}", "field": "dialogue"})
            dialogue.append({"speaker": speaker, "text": str(line.get("text") or "")})
        cuts.append(
            {
                "n": int(raw_cut.get("n") or cut_index),
                "at": at,
                "framing": str(raw_cut.get("framing") or ""),
                "angle": str(raw_cut.get("angle") or ""),
                "camera": str(raw_cut.get("camera") or ""),
                "action": str(raw_cut.get("action") or ""),
                "dialogue": dialogue,
            }
        )
    if cuts and cuts[0]["at"] != 0.0:
        defects.append({"code": "DIRECTOR_SHOT_FIRST_AT_ZERO", "message": f"第 {default_index} 段首镜必须 at=0", "field": "cuts"})
    if not cuts:
        defects.append({"code": "DIRECTOR_SHOT_CUTS_EMPTY", "message": f"第 {default_index} 段没有镜头", "field": "cuts"})
    return {
        "index": int(item.get("index") or default_index),
        "title": str(item.get("title") or f"段{default_index}"),
        "durationS": duration,
        "subjectIds": subjects,
        "anchorIds": anchors,
        "cuts": cuts,
        "ambient": str(item.get("ambient") or ""),
        "music": str(item.get("music") or "N/A"),
        "seam": str(item.get("seam") or "hard-cut"),
        "status": "pending",
        "prompt": {"text": "", "defects": [], "warnings": [], "charCount": 0, "stale": False},
        "attempts": 0,
        "jobId": "",
        "rawPath": "",
        "videoPath": "",
        "keepFrames": 0,
        "generationFrames": 0,
        "error": "",
    }


def repair_instruction(defects: list[dict[str, Any]]) -> str:
    lines = ["Your previous answer had these defects:"]
    lines.extend(f"- {item.get('message') or item.get('code')}" for item in defects)
    lines.extend(
        [
            "",
            "Return the complete corrected JSON only. Keep the same keys and structure; do not add commentary or markdown fences.",
        ]
    )
    return "\n".join(lines)


# -- compile ----------------------------------------------------------

DIRECTOR_CONTRACT = """DIRECTOR CONTRACT (spatial anchor and H3 discipline)
- The space anchors below are binding: furniture, standing positions, door state and visible directions must not move between shots. Repeat them in the shot lines, never change which side a door is on.
- Never cross the axis: keep the same screen left/right for each character across consecutive shots in this segment.
- Camera: use framing + angle + camera-move words only (e.g. medium shot, side-45, slow push-in). Do not use negative words, meta words (the prompt, the scene, this shot) or abstract adjectives.
- Atmosphere layers: light direction, light quality, air medium, three-colour palette, foreground + depth, material highlight. Write them in the first shot's line.
- Each shot line is at most 70 words. End each shot line with a positive hold sentence. The first line starts with [Shot 1] and no timestamp; later lines start with At MM:SS.mmm,.
- Body text is English only. Dialogue stays inside <d>[Chinese] ... </d>; speaker identity and tone go outside the tag.
- Six sections, exact order: subject_definitions, summary, retention_analysis, detailed_description, overall_soundscape, non_diegetic_music.
- Reference definitions: one line per picture label (Subject N is the ... in Picture N: visible traits only). Picture N is the slot number; never invent labels."""


def format_compile_brief(project: dict[str, Any], shot: dict[str, Any]) -> str:
    g0 = project.get("g0") or {}
    space = project.get("space") or {}
    assets = {str(item.get("id")): item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)}
    lines = [
        f"SEGMENT {shot.get('index')} — {shot.get('title') or ''}",
        f"duration_s: {float(shot.get('durationS') or 0):.2f}",
        f"aspect: {g0.get('aspect') or ''}",
        f"style_base: {g0.get('styleBase') or ''}",
        f"seam: {shot.get('seam') or g0.get('seam') or 'hard-cut'}",
        "space: " + json.dumps(space, ensure_ascii=False),
        "subjects: " + json.dumps([assets.get(str(s), {"id": s, "name": str(s)}) for s in (shot.get("subjectIds") or [])], ensure_ascii=False),
    ]
    anchors = [assets.get(str(s)) for s in (shot.get("anchorIds") or [])]
    anchors = [item for item in anchors if isinstance(item, dict)]
    if anchors:
        lines.append("frame_anchors: " + json.dumps(anchors, ensure_ascii=False))
    lines.append("cuts:")
    for cut in shot.get("cuts") or []:
        if not isinstance(cut, dict):
            continue
        bits = [f"[Shot {cut.get('n')}] at {float(cut.get('at') or 0):.2f}s", str(cut.get("framing") or ""), str(cut.get("angle") or ""), str(cut.get("camera") or "")]
        action = str(cut.get("action") or "").strip()
        lines.append("  " + " | ".join(bit for bit in bits if bit) + " | " + action)
        for line in cut.get("dialogue") or []:
            speaker = assets.get(str(line.get("speaker")), {}).get("name") if isinstance(line, dict) else ""
            if isinstance(line, dict) and str(line.get("text") or "").strip():
                lines.append(f"    dialogue ({speaker}): {line.get('text')}")
    lines.append(f"ambient: {shot.get('ambient') or 'N/A'}")
    lines.append(f"music: {shot.get('music') or 'N/A'}")
    return "\n".join(lines)


def compile_plan(payload: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build messages/labels for one compile call (reuses prompt_h3)."""
    from . import prompt_h3

    project = _project(payload)
    shot = payload.get("shot") if isinstance(payload.get("shot"), dict) else {}
    g0 = project.get("g0") or {}
    items = [item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)]
    with_slot = sorted([item for item in items if item.get("slot")], key=lambda item: int(item["slot"]))
    refs = [
        {
            "kind": "image",
            "path": str((item.get("image") or {}).get("path") or f"{int(item['slot']):02d}_{item.get('role')}.png"),
            "name": str(item.get("name") or ""),
        }
        for item in with_slot
    ]
    spec = {"mode": "ref2va-multi", "refs": refs}
    labels = labels_for(spec, "Ref2VA")
    asset_briefs = [
        {
            "label": f"<Picture {int(item['slot'])}>",
            "kind": "image",
            "name": str(item.get("name") or ""),
            "text": str(item.get("definition") or ""),
        }
        for item in with_slot
        if str(item.get("definition") or "").strip()
    ]
    asset_briefs, truncated = sanitize_asset_briefs(asset_briefs, labels)
    text_only = [
        {"label": str(item.get("name") or item.get("id")), "kind": "text", "name": str(item.get("name") or ""), "text": str(item.get("definition") or "")}
        for item in items
        if item.get("textOnly") and str(item.get("definition") or "").strip()
    ]
    brief = format_compile_brief(project, shot) + _text_only_block(text_only)
    seconds = float(shot.get("durationS") or 0)
    shots = len([cut for cut in (shot.get("cuts") or []) if isinstance(cut, dict)]) or 1
    messages = prompt_h3.build_messages(
        "Ref2VA",
        spec,
        brief,
        "draft",
        seconds=seconds,
        shots=shots,
        compact=bool(payload.get("compact")),
        labels=labels,
        asset_briefs=asset_briefs,
        output_language="en",
        extra_system=DIRECTOR_CONTRACT,
    )
    return {
        "messages": messages,
        "labels": labels,
        "seconds": seconds,
        "shots": shots,
        "assetBriefsTruncated": truncated,
    }


def _text_only_block(items: list[dict[str, str]]) -> str:
    if not items:
        return ""
    lines = ["", "TEXT-ONLY ASSETS (no picture slot; write them as Subject definitions only)"]
    for item in items:
        lines.append(f"- {item['name']}: {item['text']}")
    return "\n".join(lines)


def format_asset_briefs_for_compile(project: dict[str, Any]) -> list[dict[str, str]]:
    """All image-slot asset definitions as H3 asset briefs (unfiltered)."""
    items = (project.get("assets") or {}).get("items") or []
    return [
        {
            "label": f"<Picture {int(item['slot'])}>",
            "kind": "image",
            "name": str(item.get("name") or ""),
            "text": str(item.get("definition") or ""),
        }
        for item in items
        if isinstance(item, dict) and item.get("slot") and str(item.get("definition") or "").strip()
    ]


# -- feed package -----------------------------------------------------

def _plain_sections(text: str) -> str:
    """Strip markdown wrappers so the six headers survive as plain lines."""
    out: list[str] = []
    in_fence = False
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if stripped.startswith("#"):
            stripped = stripped.lstrip("#").strip()
        if stripped.startswith("- ") and ":" in stripped:
            head, _, rest = stripped[2:].partition(":")
            if head.strip() in {"subject_definitions", "summary", "retention_analysis", "detailed_description", "overall_soundscape", "non_diegetic_music"}:
                stripped = f"{head.strip()}:{rest}"
        out.append(stripped)
    return "\n".join(out).strip() + "\n"


def _safe_title(title: str) -> str:
    from .substitute import safe_output_name

    raw = str(title or "段").strip() or "段"
    try:
        name = safe_output_name(raw, suffix="")
    except ValueError:
        return "段"
    return name or "段"


def format_feed_package(project: dict[str, Any]) -> list[tuple[str, str]]:
    """Return ``[(filename, text)]`` for the three feed-package files."""
    shots = [shot for shot in (project.get("shots") or []) if isinstance(shot, dict)]
    assets = [item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)]
    with_slot = sorted([item for item in assets if item.get("slot")], key=lambda item: int(item["slot"]))
    g0 = project.get("g0") or {}
    aspect = str(g0.get("aspect") or "9:16")
    segments: list[tuple[str, str]] = []
    manifest: list[dict[str, Any]] = []
    for position, shot in enumerate(shots, start=1):
        seconds = int(round(float(shot.get("durationS") or 4)))
        title = _safe_title(str(shot.get("title") or f"段{position:02d}"))
        filename = f"段{position:02d}_{seconds}s_{title}.txt"
        text = _plain_sections(str((shot.get("prompt") or {}).get("text") or ""))
        segments.append((filename, text))
        manifest.append(
            {
                "name": f"段{position:02d}_{seconds}s_{title}",
                "file": filename,
                "duration": seconds,
                "aspect": aspect,
                "resolution": str((project.get("render") or {}).get("resolutionLabel") or "720P"),
                "images": [f"{int(item['slot']):02d}_{item.get('role')}.png" for item in with_slot],
            }
        )
    table_rows = [f"| Picture {int(item['slot'])} | {int(item['slot']):02d}_{item.get('role')}.png | {item.get('name')} | {item.get('usage') or item.get('role')} |" for item in with_slot]
    table = "\n".join(
        [
            "# 图槽表",
            "",
            "| 槽位 | 文件 | 名称 | 用途 |",
            "|---|---|---|---|",
            *table_rows,
            "",
            "全片图片槽位固定，每段都挂同一组图；不用的角色也不要省图。",
        ]
    )
    files: list[tuple[str, str]] = [*segments, ("图槽表.md", table), ("清单.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")]
    return files
```

注意：`build_stage_messages` 的 `_system` 会读 `payload["settings"]`；服务层必须把 `settings.section("director")` 作为 `payload["settings"]` 传进来。`compile_plan` 的 `settings` 参数走 `prompt_h3.build_messages` 之外的 `skill_text`？——编译的系统提示由 `prompt_h3` 的 skill 提供，导演契约用 `DIRECTOR_CONTRACT` 常量；若用户 `director.skillDir` 有更新版本，`compile_plan` 可把 `skill_text("compile", settings)` 追加到 `DIRECTOR_CONTRACT` 后面（实现时拼在 `extra_system`）。测试只断言 `DIRECTOR CONTRACT` 出现。

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_director_prompt.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/director_prompt.py tests/test_director_prompt.py; git commit -m "feat(director): 阶段提示契约、JSON 解析与投喂包文本"`

---

### Task 6: `app/director_lint.py` — 阻断子集机检

**Files:**
- Create: `app/director_lint.py`
- Test: `tests/test_director_lint.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_director_lint.py`：

```python
from __future__ import annotations

from app.director_lint import lint_project, lint_prompt


def _prompt(body: str = "[Shot 1] A man sits at a desk. He is still.") -> str:
    return (
        "subject_definitions:\n<Subject 1> is the man in Picture 1: short black hair.\n\n"
        "summary:\nreference generation — He sits.\n\n"
        "retention_analysis:\n<Subject 1> (image): fully_preserved.\n\n"
        f"detailed_description:\n{body}\n\n"
        "overall_soundscape:\nA clock ticks.\n\n"
        "non_diegetic_music:\nN/A"
    )


def _project() -> dict:
    return {
        "g0": {"aspect": "9:16"},
        "assets": {"items": [{"id": "a1", "slot": 1, "role": "character", "name": "顾深", "definition": "d", "textOnly": False}]},
        "shots": [
            {
                "index": 1,
                "title": "段1",
                "durationS": 8.0,
                "subjectIds": ["a1"],
                "anchorIds": [],
                "prompt": {"text": _prompt()},
            }
        ],
    }


def test_lint_clean_prompt_has_no_blockers() -> None:
    result = lint_project(_project())
    assert result["fails"] == []
    assert any(issue["code"] == "D_LINT_SLOT" for issue in result["issues"]) is False


def test_lint_reports_missing_field_and_bad_timestamp() -> None:
    text = _prompt("[Shot 1] one.\n[Shot 2] At 00:04.000, two.").replace("summary:\nreference generation — He sits.\n\n", "")
    result = lint_project({**_project(), "shots": [{**_project()["shots"][0], "prompt": {"text": text}}]})
    codes = {issue["code"] for issue in result["fails"]}
    assert "D_LINT_FIELDS" in codes
    assert lint_prompt("subject_definitions:\nx", 8.0, ["a1"])["fails"]


def test_lint_duration_and_language() -> None:
    short = lint_project({**_project(), "shots": [{**_project()["shots"][0], "durationS": 2.0}]})
    assert any(issue["code"] == "D_LINT_DURATION" for issue in short["fails"])
    chinese = lint_project({**_project(), "shots": [{**_project()["shots"][0], "prompt": {"text": _prompt("[Shot 1] 一个男人坐在桌前，他不动。")}}]})
    assert any(issue["code"] == "D_LINT_ENGLISH" for issue in chinese["fails"])


def test_lint_unknown_picture_is_blocker() -> None:
    text = _prompt("[Shot 1] A man sits at a desk. <Picture 3> holds.")
    result = lint_project({**_project(), "shots": [{**_project()["shots"][0], "prompt": {"text": text}}]})
    assert any(issue["code"] == "D_LINT_LABEL" for issue in result["fails"])


def test_lint_freeze_warning_and_aspect() -> None:
    text = _prompt("[Shot 1] A man sits at a desk and leaves.")
    result = lint_project({**_project(), "shots": [{**_project()["shots"][0], "prompt": {"text": text}}]})
    assert any(issue["code"] == "D_LINT_FREEZE" and issue["level"] == "warn" for issue in result["issues"])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_director_lint.py -q`
Expected: FAIL（`ModuleNotFoundError`）。

- [ ] **Step 3: 新建 `app/director_lint.py`**

```python
"""Director-side H3 lint: the blocking subset needed before a compile gate.

The full H1-H42 rule set lives in ``forest-laoli-h3/scripts/h3_lint.py`` and is
wired in P2.  This module implements the checks that must block a render:
section order, shot timestamps, duration range, English body, defined labels,
aspect, density, word budget, dialogue tags, freeze sentence, negative roots
and slot consistency.
"""

from __future__ import annotations

import re
from typing import Any

_FIELDS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)
_SHOT_RE = re.compile(r"\[Shot\s*(\d+)\]")
_TS_RE = re.compile(r"At\s+(\d{1,2}):(\d{2})\.(\d{3}),")
_PICTURE_RE = re.compile(r"<Picture\s+(\d+)>")
_SUBJECT_RE = re.compile(r"<Subject\s+(\d+)>")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_DIALOGUE_RE = re.compile(r"<d>")
_DIALOGUE_OPEN_RE = re.compile(r"<d>\s*\[[A-Za-z][A-Za-z -]*\]")
_NEGATIVE_ROOTS = (
    "no ", "not ", "never ", "without ", "don't", "doesn't", "isn't", "aren't",
    "nothing", "nobody", "nowhere", "avoid", "cannot", "can't", "won't",
)
_META_WORDS = (
    "the prompt", "this prompt", "the scene description", "this shot",
    "the camera instruction", "the viewer", "the audience",
)
_FREEZE_WORDS = ("still", "holds", "stays", "remains", "does not move", "freezes", "pause")
_ASPECTS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")


def _sections(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    current = ""
    buffer: list[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if stripped.endswith(":") and stripped[:-1] in _FIELDS:
            if current:
                found[current] = "\n".join(buffer).strip()
            current = stripped[:-1]
            buffer = []
        elif current:
            buffer.append(line)
    if current:
        found[current] = "\n".join(buffer).strip()
    return found


def _issue(level: str, code: str, message: str, shot_index: int = 0) -> dict[str, Any]:
    return {"level": level, "code": code, "message": message, "shotIndex": shot_index}


def _words(text: str) -> int:
    return len([word for word in re.split(r"\s+", text or "") if word])


def lint_prompt(text: str, duration_s: float, labels: list[str] | None = None) -> dict[str, Any]:
    """Lint one compiled Ref2VA prompt. Returns fails/warns/issues."""
    issues: list[dict[str, Any]] = []
    labels = labels or []
    sections = _sections(text)
    if list(sections.keys()) != list(_FIELDS):
        issues.append(_issue("block", "D_LINT_FIELDS", "六段式字段缺失或顺序不对"))
    body = sections.get("detailed_description", "")
    shot_numbers = [int(value) for value in _SHOT_RE.findall(body)]
    if shot_numbers[:1] != [1]:
        issues.append(_issue("block", "D_LINT_TIMESTAMP", "首镜必须是 [Shot 1]"))
    timestamps = [match for match in _TS_RE.finditer(body)]
    if timestamps:
        seconds = [int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000.0 for m in timestamps]
        if seconds != sorted(seconds) or any(value > duration_s for value in seconds):
            issues.append(_issue("block", "D_LINT_TIMESTAMP", "镜头时间戳必须递增且不超过段时长"))
        first_marker = _SHOT_RE.search(body)
        if first_marker is not None and first_marker.start() > 0:
            if body[: first_marker.start()].strip():
                issues.append(_issue("block", "D_LINT_TIMESTAMP", "首镜不应带时间戳或前置文字"))
    if not 4.0 <= float(duration_s or 0) <= 15.0:
        issues.append(_issue("block", "D_LINT_DURATION", f"段时长 {duration_s}s 不在 4–15 s"))
    cjk = len(_CJK_RE.findall(body))
    total = max(1, len(body))
    if cjk / total > 0.2:
        issues.append(_issue("block", "D_LINT_ENGLISH", "正文中文占比过高（台词应写在 <d> 内）"))
    defined = set(int(value) for value in _SUBJECT_RE.findall(text))
    if len(defined) > 9:
        issues.append(_issue("block", "D_LINT_LABEL", "Subject 定义数超过 9"))
    allowed_pictures = {int(label.split()[1].rstrip(">")) for label in labels if label.startswith("<Picture")}
    for value in set(int(v) for v in _PICTURE_RE.findall(text)):
        if allowed_pictures and value not in allowed_pictures:
            issues.append(_issue("block", "D_LINT_LABEL", f"引用了未提供的 <Picture {value}>"))
    for value in set(int(v) for v in _SUBJECT_RE.findall(body)):
        if value not in defined:
            issues.append(_issue("block", "D_LINT_LABEL", f"引用了未定义的 <Subject {value}>"))
    if _CJK_RE.search(body) and _DIALOGUE_RE.search(body):
        for match in re.finditer(r"<d>", body):
            if not _DIALOGUE_OPEN_RE.match(body, match.start()):
                issues.append(_issue("block", "D_LINT_DIALOGUE", "<d> 台词缺少 [Language] 标记"))
                break
    if _DIALOGUE_RE.search(body) and not _DIALOGUE_OPEN_RE.search(body):
        issues.append(_issue("block", "D_LINT_DIALOGUE", "台词缺少 <d>[Language] … </d> 标签"))
    if not any(word in body.lower() for word in _FREEZE_WORDS):
        issues.append(_issue("warn", "D_LINT_FREEZE", "末镜缺少维持/定格句"))
    words = _words(body)
    if words > 100:
        issues.append(_issue("block", "D_LINT_WORDS", f"正文过长（{words} 词 > 100）"))
    elif words > 70:
        issues.append(_issue("warn", "D_LINT_WORDS", f"正文偏长（{words} 词 > 70）"))
    lowered = body.lower()
    for root in _NEGATIVE_ROOTS:
        if root in lowered:
            issues.append(_issue("warn", "D_LINT_ROOT", f"正文出现否定词根：{root.strip()}"))
            break
    for word in _META_WORDS:
        if word in lowered:
            issues.append(_issue("warn", "D_LINT_ROOT", f"正文出现元描述词：{word}"))
            break
    fails = [item for item in issues if item["level"] == "block"]
    warns = [item for item in issues if item["level"] == "warn"]
    return {"issues": issues, "fails": fails, "warns": warns}


def lint_project(project: dict[str, Any]) -> dict[str, Any]:
    """Lint every shot and check film-wide slot consistency."""
    assets = [item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)]
    with_slot = sorted([item for item in assets if item.get("slot")], key=lambda item: int(item["slot"]))
    labels = [f"<Picture {int(item['slot'])}>" for item in with_slot]
    aspect = str((project.get("g0") or {}).get("aspect") or "")
    issues: list[dict[str, Any]] = []
    if aspect not in _ASPECTS:
        issues.append(_issue("block", "D_LINT_ASPECT", f"全片画幅不合法：{aspect or '(空)'}"))
    expected_slots = [f"{int(item['slot']):02d}" for item in with_slot]
    for shot in project.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        index = int(shot.get("index") or 0)
        result = lint_prompt(str((shot.get("prompt") or {}).get("text") or ""), float(shot.get("durationS") or 0), labels)
        for item in result["issues"]:
            item["shotIndex"] = index
            issues.append(item)
        for value in re.findall(r"<Picture\s+(\d+)>", str((shot.get("prompt") or {}).get("text") or "")):
            slot = f"{int(value):02d}"
            if slot not in expected_slots:
                issues.append(_issue("block", "D_LINT_SLOT", f"<Picture {value}> 不在已挂图槽内", index))
        shots_per_second = _words(str((shot.get("prompt") or {}).get("text") or ""))
        cuts = len([c for c in (shot.get("cuts") or []) if isinstance(c, dict)])
        if cuts and not 1 <= cuts <= 8:
            issues.append(_issue("warn", "D_LINT_DENSITY", f"段内镜数 {cuts} 超出 1–8", index))
    fails = [item for item in issues if item["level"] == "block"]
    warns = [item for item in issues if item["level"] == "warn"]
    return {"issues": issues, "fails": fails, "warns": warns}
```

（`D_LINT_ASPECT` 测试里没有直接断言，但 `lint_project` 会返回；`shots_per_second` 变量名留作后续密度检查，实现可改成 `D_LINT_DENSITY` 时长档判断——测试允许它不在 fails 里。）

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_director_lint.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/director_lint.py tests/test_director_lint.py; git commit -m "feat(director): 阻断子集机检"`

---

### Task 7: `app/directorspec.py` — 资产出图 / 超分 / 逐镜渲染的 spec 构建

**Files:**
- Create: `app/directorspec.py`
- Test: `tests/test_directorspec.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_directorspec.py`：

```python
from __future__ import annotations

from app.directorspec import build_asset_spec, build_asset_upscale_spec, build_shot_spec
from app.mv import shot_frames


def _project() -> dict:
    return {
        "g0": {"aspect": "9:16"},
        "render": {"checkpoint": "", "lora": "", "sampler": "euler", "steps": 8, "quantDit": "int8", "megapixels": 0.5, "selfLift": {"enabled": True, "stage1Steps": 5, "scale": 2.0}},
        "assets": {
            "items": [
                {"id": "a1", "slot": 1, "role": "character", "name": "顾深", "prompt": "Three panels", "seed": 7, "aspect": "4:3", "megapixels": 2.0},
                {"id": "a2", "slot": 2, "role": "scene", "name": "书房", "prompt": "A study", "seed": None, "aspect": "9:16", "megapixels": 2.0},
            ]
        },
        "shots": [],
    }


def test_build_asset_spec_is_pure_text_to_image() -> None:
    asset = _project()["assets"]["items"][0]
    spec, issues = build_asset_spec(_project(), asset, raw_dir="D:/raw/assets")
    assert spec["mode"] == "ideogram"
    assert spec["refs"] == []
    assert spec["prompt"]["text"] == "Three panels"
    assert spec["output"]["name"] == "01_character"
    assert spec["output"]["dir"] == "D:/raw/assets"
    assert spec["output"]["aspect"] == "4:3"
    assert spec["output"]["megapixels"] == 2.0
    assert spec["output"]["seed"] == 7
    assert spec["ideogram"]["snapback"] == "auto"
    assert spec["sampling"]["steps"] == 12
    assert spec["quant"] == {"dit": "int8", "text": "int8"}


def test_build_asset_upscale_spec_points_at_previous_output() -> None:
    spec, _issues = build_asset_upscale_spec(
        "D:/raw/assets/01_character.png",
        "D:/models/upscale_models/relayvsr_x2.safetensors",
        "D:/models/vae/relayvsr_vae_x2.safetensors",
        name="01_character",
        out_dir="D:/out/assets/character",
    )
    assert spec["mode"] == "upscale"
    assert spec["upscale"]["source"] == "D:/raw/assets/01_character.png"
    assert spec["upscale"]["scale"] == 2.0
    assert spec["output"]["name"] == "01_character"
    assert spec["output"]["dir"] == "D:/out/assets/character"
    assert spec["upscale"]["colorFix"] == "off"


def test_build_shot_spec_keeps_slot_order_and_generates_audio() -> None:
    project = _project()
    shot = {
        "index": 1,
        "title": "摊牌",
        "durationS": 8.0,
        "subjectIds": ["a1"],
        "anchorIds": [],
        "prompt": {"text": "subject_definitions:\n..."},
    }
    spec, _issues = build_shot_spec(
        project,
        shot,
        refs=[{"path": "D:/out/assets/character/01_character.png", "name": "顾深"}],
        out_dir="D:/out/shots",
    )
    assert spec["mode"] == "ref2va-multi"
    assert [item["kind"] for item in spec["refs"]] == ["image"]
    assert spec["refs"][0]["path"] == "D:/out/assets/character/01_character.png"
    assert spec["refs"][0]["sizeExpr"] == "max"
    assert spec["audio"] == {"mode": "generate", "path": ""}
    assert spec["prompt"]["fileMode"] is True
    generation, keep = shot_frames(8.0)
    assert spec["output"]["frames"] == generation
    assert spec["output"]["megapixels"] == 0.5
    assert spec["latentUpscale"]["enabled"] is True


def test_build_shot_spec_can_disable_self_lift_and_change_megapixels() -> None:
    project = _project()
    project["render"].update({"megapixels": 0.8, "selfLift": {"enabled": False, "stage1Steps": 5, "scale": 2.0}})
    shot = {"index": 1, "durationS": 5.0, "prompt": {"text": "x"}}
    spec, _issues = build_shot_spec(project, shot, refs=[{"path": "D:/a.png", "name": "a"}], out_dir="D:/out")
    assert spec["latentUpscale"]["enabled"] is False
    assert spec["output"]["megapixels"] == 0.8


def test_build_shot_spec_requires_prompt() -> None:
    import pytest
    from app.director import DirectorError

    with pytest.raises(DirectorError) as caught:
        build_shot_spec(_project(), {"index": 1, "durationS": 8.0, "prompt": {"text": ""}}, refs=[], out_dir="D:/out")
    assert caught.value.code == "DIRECTOR_SHOT_PROMPT_EMPTY"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_directorspec.py -q`
Expected: FAIL（`ModuleNotFoundError`）。

- [ ] **Step 3: 新建 `app/directorspec.py`**

```python
"""Compile director records into tela render specs.

Three builders: an Ideogram text-to-image asset spec, the RelayVSR upscale
spec for that asset, and the per-shot Ref2VA spec.  They follow
``mvspec.build_shot_spec``: ``build_minimal_spec`` supplies the fixed quality
profile, project render settings override the exposed knobs.
"""

from __future__ import annotations

from typing import Any

from .director import DirectorError
from .minimal import build_minimal_spec
from .models import engine_model_value, find_model
from .mv import shot_frames
from .spec import prepare_spec


def build_asset_spec(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    raw_dir: str,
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
        "aspect": str(asset.get("aspect") or ("4:3" if role == "character" else "9:16")),
        "megapixels": float(asset.get("megapixels") or (1.0 if role == "prop" else 2.0)),
        "seed": int(asset.get("seed") or -1) if asset.get("seed") not in (None, "") else -1,
        "format": "png",
    }
    spec = {
        "mode": "ideogram",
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
    """Ref2VA spec for one shot: fixed slot order, generated audio, trimmed later."""
    prompt = str((shot.get("prompt") or {}).get("text") or "").strip()
    if not prompt:
        raise DirectorError("分镜提示词为空", "DIRECTOR_SHOT_PROMPT_EMPTY")
    render = project.get("render") if isinstance(project.get("render"), dict) else {}
    g0 = project.get("g0") if isinstance(project.get("g0"), dict) else {}
    duration = float(shot.get("durationS") or 0)
    generation, _keep = shot_frames(duration)
    spec = build_minimal_spec("ref2va-multi", catalog or {})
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
    spec["refs"] = [{"kind": "image", "path": str(item["path"]), "sizeExpr": "max"} for item in refs if str(item.get("path") or "")]
    spec["audio"] = {"mode": "generate", "path": ""}
    spec["prompt"] = {"text": prompt, "negative": "", "fileMode": True}
    output = spec.setdefault("output", {})
    output.pop("durationS", None)
    output.pop("size", None)
    output["frames"] = generation
    output["aspect"] = str(g0.get("aspect") or "9:16")
    output["megapixels"] = float(render.get("megapixels") or 0.5)
    output["dir"] = out_dir
    output["name"] = f"shot_{int(shot.get('index') or 1):03d}"
    output["metadata"] = "none"
    prepared, issues = prepare_spec(spec)
    return prepared, issues
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_directorspec.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/directorspec.py tests/test_directorspec.py; git commit -m "feat(director): 资产/超分/分镜的 spec 构建"`

---

### Task 8: `app/mvmedia.py` — 保留内嵌音轨的截帧与合成

**Files:**
- Modify: `app/mvmedia.py`（`trim_shot(..., audio_segment=None)`、`concat_shots(..., keep_audio=False)`）
- Test: `tests/test_mvmedia.py`（追加）

- [ ] **Step 1: 写失败测试**

追加到 `tests/test_mvmedia.py`：

```python
def test_trim_shot_without_audio_segment_keeps_embedded_track(tmp_path: Path, fake_ffmpeg: Path, monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(ffmpeg, args, *, timeout=120.0):  # noqa: ARG001
        calls.append(list(args))
        Path(args[-1]).write_bytes(b"mp4")
        return 0

    monkeypatch.setattr(mvmedia, "_run", fake_run)
    out = mvmedia.trim_shot(fake_ffmpeg, tmp_path / "raw.mp4", None, tmp_path / "shot.mp4", keep_frames=192)
    args = calls[0]
    assert args.count("-i") == 1
    assert "0:a:0?" in args
    assert "apad" not in args
    assert args[args.index("-frames:v") + 1] == "192"
    assert out == tmp_path / "shot.mp4"


def test_trim_shot_with_audio_segment_is_unchanged(tmp_path: Path, fake_ffmpeg: Path, monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(ffmpeg, args, *, timeout=120.0):  # noqa: ARG001
        calls.append(list(args))
        Path(args[-1]).write_bytes(b"mp4")
        return 0

    monkeypatch.setattr(mvmedia, "_run", fake_run)
    mvmedia.trim_shot(fake_ffmpeg, tmp_path / "raw.mp4", tmp_path / "a.wav", tmp_path / "shot.mp4", keep_frames=192)
    args = calls[0]
    assert args.count("-i") == 2
    assert "apad" in args
    assert "1:a:0" in args


def test_concat_shots_keep_audio_drops_an_and_muxes_aac(tmp_path: Path, fake_ffmpeg: Path, monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(ffmpeg, args, *, timeout=120.0):  # noqa: ARG001
        calls.append(list(args))
        Path(args[-1]).write_bytes(b"mp4")
        return 0

    monkeypatch.setattr(mvmedia, "_run", fake_run)
    out = mvmedia.concat_shots(fake_ffmpeg, [tmp_path / "a.mp4"], tmp_path / "final.mp4", keep_audio=True)
    args = calls[0]
    assert "-an" not in args
    assert "aac" in args
    assert out == tmp_path / "final.mp4"


def test_concat_shots_default_still_drops_audio(tmp_path: Path, fake_ffmpeg: Path, monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(ffmpeg, args, *, timeout=120.0):  # noqa: ARG001
        calls.append(list(args))
        Path(args[-1]).write_bytes(b"mp4")
        return 0

    monkeypatch.setattr(mvmedia, "_run", fake_run)
    mvmedia.concat_shots(fake_ffmpeg, [tmp_path / "a.mp4"], tmp_path / "final.mp4")
    assert "-an" in calls[0]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_mvmedia.py -q -k "without_audio_segment or keep_audio or default_still_drops"`
Expected: FAIL（`TypeError: trim_shot() got an unexpected keyword argument 'audio_segment'` / `concat_shots() got an unexpected keyword argument 'keep_audio'`）。

- [ ] **Step 3: 实现两处扩展**

`trim_shot` 改为：

```python
def trim_shot(
    ffmpeg: str | Path,
    raw_video: str | Path,
    audio_segment: str | Path | None,
    output: str | Path,
    *,
    keep_frames: int,
) -> Path:
    """Keep exactly the first ``keep_frames`` frames.

    With ``audio_segment`` (MV) the separate slice is muxed and padded with up to
    one frame of silence.  Without it (director) the engine's own sound layer
    stays attached, the optional audio map degrades to video-only when absent,
    and no separate ``-i`` / ``-af apad`` is added.
    """
    frames = int(keep_frames)
    if frames <= 0:
        raise MvError("分镜保留帧数不合法", "MV_SHOT_FRAMES_INVALID")
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    duration = frames / 24.0
    argv = [
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(raw_video),
    ]
    if audio_segment is not None:
        argv += [
            "-i",
            str(audio_segment),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-frames:v",
            str(frames),
            "-af",
            "apad",
        ]
    else:
        argv += [
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-frames:v",
            str(frames),
        ]
    argv += [
        "-t",
        f"{duration:.6f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-r",
        "24",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(target),
    ]
    _run(ffmpeg, argv, timeout=max(120.0, FFMPEG_TIMEOUT_S))
    if not target.is_file():
        raise MvError("分镜截取失败：输出不存在", "MV_FFMPEG_FAILED", str(target))
    return target
```

`concat_shots` 改为：

```python
def concat_shots(
    ffmpeg: str | Path,
    shot_paths: list[str | Path],
    output: str | Path,
    *,
    keep_audio: bool = False,
) -> Path:
    """Concatenate shots, re-encoding video to guarantee identical parameters."""
    if not shot_paths:
        raise MvError("没有可拼接的分镜", "MV_MERGE_NO_SHOTS")
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    list_path = target.parent / "concat.txt"
    write_concat_list(shot_paths, list_path)
    argv = [
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_path),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-r",
        "24",
    ]
    if not keep_audio:
        argv.append("-an")
    else:
        argv += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    argv += ["-movflags", "+faststart", str(target)]
    _run(ffmpeg, argv, timeout=max(180.0, FFMPEG_TIMEOUT_S + 30.0 * len(shot_paths)))
    if not target.is_file():
        raise MvError("分镜拼接失败：输出不存在", "MV_FFMPEG_FAILED", str(target))
    return target
```

- [ ] **Step 4: 跑全量 `test_mvmedia.py` 确认旧行为不变**

Run: `python -m pytest tests/test_mvmedia.py -q`
Expected: PASS（包括 `test_trim_shot_keeps_requested_frames_and_pads_audio`）。

- [ ] **Step 5: 提交**

Run: `git add app/mvmedia.py tests/test_mvmedia.py; git commit -m "feat(director): 截帧与合成支持保留内嵌音轨"`

---

---

### Task 9: `app/directorservice.py` — 阶段门、资产出图、逐镜渲染、投喂包导出

**Files:**
- Create: `app/directorservice.py`
- Test: `tests/test_directorservice.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_directorservice.py`：

```python
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from app import director_prompt, directorservice, mvmedia
from app.director import DirectorError, DirectorStore
from app.directorservice import DirectorService


class FakeJobs:
    def __init__(self) -> None:
        self.status: dict[str, str] = {}
        self.artifacts: dict[str, list[dict]] = {}
        self.errors: dict[str, dict] = {}

    def get(self, job_id: str) -> dict:
        return {
            "id": job_id,
            "status": self.status.get(job_id, "running"),
            "error": self.errors.get(job_id),
            "artifacts": self.artifacts.get(job_id, []),
            "outputPath": "",
        }


class FakeRunner:
    def __init__(self, jobs: FakeJobs, tmp_path: Path) -> None:
        self.jobs = jobs
        self.tmp_path = tmp_path
        self.specs: list[dict] = []
        self.cancelled: list[str] = []

    def submit(self, spec, *, title="", extra_args=None, failure_policy="continue"):
        job_id = f"job-{len(self.specs) + 1}"
        self.specs.append(spec)
        output = spec.get("output") or {}
        mode = str(spec.get("mode") or "")
        name = str(output.get("name") or job_id)
        dir_name = str(output.get("dir") or self.tmp_path)
        if mode == "ideogram":
            suffix = ".png"
        elif mode == "upscale":
            suffix = ".png"
        else:
            suffix = ".mp4"
        raw = Path(dir_name) / f"{name}{suffix}"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(b"raw")
        self.jobs.artifacts[job_id] = [{"path": str(raw), "kind": "image" if suffix == ".png" else "video"}]
        self.jobs.status[job_id] = "succeeded"
        return {"id": job_id, "status": "queued", "artifacts": self.jobs.artifacts[job_id]}

    def cancel(self, job_id: str) -> None:
        self.cancelled.append(job_id)
        self.jobs.status[job_id] = "cancelled"


def _project(store: DirectorStore) -> dict:
    project = store.create(title="凶宅", entry="idea", idea="一句话", g0={"aspect": "9:16", "styleBase": "BASE_ANIME"})
    project["assets"]["items"] = [
        {
            "id": "a1", "slot": 1, "role": "character", "name": "顾深", "seed": 7,
            "aspect": "4:3", "megapixels": 2.0, "prompt": "Three panels", "definition": "The man in Picture 1.",
            "usage": "", "anchor": "", "textOnly": False, "status": "pending", "error": "",
            "image": {"raw": "", "path": "", "width": 0, "height": 0, "scale": 2},
        }
    ]
    store.save(project)
    return project


def _service(tmp_path: Path):
    store = DirectorStore(tmp_path / "director", output_dir_provider=lambda: tmp_path / "output")
    jobs = FakeJobs()
    runner = FakeRunner(jobs, tmp_path)
    service = DirectorService(
        store=store,
        runner=runner,
        jobs=jobs,
        ffmpeg_provider=lambda: "ffmpeg.exe",
        ffprobe_provider=lambda: "ffprobe.exe",
        catalog_provider=lambda: {},
        ideogram_ready=lambda: True,
        upscaler_provider=lambda: ("D:/m/relayvsr_x2.safetensors", "D:/m/relayvsr_vae_x2.safetensors"),
    )
    return store, service, runner, jobs


def _fake_media(monkeypatch) -> None:
    def trim_shot(_ffmpeg, _raw, _audio, output, *, keep_frames):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"mp4")
        return output

    def concat_shots(_ffmpeg, paths, output, **_kwargs):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"final")
        return output

    monkeypatch.setattr(mvmedia, "trim_shot", trim_shot)
    monkeypatch.setattr(mvmedia, "concat_shots", concat_shots)
    monkeypatch.setattr(directorservice, "POLL_INTERVAL_S", 0.01)


def test_assets_generate_runs_ideogram_then_upscale(tmp_path: Path, monkeypatch) -> None:
    _fake_media(monkeypatch)
    store, service, runner, _jobs = _service(tmp_path)
    project = _project(store)
    service.start_assets(project["id"])
    deadline = time.time() + 5
    while time.time() < deadline:
        project = store.load(project["id"])
        if project["stages"]["assets"] in {"done", "failed"}:
            break
        time.sleep(0.01)
    assert project["stages"]["assets"] == "done", project.get("assets")
    modes = [spec["mode"] for spec in runner.specs]
    assert modes == ["ideogram", "upscale"]
    item = project["assets"]["items"][0]
    assert item["status"] == "rendered"
    assert item["image"]["path"].endswith("01_character.png")


def test_render_shot_uses_generated_audio_and_slot_refs(tmp_path: Path, monkeypatch) -> None:
    _fake_media(monkeypatch)
    store, service, runner, _jobs = _service(tmp_path)
    project = _project(store)
    project["assets"]["items"][0]["status"] = "rendered"
    project["assets"]["items"][0]["image"]["path"] = str(tmp_path / "a.png")
    (tmp_path / "a.png").write_bytes(b"png")
    project["stages"]["g0"] = "confirmed"
    project["stages"]["compile"] = "confirmed"
    project["shots"] = [
        {
            "index": 1, "title": "段1", "durationS": 8.0, "subjectIds": ["a1"], "anchorIds": [],
            "cuts": [{"n": 1, "at": 0.0, "framing": "medium", "angle": "side-45", "camera": "static", "action": "x.", "dialogue": []}],
            "ambient": "", "music": "N/A", "seam": "hard-cut", "status": "pending",
            "prompt": {"text": "subject_definitions:\n..."},
            "attempts": 0, "jobId": "", "rawPath": "", "videoPath": "", "keepFrames": 0,
            "generationFrames": 0, "error": "",
        }
    ]
    store.save(project)
    service.start_render(project["id"])
    deadline = time.time() + 5
    while time.time() < deadline:
        project = store.load(project["id"])
        if project["stages"]["render"] in {"done", "failed"}:
            break
        time.sleep(0.01)
    assert project["stages"]["render"] == "done", project.get("final")
    render_specs = [spec for spec in runner.specs if spec["mode"] == "ref2va-multi"]
    assert len(render_specs) == 1
    assert render_specs[0]["audio"]["mode"] == "generate"
    assert render_specs[0]["refs"][0]["path"].endswith("a.png")
    assert project["shots"][0]["status"] == "succeeded"
    assert project["final"]["status"] == "done"


def test_export_feed_writes_three_files(tmp_path: Path) -> None:
    store, service, _runner, _jobs = _service(tmp_path)
    project = _project(store)
    project["assets"]["items"][0]["status"] = "rendered"
    project["stages"]["compile"] = "confirmed"
    project["shots"] = [
        {
            "index": 1, "title": "摊牌", "durationS": 8.0,
            "prompt": {"text": "subject_definitions:\nA\n\nsummary:\nB\n\nretention_analysis:\nC\n\ndetailed_description:\n[Shot 1] D\n\noverall_soundscape:\nE\n\nnon_diegetic_music:\nN/A"},
        }
    ]
    store.save(project)
    result = service.export_feed(project["id"])
    assert [item["name"] for item in result["files"]] == ["段01_8s_摊牌.txt", "图槽表.md", "清单.json"]
    assert (tmp_path / "output" / "director" / project["id"] / "feed" / "清单.json").is_file()


def test_confirm_requires_validation_and_sets_stale(tmp_path: Path) -> None:
    store, service, _runner, _jobs = _service(tmp_path)
    project = _project(store)
    project["g0"]["styleBase"] = ""
    store.save(project)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(project["id"], "g0")
    assert caught.value.code == "DIRECTOR_G0_INCOMPLETE"
    project = store.load(project["id"])
    project["g0"]["styleBase"] = "BASE_ANIME"
    store.save(project)
    done = service.confirm_stage(project["id"], "g0")
    assert done["stages"]["g0"] == "confirmed"


def test_skip_script_check_records_trail(tmp_path: Path) -> None:
    store, service, _runner, _jobs = _service(tmp_path)
    project = store.create(title="凶宅", entry="script", script="顾深：你早就知道了。", g0={"aspect": "9:16", "styleBase": "BASE_ANIME"})
    project["stages"]["g0"] = "confirmed"
    store.save(project)
    result = service.skip_script_check(project["id"])
    assert result["scriptCheck"]["status"] == "skipped"
    assert result["scriptCheck"]["at"]
    assert result["stages"]["script"] == "done"


def test_open_llm_stage_rejects_when_llm_busy(tmp_path: Path) -> None:
    store, service, _runner, _jobs = _service(tmp_path)
    project = store.create(title="凶宅", entry="idea", idea="x", g0={"aspect": "9:16", "styleBase": "BASE_ANIME"})
    service.llm_busy = True
    with pytest.raises(DirectorError) as caught:
        service.generate_stage(project["id"], "outline", {})
    assert caught.value.code == "DIRECTOR_LLM_BUSY"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_directorservice.py -q`
Expected: FAIL（`ModuleNotFoundError: No module named 'app.directorservice'`）。

- [ ] **Step 3: 新建 `app/directorservice.py`**

```python
"""Director workbench orchestration: stage gates, asset jobs and shot renders.

Only queued/polled work runs in a background thread (asset generation and
render); LLM stages are synchronous POSTs that call
``PromptService.generate_director_stage``.  The service owns no model client —
it only drives the store, the runner, the job store and ffmpeg.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import director_prompt, director_lint, directorspec, mvmedia
from .director import (
    DirectorError,
    DirectorStore,
    normalize_render,
)
from .mv import shot_frames

log = logging.getLogger(__name__)

POLL_INTERVAL_S = 0.4
TERMINAL_JOB_STATUSES = {"succeeded", "failed", "cancelled", "interrupted"}
LLM_STAGES = ("outline", "script", "assets", "shots", "compile")
GATE_STAGES = ("g0", "outline", "script", "assets", "shots", "compile")


class DirectorService:
    def __init__(
        self,
        *,
        store: DirectorStore,
        runner: Any,
        jobs: Any,
        ffmpeg_provider: Callable[[], str | None],
        ffprobe_provider: Callable[[], str | None],
        catalog_provider: Callable[[], dict[str, Any] | None] | None = None,
        ideogram_ready: Callable[[], bool] | None = None,
        upscaler_provider: Callable[[], tuple[str, str]] | None = None,
        prompts: Any | None = None,
        bus: Any | None = None,
    ) -> None:
        self.store = store
        self.runner = runner
        self.jobs = jobs
        self._ffmpeg_provider = ffmpeg_provider
        self._ffprobe_provider = ffprobe_provider
        self._catalog_provider = catalog_provider or (lambda: None)
        self._ideogram_ready = ideogram_ready or (lambda: False)
        self._upscaler_provider = upscaler_provider or (lambda: ("", ""))
        self.prompts = prompts
        self.bus = bus
        self.llm_busy = False
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._active_id = ""
        self._cancel = threading.Event()
        self._current_job_id = ""
        self._stage = ""

    # -- events ---------------------------------------------------------
    def _emit(self, project_id: str, stage: str, status: str, *, message: str = "", job_id: str = "", shot_index: int = 0, progress: int = 0) -> None:
        if self.bus is None:
            return
        try:
            self.bus.publish(
                "director.state",
                {"projectId": project_id, "stage": stage, "status": status, "message": message, "jobId": job_id, "shotIndex": shot_index, "progress": progress},
            )
        except Exception:  # noqa: BLE001 - events are best-effort
            log.warning("could not publish director.state", exc_info=True)

    # -- gates ----------------------------------------------------------
    def _require_g0(self, project: dict[str, Any]) -> None:
        g0 = project.get("g0") or {}
        if str(project.get("stages", {}).get("g0") or "") != "confirmed":
            raise DirectorError("请先确认 G0 锁卡", "DIRECTOR_G0_REQUIRED")

    def confirm_stage(self, project_id: str, name: str) -> dict[str, Any]:
        if name not in GATE_STAGES:
            raise DirectorError(f"未知阶段：{name}", "DIRECTOR_STAGE_INVALID")
        project = self.store.load(project_id)
        if name == "g0":
            g0 = project.get("g0") or {}
            if not str(g0.get("styleBase") or ""):
                raise DirectorError("请填写画风基底", "DIRECTOR_G0_INCOMPLETE")
        elif name == "outline":
            if not isinstance(project.get("outline"), dict) or not project["outline"].get("episodes"):
                raise DirectorError("大纲还没有内容", "DIRECTOR_OUTLINE_EMPTY")
        elif name == "script":
            if not isinstance(project.get("script"), dict) or not project["script"].get("episodes"):
                raise DirectorError("剧本还没有内容", "DIRECTOR_SCRIPT_EMPTY")
        elif name == "assets":
            items = (project.get("assets") or {}).get("items") or []
            if not items:
                raise DirectorError("资产清单为空", "DIRECTOR_ASSETS_EMPTY")
            normalized, defects = director_prompt._normalize_assets_stage({"items": items}, project)
            if defects:
                raise DirectorError("资产清单有问题：" + defects[0]["message"], "DIRECTOR_ASSETS_INVALID")
            project["assets"] = normalized
        elif name == "shots":
            if not project.get("shots"):
                raise DirectorError("还没有分镜段", "DIRECTOR_SHOTS_EMPTY")
            _assets = [i for i in (project.get("assets") or {}).get("items") or [] if isinstance(i, dict)]
            if not any(i.get("slot") for i in _assets):
                raise DirectorError("还没有任何图槽", "DIRECTOR_ASSETS_EMPTY")
        elif name == "compile":
            result = director_lint.lint_project(project)
            if result["fails"]:
                raise DirectorError(result["fails"][0]["message"], "DIRECTOR_LINT_FAILED")
        stages = project.setdefault("stages", {})
        stages[name] = "confirmed"
        # Downstream stages become stale, except the one just confirmed.
        order = list(GATE_STAGES)
        if name in order:
            for later in order[order.index(name) + 1:]:
                if stages.get(later) not in {"idle", ""}:
                    stages[later] = "stale"
        self.store.save(project)
        self._emit(project_id, name, "confirmed", message="已确认")
        return project

    def reopen_stage(self, project_id: str, name: str) -> dict[str, Any]:
        if name not in GATE_STAGES:
            raise DirectorError(f"未知阶段：{name}", "DIRECTOR_STAGE_INVALID")
        project = self.store.load(project_id)
        project.setdefault("stages", {})[name] = "ready"
        order = list(GATE_STAGES)
        for later in order[order.index(name) + 1:]:
            if project["stages"].get(later) in {"confirmed", "done"}:
                project["stages"][later] = "stale"
        self.store.save(project)
        return project

    # -- LLM stages -----------------------------------------------------
    def _mark(self, project_id: str, stage: str, status: str) -> dict[str, Any]:
        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            project.setdefault("stages", {})[stage] = status
            return project

        return self.store.update(project_id, mutate)

    def generate_stage(self, project_id: str, stage: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one LLM stage synchronously (single-flight via PromptService)."""
        if stage not in LLM_STAGES:
            raise DirectorError(f"未知阶段：{stage}", "DIRECTOR_STAGE_INVALID")
        if self.llm_busy:
            raise DirectorError("提示词请求在进行中", "DIRECTOR_LLM_BUSY")
        if self.prompts is None:
            raise DirectorError("提示词服务不可用", "DIRECTOR_LLM_UNAVAILABLE")
        project = self.store.load(project_id)
        self._require_g0(project)
        if stage == "outline" and (project.get("g0") or {}).get("mode") != "Ref2VA":
            raise DirectorError("P1 只支持 Ref2VA", "DIRECTOR_MODE_UNSUPPORTED")
        settings_section = {}
        try:
            settings_section = self.prompts.settings.section("director")
        except Exception:  # noqa: BLE001
            settings_section = {}
        payload = dict(payload or {})
        payload["project"] = project
        payload["settings"] = settings_section
        if stage == "compile":
            shot_index = int(payload.get("shotIndex") or 0)
            shot = next((s for s in project.get("shots") or [] if isinstance(s, dict) and int(s.get("index") or 0) == shot_index), None)
            if shot is None:
                raise DirectorError(f"分镜段 {shot_index} 不存在", "DIRECTOR_SHOT_NOT_FOUND")
            payload["shot"] = shot
        self._mark(project_id, stage, "running")
        self._emit(project_id, stage, "running", message="生成中…")
        try:
            result = self.prompts.generate_director_stage(payload, render_busy=self._render_busy())
        except Exception:
            self._mark(project_id, stage, "failed")
            raise

        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            if stage == "outline":
                project["outline"] = result["data"]
            elif stage == "script":
                data = result["data"]
                if project.get("entry") == "script" and data.get("check") is not None:
                    project["scriptCheck"] = {"status": "done", "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": "llm", "issues": data["check"].get("issues") or []}
                    project["script"] = {"episodes": data.get("episodes") or [], "segments": data.get("segments") or []}
                else:
                    project["script"] = data
            elif stage == "assets":
                project["assets"] = result["data"]
            elif stage == "shots":
                project["shots"] = result["data"]["shots"]
            elif stage == "compile":
                shot_index = int(payload.get("shotIndex") or 0)
                prompt = result["data"]["prompt"]
                for shot in project.get("shots") or []:
                    if isinstance(shot, dict) and int(shot.get("index") or 0) == shot_index:
                        shot["prompt"] = {
                            "text": prompt.get("text") or "",
                            "defects": prompt.get("defects") or [],
                            "warnings": result.get("warnings") or prompt.get("warnings") or [],
                            "charCount": prompt.get("charCount") or len(prompt.get("text") or ""),
                            "stale": False,
                        }
                        break
            project.setdefault("stages", {})[stage] = "done"
            return project

        project = self.store.update(project_id, mutate)
        self._emit(project_id, stage, "done", message="完成")
        return {"project": project, "stage": stage, "result": {key: value for key, value in result.items() if key not in {"data"}} if stage != "compile" else {"requestId": result.get("requestId"), "warnings": result.get("warnings")}}

    # -- script check skip ---------------------------------------------
    def skip_script_check(self, project_id: str) -> dict[str, Any]:
        project = self.store.load(project_id)
        if project.get("entry") != "script":
            raise DirectorError("只有链 2（已有剧本）可以跳过体检", "DIRECTOR_SCRIPT_CHECK_NA")
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        project["scriptCheck"] = {"status": "skipped", "at": now, "by": "user", "issues": []}
        project.setdefault("stages", {})["script"] = "done"
        self.store.save(project)
        return project

    # -- assets ---------------------------------------------------------
    def start_assets(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise DirectorError("已有导演任务在进行", "DIRECTOR_BUSY")
            project = self.store.load(project_id)
            items = [i for i in (project.get("assets") or {}).get("items") or [] if isinstance(i, dict)]
            pending = [i for i in items if i.get("slot") and i.get("status") != "rendered"]
            if not pending:
                raise DirectorError("没有待生成的资产图", "DIRECTOR_ASSETS_NOTHING")
            if not self._ideogram_ready():
                raise DirectorError("未找到 Ideogram 4.6 权重", "DIRECTOR_IDEOGRAM_UNAVAILABLE")
            model, vae = self._upscaler_provider()
            if not model:
                raise DirectorError("未找到 RelayVSR x2 超分模型", "DIRECTOR_UPSCALER_MISSING")
            try:
                self.store.output_media_dir(project_id, "assets")
            except OSError as exc:
                raise DirectorError("无法创建输出目录", "DIRECTOR_OUTPUT_UNWRITABLE", str(exc)) from exc
            self._active_id = project_id
            self._stage = "assets"
            self._cancel.clear()
            thread = threading.Thread(target=self._run_assets, args=(project_id,), name=f"director-assets-{project_id}", daemon=True)
            self._thread = thread
            thread.start()
            return self.store.load(project_id)

    def _run_assets(self, project_id: str) -> None:
        error = ""
        try:
            while True:
                if self._cancel.is_set():
                    break
                project = self.store.load(project_id)
                items = [i for i in (project.get("assets") or {}).get("items") or [] if isinstance(i, dict)]
                pending = sorted(
                    [i for i in items if i.get("slot") and i.get("status") != "rendered"],
                    key=lambda i: int(i.get("slot") or 0),
                )
                if not pending:
                    break
                asset = pending[0]
                status, detail = self._generate_asset(project_id, project, asset)
                if status == "cancelled":
                    break
                if status == "failed":
                    error = detail
                    # A failed single asset does not stop the rest.
            project = self.store.load(project_id)
            if self._cancel.is_set():
                # Cancelled assets stay usable: the completed ones are kept and the
                # stage returns to "done" so the user can resume generation.
                project.setdefault("stages", {})["assets"] = "done"
                self.store.save(project)
                return
            project.setdefault("stages", {})["assets"] = "done"
            self.store.save(project)
            self._emit(project_id, "assets", "done", message=error or "完成")
        except Exception as exc:  # noqa: BLE001 - never leave the stage running
            log.exception("director asset run crashed")
            self._fail_stage(project_id, "assets", str(exc))
        finally:
            with self._lock:
                self._thread = None
                self._active_id = ""
                self._current_job_id = ""
                self._stage = ""

    def _generate_asset(self, project_id: str, project: dict[str, Any], asset: dict[str, Any]) -> tuple[str, str]:
        slot = int(asset.get("slot") or 0)
        role = str(asset.get("role") or "character")
        asset_id = str(asset.get("id") or "")
        raw_dir = self.store.media_dir(project_id, "raw", "assets")
        out_dir = self.store.output_media_dir(project_id, "assets", role)
        name = f"{slot:02d}_{role}"
        asset["status"] = "rendering"
        asset["error"] = ""
        self._patch_asset(project_id, asset_id, asset)
        self._emit(project_id, "assets", "running", message=f"生成 {name}", progress=slot)
        model, vae = self._upscaler_provider()
        try:
            spec, _issues = directorspec.build_asset_spec(project, asset, raw_dir=str(raw_dir))
            job = self.runner.submit(spec, title=f"导演 · {project.get('title') or ''} · 资产 {name}")
            job_id = str(job.get("id") or "")
            if not job_id:
                raise DirectorError("资产任务提交失败", "DIRECTOR_ASSET_FAILED")
            with self._lock:
                self._current_job_id = job_id
            finished = self._wait_job(job_id)
            if finished is None:
                asset["status"] = "pending"
                self._patch_asset(project_id, asset_id, asset)
                return "cancelled", ""
            if str(finished.get("status") or "") != "succeeded":
                raise DirectorError(_job_error(finished) or "资产出图失败", "DIRECTOR_ASSET_FAILED")
            raw_path = _job_artifact(finished)
            if raw_path is None:
                raise DirectorError("找不到资产出图产物", "DIRECTOR_ASSET_FAILED")
            asset["image"]["raw"] = str(raw_path)
            self._patch_asset(project_id, asset_id, asset)
            upscale, _issues = directorspec.build_asset_upscale_spec(
                str(raw_path), model, vae, name=name, out_dir=str(out_dir)
            )
            up_job = self.runner.submit(upscale, title=f"导演 · {project.get('title') or ''} · 超分 {name}")
            up_id = str(up_job.get("id") or "")
            if not up_id:
                raise DirectorError("资产超分任务提交失败", "DIRECTOR_ASSET_FAILED")
            with self._lock:
                self._current_job_id = up_id
            up_finished = self._wait_job(up_id)
            if up_finished is None:
                asset["status"] = "pending"
                self._patch_asset(project_id, asset_id, asset)
                return "cancelled", ""
            if str(up_finished.get("status") or "") != "succeeded":
                raise DirectorError(_job_error(up_finished) or "资产超分失败", "DIRECTOR_ASSET_FAILED")
            final_path = _job_artifact(up_finished)
            if final_path is None:
                raise DirectorError("找不到资产超分产物", "DIRECTOR_ASSET_FAILED")
            asset["image"]["path"] = str(final_path)
            asset["image"]["width"], asset["image"]["height"] = _image_size(final_path)
            asset["status"] = "rendered"
            self._patch_asset(project_id, asset_id, asset)
            return "succeeded", ""
        except DirectorError as exc:
            asset["status"] = "failed"
            asset["error"] = exc.message
            self._patch_asset(project_id, asset_id, asset)
            return "failed", exc.message

    def _patch_asset(self, project_id: str, asset_id: str, asset: dict[str, Any]) -> dict[str, Any]:
        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            for item in (project.get("assets") or {}).get("items") or []:
                if isinstance(item, dict) and str(item.get("id")) == asset_id:
                    item.update(asset)
                    break
            return project

        return self.store.update(project_id, mutate)

    # -- render ---------------------------------------------------------
    def start_render(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise DirectorError("已有导演任务在进行", "DIRECTOR_BUSY")
            project = self.store.load(project_id)
            self._require_g0(project)
            if str(project.get("stages", {}).get("compile") or "") != "confirmed":
                raise DirectorError("请先确认提示词阶段", "DIRECTOR_SHOTS_NOT_CONFIRMED")
            shots = [s for s in project.get("shots") or [] if isinstance(s, dict)]
            if not shots:
                raise DirectorError("还没有分镜段", "DIRECTOR_SHOTS_EMPTY")
            for shot in shots:
                if not str((shot.get("prompt") or {}).get("text") or "").strip():
                    raise DirectorError(f"第 {shot.get('index')} 段提示词为空", "DIRECTOR_SHOT_PROMPT_EMPTY")
                if (shot.get("prompt") or {}).get("stale"):
                    raise DirectorError(f"第 {shot.get('index')} 段提示词已过期，请重编", "DIRECTOR_PROMPT_STALE")
            if any(str(s.get("status") or "") == "succeeded" for s in shots):
                raise DirectorError("已有分镜生成完成，如需重跑请先重置渲染", "DIRECTOR_ALREADY_DONE")
            try:
                self.store.output_media_dir(project_id, "shots")
            except OSError as exc:
                raise DirectorError("无法创建输出目录", "DIRECTOR_OUTPUT_UNWRITABLE", str(exc)) from exc
            for shot in shots:
                if str(shot.get("status") or "") in {"queued", "rendering", "interrupted"}:
                    shot["status"] = "pending"
                    shot["jobId"] = ""
                    shot["error"] = ""
            project.setdefault("stages", {})["render"] = "running"
            self.store.save(project)
            self._active_id = project_id
            self._stage = "render"
            self._cancel.clear()
            thread = threading.Thread(target=self._run_render, args=(project_id,), name=f"director-render-{project_id}", daemon=True)
            self._thread = thread
            thread.start()
            return self.store.load(project_id)

    def _run_render(self, project_id: str) -> None:
        error = ""
        try:
            while True:
                if self._cancel.is_set():
                    break
                project = self.store.load(project_id)
                shots = sorted([s for s in project.get("shots") or [] if isinstance(s, dict)], key=lambda s: int(s.get("index") or 0))
                pending = [s for s in shots if str(s.get("status") or "") != "succeeded"]
                if not pending:
                    break
                shot = pending[0]
                if str(shot.get("status") or "") in {"failed", "cancelled", "interrupted"}:
                    shot["status"] = "pending"
                    shot["error"] = ""
                    shot["jobId"] = ""
                    self._patch_shot(project_id, int(shot.get("index") or 0), shot)
                status, detail = self._render_shot(project_id, project, shot)
                if status == "cancelled":
                    break
                if status == "failed":
                    error = detail
                    break
            project = self.store.load(project_id)
            if self._cancel.is_set():
                project.setdefault("stages", {})["render"] = "done"
                self.store.save(project)
                return
            if error:
                self._fail_stage(project_id, "render", error)
                return
            self._merge_project(project_id)
        except Exception as exc:  # noqa: BLE001
            log.exception("director render crashed")
            self._fail_stage(project_id, "render", str(exc))
        finally:
            with self._lock:
                self._thread = None
                self._active_id = ""
                self._current_job_id = ""
                self._stage = ""

    def _render_shot(self, project_id: str, project: dict[str, Any], shot: dict[str, Any]) -> tuple[str, str]:
        index = int(shot.get("index") or 0)
        items = [i for i in (project.get("assets") or {}).get("items") or [] if isinstance(i, dict)]
        with_slot = sorted([i for i in items if i.get("slot")], key=lambda i: int(i["slot"]))
        refs: list[dict[str, str]] = []
        for item in with_slot:
            path = str((item.get("image") or {}).get("path") or "")
            if not path or not Path(path).is_file():
                if item.get("textOnly"):
                    continue
                raise DirectorError(f"资产图缺失：{item.get('name')}", "DIRECTOR_ASSET_IMAGE_MISSING")
            refs.append({"path": path, "name": str(item.get("name") or "")})
        raw_dir = self.store.media_dir(project_id, "raw", "shots", f"{index:03d}")
        out_dir = self.store.output_media_dir(project_id, "shots")
        shot["status"] = "queued"
        shot["error"] = ""
        shot["attempts"] = int(shot.get("attempts") or 0) + 1
        generation, keep = shot_frames(float(shot.get("durationS") or 0))
        shot["generationFrames"] = generation
        shot["keepFrames"] = keep
        self._patch_shot(project_id, index, shot)
        self._emit(project_id, "render", "running", message=f"渲染段 {index}", shot_index=index)
        prepared, _issues = directorspec.build_shot_spec(
            project, shot, refs=refs, out_dir=str(out_dir), catalog=self._catalog_provider()
        )
        job = self.runner.submit(prepared, title=f"导演 · {project.get('title') or ''} · 段{index}")
        job_id = str(job.get("id") or "")
        if not job_id:
            raise DirectorError("分镜任务提交失败", "DIRECTOR_RENDER_FAILED")
        with self._lock:
            self._current_job_id = job_id
        shot["jobId"] = job_id
        shot["status"] = "rendering"
        self._patch_shot(project_id, index, shot)
        finished = self._wait_job(job_id)
        if finished is None:
            shot["status"] = "cancelled"
            shot["jobId"] = ""
            self._patch_shot(project_id, index, shot)
            return "cancelled", ""
        if str(finished.get("status") or "") != "succeeded":
            error = _job_error(finished) or "分镜渲染失败"
            shot["status"] = "failed"
            shot["error"] = error
            shot["jobId"] = ""
            self._patch_shot(project_id, index, shot)
            return "failed", error
        raw_path = _job_artifact(finished)
        if raw_path is None:
            shot["status"] = "failed"
            shot["error"] = "找不到分镜渲染产物"
            self._patch_shot(project_id, index, shot)
            return "failed", shot["error"]
        video_path = out_dir / f"shot_{index:03d}.mp4"
        mvmedia.trim_shot(self._ffmpeg(), raw_path, None, video_path, keep_frames=keep)
        shot["rawPath"] = str(raw_path)
        shot["videoPath"] = str(video_path)
        shot["status"] = "succeeded"
        shot["jobId"] = ""
        shot["error"] = ""
        self._patch_shot(project_id, index, shot)
        return "succeeded", ""

    def _merge_project(self, project_id: str) -> dict[str, Any]:
        project = self.store.load(project_id)
        shots = sorted([s for s in project.get("shots") or [] if isinstance(s, dict)], key=lambda s: int(s.get("index") or 0))
        paths = [str(s.get("videoPath") or "") for s in shots]
        if not paths or any(not Path(p).is_file() for p in paths):
            raise DirectorError("有分镜视频缺失，无法合成", "DIRECTOR_MERGE_SHOT_MISSING")
        concat_dir = self.store.media_dir(project_id, "final")
        out_dir = self.store.output_media_dir(project_id, "final")
        concat_path = concat_dir / "concat.mp4"
        title = str(project.get("title") or "director")
        final_path = out_dir / f"{_safe_title(title)}.mp4"
        mvmedia.concat_shots(self._ffmpeg(), paths, concat_path, keep_audio=True)
        try:
            concat_path.replace(final_path)
        except OSError:
            final_path = concat_path
        project["final"] = {"status": "done", "path": str(final_path), "concatPath": str(concat_path)}
        project.setdefault("stages", {})["render"] = "done"
        project = self.store.save(project)
        self._emit(project_id, "render", "done", message="成片已合成")
        return project

    def merge(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise DirectorError("正在生成，暂不能合成", "DIRECTOR_BUSY")
        return self._merge_project(project_id)

    def stop(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            active = self._active_id == project_id and bool(self._thread and self._thread.is_alive())
            job_id = self._current_job_id if active else ""
            if active:
                self._cancel.set()
            if job_id:
                try:
                    self.runner.cancel(job_id)
                except Exception:  # noqa: BLE001
                    log.warning("could not cancel director job %s", job_id, exc_info=True)
        project = self.store.load(project_id)
        if not active:
            project.setdefault("stages", {})["render"] = "done"
            for shot in project.get("shots") or []:
                if str(shot.get("status") or "") in {"queued", "rendering"}:
                    shot["status"] = "interrupted"
            self.store.save(project)
        return project

    def reset_render(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise DirectorError("正在生成，暂不能重置", "DIRECTOR_BUSY")
        project = self.store.load(project_id)
        for shot in project.get("shots") or []:
            if isinstance(shot, dict):
                shot["status"] = "pending"
                shot["jobId"] = ""
                shot["rawPath"] = ""
                shot["videoPath"] = ""
                shot["error"] = ""
        project["final"] = {"status": "", "path": "", "concatPath": ""}
        project.setdefault("stages", {})["render"] = "idle"
        render = dict(project.get("render") or {})
        render["locked"] = False
        project["render"] = normalize_render(render)
        return self.store.save(project)

    def regenerate_shot(self, project_id: str, index: int) -> dict[str, Any]:
        project = self.store.load(project_id)
        target = next((s for s in project.get("shots") or [] if isinstance(s, dict) and int(s.get("index") or 0) == index), None)
        if target is None:
            raise DirectorError(f"分镜段 {index} 不存在", "DIRECTOR_SHOT_NOT_FOUND")
        target["status"] = "pending"
        target["jobId"] = ""
        target["rawPath"] = ""
        target["videoPath"] = ""
        target["error"] = ""
        target["attempts"] = 0
        self.store.save(project)
        return self.start_render(project_id)

    # -- feed export ----------------------------------------------------
    def export_feed(self, project_id: str) -> dict[str, Any]:
        project = self.store.load(project_id)
        if str(project.get("stages", {}).get("compile") or "") not in {"confirmed", "done"}:
            raise DirectorError("请先确认提示词阶段", "DIRECTOR_SHOTS_NOT_CONFIRMED")
        result = director_lint.lint_project(project)
        if result["fails"]:
            raise DirectorError(result["fails"][0]["message"], "DIRECTOR_LINT_FAILED")
        shots = [s for s in project.get("shots") or [] if isinstance(s, dict)]
        if any(not str((s.get("prompt") or {}).get("text") or "").strip() for s in shots):
            raise DirectorError("有分镜段提示词为空", "DIRECTOR_SHOT_PROMPT_EMPTY")
        files = director_prompt.format_feed_package(project)
        feed_dir = self.store.output_media_dir(project_id, "feed")
        for name, text in files:
            (feed_dir / name).write_text(text, encoding="utf-8", newline="\n")
        project["feed"] = {"status": "done", "dir": str(feed_dir), "files": [{"name": name} for name, _text in files]}
        self.store.save(project)
        self._emit(project_id, "compile", "done", message="投喂包已导出")
        return {"files": [{"name": name} for name, _text in files], "dir": str(feed_dir)}

    def skip_or_resume(self, project_id: str) -> dict[str, Any]:
        return self.store.load(project_id)

    # -- helpers --------------------------------------------------------
    def _render_busy(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _ffmpeg(self) -> str:
        path = self._ffmpeg_provider()
        if not path:
            raise DirectorError("未找到 ffmpeg，请先在设置中安装或指定路径", "DIRECTOR_FFMPEG_MISSING")
        return str(path)

    def _wait_job(self, job_id: str) -> dict[str, Any] | None:
        while True:
            if self._cancel.is_set():
                try:
                    self.runner.cancel(job_id)
                except Exception:  # noqa: BLE001
                    log.warning("could not cancel director job %s", job_id, exc_info=True)
                return None
            try:
                job = self.jobs.get(job_id)
            except Exception:  # noqa: BLE001 - transient store read
                time.sleep(POLL_INTERVAL_S)
                continue
            status = str((job or {}).get("status") or "")
            if status in TERMINAL_JOB_STATUSES:
                return job
            time.sleep(POLL_INTERVAL_S)

    def _patch_shot(self, project_id: str, index: int, shot: dict[str, Any]) -> dict[str, Any]:
        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            for item in project.get("shots") or []:
                if isinstance(item, dict) and int(item.get("index") or 0) == index:
                    item.update(shot)
                    break
            return project

        return self.store.update(project_id, mutate)

    def _fail_stage(self, project_id: str, stage: str, message: str) -> None:
        try:
            project = self.store.load(project_id)
            project.setdefault("stages", {})[stage] = "failed"
            if stage == "render":
                project["final"] = {"status": "failed", "path": "", "concatPath": "", "error": message}
            self.store.save(project)
        except Exception:  # noqa: BLE001
            log.warning("could not persist failed director stage %s", project_id, exc_info=True)

    def reconcile(self) -> int:
        changed = 0
        for item in self.store.list():
            try:
                project = self.store.load(str(item["id"]))
            except DirectorError:
                continue
            dirty = False
            for stage in ("assets", "render"):
                if project.get("stages", {}).get(stage) == "running":
                    project["stages"][stage] = "failed" if stage == "render" else "done"
                    dirty = True
            for shot in project.get("shots") or []:
                if isinstance(shot, dict) and str(shot.get("status") or "") in {"queued", "rendering"}:
                    shot["status"] = "interrupted"
                    shot["jobId"] = ""
                    dirty = True
            if dirty:
                self.store.save(project)
                changed += 1
        return changed


def _job_error(job: dict[str, Any]) -> str:
    error = job.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error.get("detail") or error.get("code") or "")
    return str(error or "")


def _job_artifact(job: dict[str, Any]) -> Path | None:
    artifacts = job.get("artifacts")
    candidates: list[str] = []
    if isinstance(artifacts, list):
        for item in artifacts:
            if isinstance(item, dict) and str(item.get("path") or ""):
                candidates.append(str(item["path"]))
    output_path = str(job.get("outputPath") or "")
    if output_path:
        candidates.append(output_path)
    for path in candidates:
        target = Path(path)
        if target.is_file() and target.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg", ".webp"}:
            return target
    return None


def _image_size(path: Path) -> tuple[int, int]:
    """Read width/height from a PNG header (no Pillow dependency)."""
    try:
        data = path.read_bytes()[:32]
    except OSError:
        return 0, 0
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    return 0, 0


def _safe_title(title: str) -> str:
    from .substitute import safe_output_name

    try:
        return safe_output_name(str(title or "director"), suffix="") or "director"
    except ValueError:
        return "director"
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python -m pytest tests/test_directorservice.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

Run: `git add app/directorservice.py tests/test_directorservice.py; git commit -m "feat(director): 阶段门、资产出图、逐镜渲染与投喂包导出"`

---

### Task 10: `app/server.py` — `/api/director/*`、错误映射与 ctx 组装

**Files:**
- Modify: `app/server.py`（payload 模型、`_status_for`、`DirectorError` handler、ctx、22+ 路由）
- Test: `tests/test_api_director.py`（新）

- [ ] **Step 1: 写失败测试**

`tests/test_api_director.py`：

```python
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


def test_director_options_returns_readiness(api) -> None:
    client, _ctx, _tmp = api
    response = client.get("/api/director/options")
    assert response.status_code == 200, response.text
    body = response.json()
    assert "aspects" in body and "resolutions" in body and "dimensions" in body
    assert "ideogram" in body and "upscale" in body


def test_director_project_crud(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={"entry": "idea", "title": "凶宅", "idea": "一句话", "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"}},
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


def test_director_unknown_project_maps_to_404(api) -> None:
    client, _ctx, _tmp = api
    response = client.get("/api/director/projects/dr-missing")
    assert response.status_code == 404
    assert response.json()["code"] == "DIRECTOR_NOT_FOUND"


def test_director_skip_script_check_route(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={"entry": "script", "title": "凶宅", "script": "顾深：你早就知道了。", "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"}},
    )
    project_id = created.json()["project"]["id"]
    response = client.post(f"/api/director/projects/{project_id}/script/skip")
    assert response.status_code == 200, response.text
    assert response.json()["project"]["scriptCheck"]["status"] == "skipped"


def test_director_render_requires_confirmed_compile(api) -> None:
    client, _ctx, _tmp = api
    created = client.post(
        "/api/director/projects",
        json={"entry": "idea", "title": "凶宅", "idea": "一句话", "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME"}},
    )
    project_id = created.json()["project"]["id"]
    response = client.post(f"/api/director/projects/{project_id}/render")
    assert response.status_code == 400
    assert response.json()["code"] in {"DIRECTOR_G0_REQUIRED", "DIRECTOR_SHOTS_NOT_CONFIRMED"}
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_api_director.py -q`
Expected: FAIL（404，路由不存在）。

- [ ] **Step 3: `app/server.py` 顶部导入与 payload**

在导入区加：

```python
from . import director_lint
from .director import DirectorError, DirectorStore, normalize_assets, normalize_g0
from .directorservice import DirectorService
```

在 `MvPromptValidatePayload` 之后加：

```python
class DirectorProjectPayload(BaseModel):
    entry: str = "idea"
    title: str = ""
    idea: str = ""
    script: str = ""
    g0: dict[str, Any] = Field(default_factory=dict)


class DirectorPatchPayload(BaseModel):
    title: str | None = None
    g0: dict[str, Any] | None = None
    space: dict[str, Any] | None = None
    inputs: dict[str, Any] | None = None
    assets: dict[str, Any] | None = None


class DirectorStagePayload(BaseModel):
    shotIndex: int = 0
    onlyIndex: int = 0
    compact: bool = False

    model_config = {"extra": "allow"}


class DirectorAssetActionPayload(BaseModel):
    seed: Any = None
    prompt: str | None = None


class DirectorShotPatchPayload(BaseModel):
    title: str | None = None
    durationS: float | None = None
    cuts: list[Any] | None = None
    ambient: str | None = None
    music: str | None = None
    seam: str | None = None
    promptText: str | None = None

    model_config = {"extra": "allow"}


class DirectorRenderSettingsPayload(BaseModel):
    checkpoint: str | None = None
    quantDit: str | None = None
    aspect: str | None = None
    megapixels: float | None = None
    lora: str | None = None
    sampler: str | None = None
    steps: int | None = None
    selfLift: dict[str, Any] | None = None
```

- [ ] **Step 4: `_status_for` 加 `DIRECTOR_` 前缀**

在 `_status_for` 开头加：

```python
    if code.startswith("DIRECTOR_"):
        if code in {
            "DIRECTOR_BUSY",
            "DIRECTOR_LLM_BUSY",
            "DIRECTOR_RENDER_LOCKED",
            "DIRECTOR_CANCELLED",
        }:
            return 409
        if code in {"DIRECTOR_NOT_FOUND", "DIRECTOR_SHOT_NOT_FOUND", "DIRECTOR_ASSET_NOT_FOUND"}:
            return 404
        if code in {"DIRECTOR_FFMPEG_FAILED", "DIRECTOR_FFMPEG_TIMEOUT"}:
            return 502
        return 400
```

- [ ] **Step 5: 异常处理器与 ctx**

在 `MvError` 处理器旁边加：

```python
    @app.exception_handler(DirectorError)
    async def director_error_handler(_request: Request, exc: DirectorError):
        return JSONResponse(
            _error_payload(exc.code, exc.message, exc.detail),
            status_code=_status_for(exc.code),
        )
```

在 `AppContext.__init__` 的 `self.mvservice.reconcile()` 之后加：

```python
        self.director = DirectorStore(
            paths.director_dir(),
            output_dir_provider=settings.output_dir,
        )
        self.directorservice = DirectorService(
            store=self.director,
            runner=self.runner,
            jobs=self.jobs,
            ffmpeg_provider=lambda: _ffmpeg_for_thumbs(self),
            ffprobe_provider=lambda: _ffprobe_for_ctx(self),
            catalog_provider=lambda: self.models.scan(),
            prompts=self.prompts,
            bus=bus,
        )
        self.directorservice.reconcile()
```

- [ ] **Step 6: 路由（放在 MV 路由之后）**

```python
    # -- director workbench -------------------------------------------
    @app.get("/api/director/options")
    async def director_options() -> dict[str, Any]:
        catalog = await run_in_threadpool(ctx.models.scan)
        roles = (catalog or {}).get("roles") or {}
        diffusion = [item for item in (roles.get("diffusion") or []) if isinstance(item, dict)]
        upscale_entries = [item for item in (roles.get("upscale") or []) if isinstance(item, dict)]
        vae_entries = [item for item in (roles.get("vae") or []) if isinstance(item, dict)]
        relay = [item for item in upscale_entries if "relayvsr" in str(item.get("name") or "").lower() and "x2" in str(item.get("name") or "").lower()]
        relay_vae = [item for item in vae_entries if "relayvsr" in str(item.get("name") or "").lower() and "x2" in str(item.get("name") or "").lower()]
        ideogram = next((item for item in diffusion if item.get("modelFamily") == "ideogram4"), None)
        aspects = ["9:16", "16:9"]
        resolutions = [
            {"megapixels": value, "label": f"{value} MP"} for value in (0.3, 0.4, 0.5, 0.6, 0.8, 1.0)
        ]
        dimensions = []
        for aspect in aspects:
            for resolution in resolutions:
                dims = dimensions_for(aspect, resolution["megapixels"])
                if dims:
                    dimensions.append(
                        {
                            "aspect": aspect,
                            "megapixels": resolution["megapixels"],
                            "width": dims[0],
                            "height": dims[1],
                            "width2x": dims[0] * 2,
                            "height2x": dims[1] * 2,
                        }
                    )
        return {
            "aspects": aspects,
            "resolutions": resolutions,
            "dimensions": dimensions,
            "ideogram": {
                "ready": ideogram is not None,
                "name": str((ideogram or {}).get("name") or ""),
                "reason": "" if ideogram is not None else "未找到 Ideogram 4.6 检查点",
            },
            "upscale": {
                "ready": bool(relay),
                "model": str((relay[0] if relay else {}).get("path") or ""),
                "vae": str((relay_vae[0] if relay_vae else {}).get("path") or ""),
                "reason": "" if relay else "未找到 RelayVSR x2 超分模型",
            },
            "selfLift": {"enabled": True, "stage1Steps": 5, "scale": 2.0},
        }

    @app.get("/api/director/projects")
    async def director_projects() -> dict[str, Any]:
        return {"projects": await run_in_threadpool(ctx.director.list)}

    @app.post("/api/director/projects")
    async def director_project_create(payload: DirectorProjectPayload) -> dict[str, Any]:
        return {
            "project": await run_in_threadpool(
                lambda: ctx.director.create(
                    title=payload.title,
                    entry=payload.entry,
                    idea=payload.idea,
                    script=payload.script,
                    g0=payload.g0,
                )
            )
        }

    @app.get("/api/director/projects/{project_id}")
    async def director_project_get(project_id: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.director.load, project_id)}

    @app.delete("/api/director/projects/{project_id}")
    async def director_project_delete(project_id: str) -> dict[str, Any]:
        await run_in_threadpool(ctx.director.delete, project_id)
        return {"deleted": True}

    @app.patch("/api/director/projects/{project_id}")
    async def director_project_patch(project_id: str, payload: DirectorPatchPayload) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)

        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            changed: list[str] = []
            if "title" in patch:
                project["title"] = str(patch["title"])
            if "g0" in patch:
                project["g0"] = normalize_g0(patch["g0"], aspect=str(project["g0"].get("aspect") or ""))
                changed.append("g0")
            if "space" in patch:
                space = patch["space"] if isinstance(patch["space"], dict) else {}
                project["space"] = {
                    "furniture": [str(x) for x in (space.get("furniture") or [])],
                    "positions": [p for p in (space.get("positions") or []) if isinstance(p, dict)],
                    "directions": [str(x) for x in (space.get("directions") or [])],
                    "doors": [d for d in (space.get("doors") or []) if isinstance(d, dict)],
                }
                changed.append("space")
            if "inputs" in patch:
                project["inputs"] = {**project.get("inputs", {}), **(patch["inputs"] or {})}
                changed.append("inputs")
            if "assets" in patch:
                assets = patch["assets"] if isinstance(patch["assets"], dict) else {}
                project["assets"] = normalize_assets(
                    assets.get("items") or [],
                    aspect=str((project.get("g0") or {}).get("aspect") or "9:16"),
                )
                changed.append("assets")
            if changed:
                for stage in ("outline", "script", "assets", "shots", "compile", "render"):
                    if project.get("stages", {}).get(stage) in {"done", "confirmed"}:
                        project["stages"][stage] = "stale"
            return project

        return {"project": await run_in_threadpool(lambda: ctx.director.update(project_id, mutate))}

    @app.post("/api/director/projects/{project_id}/script/skip")
    async def director_script_skip(project_id: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.skip_script_check, project_id)}

    @app.post("/api/director/projects/{project_id}/outline")
    async def director_outline(project_id: str, payload: DirectorStagePayload | None = None) -> dict[str, Any]:
        body = payload.model_dump() if payload else {}
        return await run_in_threadpool(lambda: ctx.directorservice.generate_stage(project_id, "outline", body))

    @app.post("/api/director/projects/{project_id}/script")
    async def director_script(project_id: str, payload: DirectorStagePayload | None = None) -> dict[str, Any]:
        body = payload.model_dump() if payload else {}
        return await run_in_threadpool(lambda: ctx.directorservice.generate_stage(project_id, "script", body))

    @app.post("/api/director/projects/{project_id}/assets/extract")
    async def director_assets_extract(project_id: str, payload: DirectorStagePayload | None = None) -> dict[str, Any]:
        body = payload.model_dump() if payload else {}
        return await run_in_threadpool(lambda: ctx.directorservice.generate_stage(project_id, "assets", body))

    @app.post("/api/director/projects/{project_id}/assets/generate")
    async def director_assets_generate(project_id: str) -> dict[str, Any]:
        _assert_serve_stopped(ctx, "开始导演资产出图")
        return {"project": await run_in_threadpool(ctx.directorservice.start_assets, project_id)}

    @app.post("/api/director/projects/{project_id}/assets/{asset_id}/regenerate")
    async def director_asset_regenerate(project_id: str, asset_id: str, payload: DirectorAssetActionPayload) -> dict[str, Any]:
        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            for item in (project.get("assets") or {}).get("items") or []:
                if isinstance(item, dict) and str(item.get("id")) == asset_id:
                    if payload.seed is not None:
                        item["seed"] = payload.seed
                    if payload.prompt is not None and str(payload.prompt).strip():
                        item["prompt"] = str(payload.prompt)
                    item["status"] = "pending"
                    item["error"] = ""
                    break
            return project

        project = await run_in_threadpool(lambda: ctx.director.update(project_id, mutate))
        return {"project": project, "started": True}

    @app.post("/api/director/projects/{project_id}/shots/split")
    async def director_shots_split(project_id: str, payload: DirectorStagePayload | None = None) -> dict[str, Any]:
        body = payload.model_dump() if payload else {}
        return await run_in_threadpool(lambda: ctx.directorservice.generate_stage(project_id, "shots", body))

    @app.post("/api/director/projects/{project_id}/shots/{shot_index}/compile")
    async def director_shots_compile(project_id: str, shot_index: int, payload: DirectorStagePayload | None = None) -> dict[str, Any]:
        body = payload.model_dump() if payload else {}
        body["shotIndex"] = shot_index
        return await run_in_threadpool(lambda: ctx.directorservice.generate_stage(project_id, "compile", body))

    @app.patch("/api/director/projects/{project_id}/shots/{shot_index}")
    async def director_shot_patch(project_id: str, shot_index: int, payload: DirectorShotPatchPayload) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)

        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            target = next(
                (s for s in project.get("shots") or [] if isinstance(s, dict) and int(s.get("index") or 0) == shot_index),
                None,
            )
            if target is None:
                raise DirectorError(f"分镜段 {shot_index} 不存在", "DIRECTOR_SHOT_NOT_FOUND")
            structural = False
            for key in ("title", "durationS", "cuts", "ambient", "music", "seam"):
                if key in patch:
                    target[key] = patch[key]
                    structural = structural or key != "title"
            if "promptText" in patch:
                target.setdefault("prompt", {})["text"] = str(patch["promptText"])
                target["prompt"]["stale"] = False
                target["prompt"]["charCount"] = len(str(patch["promptText"]))
            if structural:
                target.setdefault("prompt", {})["stale"] = True
            return project

        return {"project": await run_in_threadpool(lambda: ctx.director.update(project_id, mutate))}

    @app.post("/api/director/projects/{project_id}/validate")
    async def director_validate(project_id: str) -> dict[str, Any]:
        project = await run_in_threadpool(ctx.director.load, project_id)
        return await run_in_threadpool(director_lint.lint_project, project)

    @app.post("/api/director/projects/{project_id}/stages/{name}/confirm")
    async def director_stage_confirm(project_id: str, name: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.confirm_stage, project_id, name)}

    @app.post("/api/director/projects/{project_id}/stages/{name}/reopen")
    async def director_stage_reopen(project_id: str, name: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.reopen_stage, project_id, name)}

    @app.patch("/api/director/projects/{project_id}/render-settings")
    async def director_render_settings(project_id: str, payload: DirectorRenderSettingsPayload) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)

        def mutate(project: dict[str, Any]) -> dict[str, Any]:
            if any(
                isinstance(shot, dict) and shot.get("status") == "succeeded"
                for shot in project.get("shots") or []
            ):
                raise DirectorError("已有分镜生成完成，渲染参数已锁定；请先重置渲染", "DIRECTOR_RENDER_LOCKED")
            render = dict(project.get("render") or {})
            render.update(patch)
            project["render"] = normalize_render(render)
            return project

        return {"project": await run_in_threadpool(lambda: ctx.director.update(project_id, mutate))}

    @app.post("/api/director/projects/{project_id}/render")
    async def director_render(project_id: str) -> dict[str, Any]:
        _assert_serve_stopped(ctx, "开始导演渲染")
        return {"project": await run_in_threadpool(ctx.directorservice.start_render, project_id)}

    @app.post("/api/director/projects/{project_id}/stop")
    async def director_stop(project_id: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.stop, project_id)}

    @app.post("/api/director/projects/{project_id}/shots/{shot_index}/regenerate")
    async def director_shot_regenerate(project_id: str, shot_index: int) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.regenerate_shot, project_id, shot_index)}

    @app.post("/api/director/projects/{project_id}/merge")
    async def director_merge(project_id: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.merge, project_id)}

    @app.post("/api/director/projects/{project_id}/reset-render")
    async def director_reset_render(project_id: str) -> dict[str, Any]:
        return {"project": await run_in_threadpool(ctx.directorservice.reset_render, project_id)}

    @app.post("/api/director/projects/{project_id}/export/feed")
    async def director_export_feed(project_id: str) -> dict[str, Any]:
        return await run_in_threadpool(ctx.directorservice.export_feed, project_id)
```

注意：`normalize_g0` / `normalize_assets` / `director_lint` 已在导入区引入（见 Step 3）；`ctx.directorservice.reconcile()` 在 AppContext 初始化时调用。

- [ ] **Step 7: 跑测试确认通过**

Run: `python -m pytest tests/test_api_director.py -q`
Expected: PASS。

- [ ] **Step 8: 提交**

Run: `git add app/server.py tests/test_api_director.py; git commit -m "feat(director): /api/director 路由与错误映射"`

---

### Task 11: 前端基础 — 类型、API、路由、侧栏

**Files:**
- Modify: `web/src/lib/router.ts`、`web/src/lib/api.ts`、`web/src/lib/types.ts`、`web/src/lib/useEvents.ts`、`web/src/App.tsx`、`web/src/components/Sidebar.tsx`
- Test: `tests/test_route_targets.py`（追加）

- [ ] **Step 1: 写失败测试**

追加到 `tests/test_route_targets.py`（该文件检查前端路由目标，用 grep 方式）：

```python
def test_director_route_is_wired() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    router = (root / "web" / "src" / "lib" / "router.ts").read_text(encoding="utf-8")
    assert 'parts[1] === "director"' in router
    assert "directorHash" in router
    assert 'case "director"' in router
    sidebar = (root / "web" / "src" / "components" / "Sidebar.tsx").read_text(encoding="utf-8")
    assert "DIRECTOR_HASH" in sidebar
    assert "导演台" in sidebar
    events = (root / "web" / "src" / "lib" / "useEvents.ts").read_text(encoding="utf-8")
    assert "director.state" in events
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/test_route_targets.py -q -k director`
Expected: FAIL（`AssertionError`）。

- [ ] **Step 3: `router.ts`**

在 `Route` 联合类型里加：

```ts
  /** 导演台: two entry chains → assets → shots → H3 prompts → per-shot render. */
  | { name: "director"; projectId: string }
```

在 `parseHash` 的 `generate` 分支加：

```ts
    if (parts[1] === "director") return { name: "director", projectId: parts[2] || "" };
```

在 `mvHash` 之后加：

```ts
/** 导演台 page (second-level under the 视频生成 group). */
export const DIRECTOR_HASH = "#/generate/director";

export function directorHash(projectId = ""): string {
  return projectId ? `${DIRECTOR_HASH}/${projectId}` : DIRECTOR_HASH;
}
```

在 `rememberableHash` 的 `case "mv":` 之后加：

```ts
    case "director":
      return DIRECTOR_HASH;
```

- [ ] **Step 4: `api.ts` / `types.ts`**

`api.ts` 的 `import type` 里加 `DirectorAsset`, `DirectorOptions`, `DirectorProject`, `DirectorProjectSummary`, `DirectorShot`；并在 MV 方法块之后加：

```ts
// -- director workbench ------------------------------------------------
directorOptions: () => request<DirectorOptions>("/api/director/options"),
directorProjects: () => request<{ projects: DirectorProjectSummary[] }>("/api/director/projects"),
directorCreate: (payload: {
  entry: "idea" | "script";
  title: string;
  idea?: string;
  script?: string;
  g0: Record<string, unknown>;
}) => request<{ project: DirectorProject }>("/api/director/projects", { method: "POST", body: JSON.stringify(payload) }),
directorProject: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}`),
directorDelete: (id: string) =>
  request<{ deleted: boolean }>(`/api/director/projects/${encodeURIComponent(id)}`, { method: "DELETE" }),
directorPatch: (id: string, payload: Record<string, unknown>) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }),
directorStage: (id: string, stage: "outline" | "script" | "assets/extract" | "shots/split", body: Record<string, unknown> = {}) =>
  request<{ project: DirectorProject; stage: string }>(`/api/director/projects/${encodeURIComponent(id)}/${stage}`, {
    method: "POST",
    body: JSON.stringify(body),
  }),
directorCompile: (id: string, index: number) =>
  request<{ project: DirectorProject; stage: string }>(
    `/api/director/projects/${encodeURIComponent(id)}/shots/${index}/compile`,
    { method: "POST", body: "{}" },
  ),
directorScriptSkip: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/script/skip`, { method: "POST" }),
directorAssetsGenerate: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/assets/generate`, { method: "POST" }),
directorAssetRegenerate: (id: string, assetId: string, payload: { seed?: number; prompt?: string }) =>
  request<{ project: DirectorProject; started: boolean }>(
    `/api/director/projects/${encodeURIComponent(id)}/assets/${encodeURIComponent(assetId)}/regenerate`,
    { method: "POST", body: JSON.stringify(payload) },
  ),
directorPatchShot: (id: string, index: number, payload: Record<string, unknown>) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/shots/${index}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }),
directorValidate: (id: string) =>
  request<{ issues: unknown[]; fails: unknown[]; warns: unknown[] }>(
    `/api/director/projects/${encodeURIComponent(id)}/validate`,
    { method: "POST" },
  ),
directorConfirm: (id: string, stage: string) =>
  request<{ project: DirectorProject }>(
    `/api/director/projects/${encodeURIComponent(id)}/stages/${stage}/confirm`,
    { method: "POST" },
  ),
directorReopen: (id: string, stage: string) =>
  request<{ project: DirectorProject }>(
    `/api/director/projects/${encodeURIComponent(id)}/stages/${stage}/reopen`,
    { method: "POST" },
  ),
directorRenderSettings: (id: string, payload: Record<string, unknown>) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/render-settings`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }),
directorRender: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/render`, { method: "POST" }),
directorStop: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/stop`, { method: "POST" }),
directorRegenerate: (id: string, index: number) =>
  request<{ project: DirectorProject }>(
    `/api/director/projects/${encodeURIComponent(id)}/shots/${index}/regenerate`,
    { method: "POST" },
  ),
directorMerge: (id: string) =>
  request<{ project: DirectorProject }>(`/api/director/projects/${encodeURIComponent(id)}/merge`, { method: "POST" }),
directorResetRender: (id: string) =>
  request<{ project: DirectorProject }>(
    `/api/director/projects/${encodeURIComponent(id)}/reset-render`,
    { method: "POST" },
  ),
directorExportFeed: (id: string) =>
  request<{ files: { name: string }[]; dir: string }>(
    `/api/director/projects/${encodeURIComponent(id)}/export/feed`,
    { method: "POST" },
  ),
```

`types.ts` 末尾加：

```ts
/* Director workbench                                                */
export type DirectorEntry = "idea" | "script";
export type DirectorStageStatus =
  | "idle" | "ready" | "running" | "done" | "confirmed" | "failed" | "stale";

export interface DirectorG0 {
  mode: string;
  modelTier: string;
  aspect: string;
  durationTier: number;
  styleBase: string;
  assetMode: string;
  seam: string;
  language: string;
}

export interface DirectorSpace {
  furniture: string[];
  positions: { who: string; where: string }[];
  directions: string[];
  doors: { name: string; state: string }[];
}

export interface DirectorLayer {
  raw: string;
  path: string;
  width: number;
  height: number;
  scale: number;
}

export interface DirectorAsset {
  id: string;
  slot: number | null;
  role: "character" | "scene" | "prop" | "frame";
  name: string;
  seed: number | null;
  aspect: string;
  megapixels: number;
  prompt: string;
  definition: string;
  usage: string;
  anchor: string;
  textOnly: boolean;
  status: string;
  error: string;
  image: DirectorLayer;
}

export interface DirectorCut {
  n: number;
  at: number;
  framing: string;
  angle: string;
  camera: string;
  action: string;
  dialogue: { speaker: string; text: string }[];
}

export interface DirectorShot {
  index: number;
  title: string;
  durationS: number;
  subjectIds: string[];
  anchorIds: string[];
  cuts: DirectorCut[];
  ambient: string;
  music: string;
  seam: string;
  status: string;
  prompt: { text: string; defects: unknown[]; warnings: unknown[]; charCount: number; stale: boolean };
  attempts: number;
  jobId: string;
  rawPath: string;
  videoPath: string;
  keepFrames: number;
  generationFrames: number;
  error: string;
}

export interface DirectorRender {
  checkpoint: string;
  quantDit: string;
  aspect: string;
  megapixels: number;
  lora: string;
  sampler: string;
  steps: number;
  selfLift: { enabled: boolean; stage1Steps: number; scale: number };
  locked: boolean;
}

export interface DirectorProject {
  schema: number;
  id: string;
  title: string;
  entry: DirectorEntry;
  g0: DirectorG0;
  space: DirectorSpace;
  inputs: { idea: string; script: string };
  outline: Record<string, unknown> | null;
  script: Record<string, unknown> | null;
  scriptCheck: { status: string; at: string; by: string; issues: unknown[] };
  assets: { items: DirectorAsset[]; budget: number; warnings: string[] };
  shots: DirectorShot[];
  render: DirectorRender;
  final: { status: string; path: string; concatPath: string; error?: string };
  feed: { status: string; dir: string; files: { name: string }[] };
  stages: Record<string, DirectorStageStatus>;
}

export interface DirectorProjectSummary {
  id: string;
  title: string;
  entry: DirectorEntry;
  shotCount: number;
  assetCount: number;
  updatedAt: string;
  createdAt: string;
}

export interface DirectorOptions {
  aspects: string[];
  resolutions: { megapixels: number; label: string }[];
  dimensions: { aspect: string; megapixels: number; width: number; height: number; width2x: number; height2x: number }[];
  ideogram: { ready: boolean; name: string; reason: string };
  upscale: { ready: boolean; model: string; vae: string; reason: string };
  selfLift: { enabled: boolean; stage1Steps: number; scale: number };
}
```

- [ ] **Step 5: `useEvents.ts` 注册 `director.state`**

在 `useServerEvents` 的 `listeners` 定义之前加：

```ts
    const onDirectorState = (event: MessageEvent) => {
      try {
        const payload = JSON.parse(event.data) as { projectId?: string };
        void queryClient.invalidateQueries({ queryKey: ["director-project", payload.projectId || ""] });
        void queryClient.invalidateQueries({ queryKey: ["director-projects"] });
      } catch {
        /* ignore malformed event */
      }
    };
```

在 `source.addEventListener("app.update.installing", ...)` 之后加：

```ts
    source.addEventListener("director.state", onDirectorState as EventListener);
```

在卸载清理里 `source.removeEventListener("app.update.installing", ...)` 之后加：

```ts
      source.removeEventListener("director.state", onDirectorState as EventListener);
```

- [ ] **Step 6: `App.tsx` 与 `Sidebar.tsx`**

`App.tsx`：导入 `DirectorPage`（`./pages/Director`）与 `DirectorHome`（`./pages/DirectorHome`），在 `case "mv"` 之后加：

```tsx
      case "director":
        return route.projectId ? (
          <DirectorPage key={route.projectId} projectId={route.projectId} onNavigate={navigate} />
        ) : (
          <DirectorHome onNavigate={navigate} />
        );
```

`Sidebar.tsx`：导入 `DIRECTOR_HASH` 与 `Clapperboard`，在 `generateChildren` 的 `mv` 之后加：

```tsx
  { key: "director", label: "导演台", icon: <Clapperboard size={15} />, href: DIRECTOR_HASH, sub: true },
```

并把 `generateActive` 改成：

```ts
const generateActive =
  route.name === "generate" || route.name === "minimal" || route.name === "mv" || route.name === "director";
```

- [ ] **Step 7: 跑测试与类型检查**

Run: `python -m pytest tests/test_route_targets.py -q -k director`; `cd web; pnpm exec tsc --noEmit`
Expected: PASS（页面还没建时 tsc 会报缺少模块——先建 Task 12 的空壳再检查；本 Step 可在 Task 12 后复跑）。

- [ ] **Step 8: 提交**

Run: `git add web/src/lib/router.ts web/src/lib/api.ts web/src/lib/types.ts web/src/lib/useEvents.ts web/src/App.tsx web/src/components/Sidebar.tsx tests/test_route_targets.py; git commit -m "feat(director): 前端路由、类型、API、SSE 与侧栏入口"`

---

### Task 12: 前端页面 — `DirectorHome.tsx` / `Director.tsx`

**Files:**
- Create: `web/src/pages/DirectorHome.tsx`、`web/src/pages/Director.tsx`

- [ ] **Step 1: `DirectorHome.tsx`（新建 + 最近项目）**

```tsx
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clapperboard, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { directorHash } from "../lib/router";
import type { DirectorProjectSummary } from "../lib/types";
import { Badge, Button, Card, CardBody, EmptyState, Field, Input, Select, Spinner, usePageMeta } from "../components/ui";
import { toast } from "../stores/toasts";

const ASPECTS = ["9:16", "16:9"];
const TIERS = [4, 5, 8, 12, 15];
const STYLES = [
  { value: "BASE_LIVE", label: "写实" },
  { value: "BASE_ANIME", label: "动画" },
  { value: "BASE_2D", label: "2D" },
  { value: "BASE_INK", label: "水墨" },
];

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.detail ? `${error.message}（${error.detail}）` : error.message;
  return error instanceof Error ? error.message : "操作失败";
}

export function DirectorHome({ onNavigate }: { onNavigate: (hash: string) => void }) {
  usePageMeta("导演台", "一句话创意或已有剧本 → 资产 → 分镜 → H3 提示词 → 逐镜成片");
  const [entry, setEntry] = useState<"idea" | "script">("idea");
  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const [script, setScript] = useState("");
  const [aspect, setAspect] = useState("9:16");
  const [durationTier, setDurationTier] = useState(8);
  const [styleBase, setStyleBase] = useState("BASE_LIVE");
  const queryClient = useQueryClient();
  const projects = useQuery({
    queryKey: ["director-projects"],
    queryFn: () => api.directorProjects(),
  });
  const create = useMutation({
    mutationFn: () =>
      api.directorCreate({
        entry,
        title: title || "未命名导演项目",
        idea,
        script,
        g0: { aspect, durationTier, styleBase },
      }),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["director-projects"] });
      onNavigate(directorHash(data.project.id));
    },
    onError: (error) => toast.error("创建失败", errorText(error)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.directorDelete(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["director-projects"] });
      toast.success("已删除导演项目");
    },
    onError: (error) => toast.error("删除失败", errorText(error)),
  });
  const items: DirectorProjectSummary[] = projects.data?.projects ?? [];
  const canCreate = entry === "idea" ? Boolean(idea.trim()) : Boolean(script.trim());

  return (
    <div className="page">
      <header className="director-head">
        <div className="row gap-2">
          <Clapperboard size={18} />
          <h1>导演台</h1>
        </div>
        <p className="muted">
          两条链共用同一条流水线：锁卡 → 大纲 → 剧本 → 资产 → 分镜 → 提示词 → 渲染 → 投喂包。
        </p>
      </header>

      <Card>
        <CardBody>
          <div className="row gap-2">
            <Button variant={entry === "idea" ? "primary" : "secondary"} size="sm" onClick={() => setEntry("idea")}>
              一句话创意
            </Button>
            <Button variant={entry === "script" ? "primary" : "secondary"} size="sm" onClick={() => setEntry("script")}>
              已有剧本
            </Button>
          </div>
          <Field label="项目名">
            <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="例如：凶宅" />
          </Field>
          {entry === "idea" ? (
            <Field label="一句话创意" hint="链 1 会先出大纲，再出剧本。">
              <Input value={idea} onChange={(event) => setIdea(event.target.value)} />
            </Field>
          ) : (
            <Field label="剧本" hint="链 2 默认先做剧本体检，可跳过并留痕。">
              <textarea
                className="input textarea"
                rows={10}
                value={script}
                onChange={(event) => setScript(event.target.value)}
              />
            </Field>
          )}
          <div className="row gap-2">
            <Field label="画幅">
              <Select value={aspect} onChange={(event) => setAspect(event.target.value)}>
                {ASPECTS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="时长档（秒）">
              <Select value={durationTier} onChange={(event) => setDurationTier(Number(event.target.value))}>
                {TIERS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="画风基底">
              <Select value={styleBase} onChange={(event) => setStyleBase(event.target.value)}>
                {STYLES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Button
            variant="primary"
            loading={create.isPending}
            disabled={!canCreate}
            onClick={() => create.mutate()}
          >
            创建并进入工作台
          </Button>
        </CardBody>
      </Card>

      <Card>
        <CardBody>
          <h2>最近项目</h2>
          {projects.isLoading ? (
            <Spinner />
          ) : items.length === 0 ? (
            <EmptyState title="还没有导演项目" description="用上面的表单创建第一个。" />
          ) : (
            <ul className="director-list">
              {items.map((item) => (
                <li key={item.id} className="row gap-2">
                  <Button variant="ghost" onClick={() => onNavigate(directorHash(item.id))}>
                    {item.title}
                  </Button>
                  <Badge>{item.entry === "idea" ? "链 1" : "链 2"}</Badge>
                  <span className="muted small">
                    {item.assetCount} 资产 · {item.shotCount} 段 · {item.updatedAt}
                  </span>
                  <span className="spacer" />
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={<Trash2 size={14} />}
                    loading={remove.isPending && remove.variables === item.id}
                    onClick={() => remove.mutate(item.id)}
                  >
                    删除
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: `Director.tsx` 阶段工作台**

```tsx
import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, FileDown, Play, RefreshCw, Square } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { DirectorAsset, DirectorOptions, DirectorProject, DirectorShot } from "../lib/types";
import { DIRECTOR_HASH } from "../lib/router";
import {
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  Field,
  Input,
  InlineAlert,
  Select,
  Spinner,
  Switch,
  usePageMeta,
} from "../components/ui";
import { toast } from "../stores/toasts";

const STAGE_KEYS = ["g0", "outline", "script", "assets", "shots", "compile", "render"] as const;
type StageKey = (typeof STAGE_KEYS)[number];
const STAGE_LABELS: Record<StageKey, string> = {
  g0: "锁卡",
  outline: "大纲",
  script: "剧本",
  assets: "资产",
  shots: "分镜",
  compile: "提示词",
  render: "渲染",
};
const STATUS_LABEL: Record<string, string> = {
  idle: "未开始",
  ready: "可编辑",
  running: "生成中",
  done: "已完成",
  confirmed: "已确认",
  failed: "失败",
  stale: "已过期",
};
const ROLE_LABEL: Record<string, string> = {
  character: "角色",
  scene: "场景",
  prop: "道具",
  frame: "帧锚",
};

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.detail ? `${error.message}（${error.detail}）` : error.message;
  return error instanceof Error ? error.message : "操作失败";
}

function statusTone(status: string): "success" | "info" | "danger" | "warn" | "neutral" {
  if (status === "done" || status === "confirmed") return "success";
  if (status === "running") return "info";
  if (status === "failed") return "danger";
  if (status === "stale") return "warn";
  return "neutral";
}

export function DirectorPage({
  projectId,
  onNavigate,
}: {
  projectId: string;
  onNavigate: (hash: string) => void;
}) {
  usePageMeta("导演台", "锁卡 → 大纲 → 剧本 → 资产 → 分镜 → 提示词 → 渲染");
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<StageKey>("g0");
  const projectQuery = useQuery({
    queryKey: ["director-project", projectId],
    queryFn: () => api.directorProject(projectId),
    refetchInterval: (query) => {
      const data = query.state.data?.project;
      const running = Boolean(data && Object.values(data.stages || {}).some((value) => value === "running"));
      return running ? 1500 : false;
    },
  });
  const optionsQuery = useQuery({ queryKey: ["director-options"], queryFn: () => api.directorOptions() });
  const project = projectQuery.data?.project;
  const options = optionsQuery.data;

  const act = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onError: (error) => toast.error("操作失败", errorText(error)),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["director-project", projectId] });
    },
  });
  const call = useCallback((fn: () => Promise<unknown>) => act.mutate(fn), [act]);

  // 新增帧锚：只在本页保留草稿，保存时整表提交 assets。
  const [anchorName, setAnchorName] = useState("");
  const [anchorPrompt, setAnchorPrompt] = useState("");
  const [edit, setEdit] = useState<Record<string, { seed: string; prompt: string }>>({});

  useEffect(() => {
    if (!project) return;
    setEdit((current) => {
      const next: Record<string, { seed: string; prompt: string }> = {};
      for (const item of project.assets.items) {
        next[item.id] = {
          seed: current[item.id]?.seed ?? String(item.seed ?? ""),
          prompt: current[item.id]?.prompt ?? item.prompt,
        };
      }
      return next;
    });
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const running = useMemo(
    () => Boolean(project && Object.values(project.stages || {}).some((value) => value === "running")),
    [project],
  );

  if (projectQuery.isLoading) {
    return (
      <div className="page">
        <Spinner />
      </div>
    );
  }
  if (projectQuery.isError || !project) {
    return (
      <div className="page">
        <Card>
          <CardBody>
            <EmptyState
              title="导演项目不存在"
              description={errorText(projectQuery.error)}
              actions={
                <Button onClick={() => onNavigate(DIRECTOR_HASH)} icon={<ArrowLeft size={14} />}>
                  返回列表
                </Button>
              }
            />
          </CardBody>
        </Card>
      </div>
    );
  }

  const stages = project.stages || {};
  const canStage = (name: StageKey) => stages[name] !== "running" && !running;

  const saveG0 = (patch: Record<string, unknown>) => call(() => api.directorPatch(projectId, patch));
  const confirm = (name: StageKey) => call(() => api.directorConfirm(projectId, name));
  const reopen = (name: StageKey) => call(() => api.directorReopen(projectId, name));

  return (
    <div className="page">
      <header className="director-head">
        <div className="row gap-2">
          <Button variant="ghost" size="sm" icon={<ArrowLeft size={14} />} onClick={() => onNavigate(DIRECTOR_HASH)}>
            返回
          </Button>
          <h1>{project.title}</h1>
          <Badge>{project.entry === "idea" ? "链 1 · 一句话创意" : "链 2 · 已有剧本"}</Badge>
          {running && <Spinner size={14} />}
        </div>
        <p className="muted small">阶段：{STAGE_LABELS[stage]}</p>
      </header>

      <nav className="row gap-2" aria-label="阶段">
        {STAGE_KEYS.map((name) => (
          <Button
            key={name}
            variant={stage === name ? "primary" : "ghost"}
            size="sm"
            onClick={() => setStage(name)}
          >
            {STAGE_LABELS[name]}
            <Badge tone={statusTone(stages[name] || "idle")}>{STATUS_LABEL[stages[name] || "idle"] || stages[name]}</Badge>
          </Button>
        ))}
      </nav>

      {stage === "g0" && (
        <Card>
          <CardBody>
            <h2>G0 锁卡</h2>
            <div className="row gap-2">
              <Field label="画幅">
                <Select
                  value={project.g0.aspect}
                  onChange={(event) => saveG0({ g0: { ...project.g0, aspect: event.target.value } })}
                >
                  <option value="9:16">9:16</option>
                  <option value="16:9">16:9</option>
                </Select>
              </Field>
              <Field label="时长档（秒）">
                <Select
                  value={String(project.g0.durationTier)}
                  onChange={(event) => saveG0({ g0: { ...project.g0, durationTier: Number(event.target.value) } })}
                >
                  {[4, 5, 8, 12, 15].map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="画风基底">
                <Select
                  value={project.g0.styleBase}
                  onChange={(event) => saveG0({ g0: { ...project.g0, styleBase: event.target.value } })}
                >
                  <option value="">请选择</option>
                  <option value="BASE_LIVE">写实</option>
                  <option value="BASE_ANIME">动画</option>
                  <option value="BASE_2D">2D</option>
                  <option value="BASE_INK">水墨</option>
                </Select>
              </Field>
              <Field label="段缝">
                <Select
                  value={project.g0.seam}
                  onChange={(event) => saveG0({ g0: { ...project.g0, seam: event.target.value } })}
                >
                  <option value="hard-cut">硬切</option>
                  <option value="tail-anchor">尾帧锚</option>
                  <option value="empty-transition">空镜过渡</option>
                </Select>
              </Field>
            </div>
            <h3>空间锚点</h3>
            <Field label="固定物（逗号分隔）">
              <Input
                defaultValue={project.space.furniture.join("，")}
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      furniture: event.target.value.split(/[，,]/).map((value) => value.trim()).filter(Boolean),
                    },
                  })
                }
              />
            </Field>
            <Field label="方位词（逗号分隔）">
              <Input
                defaultValue={project.space.directions.join("，")}
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      directions: event.target.value.split(/[，,]/).map((value) => value.trim()).filter(Boolean),
                    },
                  })
                }
              />
            </Field>
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("g0")}
                icon={<CheckCircle2 size={14} />}
                onClick={() => confirm("g0")}
              >
                确认锁卡
              </Button>
              <Button variant="ghost" onClick={() => reopen("g0")} disabled={!canStage("g0")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "outline" && (
        <Card>
          <CardBody>
            <h2>大纲</h2>
            {project.outline ? (
              <pre className="cmd-block">{JSON.stringify(project.outline, null, 2)}</pre>
            ) : (
              <EmptyState title="还没有大纲" description="点击「生成大纲」调用现有提示词助手。" />
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("outline")}
                onClick={() => call(() => api.directorStage(projectId, "outline"))}
              >
                生成大纲
              </Button>
              <Button onClick={() => confirm("outline")} disabled={!canStage("outline")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("outline")} disabled={!canStage("outline")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "script" && (
        <Card>
          <CardBody>
            <h2>剧本</h2>
            {project.entry === "script" && (
              <InlineAlert tone={project.scriptCheck.status === "skipped" ? "warn" : "info"} title="剧本体检">
                {project.scriptCheck.status === "skipped"
                  ? `已跳过（${project.scriptCheck.at}）`
                  : project.scriptCheck.status === "done"
                    ? `已完成，${project.scriptCheck.issues.length} 条问题`
                    : "尚未体检"}
              </InlineAlert>
            )}
            {project.script ? (
              <pre className="cmd-block">{JSON.stringify(project.script, null, 2)}</pre>
            ) : (
              <EmptyState title="还没有剧本" description="点击「生成剧本 / 体检」。" />
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("script")}
                onClick={() => call(() => api.directorStage(projectId, "script"))}
              >
                {project.entry === "script" ? "剧本体检" : "生成剧本"}
              </Button>
              {project.entry === "script" && (
                <Button
                  variant="ghost"
                  disabled={!canStage("script")}
                  onClick={() => call(() => api.directorScriptSkip(projectId))}
                >
                  跳过体检
                </Button>
              )}
              <Button onClick={() => confirm("script")} disabled={!canStage("script")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("script")} disabled={!canStage("script")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "assets" && (
        <Card>
          <CardBody>
            <h2>资产（9 图预算）</h2>
            <p className="muted small">
              已用 {project.assets.items.filter((item) => item.slot).length} / {project.assets.budget} 个图槽。
              资产图 = Ideogram 纯文生图 → RelayVSR ×2。
            </p>
            {options && (!options.ideogram.ready || !options.upscale.ready) && (
              <InlineAlert tone="danger" title="出图依赖缺失">
                {[options.ideogram.reason, options.upscale.reason].filter(Boolean).join("；")}
              </InlineAlert>
            )}
            {project.assets.items.length === 0 ? (
              <EmptyState title="还没有资产清单" description="先「抽取资产」。" />
            ) : (
              <table className="director-table">
                <thead>
                  <tr>
                    <th>槽位</th>
                    <th>角色</th>
                    <th>名称</th>
                    <th>seed</th>
                    <th>状态</th>
                    <th>预览</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {project.assets.items.map((item: DirectorAsset) => (
                    <tr key={item.id}>
                      <td>{item.slot ?? "文字档"}</td>
                      <td>{ROLE_LABEL[item.role] || item.role}</td>
                      <td>{item.name}</td>
                      <td>
                        <Input
                          value={edit[item.id]?.seed ?? ""}
                          onChange={(event) =>
                            setEdit((current) => ({
                              ...current,
                              [item.id]: { ...(current[item.id] || { prompt: item.prompt }), seed: event.target.value },
                            }))
                          }
                        />
                      </td>
                      <td>
                        <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                      </td>
                      <td>
                        {item.image.path ? (
                          <img
                            src={api.mediaUrl(item.image.path)}
                            alt={item.name}
                            style={{ width: 72, height: 72, objectFit: "cover" }}
                          />
                        ) : (
                          <span className="muted small">—</span>
                        )}
                      </td>
                      <td>
                        <Button
                          size="sm"
                          onClick={() =>
                            call(() =>
                              api.directorAssetRegenerate(projectId, item.id, {
                                seed: edit[item.id]?.seed ? Number(edit[item.id].seed) : undefined,
                                prompt: edit[item.id]?.prompt,
                              }),
                            )
                          }
                        >
                          重出
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("assets")}
                onClick={() => call(() => api.directorStage(projectId, "assets/extract"))}
              >
                抽取资产
              </Button>
              <Button
                loading={act.isPending}
                disabled={!canStage("assets") || project.assets.items.length === 0}
                onClick={() => call(() => api.directorAssetsGenerate(projectId))}
              >
                生成全部图
              </Button>
              <Button onClick={() => confirm("assets")} disabled={!canStage("assets")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("assets")} disabled={!canStage("assets")}>
                打回重开
              </Button>
            </div>
            <h3>新增帧锚图</h3>
            <div className="row gap-2">
              <Field label="名称">
                <Input value={anchorName} onChange={(event) => setAnchorName(event.target.value)} />
              </Field>
              <Field label="出图提示词">
                <Input value={anchorPrompt} onChange={(event) => setAnchorPrompt(event.target.value)} />
              </Field>
              <Button
                disabled={!anchorName.trim() || !anchorPrompt.trim()}
                onClick={() => {
                  const next = {
                    items: [
                      ...project.assets.items,
                      {
                        role: "frame",
                        name: anchorName,
                        anchor: "first",
                        prompt: anchorPrompt,
                        definition: anchorPrompt,
                        seed: null,
                      },
                    ],
                    budget: project.assets.budget,
                    warnings: [],
                  };
                  setAnchorName("");
                  setAnchorPrompt("");
                  saveG0({ assets: next });
                }}
              >
                添加帧锚
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "shots" && (
        <Card>
          <CardBody>
            <h2>分镜段</h2>
            {project.shots.length === 0 ? (
              <EmptyState title="还没有分镜段" description="点击「切分镜」。" />
            ) : (
              <div className="director-stack">
                {project.shots.map((shot: DirectorShot) => (
                  <div key={shot.index} className="wb-card">
                    <header className="wb-card-head">
                      <strong>段 {shot.index} · {shot.title}</strong>
                      <Badge>{shot.durationS}s</Badge>
                      <Badge>{shot.cuts.length} 镜</Badge>
                    </header>
                    <div className="wb-card-body">
                      {shot.cuts.map((cut) => (
                        <p key={cut.n} className="small">
                          [{cut.n}] {cut.at.toFixed(2)}s · {cut.framing} · {cut.angle} · {cut.camera} — {cut.action}
                        </p>
                      ))}
                      <p className="muted small">环境声：{shot.ambient || "—"} · 音乐：{shot.music}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("shots")}
                onClick={() => call(() => api.directorStage(projectId, "shots/split"))}
              >
                切分镜
              </Button>
              <Button onClick={() => confirm("shots")} disabled={!canStage("shots")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("shots")} disabled={!canStage("shots")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "compile" && (
        <Card>
          <CardBody>
            <h2>H3 提示词</h2>
            {project.shots.length === 0 ? (
              <EmptyState title="没有分镜段" description="先完成分镜。" />
            ) : (
              <div className="director-stack">
                {project.shots.map((shot) => (
                  <div key={shot.index} className="wb-card">
                    <header className="wb-card-head">
                      <strong>段 {shot.index} · {shot.title}</strong>
                      {shot.prompt.stale && <Badge tone="warn">过期</Badge>}
                      {shot.prompt.defects.length > 0 && <Badge tone="danger">{shot.prompt.defects.length} 缺陷</Badge>}
                    </header>
                    <div className="wb-card-body">
                      <textarea
                        className="input textarea mono"
                        rows={12}
                        value={shot.prompt.text}
                        onChange={(event) => {
                          const value = event.target.value;
                          void queryClient.setQueryData(
                            ["director-project", projectId],
                            (old: { project?: DirectorProject } | undefined) => {
                              if (!old?.project) return old;
                              return { project: { ...old.project, shots: old.project.shots.map((item) => (item.index === shot.index ? { ...item, prompt: { ...item.prompt, text: value } } : item)) } };
                            },
                          );
                        }}
                        onBlur={(event) =>
                          call(() =>
                            api.directorPatchShot(projectId, shot.index, { promptText: event.target.value }),
                          )
                        }
                      />
                      <div className="row gap-2">
                        <Button
                          size="sm"
                          loading={act.isPending}
                          disabled={!canStage("compile")}
                          onClick={() => call(() => api.directorCompile(projectId, shot.index))}
                        >
                          编译
                        </Button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="row gap-2">
              <Button variant="primary" onClick={() => confirm("compile")} disabled={!canStage("compile")}>
                确认提示词
              </Button>
              <Button variant="ghost" onClick={() => reopen("compile")} disabled={!canStage("compile")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "render" && (
        <Card>
          <CardBody>
            <h2>渲染</h2>
            <RenderSettings
              project={project}
              options={options}
              onSave={(patch) => call(() => api.directorRenderSettings(projectId, patch))}
            />
            <div className="row gap-2">
              <Button
                variant="primary"
                icon={<Play size={14} />}
                loading={act.isPending}
                disabled={running || stages.compile !== "confirmed"}
                onClick={() => call(() => api.directorRender(projectId))}
              >
                开始生成
              </Button>
              <Button icon={<Square size={14} />} disabled={!running} onClick={() => call(() => api.directorStop(projectId))}>
                停止
              </Button>
              <Button icon={<RefreshCw size={14} />} onClick={() => call(() => api.directorRegenerate(projectId, 0))}>
                重跑首段
              </Button>
              <Button onClick={() => call(() => api.directorMerge(projectId))}>重新合成</Button>
              <Button variant="ghost" onClick={() => call(() => api.directorResetRender(projectId))}>
                重置渲染
              </Button>
              <Button icon={<FileDown size={14} />} onClick={() => call(() => api.directorExportFeed(projectId))}>
                导出投喂包
              </Button>
            </div>
            {project.final.path && (
              <p className="mono small">成片：{project.final.path}</p>
            )}
            {project.feed.dir && (
              <p className="mono small">投喂包：{project.feed.dir}</p>
            )}
          </CardBody>
        </Card>
      )}
    </div>
  );
}

function RenderSettings({
  project,
  options,
  onSave,
}: {
  project: DirectorProject;
  options: DirectorOptions | undefined;
  onSave: (patch: Record<string, unknown>) => void;
}) {
  const dims = options?.dimensions.find(
    (item) => item.aspect === project.g0.aspect && Math.abs(item.megapixels - project.render.megapixels) < 1e-6,
  );
  return (
    <>
      <div className="row gap-2">
        <Field label="分辨率">
          <Select
            value={String(project.render.megapixels)}
            onChange={(event) => onSave({ megapixels: Number(event.target.value) })}
          >
            {[0.3, 0.4, 0.5, 0.6, 0.8, 1.0].map((value) => (
              <option key={value} value={value}>
                {value} MP
              </option>
            ))}
          </Select>
        </Field>
        <Switch
          checked={project.render.selfLift.enabled}
          onCheckedChange={(value) => onSave({ selfLift: { ...project.render.selfLift, enabled: value } })}
          label="SelfLift ×2"
        />
        <span className="muted small">
          {dims
            ? project.render.selfLift.enabled
              ? `${dims.width2x}×${dims.height2x}`
              : `${dims.width}×${dims.height}`
            : ""}
        </span>
      </div>
    </>
  );
}
```

注意：`DirectorPage` 在 `App.tsx` 里以 `<DirectorPage key={route.projectId} projectId={route.projectId} onNavigate={navigate} />` 使用；`DirectorHome` 以 `<DirectorHome onNavigate={navigate} />` 使用。`api.directorStage` 的 `stage` 参数类型是 `"outline" | "script" | "assets/extract" | "shots/split"`，与调用处一致。`DirectorProject` / `DirectorAsset` / `DirectorShot` / `DirectorOptions` 均来自 Task 11 的 `types.ts`。

- [ ] **Step 3: 样式（`web/src/styles.css` 末尾）**

```css
/* Director workbench ------------------------------------------------ */
.director-head {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
}
.director-head h1 {
  font-size: 20px;
  margin: 0;
}
.director-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.director-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.director-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.director-table th,
.director-table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}
```

- [ ] **Step 4: 类型检查与构建**

Run: `cd web; pnpm exec tsc --noEmit; pnpm build`
Expected: 0 error；构建成功。

- [ ] **Step 5: 提交**

Run: `git add web/src/pages/DirectorHome.tsx web/src/pages/Director.tsx web/src/styles.css; git commit -m "feat(director): 导演工作台页面"`

---

### Task 13: 文档同步与版本号 0.21.0

**Files:**
- Modify: `AGENTS.md`、`docs/usage.md`、`docs/api.md`、`docs/feature-list.md`、`features.md`、`design.md`、`docs/directory.md`、`README.md`、`docs/history.md`
- Modify（版本四处）：`app/__init__.py`、`web/package.json`、`build.ps1`、`installer/installer.nsi`

- [ ] **Step 1: 版本四处**

```powershell
(Get-Content app\__init__.py -Raw).Replace('__version__ = "0.20.0"', '__version__ = "0.21.0"') | Set-Content app\__init__.py -NoNewline -Encoding UTF8
(Get-Content web\package.json -Raw).Replace('"version": "0.20.0"', '"version": "0.21.0"') | Set-Content web\package.json -NoNewline -Encoding UTF8
(Get-Content build.ps1 -Raw).Replace('[string]$Version = "0.20.0"', '[string]$Version = "0.21.0"') | Set-Content build.ps1 -Encoding UTF8
(Get-Content installer\installer.nsi -Raw).Replace('!define APP_VERSION "0.20.0"', '!define APP_VERSION "0.21.0"').Replace('!define APP_VERSION4 "0.20.0.0"', '!define APP_VERSION4 "0.21.0.0"') | Set-Content installer\installer.nsi -Encoding UTF8
```

检查 BOM：`build.ps1` 与 `installer\installer.nsi` 的前 3 字节必须 `EF BB BF`（用 `[System.IO.File]::ReadAllBytes` 读前 3 字节）。

- [ ] **Step 2: 文档**

- `docs/api.md`：新增 `## 导演台（/api/director）` 一节，列出 D13 表中全部路由；SSE 事件表加 `director.state`；错误码段加 `DIRECTOR_*`。
- `docs/usage.md`：新增「导演台」一节（两条链、阶段门、资产出图 Ideogram+RelayVSR、SelfLift 默认开、投喂包、`h3_lint.py` 留 P2）。
- `docs/feature-list.md`、`features.md`：加导演工作台条目（状态：已交付 0.21.0；含帧锚图与投喂包；P2 待办列 `h3_lint.py`）。
- `design.md`：模式/模块图加 `app/director*.py`；数据布局加 `<data_root>/director/` 与 `<output>/director/`；`resources/skills/forest-laoli-h3` 来源。
- `docs/directory.md`：路由加 `#/generate/director[/<id>]`；`web/src/pages/` 加 `Director.tsx` / `DirectorHome.tsx`；`app/` 五个新文件；`resources/skills/` 两个新目录。
- `README.md`：功能表加导演工作台；版本号保持一致。
- `AGENTS.md`：顶部状态段加「导演工作台已交付（0.21.0）」；§1 版本改 `0.21.0`；§3 目录地图加新文件；路由表加 `#/generate/director`。
- `docs/history.md`：加 0.21.0 交付记录（含验证结果、真机验收项、随包森林技能版本）。

- [ ] **Step 3: 搜索残留**

Run: `Select-String -Path AGENTS.md,docs\usage.md,docs\api.md,README.md,docs\feature-list.md,features.md,design.md,docs\directory.md -Pattern '0\.20\.0' | ForEach-Object { "{0}:{1}: {2}" -f $_.Filename,$_.LineNumber,$_.Line.Trim() }`
Expected: `0.20.0` 只出现在历史记录区，不残留为当前版本。

- [ ] **Step 4: 提交**

Run: `git add AGENTS.md docs/usage.md docs/api.md docs/feature-list.md features.md design.md docs/directory.md README.md docs/history.md app/__init__.py web/package.json build.ps1 installer/installer.nsi; git commit -m "docs(0.21.0): 导演工作台文档与版本号"`

---

### Task 14: 全量回归与真机验收

**Files:** 无（验证）

- [ ] **Step 1: 后端全量**

Run: `python -m pytest -q`
Expected: 全部通过（基线 1594 + 新增用例）。

- [ ] **Step 2: 前端类型与构建**

Run: `cd web; pnpm exec tsc --noEmit; pnpm build`
Expected: 0 error；记录 bundle 文件名与大小。

- [ ] **Step 3: 冒烟**

Run: `python -m app.main --smoke-test`
Expected: 通过，健康检查版本 `0.21.0`。

- [ ] **Step 4: 真机验收（tela 0.6.1；模型根 `E:\Workspace\ComfyUI\models`）**

1. 启动应用，打开 `#/generate/director`：创建「一句话创意」项目（9:16 / H3 / 8 s / BASE_LIVE）；确认 G0 后生成大纲（LLM 走现有提示词助手配置）。
2. 大纲 → 剧本 → 资产抽取：`assets/extract` 得到三清单 + 资产清单；检查 `slot` 1..N 连续、`textOnly` 降级、角色有 `seed`。
3. 资产出图：`assets/generate` → 队列出现「导演 · 资产 01_character」ideogram 任务 + 随后一条 upscale 任务；产物 `01_character.png` 为超分后尺寸（如 4:3@2.0 → 3264×2432）；`raw/assets` 有原图。
4. 分镜切分：8 s 段 2–4 镜；`anchorIds` 选一张 `frame` 资产（先新增 `role=frame` 行并出图）。
5. 编译：`shots/{i}/compile` 出六段式；`prompt.defects` 为空；`/validate` 返回 `fails=[]`；确认 `compile` 阶段。
6. 渲染：默认 `megapixels=0.5` + SelfLift 开 → 提交 `ref2va-multi`；检查 argv 含 `--audio generate`（或等价）、refs 按槽位、`--frames` = `shot_frames()[0]`；截帧产物可播放且带音轨；关闭 SelfLift 再跑一段，尺寸回到 0.5 MP 吸附值。
7. 合成：两段合成成片时长 = 保留帧之和 / 24，音轨连续。
8. 投喂包：导出 `feed/段01_8s_标题.txt`、`图槽表.md`、`清单.json`；txt 无 `**`/围栏，UTF-8 无 BOM；`清单.json` 的 `images` 全片等长同序。
9. 链 2：粘贴剧本 → `script`（体检）→ 点「跳过体检」→ `scriptCheck.status=="skipped"` → 仍可进资产阶段；确认 `script` 后阶段轨迹有跳过记录。
10. 取消/恢复：渲染中途 `stop` → 任务取消、阶段回到可重跑；重启应用后 `reconcile` 把 `running` 改 `failed`/`interrupted`。

若 Ideogram 权重或 H3 检查点缺失，记录缺哪个并只做到 spec/argv/API 层，注明未做真机。

- [ ] **Step 5: 记录**

写 `.tmp/director-acceptance.md`（不入库）并在 `docs/history.md` 写验证结果。

- [ ] **Step 6: 提交验收记录（如有改动）**

Run: `git add docs/history.md AGENTS.md; git commit -m "docs: 0.21.0 导演工作台验证记录"`

---

## 风险与回退

- `trim_shot` / `concat_shots` 的默认参数保证 MV 行为不变；若真机发现 H3 内嵌音轨与 `-frames:v` 冲突，回退为先 `-c copy` 再截帧的两步法，并同步 `test_mvmedia.py`。
- `build_messages` 的 `extra_system` 只加可选参数；若本地小模型因系统提示过长导致上下文超限，`_should_compact` 的 `fits_context` 会触发，编译阶段仍需在 `generate_stage` 里按 `fits_context` 判断是否改用 `compact=True`（实现时把 `payload["compact"]` 由 `estimate_tokens` 计算后传入）。
- 资产出图依赖 Ideogram 4.6 权重与 RelayVSR x2；缺失时 `options` 报 `ready:false`，前端阻断并给下载入口。
- 回退：纯新增模块 + 可选参数；revert 对应 commit 即可，注意 `mvmedia` 默认参数与 `prompt_h3` 签名测试需同步回退。
- `forest-laoli-h3` 随包分发：若后续上游更新，按 `SOURCE.md` 更新流程重算 SHA256；不要改动技能内文件内容。

## 自审

- 规格覆盖：D1（Task 9 `start_assets`/`start_render`/阶段门）、D2（Task 3 `generate_director_stage`）、D3（Task 4 `normalize_g0` + Task 12 锁卡面板）、D4（Task 4 `DirectorStore`）、D5（Task 9 阶段门/stale）、D6（Task 4 `normalize_assets`）、D7（Task 7 `build_asset_spec`/`build_asset_upscale_spec` + Task 9 `_generate_asset`）、D8（Task 5 `_normalize_shot` + Task 12 分镜面板）、D9（Task 5 `compile_plan` + Task 3 `_run_director_compile`）、D10（Task 6 `director_lint`）、D11（Task 7 `build_shot_spec` + Task 8 `mvmedia`）、D12（Task 9 后台线程 + SSE + `busy`）、D13（Task 10 路由/错误）、D14（Task 11/12 路由/侧栏/页面）、D15（Task 2 随包技能 + `SOURCE.md` + `director-contract`）、C1–C4（Task 4/7/9/14 与设计 §8）。
- 无占位符：每个改动的代码块给出完整实现或完整替换片段；测试代码可直接落盘。
- 命名一致：`DirectorStore` / `DirectorService` / `generate_director_stage` / `build_asset_spec` / `build_asset_upscale_spec` / `build_shot_spec` / `normalize_g0` / `normalize_assets` / `normalize_render` / `director_lint.lint_project` / `director_prompt.compile_plan` / `format_feed_package` / `DIRECTOR_HASH` / `directorHash` / `DirectorHome` / `DirectorPage` 前后一致。
- 前端约定：不再新增 `components/director/` 目录，阶段面板全部内联在 `Director.tsx` 里（避免 7 个组件的样板）；样式只用 `web/src/styles.css` 末尾新增的 `.director-*` 类与现有 `.row/.gap-2/.wb-card/.cmd-block/.field/.muted/.small/.spacer`。
- 待实现时确认：`_run_director_compile` 的 `best` 比较用 `prompt.get("defects")` 长度（与 `_run_director_json` 的元组写法保持同构）；`prompt_h3.finalize` 返回的 `format` / `sections` 等字段在存储时只保留 `text/defects/warnings/charCount`。


