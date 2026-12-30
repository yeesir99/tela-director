# 图像 / 视频超分（图像与视频超分工具）设计

> 状态：设计稿，已确认方案，待评审后落实现计划。日期：2026-12-27。基线：Tela Desktop `0.19.1`。
> 范围：新增独立工具页 `#/tools/upscale`（图像 / 视频超分），并在产物处提供进入该工具的入口。本次只落设计文档，不改代码。
> 参考：<https://github.com/sfumato-ai/tela> 的 `tela render --upscaler`；tela `0.6.1` 实测与 `render --help`；HF 仓库 `Comfy-Org/RelayVSR`、`Comfy-Org/SeedVR2`；本机 `F:\Workspace\tela-windows-x86_64-cu134-0.6.1\bin\tela.exe`。

## 摘要

- 新增一个**独立工具页** `#/tools/upscale`，做图像 / 视频超分，复用现成的任务队列、校验、模型下载中心与作品库，不往工作台里塞新表单。
- 对应后端新增隐藏模式 `upscale`：`tela render -i <source> --upscaler <模型/参数> -o <out>`。**独立超分不加载采样栈**：不发 `--checkpoint`、`--prompt`、`--prompt-neg`、采样器、`--ref`、首尾帧、`--audio`、`--width/--height/--size`、`--frames`（视频）等。
- 引擎门控：`--upscaler` 自 tela **0.5.19** 起可用（`UPSCALE_MIN_ENGINE = (0, 5, 19)`）；本地 0.6.1 的 `render --help` 上有 `--upscaler`。`capabilities.upscaler` 按版本门给，`CAPABILITY_PROBE_VERSION` 5 → 6。
- 模型：新增清单角色 `upscale`（`upscale_models/` 目录）+ `vae/` 下的 upscaler VAE；RelayVSR（x2 / x4）与 SeedVR2（3B / 7B）共 7 个文件写进 `resources/models/manifest.json`，全部 `optional: true`、`packs: []`（不进任何下载包，用户按需在下载中心勾选）。
- 应用传**绝对路径**给 `--upscaler`（别名只在 `upscale_models/` 下按名查找，绝对路径永远可用）；VAE 用 `:vae=<绝对路径>`。
- 新增规则 **37**（`V37_*`）做 upscale 专属校验；既有 V03/V04/V05/V17 等规则对 `upscale` 模式跳过，避免误伤（图像源 frames=1、视频源不改几何）。
- **入口补充**：图像 / 视频生成的任务详情页「产物」列表和作品库详情页增加「超分」按钮，把产物路径带进超分工具页（`#/tools/upscale?source=<encodeURIComponent(path)>`）。哈希查询参数天然可深链，不需要新后端端点、存储或 sessionStorage。
- 版本：应用 `0.19.1` → **`0.20.0`**（四处同步：`app/__init__.py`、`web/package.json`、`build.ps1`、`installer/installer.nsi`）。
- 本次只写设计；实现按 `docs/superpowers/plans/` 单独出计划。

## 1. 现状与约束

### 1.1 引擎契约（tela 0.6.1 实测）

- 超分是 `render` 的一个模式：`tela render -i <path> --upscaler <name|path|off>[:x<scale>][:vae=<path>][:quant=int8|bf16][:detail=<0..1>][:interval=<n>][:color-fix=lab|wavelet|adain|off][:batch=<4k+1>][:overlap=<n>][:tile=<px>][:tile-overlap=<px>][:noise=<f>][:seed=<n>] -o <out>`。
- 输出：后缀跟输入种类走——图片源出 `.png`，视频源出 `.mp4`；**视频保持原生 FPS / 帧数，原音频（AAC）保留**。实测：1400×400 图像 x2 → 2800×800 PNG，峰值显存 6.50 GiB、约 2.3 s；320×180 / 24 fps / 6 帧视频 → 640×360 / 24 fps / 6 帧且音轨保留，峰值 6.40 GiB。
- 实测要点：
  - 图片源必须 `frames == 1`；视频源不能输出 `.png`（引擎拒绝）。
  - **不要发 `--audio`**：`audio=none` → `unsupported extra option`；`audio=copy` → `unsupported --ref extension ''`。视频音轨自动保留，不需显式参数。
  - `--width/--height` 会覆盖最终输出尺寸（独立超分里省略，让引擎按输入 × 倍率算）；`--frames` 对视频被忽略。
  - 可共存：`--seed`、`--crf`、`--pix-fmt`、`--metadata none`、`--name`、`--preview on`。
  - 引擎拒绝：`--upscaler` 与 `--dub`、`--latent-upscaler`、主 upscaler checkpoint 同用；2D upscaler 要求 `frames == 1`，3D 要求 `frames > 1`。
  - RelayVSR 的 `:x<scale>` 必须与 checkpoint 的倍率一致（x2 模型只能 `:x2` / x4 只能 `:x4`）；`x1.5/x3/x8/x1` 被拒；`:x0` 会报 `--prompt is missing`。倍率范围 `(0, 8]`；SeedVR2 的 `:noise` 范围 `[0, 2]`。
- 引擎别名（`relayvsr` / `relayvsr-x2` / `relayvsr_x2` / `relayvsr-x4` / `relayvsr_x4` / `seedvr2` / `seedvr2-3b` / `seedvr2-7b` / `seedvr2-7b-sharp`）本质是 `upscale_models/` 下的文件名查找；**绝对路径永远可用**，所以应用统一传绝对路径，不依赖别名解析。VAE 自动发现认 `vae/relayvsr/<file>` 或扁平 `vae/<file>`。
- tela 0.6.1 安装目录里没有 upscaler 文档；结论来自 `render --help` 与真机实测。

### 1.2 应用侧现状

- 模式是 `app/spec.py` 的 `MODE_IDS` 17 个（含 `ideogram`）；`IMAGE_MODES` 只含两个 H3 图片模式；`VIDEO_MODES = MODE_IDS - IMAGE_MODES - {refmod, quantize, dub, ideogram}`。**没有 `upscale` 模式**。
- `_base_spec()` 没有 `upscale` 段；`default_spec` 对未知模式抛 `SPEC_MODE_INVALID`。
- `app/command.py` **没有 `-i` / `--input` 的拼装**（grep 确认）：所有 render 都走 `_render_argv`，且无条件拼 H3 参数（`--checkpoint`、`--image-vae`、`--shift`、`--audio`、`--ref`…）。独立超分必须走**白名单式**新函数，否则 H3 字段会误传给引擎。
- `app/runner.py` 的 `submit` 有 `is_storyboard` / `is_refmod` / `is_replay` 分支；**没有 upscale 分支**。`build_spec_args` 也无 upscale 分派。
- 校验规则最高 **36**（`_rule_ideogram`）；`PROMPTLESS_MODES = {"storyboard","refmod","replay","dub"}`；`_rule_frames` / `_rule_dimensions` / `_rule_output_kind` / `_rule_vram_budget` / `_rule_lcm_lora` 都按 H3 假设跑，upscale 会误报。
- `app/models.py` 的 `ROLE_DIRS` 有 `diffusion` / `text_encoder` / `vae` / `lora` / `refmod` / `latent_upscaler`，**没有 upscale 角色**；`app/manifest.py` 的 `VALID_ROLES` 同理。
- `app/modelplan.py` 的 `required_model_ids` 对 H3 要求 checkpoint / 文本编码器 / 视频 VAE；upscale 没有这些，必须单独分支，否则校验会报「缺文本编码器」。
- 前端：`web/src/pages/Tools.tsx` 已有 5 张工具卡；`web/src/lib/router.ts` 的 `Route` 与 `parseHash` 没有 `upscale`；`JobDetail` / `ArtifactList` 只给「定位 / 在作品库查看」，没有「超分」；`Library` 详情操作区没有「超分」。
- `app/server.py` 的 `_spec_asset_paths` 负责「草稿预览可访问的素材路径」白名单；`app/pathalias.py` 的 `engine_paths` 负责「会进 ffprobe/ffmpeg 的素材路径」。两者都没有 `upscale.source`。
- 本地可用权重：`E:\Workspace\ComfyUI\models`（`TELA_MODELS`）下有 RelayVSR x2/x4 + 两个 RelayVSR VAE；**没有 SeedVR2**。本机 `TELA_MODELS` 指向 ComfyUI 只读目录，扫描走只读复用路径。

## 2. 目标与非目标

### 2.1 目标

- 打开 `#/tools/upscale`（或从任务详情 / 作品库点「超分」带产物路径进来），选好源文件与超分模型，一键入队，产物进作品库。
- 默认模型 RelayVSR ×2（`relayvsr_x2_lightx2v_int8_convrot.safetensors` + 对应 x2 VAE）；可选 x4、SeedVR2 3B、SeedVR2 7B。
- 图像源、视频源都能跑；视频保留帧数 / 帧率与音轨，不重新编码采样。
- 引擎 < 0.5.19 时给明确阻断（`V37_ENGINE`），而不是拼出必然失败的 argv。
- 下载中心能看到 7 个超分权重的条目并按需下载（不进默认包）；资产页「超分模型」分组展示扫描结果。
- 任务详情产物与作品库详情的「超分」入口能把产物带到超分工具页并预填源文件。
- 不改 H3 / Ideogram / 故事板 / RefMod / 配音 / 局部重绘的既有行为。

### 2.2 非目标

- 不做 `--upscaler off`、`--latent-upscaler` 组合、upscaler + checkpoint 同用、`--dub` + `--upscaler` 这些组合（规则 block）。
- 不做 SeedVR2 的多帧（3D）跨帧一致性参数（`:interval` / `:batch` / `:overlap`）的前端细调——作为高级参数透传一部分即可（见 D8）。
- 不做自动选择倍率（按源尺寸推）、不做批量超分、不做与 `--extend` / 故事板 / 局部重绘的组合。
- 不做「超分结果与原图并排对比」页（可选 P2，复用 `BeforeAfterCompare`）。
- 不打包、不改版本号以外的发布动作（本次仅设计）。

## 3. 关键决策

### D1：独立工具页 `#/tools/upscale`，后端是隐藏模式 `upscale`

- `MODE_META["upscale"]`：`label: "图像/视频超分"`、`output: "png/mp4"`、`p0: false`、`requires: ["upscaleSource"]`、`inputs: ["upscaleSource"]`、`"hidden": True`。
- 不进 `ModePicker`（跟 `replay` / `dub` 一样隐藏，加注释说明）；用户从工具页 / 产物入口进。
- 不进 `IMAGE_MODES` / `VIDEO_MODES`；从 `VIDEO_MODES` 的集合差里显式排除 `upscale`（否则会被当视频模式跑 H3 帧数规则）。
- 工具页第 6 张卡「图像 / 视频超分」→ `#/tools/upscale`；`usePageMeta` 文案补上「超分」。

### D2：超分 argv 是独立白名单，不发 H3 参数

- 新增 `build_upscale_args(spec, *, output_path=None) -> list[str]`，只拼：
  `render`、`-i <source>`、`--upscaler <token>`、`-o <out>`，以及可选的 `--seed`、`--crf`、`--pix-fmt`、`--metadata none`、`--name`。
- `<token>` 的拼装：`<绝对模型路径>`，有倍率时 `:x<scale>`，有 VAE 时 `:vae=<绝对VAE路径>`，其它高级项按 D4。**绝不**发：`--checkpoint`、`--prompt`、`--prompt-neg`、`--ref`、`--first-frame`、`--last-frame`、`--audio`、`--width`、`--height`、`--size`、`--frames`（视频源）、`--sampler`、`--steps`、`--cfg`、`--shift`、`--knots`、`--guidance`、`--slg`、`--dial`、`--lora`、`--text-encoder`、`--dwd-adapter`、`--image-vae`、`--latent-upscaler`、`--canvas`/`--mask`、`--window-*`、`--extend`、`--refmod`、`--shots`、`--dub`、`--upscaler off`。
- 供 `preview_command` 用：upscale 分支走 `promptPath: ""`（跟 replay 一样没有提示词文件），`outputPath` 用 `default_output_path(spec)`。
- `build_spec_args` 增加 `mode == "upscale"` 分派到 `build_upscale_args`；`_render_argv` 的分派也能命中（或者 `build_spec_args` 在更早处早退，看实现时哪条路径更干净——两者都要覆盖，测试钉死）。
- 输出路径后缀：`default_output_path` 对 `upscale` 按 `upscale.source` 的媒体种类给 `.png` 或 `.mp4`（不看 `output.frames`，因为视频源 `frames` 在 spec 里是 0）。
- **黄金 argv 测试**（图像源 / 视频源 / 带 VAE / 带倍率 / 高级参数）钉死「不含任何 H3 参数」。

### D3：引擎能力按 `0.5.19` 版本门

- `app/engine.py`：`CAPABILITY_PROBE_VERSION` 5 → **6**；缓存回填与数据字典各加一项 `"upscaler": version_key(version) >= (0, 5, 19)`。
- `app/validate.py`：`UPSCALE_MIN_ENGINE = (0, 5, 19)`；`V37_ENGINE` 在引擎版本 < 0.5.19（或 `capabilities.upscaler` 为 false）时 block。
- 不依赖 `--help` 里的 `--upscaler` 字样（旧版本也可能能识别；版本门更稳定）。注意 `--upscaler` 目前只出现在 `_rule_latent_upscale` 的冲突集合里（第 2444 行附近），**不在 V27 的允许集合**；`--help` 若未列出它会被 V27 误报。处理：把 `--upscaler` 加进 `HIDDEN_FLAGS`（与 `--snapback` 的 mode 特判同理），并写一条测试钉死。

### D4：Spec 新段 `upscale` 与归一化

- `_base_spec()` 加：
  ```json
  "upscale": {
    "source": "",
    "model": "",
    "vae": "",
    "scale": 2,
    "quant": "",
    "detail": null,
    "colorFix": "off",
    "noise": null,
    "seed": null,
    "tile": 0,
    "tileOverlap": 0,
    "batch": 0,
    "overlap": 0,
    "interval": 0
  }
  ```
  实际字段以 `default_spec("upscale")` 为准；`prepare_spec` 归一化时清掉无关字段。
- `default_spec("upscale")` 的模型**默认留空字符串**，由前端在加载默认 spec 后按模型扫描结果挑第一个可用项（与现有工作台「不预填 checkpoint」一致，避免写死某台机器的路径）；扫描为空时工具页显示「未选择模型」并给「去资产页 / 下载中心」的引导。`output`：`frames: 0`（视频源）、`metadata: "none"`；`prompt` 空；`audio: none`。
  - 备注：`output.frames` 在 upscale 里只是占位，`prepare_spec` 会按源种类设（图像 1 / 视频 0）；`default_output_path` 不看它。
- `prepare_spec` 的 `upscale` 归一化：
  - 清 `refs` / `firstFrame` / `lastFrame` / `prompt.text` / `prompt.negative` / `latentUpscale`（外键残留不让它泄漏进 argv）/ `model.checkpoint`、`preset`、`loras`、`sampling` / `audio`；
  - **不**做 width/height/size 的 32 吸附（引擎按输入倍率算输出）；`output.size` 保留为空；
  - 如果 `upscale.source` 是图像 → `output.frames = 1`；视频 → `output.frames = 0`（占位）；
  - **不**发 `durationS`。
  - 保留 `output.name` / `output.dir` / `output.seed` / `output.crf` / `output.pixFmt` / `output.metadata`，因为 argv 要用。
- `upscale.model`：清单里能解析到的绝对路径，或者用户手选的文件路径。`upscale.vae` 可空 → 若空且清单里有对应 VAE 的自动发现目录，交给引擎自动发现（`vae/relayvsr/...`）。应用不猜 VAE；UI 给「VAE（可留空自动发现）」字段。

### D5：模型角色、清单与下载

- `app/models.py`：`ROLE_DIRS["upscale"] = ("upscale_models",)`；`ROLE_LABELS["upscale"] = "超分模型"`。
- `app/manifest.py`：`VALID_ROLES` 加 `"upscale"`。
- `resources/models/manifest.json`：追加 7 条（`optional: true`、`packs: []`、`role: "upscale"`、`target: "upscale_models"` 或 `"vae"`），以 HF 核实过的字节数与 sha256 为准：
  | id | repo / file | target | 大小 |
  |---|---|---|---|
  | `upscale-relayvsr-x2` | `Comfy-Org/RelayVSR` · `diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors` | `upscale_models` | 5,163,295,248 |
  | `upscale-relayvsr-x4` | `Comfy-Org/RelayVSR` · `diffusion_models/relayvsr_x4_int8_convrot.safetensors` | `upscale_models` | 5,164,179,952 |
  | `upscale-relayvsr-vae-x2` | `Comfy-Org/RelayVSR` · `vae/relayvsr_flash_vae_x2_fp32.safetensors` | `vae` | 127,759,464 |
  | `upscale-relayvsr-vae-x4` | `Comfy-Org/RelayVSR` · `vae/relayvsr_flash_vae_x4_fp32.safetensors` | `vae` | 127,759,784 |
  | `upscale-seedvr2-3b` | `Comfy-Org/SeedVR2` · `diffusion_models/seedvr2_3b_int8_convrot.safetensors` | `upscale_models` | 3,458,259,704 |
  | `upscale-seedvr2-7b-sharp` | `Comfy-Org/SeedVR2` · `diffusion_models/seedvr2_7b_sharp_fp16.safetensors` | `upscale_models` | 16,480,583,960 |
  | `upscale-seedvr2-vae` | `Comfy-Org/SeedVR2` · `vae/seedvr2_ema_vae_fp16.safetensors` | `vae` | 501,324,814 |
  `license: "Apache-2.0"`、`homepage` 用对应 HF 页；`precision` 按文件名（int8 / fp16 / fp32）。sha256 用已核实的值。
- `app/modelplan.py`：`required_model_ids` 加 upscale 分支：只返回被选中的 `upscale.model` 对应 id 与 `upscale.vae` 对应 id（默认空时给 RelayVSR x2 + 其 VAE）；**不**返回 H3 的 text_encoder / video_vae / audio_vae。
- 资产页 / 下载中心角色排序加 `upscale`（`DownloadCenter.tsx`、`ModelFiles.tsx`、`Assets.tsx` 的 `ROLE_ORDER` / `ROLE_LABELS`）。
- `app/server.py` 的 `_spec_asset_paths` 加 `upscale.source`、`upscale.model`、`upscale.vae`，让草稿预览 / 媒体白名单能访问它们；`app/pathalias.py` 的 `engine_paths` 与 rewrite 循环加 `upscale.source`（引擎要做媒体解复用）。
- 不往 `packs` 加（用户按需勾选）；不改变任何现有包的构成。

### D6：规则 37（`V37_*`）

- 新增 `_rule_upscale`（规则号 **37**），在 `validate_spec` 的 dispatch 里挂在 `_rule_ideogram` 旁边；只有 `mode == "upscale"` 或 `upscale` 模式特有的情况才进。
- 既有规则对 `upscale` **跳过**（避免 H3 假设误杀）：`_rule_frames`（视频源 frames=0 不在 17k+5 网格）、`_rule_dimensions`、`_rule_output_kind`（输出名后缀跟源种类）、`_rule_vram_budget`（INT4 建议不适用）、`_rule_lcm_lora`、`_rule_quant_checkpoint` / `_rule_quant_arch`。`_rule_models` 仍跑（但 `required` 不含 checkpoint，`missing_models` 不报 checkpoint 缺失）。
- 规则表：
  | code | 级别 | 条件 |
  |---|---|---|
  | `V37_SOURCE_REQUIRED` | block | `upscale.source` 为空 |
  | `V37_SOURCE_MISSING` | block | 源文件不存在 / 不是媒体文件 |
  | `V37_SOURCE_KIND` | block | 源是音频或未知类型（只接受图像 / 视频） |
  | `V37_MODEL_REQUIRED` | block | `upscale.model` 为空 |
  | `V37_MODEL_MISSING` | block | 模型文件不存在 |
  | `V37_MODEL_KIND` | block | 选中的模型不是 upscaler 权重（按文件名/角色判断） |
  | `V37_SCALE` | block | 倍率不在 `(0, 8]`，或 RelayVSR 的倍率与文件名里的 x2/x4 不一致 |
  | `V37_VAE` | block | 指定了 `upscale.vae` 但文件不存在 |
  | `V37_VIDEO_OUTPUT` | block | 视频源输出名是图片扩展名，或图像源输出名是视频扩展名（`prepare_spec` 已按源种类定后缀，这里拦用户手填冲突） |
  | `V37_ENGINE` | block | 引擎 < 0.5.19（或 `capabilities.upscaler` 为 false） |
  | `V37_QUANT` | block | `upscale.quant` 不在 `{"", "int8", "bf16"}` |
  | `V37_NOISE` | block | `upscale.noise` 不在 `[0, 2]`（SeedVR2 限定），或对 RelayVSR 设置了 noise |
  | `V37_CONFLICT` | block | `latentUpscale.enabled`、`dub`、主 checkpoint 等冲突项被残留 |
- `V37_ENGINE` 的 hint 指向 `#/settings/engine`；`V37_MODEL_MISSING` 的 hint 带「去下载」（若清单有对应 id），跟 V22 的下载 offer 一致。
- `PROMPTLESS_MODES` 加 `"upscale"`；`_rule_prompt_required` 跳过。
- `HIDDEN_FLAGS` 加 `"--upscaler"`（见 D3）；若有 help 未暴露的 upscale 参数也一并处理，并写测试钉死。
- `_rule_serve` 照常 warn（serve 运行时本地渲染争显存）。

### D7：Runner / 提交路径

- `app/runner.py` 的 `submit`：`is_upscale = mode == "upscale"`；argv 分派与 `shown` 分派都加 `build_upscale_args` 分支。
- 不追加 `--preview`：`engine.previewArgs` 只在非 upscale 的 body 上追加（引擎的采样预览对独立超分没有意义，HUD 只报进度）。采样预览解码也跳过（`preview_decoder` 只对非 upscale 创建）。
- `_collect_artifacts` 照常收集（按 `output_path` 与 `-o`）；upscale 输出 `.png`/`.mp4` 都在可识别后缀内。
- 任务标题：`超分 · <源文件名>`。

### D8：前端超分页（`web/src/pages/Upscale.tsx`）

- 复用 `Dub.tsx` 的形态：`usePageMeta`、`spec` 状态（从 `api.defaults("upscale")` 加载）、去抖 `useValidation` / `useCommandPreview`（`{keepPrevious: true}`）、`useModels` / `roleOptions`、`useMutation` 提交 → `toast.success` + `onNavigate(queueHash(job.id))`。
- 布局三卡：
  1. **源素材**：`probeAssets` + `api.mediaUrl` 预览（图/视频）；「选择文件」「从作品库选」（`LibraryPickerDialog`）；显示类型 / 尺寸 / 帧数 / 大小；清空。
  2. **超分模型**：模型下拉（`role: "upscale"` 的角色选项；默认 RelayVSR x2，若扫描不到则提示去资产页 / 下载中心）；倍率（1.5/2/4 或按模型固定）；VAE（可留空自动发现）；量化（auto / int8 / bf16）；高级折叠（detail / colorFix / noise / seed / tile / tileOverlap / batch / overlap / interval）。
  3. **输出与校验**：输出目录 / 文件名（来自 `output.name` / `nameTemplate`），校验 Issue 列表，命令预览（`CommandBlock`），提交按钮（`blocks === 0` 才可点）。
- 接收 `initialSource`：默认 spec 加载完成后，把 `upscale.source` 写成 `initialSource`。**不自动提交**；允许清空 / 改选。`App` 传 `key={route.source ?? ""}` 让不同入口重新挂载。
- `Spec` 类型加 `upscale` 段；`SpecModeMeta` 类型加 `hidden?: boolean` 和 `requires` 里的 `upscaleSource`。
- 空态：源为空时仍显示模型与输出卡，校验给 `V37_SOURCE_REQUIRED` block；提交按钮 disabled 并说明。

### D9：入口（产物 → 超分工具页）

- 哈希协议：`#/tools/upscale`（不带源）或 `#/tools/upscale?source=<encodeURIComponent(path)>`。
- `web/src/lib/router.ts`：
  - `Route` 加 `| { name: "upscale"; source?: string }`；
  - `parseHash` 的 `tools` 分支：先拆 `?query`（当前 parser 只按 `/` 切，**不处理 `?`**，必须先把 `clean` 的 query 剥掉再按 `/` 切，用 `URLSearchParams` 取 `source`）；
  - 新增 `upscaleHash(source?: string)`：无 source 返回 `#/tools/upscale`，有则 `#/tools/upscale?source=` + `encodeURIComponent(source)`；
  - `rememberableHash` **不**加 `upscale`（跟其它工具子页一致，不记忆）。
- `App.tsx` 的 switch：`case "upscale": return <UpscalePage key={route.source ?? ""} initialSource={route.source ?? ""} onNavigate={navigate} />;`。
- `web/src/components/queue/LogPanel.tsx` 的 `ArtifactList`：加可选 `onUpscale?: (path: string) => void`；只对图像 / 视频产物显示「超分」按钮（`isImage` / `isVideo` 判定）。
- `JobDetail.tsx`：props 加 `onUpscale?: (path: string) => void`；产物区透传。
- `Queue.tsx`：`onUpscale={(path) => { window.location.hash = upscaleHash(path); }}`。
- `Library.tsx`：详情操作区加「超分」按钮（`detail.kind` 为 image / video 才显示），文件不存在时禁用；点击 `onNavigate(upscaleHash(detail.path))`。
- `Sidebar.tsx`：`renderItem` 的 active 判断加 `route.name === "upscale"` 归到「工具」；顺手修掉现有 `dub` / `inpaint` / `refmod` / `prompt-assistant` 未高亮的缺口（同一处）。

### D10：校验误伤与数据流

- `server.py` 的 `_spec_asset_paths` 加 `upscale.source` / `model` / `vae`，确保从作品库 / 队列带进来的源路径在草稿预览白名单里；否则刷新页面后的预览会 403。
- `pathalias.py` 对非 ASCII 源路径同样做绕道（`engine_paths` + rewrite）。
- `estimate.py`：upscale 估算是粗略值——RelayVSR 约 6.5 GiB 峰值，SeedVR2 3B 约 18.4 GiB、7B 更大；耗时 RelayVSR 约 3 s / 73 帧 4MP，SeedVR2 63–77 s。`notes` 注明是实测区间。
- 草稿：upscale 页使用 `api.defaults("upscale")`，不写工作台草稿（跟其它工具页一致）；若用户从队列「一键复现」到 upscale，`renderspec` 的映射在 P1 不做（非目标），只提示不支持。

## 4. 接口与数据

### 4.1 Spec 形状

```json
{
  "mode": "upscale",
  "upscale": {
    "source": "D:/media/clip.mp4",
    "model": "D:/models/upscale_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
    "vae": "D:/models/vae/relayvsr/relayvsr_flash_vae_x2_fp32.safetensors",
    "scale": 2,
    "quant": "",
    "detail": null,
    "colorFix": "off",
    "noise": null,
    "seed": null,
    "tile": 0,
    "tileOverlap": 0,
    "batch": 0,
    "overlap": 0,
    "interval": 0
  },
  "output": { "dir": "", "name": "", "frames": 0, "seed": -1, "crf": 16, "pixFmt": "yuv420p", "metadata": "none" },
  "prompt": { "text": "", "negative": "", "fileMode": true },
  "audio": { "mode": "none", "path": "" }
}
```

- `output.frames` 对图像源是 1、视频源是 0；`prepare_spec` 按 `upscale.source` 的 `media_kind` 定。
- 其余 H3 段（`model`、`refs`、`sampling`、`latentUpscale`、`dials`、`quant`、`accel`）在 upscale 下保持默认 / 空，argv 不读它们。

### 4.2 API

- 无新增端点：复用 `/api/spec/defaults?mode=upscale`、`/api/validate`、`/api/command/preview`、`/api/jobs`、`/api/models`、`/api/assets/probe`、`/api/media/*`。
- `/api/spec/modes` 自然多出 `upscale` 一条（`MODE_META` 自动透传，带 `hidden: true`）。
- 草稿预览路径白名单：`_spec_asset_paths` 已覆盖。

### 4.3 路径与文件名

- 默认输出名：`output.name` 为空时用 `nameTemplate`（默认 `{mode}_{seed}` → `upscale_-1`）；建议工具页默认 `output.name` 留空并在前端展示「自动命名 / 手填」。后缀按源种类。
- 源文件名带中文：`pathalias` 负责绕道。

## 5. 文件改动清单

- `app/spec.py`：`MODE_IDS` 加 `"upscale"`；`MODE_META["upscale"]`（hidden）；`VIDEO_MODES` 排除；`_base_spec()` 的 `upscale` 段；`default_spec("upscale")`；`prepare_spec` 的 upscale 归一化（清冲突段、按源种类定 `output.frames`、不吸附几何）。
- `app/command.py`：`build_upscale_args()`；`_render_argv` / `build_spec_args` 分派；`default_output_path` 按源种类给后缀；`preview_command` 的 upscale 分支（空 `promptPath`）。
- `app/validate.py`：`UPSCALE_MIN_ENGINE`、`_rule_upscale`（规则 37）、dispatch 挂载、`PROMPTLESS_MODES` 加 `"upscale"`、`_rule_frames` / `_rule_dimensions` / `_rule_output_kind` / `_rule_vram_budget` / `_rule_lcm_lora` / `_rule_quant_*` 跳过 upscale、flags 允许集合。
- `app/runner.py`：`submit` 的 `is_upscale` 分支（argv / shown / 错误文案）；不追加预览参数。
- `app/engine.py`：`CAPABILITY_PROBE_VERSION` 6；`capabilities.upscaler`（缓存分支 + 数据字典）。
- `app/models.py`：`ROLE_DIRS` / `ROLE_LABELS` 加 `upscale`。
- `app/manifest.py`：`VALID_ROLES` 加 `"upscale"`。
- `resources/models/manifest.json`：追加 7 条（sizes/sha256 见 D5）。
- `app/modelplan.py`：`required_model_ids` 的 upscale 分支。
- `app/server.py`：`_spec_asset_paths` 加 upscale 路径。
- `app/pathalias.py`：`engine_paths` + rewrite 循环加 `upscale.source`。
- `app/estimate.py`：upscale 估算分支 + notes。
- 前端：`web/src/pages/Upscale.tsx`（新）、`web/src/pages/Tools.tsx`（第 6 张卡 + meta）、`web/src/lib/router.ts`（Route / parseHash / upscaleHash）、`web/src/App.tsx`（分派）、`web/src/lib/types.ts`（`Spec.upscale`、`SpecModeMeta.hidden`）、`web/src/components/queue/LogPanel.tsx`（`ArtifactList.onUpscale`）、`web/src/components/queue/JobDetail.tsx`（`onUpscale`）、`web/src/pages/Queue.tsx`、`web/src/pages/Library.tsx`、`web/src/components/Sidebar.tsx`、`web/src/components/workbench/ModePicker.tsx`（注释说明隐藏）。
- 测试：`tests/test_spec.py`（`test_every_mode_declares_which_material_slots_it_uses` 的 `allowed` 加 `upscaleSource`；`test_blank_prompt_is_ignored_by_promptless_modes` 加 `upscale`；`test_mode_meta_covers_every_mode` 自然通过）；新增/扩充 `tests/test_command.py`（upscale 黄金 argv）、`tests/test_validate.py`（V37 各码）、`tests/test_engine.py`（capabilities.upscaler 0.5.18 / 0.5.19）、`tests/test_modelplan.py`（upscale 不返回 H3 条目）、`tests/test_models.py` / `tests/test_manifest.py`（role 与清单 7 条）。
- 文档：`docs/api.md`（模式数 17 → 18、规则 36 → 37）；`docs/usage.md`（「36 条硬约束」→ 37，加超分一节）；`docs/feature-list.md`；`features.md`（规则表 §6、模式矩阵 §7）；`design.md`；`docs/directory.md`（路由 / 页面 / 目录）；`AGENTS.md`（版本与 §1；规则数）；`docs/history.md`；`README.md`；`resources/models/manifest.json` 已在上面。
- 版本：`app/__init__.py`、`web/package.json`、`build.ps1`（默认 `-Version`）、`installer/installer.nsi`（`APP_VERSION` / `APP_VERSION4`）→ `0.20.0`；`build.ps1` / `installer.nsi` 保持 UTF-8 BOM。

## 6. 测试计划

### 6.1 单元 / 夹具（不依赖 GPU）

- Spec：`default_spec("upscale")` 的字段/默认；`prepare_spec` 的对图像/视频源 `output.frames`、几何不吸附、冲突段清空、旧草稿带 H3 字段不报错。
- 命令：图像源黄金 argv（无任何 H3 flag、`.` 后缀 `.png`）、视频源（`.mp4`、无 `--frames`）、带 VAE / 倍率 / 高级参数；`preview_command` 的 upscale 分支 `promptPath == ""`；`default_output_path` 按源种类。
- 校验：V37 每个 code 一条；H3 / Ideogram / 故事板 / RefMod / 配音 / 局部重绘的既有测试全绿、不出现 V37；引擎 0.5.18 → `V37_ENGINE` block，0.5.19+ 通过；`PROMPTLESS_MODES` 的 `test_blank_prompt_is_ignored_by_promptless_modes` 加 upscale。
- engine：`capabilities.upscaler` 版本门与缓存回填；`probeVersion` 递增后缓存失效。
- models / manifest：`scan_models` 把 `upscale_models/*.safetensors` 归到 `upscale` 角色；7 条清单能解析、`role == "upscale"`、size/sha 结构合法（不联网）。
- modelplan：upscale 只返回选中的 upscaler + VAE，不返回 H3 条目。
- 前端：`tsc --noEmit`；`router.parseHash` 的 `#/tools/upscale?source=...` 解析（若有 vitest 也补一条）；`pnpm build`。

### 6.2 真机验收（tela 0.6.1 + RelayVSR x2/x4 + VAE；本机已有）

- 图像 1400×400 x2 → 2800×800 PNG；视频 320×180 24fps 6f → 640×360 6f 24fps 音轨保留。
- 从队列产物 / 作品库点「超分」进入，源已预填且不自动提交；提交后任务进队列、产物进作品库。
- 命令预览 / 日志 argv 检查：只有 `render -i … --upscaler … -o …` 与可选参数。
- 记录到 `.tmp/`（不入库）；更新 `docs/history.md` 时写入。

## 7. 分阶段与风险

- **P1（本次设计范围）**：`upscale` 模式 + argv + 规则 37 + 引擎门 + 模型角色 / 清单 7 条 + 模型计划 + 前端超分页 + 工具卡 + 产物 / 作品库入口 + 文档 + 0.20.0。
- **P2（后续，可选）**：并排对比页、批量超分、`:interval` / `:batch` / `:overlap` 的 UI 细调、`--from` 回放映射到 upscale、自动倍率推算、把超分权重加入下载包。
- 风险：
  1. **引擎老版本没有 `--upscaler`**：版本门 0.5.19 兜底；`V37_ENGINE` 阻断。
  2. **`--upscaler` 参数语法复杂**（冒号分隔 modifiers）：应用只拼自己理解的子集，其余不暴露；黄金 argv 钉死，避免把 `:vae=` 或 `:x` 拼错。
  3. **H3 回归**：改动集中在新增分支，但 `_base_spec` / `default_spec` / `prepare_spec` / `build_spec_args` 是共用路径——全量 pytest 回归；upscale 段对 H3 不读、不写。
  4. **SeedVR2 未本机实测**（无权重）：以 RelayVSR 实测为准，SeedVR2 的 3D/2D 行为与 `:noise` 范围按文档与 CLI help 实现，真机验收补测。
  5. **路径含中文**：`pathalias` 加 `upscale.source`，否则 ffprobe / ffmpeg 在非 ASCII 路径上失败。
  6. **`_rule_flags` 的允许集合**：`--upscaler` 若不在 `--help` 的 flags 里可能被 V27 误报；加进 `HIDDEN_FLAGS` / mode 特判并写测试。

## 8. 待确认 / 留待实现计划

- 超分页是否显示「输出宽度/高度」只读换算（输入 × 倍率）作为提示（不发送）：倾向显示只读提示。
- 入口按钮在作品库卡片（`LibraryCard`）上是否也加（当前只加详情操作区）——倾向 P1 只加详情，卡片不加。
- 引擎 0.5.19 真实路径是否含 `:vae=` 与 `:color-fix=`（0.6.1 实测有）——实现计划里用 0.5.19 的 `render --help` 复核一次。
- SeedVR2 3B / 7B 与本机无权重时的 2D / 3D 判定（`:noise` 范围、视频源是否必须 3D 权重）——实现计划里以 HF 权重真机补测。
