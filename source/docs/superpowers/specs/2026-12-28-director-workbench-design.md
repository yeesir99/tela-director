# 全链路短剧 / 漫剧导演工作台设计

> 状态：设计稿（2026-12-28 已按六项确认调整），待落实现计划。日期：2026-12-28。基线：Tela Desktop `0.20.0`。
> 范围：在现有提示词助手之上新增轻量 Agent 层与「导演工作台」，串起「无剧本 / 有剧本」两条链 → 资产 → 分镜 → H3 提示词 → 逐镜渲染 → 合成 → 投喂包。本次只落设计文档，不改代码。
> 参考：`forest-laoli-h3` v3.3.1（上游 `lixiaoxiao9888-create/forest-laoli-h3`，**MIT**，commit `b7618696e8fa699585842a0aeead87c64207fdaa`，随应用分发）；上游 `manju-laoli-skill` V9.0.0（MIT，仅作产品形态参考，不用于 H3 提示词语法）；tela `0.6.1` 的 `ideogram` 与 `--upscaler` 契约；应用内既有 `PromptService` / `prompt_h3` / MV 工作台 / `upscale` 模式。

## 摘要

- 新增「导演工作台」：**两条入口链共用同一条阶段流水线**。链 1（无剧本）= 一句话创意 → 大纲 → 剧本 → 资产 → 分镜 → H3 提示词 → 逐镜渲染 → 合成；链 2（有剧本）= 用户剧本 → 剧本体检 → 资产 → 分镜 → H3 提示词 → 逐镜渲染 → 合成。两条链在「资产」阶段合流，之后完全一致。
- 所谓「轻量 Agent」**不是自主规划的通用 Agent**，而是**阶段状态机 + LLM 调用 + 校验/修复循环 + 人工阶段门**：每个阶段有固定输入输出、可编辑产物、通过/打回判据，下游只能在上游 `confirmed` 后启动。模型配置**完全复用现有提示词助手**（云端 / 本地 llama.cpp 二选一），不新增模型设置项。
- 资产出图走**应用自己的 `ideogram` 模式**（纯文生图、0 张参考图），每张资产出图后**自动入队一次 `upscale` 任务**（RelayVSR ×2 + 对应 x2 VAE），产物落 `<output>/director/<id>/assets/`。角色三视图 `4:3 @ 2.0 MP`（1632×1216 → ×2 后 3264×2432），场景跟成片画幅 `@ 2.0 MP`（9:16 → 1056×1888 → 2112×3776），道具 `1:1 @ 1.0 MP`（992×992 → 1984×1984）。
- H3 编译**复用 `app/prompt_h3.py`**：Ref2VA 六段式、`finalize()` 归一化与修复循环、`validate_prompt()`；导演层只追加导演约束（空间锚点 / 站位 / 越轴 / 氛围六件套 / 词根清洗），不重写官方字段契约。正文强制英文（`output_language="en"`），台词原文留在 `<d>` 里。
- 每段（一次 H3 生成，4–15 s）的参考图列表**全片固定**：按图槽 1..N 顺序挂全部资产图，`MAX_SHOT_REFS=16` 足够（H3 语义上限是 9 张图，应用按 9 张卡死）。
- 逐镜渲染**仿 MV**：`build_minimal_spec("ref2va-multi")` 生成默认 spec，再覆写 refs / prompt / frames / aspect / megapixels；`runner.submit` → 轮询 → 截帧 → 合成。`app/mvmedia.py` 需扩两处：`trim_shot` 支持无独立音频段（保留内嵌音轨）、`concat_shots` 支持保留音轨（MV 的 `-an` 不能复用）。
- 机检先落**阻断子集**（`app/director_lint.py`，字段/时长/语言/标签/词数/画幅/密度），完整 H1–H42 由 `forest-laoli-h3` 的 `h3_lint.py` 负责（**P2 接入**，应用用 `util.run_capture` 调 `--json`）。
- **技能分发**：`forest-laoli-h3` 上游仓库是 **MIT**（`LICENSE` 在仓库根目录）。**最新版随应用分发**：`resources/skills/forest-laoli-h3/` 整包带上 `SKILL.md` / `CHANGELOG.md` / `references/` / `scripts/h3_lint.py` / `scripts/tests/`，并把仓库根的 `LICENSE`（与 `README.md`）一并放进技能目录；`SOURCE.md` 记录版本 `v3.3.1`、commit `b7618696e8fa699585842a0aeead87c64207fdaa`、逐文件 SHA256 与更新流程（仿 `h3-prompt-writing/SOURCE.md`）。设置 `director.skillDir` 可覆盖为用户自选副本。
- 版本：应用 `0.20.0` → **`0.21.0`**（四处同步：`app/__init__.py`、`web/package.json`、`build.ps1`、`installer/installer.nsi`）。
- 本次只写设计；实现按 `docs/superpowers/plans/` 单独出计划。

## 1. 现状与约束

### 1.1 应用侧已有能力

- **提示词助手**（`app/prompts.py`）：`PromptService.optimize()` 与 `generate_mv_storyboard()` 共用一把 `threading.Lock` 做单飞；`_require_provider` 处理 `off` / `cloud` / `local` 与 `render_busy`（本地模型与渲染互斥）；`_chat` 云端走 `cloud.get("temperature", 0.6)` / `maxTokens` / `timeoutS`，本地走 `LOCAL_TEMPERATURE=0.4`、`LOCAL_MAX_TOKENS=16384`、`timeout=300`。MV 分镜是**现成的「JSON 阶段调用」模板**：`_chat_mv` 给云端 `min(32768, max(8192, maxTokens))`、本地 `_mv_local_tokens`（保留 2500 token、下限 2048、上限 16384），最多 3 次「解析 → 校验 → 追加修复指令」。
- **H3 提示词**（`app/prompt_h3.py`）：`target_for` / `labels_for` / `build_messages` / `sanitize_asset_briefs` / `format_asset_briefs` / `finalize` / `validate_prompt` / `fits_context` / `estimate_tokens`。`labels_for(spec, "Ref2VA")` 按 refs 顺序给出 `<Picture N>`，`note` 取 `ref.name` 或文件名。`MAX_PROMPT_CHARS=16000`、`MAX_REPAIR_ATTEMPTS=2`。
- **H3 引擎规格**：单段 4–15 s；图 ≤9、视频 ≤3、音频 ≤3、混合 ≤12；正文全英文；`<d>[Language] …</d>` 台词；`<Picture N>` 是**图槽序号**，全片顺序固定、每段全挂、空槽留尾；首镜 `[Shot 1]` 无时间戳，其后 `At MM:SS.mmm,`；单镜 ≤70 词（>75 告警）；末 1 秒定格/维持句。
- **MV 工作台**（`app/mv.py` / `mvservice.py` / `mvspec.py` / `mvmedia.py`）：`MvStore` 的 `project.json` 存储、`shot_frames()`（`duration<14` 生成 `floor+1` 秒，再吸到 `5+17k`；保留帧 `ceil(duration*24)`）、`MvService` 后台线程轮询 `JobStore.get()`（`POLL_INTERVAL_S=0.4`）、`build_shot_spec()` 逐镜建 spec、`trim_shot` / `concat_shots` / `mux_full_audio`。
- **Ideogram 4.6**（`ideogram` 模式）：PNG 单帧、无音频、0–3 张图片参考、纯自然语言**英文**提示词；`--width/--height` 或 `--size`；`followRefSize` 只在有参考图时生效；`IDEOGRAM_MAX_REFS=3`；不支持 AI 优化（`PROMPT_MODE_UNSUPPORTED`）。
- **超分**（`upscale` 模式，`0.20.0`）：`render -i <source> --upscaler <模型>[:x2][:vae=<路径>] -o <out>`；图像源出 `.png`；RelayVSR 的 `:x2` 必须与模型倍率一致；模型角色 `upscale`（`upscale_models/`）+ `vae/`；默认清单条目 `upscale-relayvsr-x2` / `upscale-relayvsr-vae-x2`。
- **任务与媒体**：`JobRunner` 串行执行，`runner.submit(spec)` 按 mode 分派（storyboard / refmod / replay / upscale / 其余 H3）；`_before_render` 在渲染开始前**取消进行中的提示词请求并停 llama-server**；产物在 `<output>/…` 与 `<data_root>/…` 内，媒体预览白名单天然放行。
- **技能包**：`resources/skills/h3-prompt-writing/`（含 `SOURCE.md` 记录授权、SHA256 与更新流程）、`resources/skills/h3-mv-spec-v2/`；`TelaDesktop.spec` 整目录打包 `resources/skills`。
- **前端**：手写 hash 路由；`#/generate/mv` 与 `#/generate/mv/<id>` 是同类「项目制工作台」的现成范式；`useEvents.ts` 订阅 SSE；`PromptEditor` 可解析六段式并着色 `<Picture N>`。

### 1.2 参考技能盘点

- `forest-laoli-h3` v3.3.1：**69 个文件 / 535,276 B**；`SKILL.md` 26,220 B + `CHANGELOG.md` 19,601 B；`references/` 22 个（`camera-movement.md` 36.7 KB、`dialogue-density.md` 30.9 KB、`h3-shot-grammar.md` 20.4 KB、`gates.md` 8.4 KB、`asset-layer.md` 14.2 KB、`delivery.md` 5.8 KB、`script-layer.md` 15.7 KB、`h3-format.md` 15.3 KB 等）；`scripts/h3_lint.py` 78,181 B / 1,553 行（仅标准库）、`scripts/tests/` 41 例。
- **许可**：上游仓库 `lixiaoxiao9888-create/forest-laoli-h3` 为 **MIT**（仓库根 `LICENSE` 1,093 B，"Copyright (c) 2026 H3 Short-Drama Director contributors"）；本机副本没有 LICENSE 文件，但上游有，因此**可以随应用分发**。最新提交 `b7618696e8fa699585842a0aeead87c64207fdaa`（2026-12-16，v3.3.1）；仓库布局为根 `LICENSE` / `README.md` / `README.en.md` + 子目录 `forest-laoli-h3/{SKILL.md, CHANGELOG.md, references/, scripts/}`。
- G0 六锁在上游 v3.3.1 的写法：A 模式 / B 模型与时长档（`H3` 4–15 s、`H3-Highspeed` 4–30 s、`H3-Lite` 4–15 s）/ C 画风基底 / D 资产形态 / E 段缝 / F 空间锚点；阶段为 `G0 → ①剧本 → ②资产 → ③分镜 → ③·补表演 → ④H3编译 → ⑤清洗机检 → ⑥交付`；本设计 P1 对齐到 `H3` 4–15 s 档（`H3-Highspeed` 的 30 s 不在 P1）。
- 上游 `manju-laoli-skill` V9.0.0 是 **Seedance 锁定**（强制模型版本、`@图N`、`台词：角色（语气）`），MIT；master `SKILL.md` 148 KB、全仓 184 文件 / 约 4.57 MB。它只能提供产品形态参考（三清单、九宫格、投喂稿），**不能作为 H3 提示词语法来源**，也不适合整包注入。
- 技能体量决定了注入方式：单次调用不可能塞下 500 KB；导演层必须**按阶段挑参考文件 + 字符预算 + 精简契约兜底**（见 D15）。

### 1.3 必须遵守的硬约束

| 约束 | 来源 | 设计含义 |
|---|---|---|
| 单段 4–15 s；图 ≤9、混合 ≤12 | H3 规格 | 一个「分镜段」= 一次生成；图片槽 ≤9 |
| `<Picture N>` 是槽位序号，全片固定、每段全挂 | H3 / forest 铁律 | 每段 refs 列表相同，不按段裁剪 |
| 正文英文、`<d>` 台词、无否定词/元描述 | H3 / forest | 编译强制 `output_language="en"` |
| `MAX_SHOT_REFS = 16` | `command.py` | 9 张图在技术上限内 |
| 帧数 `5+17k` 吸附 | H3 规格 | 渲染帧数 = 实际时长 × 24 向上吸到 `5+17k`（`directorspec.render_frames`）；该网格帧数同时是成片帧数（不再按 `round(durationS*24)` 截帧），不复用 `mv.shot_frames` 的 `floor+1` 秒与 `ceil` 保留逻辑 |
| `ideogram`：0–3 图、PNG、英文、无 AI 优化 | `command.py` / `validate.py` | 资产图用纯文生图，不走 `optimize()` |
| `upscale`：`:x2` 与模型匹配、图像源 `frames=1` | 规则 37 | 资产超分固定 RelayVSR x2 + x2 VAE |
| 本地 LLM 与渲染互斥 | `_before_render` | 渲染开始前必须没有进行中的 LLM 阶段 |
| 单飞 `PromptService._lock` | `prompts.py` | 导演阶段调用与提示词优化互斥 |
| 串行 `JobRunner` | `runner.py` | 资产出图与逐镜渲染都排队，不并发提交 |
| 不新增端口 / 内嵌服务；hash 路由 | AGENTS.md | 所有新端点挂 `/api/director/*` |
| 版本四处同步 | AGENTS.md | 0.20.0 → 0.21.0 |

## 2. 目标与非目标

### 2.1 目标

- `#/generate/director` 新建项目：选「一句话创意」或「粘贴剧本」，填 G0 锁卡，进入阶段工作台。
- 链 1：创意 → 大纲（分集卡 + 空间锚点）→ 剧本（场次 + 台词 + 段切点）→ 资产 → 分镜 → H3 提示词。
- 链 2：剧本 → 剧本体检（场次/冲突/台词指标）→ 资产 → 分镜 → H3 提示词；**体检默认执行**，可跳过，跳过会留痕（`scriptCheck = {status, at, by}`）。
- 资产阶段：LLM 抽三清单 → 资产清单 JSON（`id/slot/role/name/seed/aspect/megapixels/prompt/definition`）→ 每张资产一个 `ideogram` 任务 → 自动 `upscale` RelayVSR ×2 → 定版图；**P1 资产图纯文生图（0 张参考图）**。
- 帧锚图（首/尾帧 / 构图锚）进 P1：资产 `role` 增加 `frame`，占 9 图预算优先级 ①（1–2 张），分镜段可用 `anchorIds` 指定挂哪几张锚图。
- 分镜阶段：LLM 把剧本切成 4–15 s 的「分镜段」，每段有镜行、台词、声音三层、`subjectIds`；可逐段编辑。
- 编译阶段：每段一次 LLM 调用产出 Ref2VA 六段式提示词，`prompt_h3.finalize` 归一化，机检给出阻断/告警；可手改并重检。
- 渲染阶段：逐段 `ref2va-multi` 生成（固定 9 图槽、`audio=generate`、默认 **0.5 MP + SelfLift ×2**，参数可改、SelfLift 可禁用）；渲染帧数由**实际段时长** × 24 向上吸到 `5+17k`（不沿用 MV 的 `floor+1` 秒生成），**引擎实际产出的网格帧数就是成片帧数**（不再有独立的保留帧裁剪目标），合成带音轨的成片；支持单段重跑、停止、重置。
- 导出「投喂包」进 P1：`段NN_时长_标题.txt`（剥壳六段式）+ `图槽表.md` + `清单.json`（`images[]` 全片等长同序，UTF-8 无 BOM），落 `<output>/director/<id>/feed/`。
- 阶段门：每个阶段可「确认」，下游只在上游确认后可跑；上游改动把下游标 `stale`，不静默重跑。
- 复用现有提示词助手模型配置；不新增 API Key / 模型设置。

### 2.2 非目标

- 不做 T2VA / I2VA / FL2VA / L2VA 链路（P1 只有有图 Ref2VA）；不做参考视频 / 参考音频槽。
- 不做通用多轮对话 Agent、不做工具调用的自主规划、不做联网检索。
- 不做分集/多集管理（P1 单集；分集卡只作大纲信息）；不做剧本文件导入（P1 粘贴文本）。
- 不做资产图「换装/改脸」编辑、不做局部重绘、不做九宫格场景图。
- 不做字幕烧录、配音、对口型（H3 自己生成声音层）。
- 完整 H1–H42 机检接入（设置里指定 `h3_lint.py`）留到 **P2**；P1 只落阻断子集。
- 不改 `h3-prompt-writing` / `h3-mv-spec-v2` 的内容；`forest-laoli-h3` 原文随包分发（见 D15），但不改其内容，只在 `SOURCE.md` 记录版本与校验。
- 不改 MV、故事板、Ideogram、超分、提示词助手的既有行为。

## 3. 关键决策

### D1：两条链共用一条阶段流水线

- 项目创建时只选入口 `entry: "idea" | "script"`，并填写项目名与创意 / 剧本；**画幅、时长档、画风、段缝不在创建表单出现**，统一在进入工作台后的 `g0` 锁卡阶段设置（避免创建时未定稿、进工作台又要改）。两条链的**分叉只在开头两个阶段**，资产阶段起完全相同：

| 阶段 | 链 1 | 链 2 | 产物 |
|---|---|---|---|
| `g0` | 必填 | 必填 | G0 锁卡 + 空间锚点 |
| `outline` | 跑 | 跳过 | 大纲 + 分集卡 + 空间锚点提案 |
| `script` | 跑 | 体检（默认跑，可跳过并留痕） | 剧本 + 场次 + 段切点表 |
| `assets` | 跑 | 跑 | 三清单 → 资产清单 → 出图 |
| `shots` | 跑 | 跑 | 分镜段 JSON（镜行 / 台词 / 声音） |
| `compile` | 跑 | 跑 | 每段 H3 六段式提示词 + 机检 |
| `render` | 跑 | 跑 | 每段 mp4 + 成片 |
| `feed` | 跑 | 跑 | 投喂包三件套（txt / 图槽表 / 清单.json） |

- 阶段状态：`idle | ready | running | done | confirmed | failed | stale`。上游阶段产物被编辑或重新生成时，下游全部置 `stale`（已生成的视频文件保留，不删）。
- 下游启动前置：上游 `confirmed`。`g0` 没有 `confirmed` 时任何 LLM 阶段都拒绝（`DIRECTOR_G0_REQUIRED`）。
- 链 2 的「剧本体检」：`POST …/script` 默认先跑体检（场次 / 冲突 / 台词指标），结果存 `scriptCheck = {status: "done", at, issues[]}`；用户点「跳过体检」则写 `scriptCheck = {status: "skipped", at, by}` 并允许 `assets/extract` 继续。跳过不阻断，但确认 `script` 阶段时把「体检已跳过」作为显式告警留在阶段轨迹里。

### D2：轻量 Agent 层 = `DirectorService` 编排 + `PromptService` 单飞

- **不新增模型配置**：导演阶段调用走 `PromptService`，读同一个 `promptAssistant` 段（provider / cloud / local / vision 的 ctxSize 等）。
- `PromptService` 新增**一个公共入口**：

  ```python
  def generate_director_stage(self, payload: dict[str, Any]) -> dict[str, Any]:
      # payload: {"stage": "outline|script|assets|shots|compile", "project": {...}, "target": "Ref2VA"?, ...}
      # 返回: {"requestId", "stage", "data", "defects": [...], "warnings": [...], "meta": {...}}
  ```

  - 复用 `self._lock`（`blocking=False` → `LLM_BUSY`）、`self._cancel`、`_require_provider`、`render_busy` 语义；`requestId = f"dr-{token_hex(4)}"`。
  - 内部仍是 MV 的「最多 3 次：解析 → 校验 → 追加修复指令」循环，**锁在整个循环期间持有**，避免修复轮次被别的请求插入。
  - `compile` 阶段的校验用 `prompt_h3.finalize` + `validate_prompt`（`target="Ref2VA"`、`labels=...`、`output_language="en"`）；其余阶段用 `app/director_prompt.py` 的解析/归一化（`defects` 列表，带 `code/field/message`）。
- `_chat` 增加可选覆盖参数（`max_tokens=None, temperature=None, timeout=None`），默认行为不变；新增 `_stage_local_tokens`（本地：`ctx - prompt - 2048`，下限 1024，上限 `LOCAL_MAX_TOKENS`）。云端阶段上限沿用 MV：`min(32768, max(8192, cloud.maxTokens))`，温度 `0.5`，超时 `max(300, cloud.timeoutS)`。本地温度 `0.4`，超时 `600`。
- 大纲与剧本支持**流式**：`LlmCloud.chat` / `LlamaServer.chat` 新增 `on_delta`，`llm_common.read_chat_stream` 解析 OpenAI 兼容 SSE（兼容非流式 JSON 回退）；`generate_director_stage` 在 outline / script 发 `director.stream`（`start/phase/reasoning/content/done/error`），阶段前端累积显示「思考过程」与「生成结果」；链 2 的剧本体检同样流式并在标题显示「正在体检剧本」。
- 思考强度：项目级 `llm.thinking`（`off/low/medium/high`，默认 `off`）作用于全部导演 LLM 阶段；`llm_common.normalize_thinking_level` 统一输入。本地 provider：关闭 → `enable_thinking=false` + `reasoning_effort=none` + `reasoning_budget_tokens=0`；低/中/高 → `enable_thinking=true` + `reasoning_budget_tokens`（1024/4096/8192，且 ≤ 阶段 token 上限一半）。云端 provider：发 `reasoning_effort`（关闭为 `none`）并同时尝试 `enable_thinking` / `chat_template_kwargs.enable_thinking`；400/422 先丢弃模板开关、再丢弃 `reasoning_effort` 重试。大纲与剧本流式展示推理；实测本地 9B 低档推理约 4,092 字符（23.9 s），无预算的高档可到数万字（约 128 s），因此默认关闭。`POST …/llm/cancel` 可终止当前 LLM 阶段并恢复此前状态；选择「关闭思考」时 SSE 左栏只显示阶段进度，若端点仍返回推理则折叠并提示。
- 阶段提示词与 JSON 契约集中在**新文件** `app/director_prompt.py`（不塞进 `prompts.py`）：`build_stage_messages` / `parse_stage` / `normalize_*` / `repair_instruction`；`build_compile_messages` 复用 `prompt_h3.build_messages`，并新增可选参数 `extra_system: str = ""` 把导演契约追加到 system 末尾（向后兼容）。
- 编排与阶段门在 `app/directorservice.py`；它**不持有模型连接**，只调 `ctx.prompts.generate_director_stage(...)`、`ctx.runner`、`ctx.jobs`、`ffmpeg/ffprobe`。

### D3：G0 六项锁与空间锚点做成前置表单

`g0` 字段（在「锁卡」阶段填写，之后可改，改动会 `stale` 下游；创建项目时使用默认值）：

| 键 | 取值 | 默认 | 说明 |
|---|---|---|---|
| `mode` | `Ref2VA`（P1 固定） | `Ref2VA` | 有资产图，六段式 |
| `modelTier` | `H3`（P1 固定，4–15 s） | `H3` | 上游 G0 锁 B「模型与时长档」；`H3-Highspeed`（4–30 s）与 `H3-Lite` 不在 P1 |
| `aspect` | `9:16` / `16:9` | `9:16` | 全片唯一；不用 `auto`；场景资产图跟这个 |
| `durationTier` | `4` / `5` / `8` / `12` / `15` | `8` | 分镜段的目标时长档（实际每段 ≤15 s） |
| `styleBase` | `BASE_LIVE` / `BASE_ANIME` / `BASE_2D` / `BASE_INK` | 必填 | 决定机位规则（3D 禁「特写×正面平视」） |
| `assetMode` | `M2` | `M2` | 工作台自动出图；单张失败可降级 `M1` 文字档 |
| `seam` | `hard-cut` / `tail-anchor` / `empty-transition` | `hard-cut` | 段缝策略 |
| `language` | `zh` / `en` | `zh` | 大纲/剧本正文语言；H3 正文恒为英文 |

项目级思考强度存在 `llm: { thinking: "off" | "low" | "medium" | "high" }`（默认 `off`，与 `g0` 分开，改它不会 `stale` 内容），由项目页头部的下拉修改；旧项目加载时缺省补 `off`，旧的布尔 `thinking` 值映射为 `off` / `medium`。

`space` 空间锚点（可手填，也可由大纲/剧本阶段提案后确认）：`furniture[]`（3–5 件固定物）、`positions[]`（谁站/坐哪）、`directions[]`（至少三个方位词，如「靠窗一侧 / 门口 / 桌后」）、`doors[]`（名称 + 初始开闭态）。`shots` 阶段开始前 `space` 为空则拒绝（`DIRECTOR_SPACE_REQUIRED`）——这是森林「未钉不许动手」的落地。

`g0` 不是模型追问，而是表单；缺项由校验返回字段级错误，前端高亮。

### D4：项目存储与目录

- `app/director.py` 的 `DirectorStore`（仿 `MvStore` / `StoryboardStore`）：
  - id：`dr-YYYYMMDD-HHMMSS-mmm-NNN`；`DIRECTOR_ID_RE = ^[a-z0-9][a-z0-9._-]{0,63}$`；`RESERVED`；`MAX_PROJECT_BYTES = 4 MiB`；原子写；`list()` 跳过损坏；`delete` 同时清数据树与输出树（输出树清理 best-effort）。
  - 数据根：`<data_root>/director/<id>/`，内含 `project.json`、`raw/assets/`、`raw/shots/`、`raw/feed/`。
  - 输出根：`<output>/director/<id>/`，内含 `assets/{character,scene,prop,frame}/`、`shots/`、`final/`、`feed/`。
- `app/paths.py` 新增 `director_dir() -> data_root() / "director"`，加入 `ensure_runtime_dirs()`；`director_skill_dir()` 先解析随包分发的 `resources/skills/forest-laoli-h3`（存在才用），再回退设置 `director.skillDir`（用户自选副本）。
- 媒体预览：产物全在 `<output>` / `<data_root>` 内，白名单天然放行；不新增 `_director_references`。`director.skillDir` 只在后端读，不进媒体白名单。

### D5：阶段产物、编辑与阶段门

- 每个阶段产物是**可编辑的结构化 JSON**（不是纯文本），UI 用表单 + 文本框编辑；保存即校验（前端去抖调 `POST …/validate`）。
- 阶段门动作：`POST /api/director/projects/{id}/stages/{name}/confirm` 与 `/reopen`；`confirm` 前跑一次校验，有 `block` 级问题则 400 并返回问题列表。
- `stale` 传播：编辑 `g0` / `space` / `outline` / `script` / `assets` 后，下游阶段 `status = "stale"`；`shots` 的 `prompt.text` 与 `status` 保留但标记需重编；已渲染视频保留。
- 渲染只要求：`g0.confirmed`、`assets.confirmed`、`shots.confirmed`、每段 `prompt.text` 非空且无 `block` 缺陷。资产图缺失（`text-only` 除外）则拒绝渲染。

### D6：资产阶段 —— 三清单 → 资产清单 JSON（≤9 图槽）

- 输入：剧本 + 已确认的 `space` + `styleBase`；输出 `assets.items[]`（先提案，确认后生成）：

```json
{
  "id": "a1",
  "slot": 1,
  "role": "character",
  "name": "顾深",
  "seed": 184372,
  "aspect": "4:3",
  "megapixels": 2.0,
  "prompt": "Three horizontal panels side by side, the same man in the same outfit under the same light: full-body front view / full-body side view / full-body back view. ...",
  "definition": "The 28-year-old East Asian man in Picture 1: short black hair, a pale scar at the tail of his left eyebrow, a grey linen shirt, a thin silver hairpin.",
  "usage": "lock character identity",
  "anchor": "",
  "textOnly": false,
  "status": "pending",
  "image": { "raw": "", "path": "", "width": 0, "height": 0, "scale": 2 }
}
```

- 字段规则（对齐 `asset-layer.md`）：
  - `name` ≤12 字（中文短名）；`role ∈ {character, scene, prop, frame}`（`frame` = 帧锚图：首/尾帧 / 构图锚，P1 起支持）；`slot` 为 `1..9` 且唯一，或 `null`（`textOnly` 条目）。
  - **槽位必须连续**：`assets/extract` 落库时由 `normalize_assets` 按优先级把 `slot` 压成 `1..N`（无空号），之后不再自动重排；`<Picture N>` 与文件名 `NN_role.png` 都取压好的 `slot`。缺号/重复由校验报错（`DIRECTOR_ASSET_SLOT_DUPLICATE` / `_SLOT_RANGE`）。用户手工改槽位时若出现空号，保存即报错要求补齐，或由「重排槽位」按钮显式触发重排（此时旧图归档到 `raw/assets/prev/` 并标 `pending` 待重出）。
  - `prompt` 是给 Ideogram 的**英文自然语言**（含三视图要求 / 主视角 / 道具设定要求 / 帧锚构图要求）；`definition` 是给 H3 `subject_definitions` 的**英文可见外观**，只写年龄段/发型发色/面部显著标记/服装/体型（角色）或空间/固定物/光源/出入口（场景）或材质/尺寸/颜色/状态（道具）或构图锚点（frame），**不写性格、身世、气质**。
  - `seed`：角色必给；场景/道具可省（省则用 `-1` 随机并在定版后写回）。
  - 默认画幅：character `4:3 @ 2.0`；scene `g0.aspect @ 2.0`；prop `1:1 @ 1.0`；frame 跟成片画幅 `g0.aspect @ 2.0`。`aspect` / `megapixels` 可改但受 Ideogram 上限约束（长边 ≤8192、总 ≤4096²、比例 ≤6:1）。
  - `usage`：锁形象 / 锁空间 / 锁道具 / 锁构图。`frame` 资产的 `usage` 为「锁构图」，并多一个 `anchor` 字段（`first` / `last` / `composition`）标明锚点类型。
- **9 图预算**：`slot` 按优先级分配——① 具体帧锚图（首/尾帧 / 构图锚，1–2 张，**P1 起**）② 主要角色三视图（主角 1 + 配角 1–2）③ 核心场景 1 张 ④ 对手/次要角色 1–2 ⑤ 道具拼一板算 1 张。超出 9 的条目 `slot: null`、`textOnly: true`，仍保留 `definition`（森林「超限降级为文字档，不丢信息」）。UI 显示「已用 N / 9」，超出时提示。帧锚图来自分镜段的 `anchor` 需求：`shots/split` 或用户手动在资产阶段指定「本段要锁哪张构图」时生成 `frame` 条目；P1 不自动为每段生成锚图，只支持用户显式添加（1–2 张），避免 9 图预算被吃光。
- 三清单里没有的实体不许引用；`definition` 里没有的 Subject 不许在分镜里用（机检 H5）。资产 `id` 形如 `a1`，由存储层按创建顺序生成且不复用；分镜只引用 `id`，不引用 `slot`。
- 资产阶段校验码：`DIRECTOR_ASSET_SLOT_DUPLICATE`、`_SLOT_RANGE`、`_ROLE_INVALID`、`_NAME_EMPTY`、`_NAME_TOO_LONG`、`_ASPECT_INVALID`、`_MEGAPIXELS`、`_PROMPT_EMPTY`、`_DEFINITION_EMPTY`、`_SEED_REQUIRED`（角色）。

### D7：资产出图 —— Ideogram 纯文生图 → 自动 RelayVSR ×2

- **P1 资产图一律纯文生图**（`refs=[]`）：角色三视图、场景主视角、道具设定图、帧锚图都从英文提示词直接生成，不挂任何参考图（森林明确建议三视图用纯文生图，避免参考槽把三格身份互相拽跑）。
- 每个资产（含 `role="frame"`）两步，**都由 `DirectorService` 的后台线程顺序提交到串行 `JobRunner`**，绝不并发：
  1. **Ideogram 出图**：`mode="ideogram"`，`refs=[]`（纯文生图；森林明确建议三视图用纯文生图，避免参考槽把三格身份互相拽跑），`prompt.text = asset.prompt`（英文）、`prompt.fileMode=true`，`output.aspect / megapixels`（`prepare_spec` 吸附出 width/height：4:3 @2.0 → 1632×1216；9:16 @2.0 → 1056×1888；1:1 @1.0 → 992×992），`format="png"`，`sampler="euler"`，`steps=12`，`cfg=1.0`，`quant={"dit":"int8","text":"int8"}`，`snapback="auto"`，`followRefSize=true`（无 refs，不生效），`audio=none`，`output.name = "{slot:02d}_{role}"`，`output.dir = <data_root>/director/<id>/raw/assets`，`output.seed = asset.seed`（为空则 `-1`；Ideogram 的 `--seed` 取 `output.seed`，见 `command._ideogram_argv`）。
  2. **自动超分**：等 Ideogram 任务成功后，立刻提交 `mode="upscale"`：`source = 上一步产物`，`model = 模型扫描里 role=upscale 且文件名含 relayvsr 的 x2 权重`（绝对路径），`vae = 对应 x2 VAE`（绝对路径，匹配不到则留空交给引擎自动发现），`scale=2`，`quant=""`，`detail=null`，`colorFix="off"`，`output.name = "{slot:02d}_{role}"`，`output.dir = <output>/director/<id>/assets/{character|scene|prop|frame}`。产物 `01_character.png` 即**定版参考图**。
- 依赖检查：`/api/director/options` 返回 `ideogram: {ready, reason}` 与 `upscale: {ready, model, vae, reason}`。缺 Ideogram 权重 / RelayVSR x2 / x2 VAE 时，`assets/generate` 直接 400（`DIRECTOR_IDEOGRAM_UNAVAILABLE` / `DIRECTOR_UPSCALER_MISSING`），带「去资产页 / 下载中心」的 actions；不静默降级为不出图。
- 文件名用**ASCII 槽位号**：`01_character.png`、`06_scene.png`、`09_prop.png`（`frame` 为 `02_frame.png`；中文名只在 JSON/UI）。原因：`pathalias` 只对 ffprobe/ffmpeg 路径绕道，ASCII 落盘最省事；森林「命名只认槽位号」的约束保留（槽位号仍决定 `<Picture N>`），中文名不参与路径。
- 单张重出：`POST …/assets/{assetId}/regenerate` 可改 `seed` 与 `prompt` 后重跑两步；旧图保留为 `raw/assets/prev/…`，不覆盖历史。
- 失败处置：单张失败 → `status="failed"` + `error`，其余继续；用户可「重试」或「降级为文字档」（`textOnly=true`，`image` 清空）。角色降级为文字档时，H3 里只写 `<Subject N>` 定义、不挂图。

### D8：分镜阶段 —— 段 / 镜行 / 台词 / 声音三层

- 输入：剧本 + 已确认资产（含 `id`/`slot`/`definition`/`usage`）+ `space` + `g0`；输出 `shots[]`（每项一个**分镜段** = 一次 H3 生成）：

```json
{
  "index": 1,
  "title": "顾深摊牌",
  "durationS": 8.0,
  "subjectIds": ["a1", "a3"],
  "anchorIds": [],
  "cuts": [
    {
      "n": 1, "at": 0.0, "framing": "medium", "angle": "side-45", "camera": "static",
      "action": "Gu Shen sets the photograph face-down on the desk, his right hand still on it.",
      "dialogue": [{ "speaker": "a1", "text": "你早就知道了。" }]
    },
    {
      "n": 2, "at": 4.2, "framing": "close-up", "angle": "side-45", "camera": "push-in-10cm",
      "action": "She lifts her eyes to him, lips pressed together.",
      "dialogue": []
    }
  ],
  "ambient": "A clock ticks in the next room; the desk lamp hums.",
  "music": "N/A",
  "seam": "hard-cut",
  "status": "idle",
  "prompt": { "text": "", "defects": [], "warnings": [], "charCount": 0, "stale": false },
  "attempts": 0,
  "jobId": "",
  "rawPath": "",
  "videoPath": "",
  "keepFrames": 0,
  "generationFrames": 0,
  "error": ""
}
```

- 约束（由 `director_prompt.normalize_shots` 与 `director_lint` 共同保证）：
  - `durationS ∈ [4, 15]`；`cuts[].at` 严格递增且 `< durationS`；首镜 `at == 0`。
  - 每段 `subjectIds` 非空且都是资产 `id`（`a1`、`a2`…，资产表内唯一、不随重排变化）；不得引用不存在的资产。`id` 用于分镜引用，`slot` 只决定 `<Picture N>`；`textOnly` 资产有 `id` 但没有 `slot`。
  - `anchorIds` 引用 `role="frame"` 的资产 `id`（最多 2 张）；帧锚图在编译时作为 `<Picture N>` 的「锁构图」用途写进 `retention_analysis` / `subject_definitions`，并写 `<Picture N> aligns with the S.SS-second mark` 类说明（首帧对齐 0.00 s、尾帧对齐段尾）。`anchorIds` 为空则本段无帧锚。
  - 首镜必须有具名主体（不许开场空镜）；段内镜数按时长档：4 s→1–2、8 s→2–4、12 s→3–6、15 s→5–8（超出给 `warn`）。
  - `dialogue[].speaker` 是资产 `id`；同段同性别多说话人给 `warn`（H3 issue #17）。
  - `ambient` / `music` 分层：环境音/物理音/非语言人声进 `ambient`；BGM 进 `music`；台词只进 `cuts[].dialogue`。`music` 无则 `N/A`。
  - 分镜阶段不写 `<Picture N>`/`<Subject N>` 标签——标签由编译阶段按槽位生成，避免编号错位。
- 编辑：UI 按段编辑 `durationS` / `cuts` / 台词 / 声音；每段可「重新切分」（LLM 只重出该段）。`shots/split` 可带 `onlyIndex` 只重做一段。

### D9：H3 编译 —— 复用 `prompt_h3`，正文强制英文

- 每段一次调用：`prompt_h3.build_messages("Ref2VA", spec, brief, "draft", seconds=shot.durationS, shots=len(cuts), compact=..., labels=labels, asset_briefs=..., output_language="en", extra_system=director_contract)`。
  - `spec` 是伪 spec：`{"mode": "ref2va-multi", "refs": [{"kind": "image", "path": 资产图路径, "name": 资产名} ... 按 slot 升序]}`；`labels = prompt_h3.labels_for(spec, "Ref2VA")` → `<Picture 1>`…`<Picture N>`，`note` 是资产中文名。
  - `asset_briefs` 只由**有图槽**的资产生成（`[{"label": "<Picture N>", "kind": "image", "name": 资产名, "text": definition}]`，N 取 `slot`）；`textOnly` 资产不占 `<Picture N>`，其 `definition` 由 `format_compile_brief` 作为文字档写进 brief，编译后由 LLM 落成 `<Subject N>` 定义行。受 `sanitize_asset_briefs` 的 12 项 / 1200 字 / 6000 字上限约束。
  - `brief` 是本段的镜行表 + 台词 + `ambient`/`music` + `space` 锚点 + `styleBase` 机位约束 + `seam`，由 `director_prompt.format_compile_brief` 生成；**不写 H3 字段名**，字段契约由 `prompt_h3` 负责。
  - `extra_system` 是导演契约（空间锚点复述、越轴不变式、站位、氛围六件套、词根清洗、单镜 ≤70 词、末 1 秒维持句、禁否定/元描述）。
- 后处理：`prompt_h3.finalize(raw, target="Ref2VA", seconds=shot.durationS, shots=len(cuts), labels=labels, output_language="en")`；`defects` 非空则按 `_repair_text` 思路追加修复消息重试（总尝试 ≤3）；`validate_prompt` 的 `warnings` 保留给机检展示。
- **强制英文**：无论 `promptAssistant.defaults.language` 是 `zh` 还是 `en`，编译阶段一律 `output_language="en"`（H3 正文必须英文）；台词原文留在 `<d>[Chinese] …</d>`。大纲/剧本阶段才跟随设置语言。
- 手改：`PATCH …/shots/{index}` 可改 D8 的结构字段（`title/durationS/cuts/ambient/music/seam`）或只改 `prompt.text`；改结构字段时该段 `prompt` 标 `stale`，只改 `prompt.text` 时跑 `finalize`/`validate_prompt`/`director_lint` 并把 `prompt.defects/warnings/charCount` 写回（视为人工确认当前提示词）。
- 缓存与失效：`compile` 结果绑定 `durationS` + `cuts` 摘要 + `assetSlots` 摘要；任一项变化把该段 `prompt` 标 `stale`（`prompt.stale = true`），渲染前必须重编或确认「使用当前提示词」。

### D10：机检 —— `app/director_lint.py` 落阻断子集

- 输入：整片（全部 `shots` 的 `prompt.text` + `durationS` + `subjectIds`）+ 资产槽表；输出 `{issues: [{level, code, message, shotIndex}], fails, warns}`。
- P1 实现（对应 `h3_lint.py` 的 H 编号）：

| code | 级别 | 检查 |
|---|---|---|
| `D_LINT_FIELDS` | block | 六段式字段集与顺序（复用 `prompt_h3.finalize` 的 `defects`）→ H1 |
| `D_LINT_TIMESTAMP` | block | `[Shot N]` 时间戳递增且 ≤ 段时长；首镜无时间戳 → H2 |
| `D_LINT_DURATION` | block | 段时长 4–15 s → H3 |
| `D_LINT_ENGLISH` | block | 正文 CJK 占比超阈值（仅 `<d>`/引号内允许）→ H4 |
| `D_LINT_LABEL` | block | 引用了未定义的 `<Picture N>`/`<Subject N>`；定义了却未引用（warn）；`<Subject>` 定义数 ≤9 → H5 / H36 |
| `D_LINT_ASPECT` | block | 全片画幅唯一且与 `g0.aspect` 一致；不得 `auto` → H14 |
| `D_LINT_DENSITY` | warn | 段内镜数按时长档 → H20 |
| `D_LINT_WORDS` | warn | 单镜正文 >70 词（>100 词 block）→ H23 |
| `D_LINT_DIALOGUE` | block | `<d>` 标签成对、带 `[Language]`；无裸台词 → `prompt_h3` 规则 |
| `D_LINT_FREEZE` | warn | 末镜缺维持/定格句 → H27 |
| `D_LINT_ROOT` | warn | 否定词/元描述词/抽象词词根 → H13 |
| `D_LINT_SLOT` | block | 跨段图槽顺序/数量一致；本段引用的 Picture 都在已挂列表内 → H34 |

- 完整 H1–H42 不移植。P2 可选：设置里填本机 `h3_lint.py` 路径，应用用 `util.run_capture` 调 `python h3_lint.py <file> --json` 并合并 `fail` 项（脚本仅标准库、退出码 0/1/2）。默认关闭，缺失不影响工作台。
- 机检是**编译后的门**：`compile` 阶段确认要求 `fails == 0`；`warns` 可确认但要在 UI 展示。

### D11：逐镜渲染 —— 仿 MV 的 per-shot spec

- `app/directorspec.py::build_shot_spec(project, shot, *, catalog)` 返回 `(prepared_spec, issues)`（仿 `mvspec.build_shot_spec`）：
  1. `spec = build_minimal_spec("ref2va-multi", catalog or {})`（固定 Singularity 检查点、ref2va LoRA、`euler` / 8 步、SelfLift `5+3 / 2×`、`dit=int8`）。
  2. 渲染设置覆写：`checkpoint`（来自 `project.render`）、`lora`、`quant.dit`、`sampling`（sampler/steps）、`latentUpscale`（selfLift 开关）。
  3. `refs = [{"kind": "image", "path": <槽位顺序的定版资产图>, "sizeExpr": "max"} for slot in 1..N]`——**全段相同**，`textOnly` 资产不占槽。`MAX_SHOT_REFS=16` ≥ 9。
  4. `audio = {"mode": "generate", "path": ""}`（默认；不注入歌曲音频）。`prompt = {"text": shot.prompt.text, "negative": "", "fileMode": True}`。
  5. `output`：`frames = directorspec.render_frames(durationS)`（实际时长 × 24 向上吸到 `5+17k`，该值同时作为 `shot.keepFrames`，成片即用该网格帧数，不再另有裁剪目标）、`aspect = g0.aspect`、`megapixels = render.megapixels`、`dir = <output>/director/<id>/raw`、`name = "shot_{index:03d}"`、`metadata = "none"`。
- 提交：`runner.submit(prepared, title=f"导演 · {title} · 段{index}")`；后台线程 `POLL_INTERVAL_S=0.4` 轮询 `jobs.get()`，取消时 `runner.cancel(job_id)`（照抄 `MvService._wait_job`）。
- 截帧：`mvmedia.trim_shot` 扩展 `audio_segment: str | Path | None = None`——为 `None` 时不加第二输入，改为 `-map 0:v:0 -map 0:a:0?`、`-frames:v <keep>`、`-t <duration>`，不再加 `-af apad`（H3 自带音轨随视频等长），仍保留 `-c:a aac -b:a 192k -ar 48000 -ac 2`；引擎产物没有音轨时 `-map 0:a:0?` 让输出退化为纯视频而不报错。MV 传 wav 时 argv 与旧行为完全一致（含 `-af apad`）。输出到 `<output>/director/<id>/shots/shot_001.mp4`。
- 合成：`mvmedia.concat_shots` 扩展 `keep_audio: bool = False`——导演传 `True`，去掉 `-an` 并加 `-c:a aac -b:a 192k -ar 48000 -ac 2`；MV 默认 `False` 不变。成片 `<output>/director/<id>/final/<safeTitle>.mp4`。
- 渲染锁：首个分镜 `succeeded` 后 `render.locked = True`，改 `checkpoint/quant/aspect/megapixels/lora/sampler/steps/selfLift` 返回 `DIRECTOR_RENDER_LOCKED`（照 MV）；`reset-render` 清空各段 `rawPath/videoPath/status` 与 `final` 并解锁。
- 渲染前置：`_render_busy`（runner 有活动任务 / 本地 LLM 在跑 / serve 在跑）时拒绝；**正在进行的 LLM 阶段**拒绝（`DIRECTOR_LLM_BUSY`，见 D12）。`_before_render` 仍会取消活动提示词并停本地模型，作为兜底。
- 渲染默认值（可改，随项目保存）：`render.megapixels = 0.5`、`render.selfLift = {enabled: true, stage1Steps: 5, scale: 2.0}`、`aspect = g0.aspect`、`quant.dit = int8`、`sampler = euler`、`steps = 8`、`checkpoint` / `lora` 同极简生成默认。UI 暴露分辨率 0.3–1.0 MP、SelfLift 开关（可禁用）、阶段一步数、放大倍率；`/api/director/options` 返回各档实际输出 `WxH`（含 SelfLift ×2 时）供显示。**SelfLift 禁用**时 `latentUpscale` 置空、实际输出尺寸回到所选 MP 的吸附值，`options` 同时给出两种尺寸。
- 依赖：检查点 / LoRA / latent upscaler / 音频 VAE 等仍走 `modelplan` 与 `validate_spec`；缺模型时按现有 `V*` 报错，不新增绕过。

### D12：进度、事件与互斥

- `DirectorService` 的后台线程只做**需要排队/轮询的事**：资产出图（N 个 ideogram+upscale）与渲染（N 段 + 合成）。LLM 阶段是**同步 POST**（MV 分镜先例），前端串行调用；「全部编译」由前端循环调 `shots/{i}/compile`，可随时取消（`POST /api/prompt/optimize/cancel` 取消活动请求，或 `POST …/stop` 停止后台出图/渲染）。
- 互斥：`DirectorService` 启动渲染前检查 `prompts.busy()`（新增只读属性，判断 `_active_id` 非空）；有活动 LLM 请求则 409 `DIRECTOR_LLM_BUSY`。`_before_render` 的取消/停模型保持兜底。
- SSE：新增 `director.state`，载荷 `{projectId, stage, status, message, jobId, shotIndex, progress}`；`web/src/lib/useEvents.ts` 注册监听，按 `projectId` 合并；页面在 `running` 时另有 1500 ms 轮询兜底（照 `Mv.tsx`）。
- 取消：`POST …/stop` 置取消标志 + `runner.cancel(jobId)`；资产出图取消后当前任务中止、后续不再提交，已完成的保留。

### D13：API 与错误码

- 前缀 `/api/director`，全部同源 Cookie 鉴权，不新增端口。错误类型 `DirectorError(message, code="DIRECTOR_INVALID", detail="")`；`_status_for` 增加：`DIRECTOR_BUSY` / `DIRECTOR_LLM_BUSY` / `DIRECTOR_RENDER_LOCKED` / `DIRECTOR_CANCELLED` → 409；`DIRECTOR_NOT_FOUND` / `DIRECTOR_SHOT_NOT_FOUND` / `DIRECTOR_ASSET_NOT_FOUND` → 404；`DIRECTOR_FFMPEG_FAILED` / `DIRECTOR_FFMPEG_TIMEOUT` → 502；其余 400。`DIRECTOR_*` 统一由 `_status_for` 先判前缀再落到通用集合。
- LLM 侧错误沿用 `LlmError`（`LLM_BUSY` / `LLM_DISABLED` / `LLM_NOT_CONFIGURED` / `LLM_NOT_INSTALLED` / `LLM_RENDER_BUSY` / `LLM_CONTEXT_TOO_SMALL`），前端已有提示。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/director/options` | 模型/画幅/分辨率/ideogram/upscale/LLM 就绪度；复用 MV 的 `dimensions` 计算 |
| GET | `/api/director/projects` | 列表摘要 |
| POST | `/api/director/projects` | 创建：`{entry, title, idea?, script?, g0}` |
| GET | `/api/director/projects/{id}` | 完整项目 |
| PATCH | `/api/director/projects/{id}` | 改 `title` / `g0` / `space` / `inputs`（触发 `stale`） |
| DELETE | `/api/director/projects/{id}` | 删项目与两棵树 |
| POST | `/api/director/projects/{id}/outline` | 链 1 大纲（LLM，流式；可带 `thinking` 覆盖项目级设置） |
| POST | `/api/director/projects/{id}/script` | 链 1 剧本 / 链 2 剧本体检（LLM，默认执行） |
| POST | `/api/director/projects/{id}/assets/extract` | 三清单 → 资产清单（LLM） |
| POST | `/api/director/projects/{id}/assets/generate` | 后台：逐张 ideogram + upscale |
| POST | `/api/director/projects/{id}/assets/{assetId}/regenerate` | 单张重出（可改 seed/prompt） |
| POST | `/api/director/projects/{id}/shots/split` | 分镜段（LLM，可带 `onlyIndex`） |
| POST | `/api/director/projects/{id}/shots/{index}/compile` | 单段 H3 提示词（LLM） |
| PATCH | `/api/director/projects/{id}/shots/{index}` | 改结构字段或提示词并校验（见 D9） |
| POST | `/api/director/projects/{id}/validate` | 整片机检（无需 LLM） |
| POST | `/api/director/projects/{id}/stages/{name}/confirm` | 阶段确认（校验门） |
| POST | `/api/director/projects/{id}/stages/{name}/reopen` | 打回重开 |
| PATCH | `/api/director/projects/{id}/render-settings` | 渲染参数（锁定后 409） |
| POST | `/api/director/projects/{id}/render` | 后台：逐段生成 → 合成 |
| POST | `/api/director/projects/{id}/stop` | 取消生成 |
| POST | `/api/director/projects/{id}/shots/{index}/regenerate` | 单段重跑 |
| POST | `/api/director/projects/{id}/merge` | 重新合成成片 |
| POST | `/api/director/projects/{id}/reset-render` | 清渲染结果并解锁 |
| POST | `/api/director/projects/{id}/export/feed` | 导出投喂包（P1）：`段NN_时长_标题.txt` + `图槽表.md` + `清单.json` 到 `<output>/director/<id>/feed/`，返回文件清单与路径 |
| POST | `/api/director/projects/{id}/script/skip` | 链 2 跳过剧本体检，写 `scriptCheck={status:"skipped",...}` 并留痕 |

### D14：前端页面、路由与侧栏

- 路由：`#/generate/director`（新建 + 最近项目）与 `#/generate/director/<projectId>`（阶段工作台），与 `#/generate/mv`、`#/generate/minimal` 同级。`router.ts` 的 `Route` 加 `{ name: "director"; projectId: string }`；`parseHash` 的 `generate` 分支加 `parts[1] === "director"`；`directorHash(id?)`；`rememberableHash` 加 `director`；`App.tsx` 分派 `<DirectorPage key={route.projectId} .../>` / `<DirectorHome .../>`。
- 侧栏：「视频生成」分组下新增「导演台」入口（与极简生成 / 工作台 / MV 制作并列，图标 `Clapperboard`）；active 判断归到该分组。不改 `NUMBERED_PAGES`。
- 页面结构（仿 `Mv.tsx`）：
  - 顶栏：项目名、入口标签、LLM 状态徽标（复用 `useLlmStatus`）、保存状态、取消按钮。
  - **创建页（2026-12-28 UI/UX 优化）**：入口切换改为 100% 宽度、两项等宽的分段选项卡（`role=tablist`）；「一句话创意」为多行 `textarea`（可写主角 / 处境 / 冲突 / 反转 / 钩子）；画幅 / 时长档 / 画风从创建表单移除，改由 `g0` 锁卡统一设置，创建页用信息条说明；「最近项目」整行可点击进入（标题、入口、资产数、段数、更新时间），删除按钮独立在行尾；行有 hover / focus-visible 状态。
  - **阶段导航（2026-12-28 UI/UX 优化）**：7 个阶段改为带序号 / 对勾的步骤轨道（`ol`，步骤间箭头连接），当前步高亮，已完成步序号打勾；状态改为高对比度药丸（底色 + 边框 + 圆点 + 文字），与阶段名分两行并保留 4px 间距，避免只有灰色小字。
  - **大纲 / 剧本流式**：大纲与剧本阶段共用一个双栏流式面板（左「思考过程」= 推理增量或阶段进度，右「生成结果」= 阶段 JSON 增量），带耗时与状态；失败时保留已收到的内容并可直接重试（不阻塞其它阶段）。思考强度为 `off` 时左栏标题改为「阶段进度」且不显示推理；若端点仍返回推理则折叠并给出提示。`PromptEditor` 不在 P1 内复用（提示词按段纯文本框 + 编译按钮），P2 再接六段式着色。
- **模型服务条（2026-12-29）**：项目页头部下方显示当前请求实际使用的模型服务（`useLlmStatus`）：本地 llama.cpp / 云端 OpenAI 兼容 / 未启用、模型名、运行状态（未启动 / 启动中 / 运行中 / 启动失败 / 切换模型需重启 / 已配置 / 缺少 API Key）与本地端口或云端主机；「更换模型」跳转设置 → 提示词助手。
- **大纲卡片（2026-12-29）**：大纲阶段不再原样输出 JSON；`components/director/OutlineView.tsx` 把 `logline` 渲染为一句话故事，`episodes[]` 渲染为分集卡片（集数 / 本集功能 / 开场 3 秒 / 钩子 / 付费卡点 / 结尾悬念 / 本集梗概），`spaceProposal` 渲染为空间锚点建议（固定物 / 人物站位 / 方位 / 门与开合状态）。
- **剧本卡片与校验（2026-12-29）**：`components/director/ScriptView.tsx` 把 `episodes[].scenes[]` 渲染为分集剧本卡片（场号 / 标题 / 冲突 / 保留换行的正文），`segments[]` 渲染为分镜段卡片（集场 / 功能 / 时长 / 钩子），体检问题列表展示；`episodes` 与 `segments` 为空时显示对应缺失提示。解析阶段要求两者非空、场次正文非空、段时长 4–15 s 且引用已存在场次；不合格最多修复 3 次，仍不合格返回 `DIRECTOR_STAGE_FAILED`，不落盘残缺剧本。其余阶段（资产表 / 分镜 / 提示词）检查后均已用表格或卡片，无原始 JSON `<pre>`。
- **防循环与截断重试（2026-12-29）**：`script` 系统/用户提示限定每场 1–3 句台词、中文 ≤200 字符、每集 1–2 场并覆盖大纲每一集；`Local.chat` 在已关闭思考且无推理时不再因 `finish_reason=length` 自动重发同一请求；大纲/剧本阶段遇到截断（`finish_reason=length`）或非 JSON 时，丢弃坏答案并改用 `compact_retry_instruction` 的短指令从基础消息重试，不把被截断的 16k 输出拼进下一轮上下文；三次仍失败才报错。
- **资产阶段优化（2026-12-29）**：资产抽取接入 SSE 流式（`stage="assets"`，与大纲/剧本共用一个流式面板，标题「正在抽取资产」），遇到截断 / 非 JSON 同样走紧凑重试；`textOnly` 条目保留 `slot=null`/`status=text-only`，不要求 prompt 与角色 seed，修复了文字档导致的三次重试与模型空答。流程拆为「抽取资产（只产出清单与出图提示词）」和「生成图像」两步：行内按钮支持单图生成（`POST …/assets/{assetId}/regenerate` 现在会真正启动该资产的后台出图），「生成全部图」处理全部 pending 图；「新增帧锚图」改为弹窗，触发按钮放在「生成全部图」之后，出图提示词用多行 textarea；资产表已出图缩略图可点击打开全屏居中的大图预览（遮罩 / Esc / 关闭按钮退出）。
- **思考强度与终止**：项目页头部（阶段进度右侧）新增「思考强度」下拉（关闭思考 / 低 / 中 / 高），PATCH `llm.thinking` 持久化；切换时禁用当次运行中的请求，页面同时把当前值带入各阶段请求体作为即时覆盖。作用于导演台所有 LLM 阶段；云端端点不支持思考字段时逐级回退。大纲/剧本/分镜/提示词编译运行中页头出现「终止生成」，调用 `POST …/llm/cancel`；取消后阶段恢复此前状态而非失败。带取消令牌的本地/云端请求强制使用流式传输，因此不显示流式内容的分镜/编译也可在下一 token 前停止；请求发起前、重试前与每行 SSE 前均检查取消标记。
  - 底部操作条：`上一步 / 确认并继续 / 重新生成`，不可用时给原因。
- `api.ts` 新增 `director*` 方法（options / projects / create / project / patch / delete / outline / script / scriptSkip / assetsExtract / assetsGenerate / assetRegenerate / shotsSplit / compile / patchShot / validate / confirm / reopen / renderSettings / render / stop / regenerate / merge / resetRender / exportFeed）。
- `types.ts` 新增 `DirectorProject` / `DirectorAsset` / `DirectorShot` / `DirectorStageStatus` / `DirectorOptions` 等。
- 空态与错误：未启用提示词助手时整页提示去设置；缺 Ideogram / RelayVSR 时资产阶段显示依赖检查与「去资产页 / 下载中心」；LLM 忙/本地模型被渲染占用时按钮禁用并说明。
- 样式：`web/src/styles.css` 末尾新增导演台专用样式（`.director-steps` / `.director-step*`、`.director-tabs` / `.director-tab`、`.director-projects` / `.director-project-*`、`.director-stream*`、`.director-model-bar*` / `.outline-view` / `.outline-episode*` / `.outline-space*` / `.script-view` / `.script-episode*` / `.script-scene*` / `.script-segment*`、`.director-head-icon`），其余复用现有 `.row/.gap-2/.wb-card/.cmd-block/.field/.muted/.small/.spacer`。
- 投喂包导出：成片或编译确认后，渲染面板「导出投喂包」按钮调用 `POST …/export/feed`，展示生成的三个文件（可打开所在目录 / 复制路径）。

### D15：技能分发与许可

- 上游 `lixiaoxiao9888-create/forest-laoli-h3` 为 **MIT**，**原文随应用分发**：
  - `resources/skills/forest-laoli-h3/` 放 `SKILL.md`、`CHANGELOG.md`、`references/`（22 个）、`scripts/h3_lint.py`、`scripts/tests/`（44 个），另把仓库根 `LICENSE`（MIT）与 `README.md` 放进去；`SOURCE.md` 记录上游 URL、版本 `v3.3.1`、commit `b7618696e8fa699585842a0aeead87c64207fdaa`、抓取日期、逐文件 SHA256、许可与更新流程（仿 `resources/skills/h3-prompt-writing/SOURCE.md`）。
  - 更新方式：按上游 `main` 拉最新版本，重算 SHA256 写入 `SOURCE.md`，并在 `CHANGELOG` 对齐；`resources/skills` 已由 `TelaDesktop.spec` 整目录打包，无需改 spec。
  - 设置 `director: {skillDir: "", refsPerStage: 2, charBudget: 8000}`：`skillDir` 为空时用随包副本；填了则用用户指定目录（例如更新到更新版本或改用本机 `~/.dsh/skills/forest-laoli-h3`）。
- 注入方式（体量决定）：按阶段挑参考文件，每文件截断到 `charBudget`，总数受 `refsPerStage` 限制；注入前用 `prompt_h3.estimate_tokens` 与 `fits_context` 判断，放不下就退到内置精简契约。
  - `outline` → `script-layer.md` + `narrative-engine.md`
  - `script` → `script-layer.md` + `dialogue-density.md`（链 2 体检另加 `h3-constraints-qc.md`）
  - `assets` → `asset-layer.md` + `spatial-anchor-and-hold.md`
  - `shots` → `h3-shot-grammar.md` + `camera-movement.md` + `acting-recipes.md`（对应上游 `③·补表演`）
  - `compile` → `h3-format.md` + `atmosphere-and-light.md` + `h3-lexicon-cleanup.md` + `h3-constraints-qc.md`
  - 读取失败 / 目录不存在时不阻断：回退到随包 `SKILL.md` 精简段（`compact.md` 由实现从 `SKILL.md` 摘出或直接截断），并在阶段 meta 里给出 `skillFallback` 提示。
- 内置兜底：`resources/skills/director-contract/{SKILL.md, compact.md, SOURCE.md}`——自写的精简导演契约（G0 判据、阶段门、三清单、9 图预算、六段式与硬规格、机检子集），用于上下文不足或随包技能缺失时；`SOURCE.md` 注明其内容为本项目自写，并指向随包 `forest-laoli-h3` 的版本。
- `paths.director_skill_dir()` 解析随包 `resources/skills/forest-laoli-h3`（仿 `h3_skill_dir()`）；`TelaDesktop.spec` 已整目录打包 `resources/skills`，新目录自动带上。

## 4. 接口与数据

### 4.1 项目 JSON（`<data_root>/director/<id>/project.json`）

```json
{
  "schema": 1,
  "id": "dr-20261228-183512-041-001",
  "title": "凶宅",
  "entry": "idea",
  "g0": {
    "mode": "Ref2VA", "modelTier": "H3", "aspect": "9:16", "durationTier": 8,
    "styleBase": "BASE_ANIME", "assetMode": "M2",
    "seam": "hard-cut", "language": "zh"
  },
  "space": {
    "furniture": ["八仙桌", "两把高背椅", "落地钟"],
    "positions": [{ "who": "顾深", "where": "桌后" }, { "who": "林晚", "where": "桌前" }],
    "directions": ["靠窗一侧", "门口", "桌后"],
    "doors": [{ "name": "正门", "state": "closed" }]
  },
  "inputs": { "idea": "一句话创意…", "script": "" },
  "outline": null,
  "script": null,
  "scriptCheck": { "status": "idle", "at": "", "by": "", "issues": [] },
  "assets": { "items": [], "budget": 9, "warnings": [] },
  "shots": [],
  "render": {
    "checkpoint": "Minimax-h3_Singularity_ref2va_v3_int8.safetensors",
    "quantDit": "int8", "aspect": "9:16", "megapixels": 0.5,
    "lora": "pika_h3_flex_turbo_8step_hd_ref2va.safetensors",
    "sampler": "euler", "steps": 8,
    "selfLift": { "enabled": true, "stage1Steps": 5, "scale": 2.0 },
    "locked": false
  },
  "final": { "status": "", "path": "", "concatPath": "" },
  "feed": { "status": "", "dir": "", "files": [] },
  "stages": {
    "g0": "idle", "outline": "idle", "script": "idle", "assets": "idle",
    "shots": "idle", "compile": "idle", "render": "idle"
  },
  "createdAt": "2026-12-28T18:35:12+08:00",
  "updatedAt": "2026-12-28T18:35:12+08:00",
  "savedAtEpoch": 0
}
```

- `outline` 形状：`{logline, episodes:[{index, function, opening3s, hooks[], paywall, endState, synopsis}], spaceProposal:{...}}`。
- `script` 形状：`{episodes:[{index, scenes:[{index, slug, conflict, text}]}], segments:[{index, episode, scene, function, durationS, hook}]}`；`text` 是可演的场次正文（含动作与台词）。
- `scriptCheck`：链 2 体检状态 `{status: "idle"|"running"|"done"|"skipped", at, by, issues[]}`；跳过由 `POST …/script/skip` 写入 `status="skipped"` 并记录时间，确认 `script` 阶段时把该记录带进阶段轨迹（不阻断）。
- `feed`：投喂包导出状态 `{status: "idle"|"done", dir, files: [{name, kind}]}`；由 `POST …/export/feed` 写入。
- `render.megapixels` 默认 `0.5`（与 MV / 极简一致，UI 可调 0.3–1.0）；`render.selfLift.enabled` 默认 `true`（可禁用）；实际输出尺寸沿用 MV 的 `dimensions` 矩阵（SelfLift 启用时 ×2，禁用时按所选 MP），由 `/api/director/options` 返回两种尺寸并在 UI 显示实际 WxH。

### 4.2 资产清单（`assets.items[]`）

- 字段见 D6。额外：`anchor: "first"|"last"|"composition"|""`（仅 `frame`）、`textOnly: bool`、`status: pending|rendering|rendered|failed|text-only`、`error: str`、`image: {raw, path, width, height, scale}`。
- 落盘：
  - Ideogram 原图：`<data_root>/director/<id>/raw/assets/01_character.png`
  - 超分定版：`<output>/director/<id>/assets/character/01_character.png`（场景 `scene/`、道具 `prop/`、帧锚 `frame/`）
  - 历史：`<data_root>/director/<id>/raw/assets/prev/01_character.<n>.png`

### 4.3 分镜段（`shots[]`）

- 字段见 D8。渲染产物：
  - 引擎原始：`<data_root>/director/<id>/raw/shots/001/take.mp4`
  - 截帧后：`<output>/director/<id>/shots/shot_001.mp4`
  - 成片：`<output>/director/<id>/final/<safeTitle>.mp4`（`safeTitle` 用 `substitute` 的文件名安全规则，缺省 `director.mp4`）
  - 合成中间：`<data_root>/director/<id>/final/concat.txt`、`concat.mp4`

### 4.4 投喂包（`<output>/director/<id>/feed/`，P1）

- 三件套（对齐 forest `delivery.md`）：
  1. `段NN_时长_标题.txt`：**剥壳后的六段式纯文本**（字段名独立一行、不带 `**`/`#`/围栏、字段间空一行、`<d>`/`<Picture N>`/`<Subject N>` 原样保留），UTF-8 无 BOM。文件名用 `NN` 两位序号 + 时长秒 + 标题（标题过 `safe_output_name` 清洗，中文保留但去掉路径分隔符与保留字符）。
  2. `图槽表.md`：`Picture 1…N` → 文件名 + 各自锁什么（人物 / 场景 / 道具 / 帧锚），全片一张表。
  3. `清单.json`：`[{name, file, duration, aspect, resolution, images[]}]`；`images` 数组顺序 = 图槽顺序，**全片长度与顺序一致**（某段不用的图也要挂上占槽），第 1 个元素即 `Picture 1`；`resolution` 填实际输出短边档（如 `720P`）；`duration` 为整数秒（4/5/8/10/12/15，与稿内切点自洽）。
- 导出前置：`shots.confirmed`、每段 `prompt.text` 非空且机检 `fails == 0`、每段 `durationS` 与编译时一致；否则 400 并返回未满足项。
- 导出**不改动**项目数据；重复导出覆盖同目录文件并写 `feed.status`。成片是否已渲染不影响导出（投喂包是「交给别的渲染端」的入口，本机渲染只是可选一步）。

### 4.5 路径与文件名

- 项目 id 只含 ASCII；资产与分镜文件名只含 ASCII 槽位号 / 序号；中文名只进 JSON 与 UI。
- 输出目录不可写：`DIRECTOR_OUTPUT_UNWRITABLE`（仿 MV）。
- 删除项目：清 `<data_root>/director/<id>` 与 `<output>/director/<id>`；输出树清理 best-effort。

## 5. 文件改动清单

- `app/director.py`（新）：`DirectorStore`（id / 校验 / 原子写 / 列表 / 删除 / `media_dir` / `output_dir` / `output_media_dir`）、项目与资产/分镜的归一化、`DIRECTOR_ID_RE`、`MAX_PROJECT_BYTES`、`DIRECTOR_STAGES`、`stage_status` 迁移规则。
- `app/director_prompt.py`（新）：阶段系统提示与 JSON 契约、`build_stage_messages`、`parse_stage`、`normalize_outline/script/assets/shots`、`repair_instruction`、`format_compile_brief`、`asset_briefs_from_assets`、导演契约文本（从随包 `forest-laoli-h3` 或 `director.skillDir` 按阶段读参考文件、按 `charBudget` 截断）、`format_feed_package`（段 txt / 图槽表 / 清单.json 的内容生成）。
- `app/director_lint.py`（新）：D10 的阻断子集（字段 / 时间戳 / 时长 / 语言 / 标签 / 画幅 / 密度 / 词数 / 台词 / 定格 / 词根 / 槽位）。
- `app/directorservice.py`（新）：阶段门校验、资产出图（ideogram → upscale）后台线程、逐段渲染（提交 / 轮询 / 截帧 / 合成）、取消、`merge`、`reset_render`、`render_settings` 锁定、`export_feed`（写投喂包）、`skip_script_check`（链 2 留痕）、`_reconcile`（启动恢复）。
- `app/directorspec.py`（新）：`build_asset_spec`（ideogram）、`build_asset_upscale_spec`（upscale）、`build_shot_spec`（ref2va-multi，仿 `mvspec`）；帧数用自有的 `render_frames`（实际时长 × 24 向上吸 `5+17k`），不再复用 `app.mv.shot_frames`。
- `app/prompts.py`：`generate_director_stage()`；`_chat` 加 `max_tokens`/`temperature`/`timeout` 覆盖参数；`_stage_local_tokens()`；`busy` 只读属性；`ACTIONS` 不变（导演不走 `optimize`）。
- `app/prompt_h3.py`：`build_messages(..., extra_system: str = "")`；其余不动。
- `app/mvmedia.py`：`trim_shot(..., audio_segment=None)`（保留内嵌音轨）；`concat_shots(..., keep_audio: bool = False)`；现有 MV 调用行为不变。
- `app/paths.py`：`director_dir()`、`director_skill_dir()`（先随包 `resources/skills/forest-laoli-h3`，再设置）；`ensure_runtime_dirs()` 加 `director_dir()`。
- `app/config.py`：默认值加 `director` 段（`skillDir` / `refsPerStage` / `charBudget`）。
- `app/server.py`：payload 模型（`DirectorProjectPayload` / `DirectorPatchPayload` / `DirectorStagePayload` / `DirectorAssetPayload` / `DirectorShotPayload` / `DirectorRenderSettingsPayload` / `DirectorCompilePayload`）；`/api/director/*` 路由（含 `export/feed`、`script/skip`）；`_status_for` 加 `DIRECTOR_*`；`DirectorError` 处理器；ctx 组装 `director = DirectorStore(paths.director_dir(), output_dir_provider=settings.output_dir)` 与 `directorservice`；`directorservice.reconcile()`；`_before_render` 不动。
- 前端：`web/src/pages/Director.tsx`、`DirectorHome.tsx`（新；阶段面板内联在 `Director.tsx`，不另建 `components/director/`）；`web/src/styles.css`（`.director-*` 小样式）；`web/src/lib/router.ts`（Route / parseHash / `directorHash` / `rememberableHash`）；`web/src/App.tsx`；`web/src/components/Sidebar.tsx`；`web/src/lib/api.ts`；`web/src/lib/types.ts`；`web/src/lib/useEvents.ts`（`director.state`）。
- 资源：`resources/skills/forest-laoli-h3/`（**随包分发**上游 v3.3.1 全文：`SKILL.md`、`CHANGELOG.md`、`references/` 22 个、`scripts/h3_lint.py`、`scripts/tests/`，加 `LICENSE` 与 `README.md`，附 `SOURCE.md` 记录版本/commit/SHA256/许可/更新流程）；`resources/skills/director-contract/{SKILL.md, compact.md, SOURCE.md}`（新，自写精简契约兜底）。
- 文档：`docs/api.md`（`/api/director/*`、错误码、SSE 事件）、`docs/usage.md`（导演工作台一节、G0、依赖）、`docs/feature-list.md`、`features.md`、`design.md`、`docs/directory.md`、`AGENTS.md`（版本与 §1）、`docs/history.md`、`README.md`。
- 版本：`app/__init__.py`、`web/package.json`、`build.ps1`（默认 `-Version`）、`installer/installer.nsi`（`APP_VERSION` / `APP_VERSION4`）→ `0.21.0`；`build.ps1` / `installer.nsi` 保持 UTF-8 BOM。
- 测试：`tests/test_director_store.py`、`test_director_prompt.py`、`test_director_lint.py`、`test_director_spec.py`、`test_director_service.py`、`test_api_director.py`、`test_director_media.py`。

## 6. 测试计划

### 6.1 单元 / 夹具（不依赖 GPU）

- **存储**：id 生成与校验；损坏 `project.json` 跳过；4 MiB 上限；原子写；删除同时清两棵树（输出树 best-effort）；`stale` 传播。
- **阶段解析**：`outline/script/assets/shots` 的正常 JSON、围栏包裹、中文别名、缺字段 → `defects` 定位；`slot` 重复/越界；角色缺 `seed`；`textOnly` 降级；`role="frame"` 的 `anchor` 字段与 `anchorIds` 引用。
- **分镜约束**：`durationS` 4–15；`cuts[].at` 递增且 < 时长；首镜 `at=0`；引用未定义 Subject；同段同性别多说话人 warn；`anchorIds` 只允许 `frame` 资产、最多 2 张。
- **H3 编译**：`finalize` 的六段式与字段顺序；`labels` 按槽位 1..N；`asset_briefs` 来自 `definition` 且受 `sanitize_asset_briefs` 上限；`output_language` 恒为 `en`（即使设置为 `zh`）；`extra_system` 追加到 system 末尾且不破坏原有 system。
- **spec**：`build_asset_spec` 的 ideogram 字段（0 refs、英文 prompt、aspect/megapixels、png、euler/12、quant int8、无 H3 flag）；`build_asset_upscale_spec`（source/model/vae/scale=2/无 H3 flag）；`build_shot_spec`（refs 全槽位顺序、`audio=generate`、frames=`render_frames(durationS)`、`output.dir=raw/`、`output.name`、`prompt.fileMode`）；`MAX_SHOT_REFS` 内。
- **投喂包**：三件套文件名与内容；段 txt 剥壳（无 `**`/围栏、字段间空行、标签原样）；`清单.json` 的 `images` 全片等长同序、第 N 个即 `Picture N`；`图槽表.md` 每槽用途；UTF-8 无 BOM；前置未满足时 400。
- **剧本体检留痕**：链 2 `script/skip` 写 `scriptCheck.status="skipped"` + 时间；确认 `script` 后阶段轨迹含该记录；`assets/extract` 在 skipped 下可继续。
- **媒体**：`trim_shot(audio_segment=None)` 的 argv（`-map 0:v:0 -map 0:a:0?`、无第二输入、`-frames:v`、`-t`、保留 aac 参数）；`trim_shot` 传 wav 时 argv 与旧行为一致；`concat_shots(keep_audio=True)` 不含 `-an` 且带 aac 参数；`keep_audio=False` 仍含 `-an`。
- **机检**：D10 每个 code 至少一例；合法六段式零 fail；`warn` 不阻断确认。
- **服务**：阶段门（上游未确认拒绝）；渲染前置（LLM 忙 / 缺资产图 / 缺模型）；渲染锁（首段成功后 409）；`reset_render` 解锁；取消后不再提交后续任务；单段重跑只影响该段。
- **API**：每个端点 200/4xx 路径；`DirectorError` → `_status_for` 状态码；`director.state` SSE 事件名与载荷。
- **前端**：`tsc --noEmit`；`router.parseHash` 的 `#/generate/director/<id>`；`pnpm build`。

### 6.2 真机验收（tela 0.6.1 + Ideogram + RelayVSR x2 + H3）

- 一张角色三视图：Ideogram 4:3 @2.0 → 1632×1216 PNG → RelayVSR x2 → 3264×2432 PNG；场景 9:16 @2.0 → 2112×3776；道具 1:1 @1.0 → 1984×1984。
- 一条 8 s 分镜段：`ref2va-multi`、`audio=generate`、refs 按槽位、默认 `megapixels=0.5` + SelfLift ×2、截帧 `keepFrames`、产物可播放且带音轨；关闭 SelfLift 后实际尺寸回到所选 MP 的吸附值，产物仍可播放。
- 两段合成：成片时长 = 各段网格帧之和 / 24（6 s 段为 158 帧 / 6.583 s），音轨连续。
- 帧锚图：新增 `role="frame"` 资产 → Ideogram 出图 → RelayVSR x2 → 该段 refs 里占对应槽位，编译后的 `retention_analysis` / `<Picture N>` 对齐说明正确。
- 投喂包：`段01_8s_标题.txt` / `图槽表.md` / `清单.json` 落 `feed/`；`清单.json` 的 `images` 全片等长同序；txt 无 Markdown 标记、UTF-8 无 BOM。
- 命令/日志 argv 检查：资产 ideogram 无 H3 flag；超分只有 `render -i … --upscaler … -o …`；分镜只有 `ref2va-multi` 的正常参数。
- 记录到 `.tmp/`（不入库），写 `docs/history.md`。

## 7. 分阶段与风险

- **P1（本次设计范围）**：`DirectorStore` + 阶段服务 + 阶段提示词与解析 + 机检子集 + 资产出图（ideogram → upscale，纯文生图）+ 帧锚图 + 分镜段 + H3 编译 + 逐镜渲染与合成（默认 0.5 MP + SelfLift ×2，可改可关）+ 投喂包导出 + `/api/director/*` + 前端页面/路由/侧栏 + 随包 `forest-laoli-h3` 与 `SOURCE.md` + 内置精简契约 + 文档 + `0.21.0`。
- **P2（后续，可选）**：完整 H1–H42 机检（设置里指定 `h3_lint.py`，`run_capture` 调 `--json`）、T2VA 无图链、参考视频/音频槽、分集管理、剧本文件导入、资产「换装」重出、导演阶段的自定义模板、`H3-Highspeed` 30 s 档。

风险：

1. **技能随包分发的维护成本**：forest 是外部 MIT 仓库，更新要重算 SHA256 并同步 `SOURCE.md`；随包副本与用户 `director.skillDir` 可能版本不一致，需在 `options` 与阶段 meta 里显示当前技能版本与来源。`LICENSE` 必须随包保留。
2. **本地模型上下文不够**：`ctxSize=32768` 放不下 26 KB 的 `SKILL.md` + 参考文件 + 长剧本。按阶段裁参考文件（`charBudget`）、单段编译（不整片一次）、`fits_context` 检查后退到 `compact.md`；剧本超长按场次分次调用。
3. **云端 `maxTokens` 默认 4096 太小**：阶段调用统一 `min(32768, max(8192, maxTokens))`，并在 `options` 里提示当前上限；输出被截断（`finish_reason == "length"`）时明确报 `DIRECTOR_OUTPUT_TRUNCATED` 而不是当解析失败。
4. **Ideogram / RelayVSR 权重缺失或 gated**：`options` 做就绪检查，缺失时资产阶段阻断并给下载入口；不做静默降级。
5. **H3 9 图预算被角色 3View 吃光**：槽位按优先级分配，超限降级文字档；UI 显示 `N/9`；机检 H5/H36 抓「定义未用 / 引用未定义」。
6. **跨段槽位错位**：全片同一 refs 列表、同一槽位顺序，`director_lint` 的 `D_LINT_SLOT` 逐段核对；编译时标签由槽位生成，不允许 LLM 自编编号。
7. **H3 回归**：改动集中在新增分支；`prompt_h3.build_messages` 只加可选参数；`mvmedia` 的扩展保持旧参数默认值，跑全量 pytest。
8. **音频合成**：MV 的 `concat_shots` 带 `-an`、`trim_shot` 需要独立音频输入；两处必须扩参并写黄金 argv 测试，否则成片会静音或截帧失败。
9. **LLM 与渲染互斥**：编译是同步 POST，渲染是后台线程；渲染前检查 `prompts.busy()`，`_before_render` 兜底取消；避免「编译中被渲染打断」造成半截提示词。
10. **非 ASCII 路径**：资产/分镜文件名只用 ASCII 槽位号与序号；中文名只在 JSON/UI；项目目录在 `<output>` / `<data_root>` 内，不触发 `pathalias` 的额外分支。
11. **耗时**：一段 8 s 的 H3 生成 + 每张资产一次 Ideogram 与一次超分，整链时间与显存占用高；UI 按段显示进度，支持单段重跑与停止；不并发提交。

## 8. 已确认决策与实现计划待办

以下六项已在 2026-12-28 确认，设计已按此调整：

1. **技能分发**：`forest-laoli-h3` 随应用分发，取上游最新版（MIT，当前 `v3.3.1` / commit `b7618696e8fa699585842a0aeead87c64207fdaa`），放 `resources/skills/forest-laoli-h3/` 并附 `LICENSE`、`SOURCE.md`（版本 / commit / 逐文件 SHA256 / 更新流程）。
2. **完整机检**：`h3_lint.py` 接入放 **P2**（设置里指向本机或随包脚本，`run_capture` 调 `--json`，默认关闭）；P1 只落 `app/director_lint.py` 的阻断子集。
3. **资产出图**：**P1 纯文生图**（0 张参考图），不挂参考槽。
4. **帧锚图与投喂包**：都进 **P1**——资产 `role` 增加 `frame`（`anchor` = `first`/`last`/`composition`），分镜段 `anchorIds` 引用；`POST …/export/feed` 导出三件套到 `<output>/director/<id>/feed/`。
5. **渲染默认**：`0.5 MP` + SelfLift ×2 默认开启，参数可改，SelfLift 可禁用；`options` 返回启用 / 禁用两种实际尺寸。
6. **链 2 剧本体检**：默认执行，可跳过，跳过写 `scriptCheck = {status: "skipped", at, by}` 留痕；确认 `script` 时把该记录带进阶段轨迹，不阻断资产阶段。

留待实现计划确定（不改变设计）：

- 资产「一致性重出」是否在 P2 引入参考槽（P1 纯文生图，重出只改 seed / prompt）。
- `durationTier` 只是 LLM 切分提示，不强制每段相等；实现计划里确认 UI 文案（「目标时长档，实际每段可不同」）。
- 真机验收时记录 9:16 下 0.5 MP + SelfLift ×2 的实际耗时 / 显存，必要时把默认值作为后续可调项写进 `docs/history.md`（默认值不变）。
