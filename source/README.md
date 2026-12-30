# TelaDirector

TelaDirector 是 [tela](https://github.com/sfumato-ai/tela) 推理引擎的 Windows 桌面工作台，把 tela 的
命令行能力翻译成一套本地 GUI：引擎安装与回滚、生成工作台、任务队列、模型资产与下载中心、作品库、
专业工具页与诊断，**全部跑在本机，没有遥测、不上传任何用户数据**。

联网只发生在这些场景：检查 / 下载 tela 引擎，从 Hugging Face 或其镜像下载模型权重，按需下载
llama.cpp / FFmpeg，以及**你主动使用云端提示词助手 / 素材理解**时把简短描述、参考图片或视频抽帧
发到你配置的端点。本地 llama.cpp 模式完全离线。

已接通的 CLI 能力：`render`（含 `render --shots` 的故事板整板渲染）、`refmod`、`doctor` 与
`serve`（本地服务控制台）。`quantize` 只有 Spec / argv 层支持，还没有 GUI 向导。

| | |
| --- | --- |
| 当前版本 | **`0.21.3`**（2026-12-30），发布包见 [GitHub Releases](https://github.com/yeesir99/tela-director/releases/latest) |
| 平台 | Windows 10/11 x64，NVIDIA RTX 20/30/40/50 系与 GTX 16 系（`sm_75` / `sm_86` / `sm_89` / `sm_120` / `sm_121`）；`sm_75` 需用 tela 源码自编译含 75 内核的引擎 |
| 形态 | 单实例桌面进程，WebView2 窗口 + 本地 FastAPI，SPA 与 API 同源 |
| 许可 | 本项目 Apache-2.0；tela 引擎与其模型权重另有协议，见[协议与上游依赖](#协议与上游依赖) |

**文档导航**：[`docs/usage.md`](docs/usage.md)（工作台、队列、引擎更新、启动排障、已知限制）·
[`docs/api.md`](docs/api.md)（本地 API 端点表、鉴权、错误信封、SSE 事件）·
[`docs/directory.md`](docs/directory.md)（源码结构、前端路由、数据布局、模型读取规则）·
[`docs/feature-list.md`](docs/feature-list.md)（功能清单与已知限制）·
[`design.md`](design.md)（架构与里程碑）· [`features.md`](features.md)（功能需求与 MVP 边界）·
[`docs/history.md`](docs/history.md)（逐条交付与验证日志）· [`AGENTS.md`](AGENTS.md)（开发约定与不变量）

## 安装必读

- **Release 安装包只包含 GUI 应用本身**：不包含运行所需的依赖（如 llama.cpp、audio.cpp、FFmpeg 等），也不包含任何模型。首次使用仍需按应用引导安装依赖并准备模型文件。
- 作者整理了一套上手资源整合包（包含上述依赖与起步模型），可前往 [夸克网盘](https://pan.quark.cn/s/1fd797694789) 获取。**声明**：虽然整合包中的资产都是开源资产，但不代表可以完全自由使用；适用范围请严格遵守对应项目的开源协议，本应用不能作为授权凭据。
- 依赖项目原始链接：
  - [llama.cpp](https://github.com/ggml-org/llama.cpp)
  - [audio.cpp](https://github.com/0xShug0/audio.cpp)
  - [FFmpeg](https://github.com/FFmpeg/FFmpeg)

## 一眼能做什么

- **引擎**：发现、检查更新、断点续传下载、SHA256 校验、安全解压、`--version` 冒烟、原子落位，
  单备份回滚、外部只读链接与能力探测；有任务运行时安装/切换一律 409。
- **极简生成**：`#/generate/minimal` 固定 checkpoint / LoRA / `euler` / 8 步 / SelfLift `5+3 / 2×`，
  只保留模式、素材、提示词、宽高比、0.2–1.0 MP 分辨率与时长；「必读」列出依赖模型和目录结构。
- **MV 制作**：`#/generate/mv` 歌曲音频 + 歌手参考图 → 内嵌 `h3-mv-spec-v2` 技能生成结构化分镜 →
  逐镜复用原音频渲染并截帧落盘 → ffmpeg 拼接并替换完整歌曲；支持可切换基础模型 / 画幅 / 分辨率、
  中途终止与继续、项目持久化与最近项目列表；渲染设置展示模型依赖并提供「必读」弹窗。
- **导演台**：`#/generate/director` 一句话创意或已有剧本 → 锁卡 → 大纲 → 剧本 → 资产（Ideogram 纯文生图 +
  自动 RelayVSR ×2 + 帧锚图）→ 分镜段 → H3 Ref2VA 六段式提示词 → 逐镜 `ref2va-multi`（默认 0.5 MP +
  SelfLift ×2，可改可关）→ 合成 → 投喂包（段 txt / 图槽表 / 清单.json）；阶段门 + `stale` 传播 +
  阻断子集机检；`forest-laoli-h3` v3.3.1（MIT）随包分发。
- **生成工作台**：18 种 Spec 模式中的 12 张卡片、素材槽（图片 / 视频 / 音频，顺序即 `<Picture N>`，支持拖入与点击插入引用）、
  六段式提示词、参数面板、37 组 138 条硬约束校验、命令预览与 `.ps1` / `.bat` 导出、草稿自动保存。
- **队列与作品库**：串行 GPU 独占队列、实时采样预览（TAEH3 / ANSI / Kitty）、日志流与 22 类失败诊断、
  作品自动索引、缩略图缓存、一键复现与 RenderSpec 1:1 回放。
- **专业工具页**：故事板编辑器、提示词助手（云端 / 本地 llama.cpp，含素材理解）、RefMod 构建器、
  配音（`--dub`）、局部重绘 / FaceFix 与图像 / 视频超分（`#/tools/upscale`），各有整页编辑器。
- **音频**：`#/audio/asr` 语音识别（音频 / 视频抽取 → 纯文本或 SRT，Qwen3-ASR + ForcedAligner）、
  `#/audio/clone` 音色克隆（参考音色 + 参考内容（可一键 ASR 提取）+ 最多 1000 字目标文本 → WAV，可切换
  `audio_models/tts` 下的 IndexTTS2.5 / CosyVoice3 / F5-TTS 等模型）；模型位于 `{TELA_MODELS}/audio_models/`，产物隔离在
  `{TELA_OUTPUT_DIR}/audio/{asr,clone}/`。
- **平台化**：`tela serve` 控制台、客户端自更新、三套皮肤（夜幕 / 晨曦 / 霓虹）、诊断包、
  Windows 通知与任务栏进度。

## 界面预览

以下为应用界面截图（来自[作者介绍文章](https://mp.weixin.qq.com/s/lt8SvaLPfLlnQPyVun-2dw)）：

| | | |
| --- | --- | --- |
| ![生成工作台：多参考生视频草稿](docs/previews/workbench-draft.png)<br>**生成工作台**：多参考生视频草稿、模式卡片与模型 / RefMod / 采样面板 | ![设置 · 引擎管理](docs/previews/engine.png)<br>**设置 · 引擎管理**：检查更新、安装、切换版本与回滚 | ![设置 · 运行时依赖](docs/previews/dependencies.png)<br>**设置 · 运行时依赖**：llama.cpp / audio.cpp / FFmpeg 检测与一键安装 |
| ![入队前校验](docs/previews/validation.png)<br>**入队前校验**：阻断项、警告与一键修复建议 | ![任务队列](docs/previews/queue.png)<br>**任务队列**：运行信息、日志与视频产物预览 | ![极简生成](docs/previews/minimal.png)<br>**极简生成**：固定 8 步采样与 SelfLift，只保留模式、素材、提示词与基础信息 |
| ![MV 制作](docs/previews/mv.png)<br>**MV 制作**：分镜逐镜生成、整首合成与项目设置 | ![生成工作台：输出与提示词](docs/previews/workbench-output.png)<br>**生成工作台**：模式、素材、提示词、输出与命令预览 | ![创作工具](docs/previews/tools.png)<br>**创作工具**：故事板、提示词助手、RefMod、配音与局部重绘入口 |

## 快速开始（开发）

要求：

- Windows 10/11 x64
- Python 3.12+（开发环境使用 3.14）
- Node.js 18+，pnpm 10+
- Microsoft Edge WebView2 Runtime（Win11 通常已内置）

安装依赖：

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt   # pytest
cd web
pnpm install
```

启动后端 + WebView2：

```powershell
python -m app.main
```

前端热更新（后端固定 8765，Vite 在 5173 代理 `/api`）：

```powershell
python -m app.main --no-window --dev --port 8765
cd web
pnpm dev
```

链接本机已有的 tela（只读，不参与版本管理）：

```powershell
python -m app.main --engine-dir "F:\Workspace\tela-windows-x86_64"
```

其他入口：

```powershell
python -m app.main --browser        # 默认浏览器模式
python -m app.main --no-window      # 只跑 API
python -m app.main --no-window --host 0.0.0.0 --port 8800   # 局域网访问（仅可信内网，需要访问口令）
python -m app.main --smoke-test     # 启动、健康检查、退出
python -m app.main --smoke-test --smoke-out build\smoke.json
```

### 局域网模式的边界

默认只监听 `127.0.0.1`。传 `--host 0.0.0.0`（或设 `TELA_BIND`）才会暴露到内网；此时还需用
`TELA_ALLOW_ORIGINS` 登记浏览器实际使用的来源（如 `http://192.168.1.6:8800`），否则写操作会被
CSRF 校验拒绝。`--host` 只能与 `--no-window` / `--browser` 搭配：窗口模式始终加载本机地址，
在那里绑定内网地址会被拒绝并退出。

`--dev` 也不能和非回环地址同时使用（开发模式关闭会话校验并开放 `/api/docs`，等同于没有鉴权）。
**非回环绑定必须有访问口令**：没设 `TELA_SHARED_SECRET` 时应用会生成一个、存进
`config/secrets.json`，并在控制台打印「局域网访问口令: …」；别的设备要先用该口令打开一次首页。
脚本 / curl 调 API 时除了会话令牌，还要带 `X-Tela-Access`。

**仅限可信内网**：接口不带 TLS，会话 cookie 只发给本机来源或过了口令门的请求；请用防火墙把来源
限制在固定网段。需要远程访问请走反向代理 + HTTPS + 访问控制，并让代理转发 `X-Forwarded-For`
（带转发头的请求不会被当成本机）。详见 [`docs/usage.md`](docs/usage.md)。

访问凭据有两层，缺哪层报哪个错：

- `tela_session` cookie 装的是会话令牌的 HMAC 派生值（不是令牌本身；`X-Tela-Token` 头仍接受
  原始令牌，脚本照旧用），只发给本机来源或过了口令门的请求。派生值只保证「从 cookie 反推
  令牌」不成立——**cookie 本身就是凭据**，拿到它就能以该会话的身份调用整套 API，泄露后果
  与泄露令牌相同。
- `tela_access` cookie 是口令门的通过凭证：值由进程内随机密钥算出，与口令无关，截获推不出口令，
  进程重启后失效。

| 情况 | 响应 |
| --- | --- |
| 没带访问口令 | `401 ACCESS_DENIED`（页面路径返回口令页） |
| 过了口令门但没有会话凭据 | `403 AUTH_REQUIRED` |
| 同一来源连续猜错口令 5 次 | `429 ACCESS_LOCKED`（带 `Retry-After`，60 秒后解锁） |

源码模式的数据目录是仓库下的 `.devdata/`，可用 `TELA_DATA_DIR` 覆盖。

## 测试

```powershell
python -m pytest -q
```

测试使用假的 `tela.exe` 与 monkeypatch 的 `run_capture`，不需要下载约 600 MB 引擎，也不需要 GPU
或网络。`tests/conftest.py` 的 `make_engine_zip()` 会生成带假 `tela.exe` 的 release 结构。
0.13.2 时全量为 **1234 passed**。

主要覆盖范围：

- **引擎**：安装 / 升级 / 单备份回滚 / 删除保护 / 外部只读；zip 路径穿越、绝对路径、符号链接拒绝；
  缓存复用、失败保留缓存、移动锁重试、版本与冒烟失败不污染当前版本。
- **基础设施**：设置深合并、API 鉴权与来源白名单、bootstrap 形状、诊断 zip 脱敏、SPA 托管、
  SSE 重放与心跳、客户端自更新检查 / 下载 / 安装编排。
- **Spec 与校验**：归一化与恶意输入防护、模型扫描、按引擎版本的能力门控、命令构建与预览、
  37 组校验规则的主要分支（含故事板 `V30`、RefMod `V31`、复现/高级控制 `V32`、SelfLift `V33`、
  局部重绘 `V34`、空提示词 `V35`、Ideogram `V36`、超分 `V37` 与 0.6.1 的 64 镜头上限）。
- **工作台**：草稿存储（id 校验、体积上限、损坏容忍、往返）、媒体探测与预览白名单、
  显存 / 耗时预估、批量矩阵、队列导入导出、配方库、输出文件名模板。
- **任务**：进度解析（不伪造、不越界）、失败诊断映射、任务存储（快照 / 日志分页 / 恢复 /
  索引重建 / 并发读写不 404 / UTC 耗时）、JobRunner（成功 / OOM / 参数错 / 取消 / 串行 /
  缺引擎 / 重试 / 逐 job 失败策略 / 事件 / 关闭清理）。
- **作品库与资产**：增量扫描、幂等、缺失清理、收藏标签、旁车、spec 往返、路径白名单；
  Range 206、缩略图缓存、越权 403；下载清单解析、推荐包、ETag / SHA256 校验、断点续传与镜像切换。
- **专业工具**：故事板 `--shots` argv 黄金用例（9 条端点）、RefMod argv / 元数据 / 批量与导入、
  提示词库与提示词助手（含 dub / FaceFix 分支与输出语言）、局部重绘的蒙版与 `V34`。
- **平台化**：`tela serve` 状态机与互斥、TAEH3 / Kitty 预览解码、未剪枝检查点拦截、
  不支持硬件时的启动阻断与安装拦截。

**沙箱注意**：pytest 按 `mode=0700` 建临时目录，受限环境下会直接报
`PermissionError: [WinError 5]`（不是代码问题）。以完整权限运行，或把 `--basetemp` 指向可写位置。
`pnpm build` 需要 spawn 子进程并捕获管道，在受限沙箱里会 `spawn EPERM`，同样需要完整权限环境。

改前端后至少运行：

```powershell
cd web
pnpm exec tsc --noEmit
pnpm build
```

`pnpm build` 会先跑 `tsc --noEmit` 再跑 Vite。注意在 PowerShell 中直接管道到 `Select-Object`
可能把 stderr 当成错误并让 `$LASTEXITCODE` 看起来是 1；需要可靠退出码时用
`pnpm build; $LASTEXITCODE` 或 `cmd /c pnpm build`。

## 打包与构建

```powershell
.\build.ps1                                  # 前端 + 应用 + NSIS 安装包
.\build.ps1 -SkipWeb                         # 复用 web\dist
.\build.ps1 -SkipApp                         # 复用已有的 dist\TelaDirector（需 -NoInstaller/-KeepApp 保留）
.\build.ps1 -KeepApp                         # 安装包构建后保留 dist\TelaDirector
.\build.ps1 -EngineDir "F:\Workspace\tela-windows-x86_64"  # 内置该 tela 引擎
.\build.ps1 -NoInstaller                     # 只出 dist\TelaDirector
.\build.ps1 -Clean                           # 清理后重建
```

产物：

- `dist\TelaDirector-Setup-<version>.exe` —— NSIS 安装包（唯一发布产物）
- `F:\TelaDirector-发布\...` —— 工作区外的发布副本（便于直接双击安装，可用
  `TELADIRECTOR_RELEASE_DIR` 覆盖）

`dist\TelaDirector\` 只是 NSIS 的输入目录：安装包生成并同步后由 `build.ps1` 删除，
`dist` 只保留安装包。需要免安装目录做冒烟或调试时，用 `-NoInstaller` 或 `-KeepApp`。

说明：

- `build.ps1` 会校验 `-Version`、`app/__init__.py`、`web/package.json` 三处版本一致，并生成
  PyInstaller 版本资源 `build\version_info.txt`。改版本时四处（含 NSIS 的 `APP_VERSION` /
  `APP_VERSION4`）一起改。
- 不传 `-EngineDir` 时安装包不内置引擎（约 20 MB），首次启动在「设置 → 引擎」下载。传入时会把
  整个引擎复制到 `build\payload\engines\tela\versions\<ver>`，安装器提供「内置 tela 引擎」可选组件。
- `installer\installer.nsi` 与 `build.ps1` 必须保持 **UTF-8 with BOM**。
- 沙箱环境下 makensis 直接从工作区运行会报 mmap / 输出文件错误；构建脚本会把 NSIS 复制到系统
  临时目录后运行，产物仍输出到 `dist\`。
- 构建前先关闭正在运行的 `TelaDirector.exe`，否则删除 `dist\TelaDirector` 时日志文件被占用。
- `dist\`、`build\`、`web\dist\`、`.devdata\`、`web\node_modules\` 都是生成物，已在 `.gitignore`
  中，不要手改。

## 目录、数据与功能

- [`docs/directory.md`](docs/directory.md) —— 源码结构、前端路由、安装后的数据布局、模型根与引擎读取规则。
- [`docs/feature-list.md`](docs/feature-list.md) —— 功能清单（已完成 / 计划中 / 明确不做）与已知限制。

## 协议与上游依赖

### 本项目协议

本项目使用 **Apache License 2.0** 协议，全文见 [`LICENSE`](LICENSE)。安装器在许可页展示同一份协议
（`installer\LICENSE.txt`），并在其后列出第三方组件说明。

### tela 引擎

本项目的推理能力全部来自上游 tela 引擎，GUI 不加载 tela 动态库、不做 ABI 绑定，只通过子进程调用
`tela.exe`。tela 是独立项目，**自动遵循 tela 官方的开源协议**，与本项目的 Apache-2.0 无关，也不因
本项目而改变：

- 官方仓库：[sfumato-ai/tela](https://github.com/sfumato-ai/tela)
- 协议：**Sfumato AI — Tela (Business Source License 1.1)**，许可方为 ScrapeGraphAI Inc.
  （d/b/a Sfumato AI）。个人、学术 / 非营利研究，以及总营收、外部融资、运营预算三项的最高值低于
  100 万美元的主体可免费用于生产；达到或超过该门槛需要商业授权（另有 60 天过渡期）。该版本在首次
  公开分发 4 年后（Change Date：2030-12-07）转为 Apache License 2.0。
- 注意：该协议只覆盖软件本体，**不授予第三方模型权重的任何权利**。
- 以官方仓库的 `LICENSE` 为准：<https://github.com/sfumato-ai/tela/blob/main/LICENSE>

使用 tela 前请自行阅读并遵守上述协议；本项目的 Apache-2.0 声明**不覆盖** tela 二进制。

### 引擎来源

TelaDirector 本身不打包 tela 引擎（除非构建时显式传入 `-EngineDir`）。运行时按以下方式之一取得
引擎，并统一记录在 `engines\tela\state.json`：

| 来源 | 说明 |
| --- | --- |
| GitHub Release 下载 | 默认路径。资产名以 `windows-x86_64.zip` 结尾，可选 `SHA256SUMS.txt` 校验；Range 断点续传，安全解压后 `--version` 冒烟再原子落位 |
| 安装包内置 | 构建时 `-EngineDir <tela目录>`，安装器提供「内置 tela 引擎」可选组件 |
| 本地 zip 导入 | `POST /api/engine/install { zipPath }` |
| 外部只读链接 | `--engine-dir` 或 `TELA_ENGINE_DIR`，标记 `source=linked`，禁用安装 / 删除 |

运行引擎还需要的环境条件：

- NVIDIA 驱动（tela 自带 CUDA 内核，不依赖系统 CUDA 工具包）
- ffmpeg / ffprobe（用于视频封装、探测与作品库视频缩略图）。**安装包不预装**：应用与引擎按
  「设置里指定的路径 → 全局 `PATH` → 应用安装的 `tools/ffmpeg/bin`」查找 `ffmpeg.exe` /
  `ffprobe.exe`，也可以在「设置 → 依赖」一键安装；都没有时 `doctor` 与失败诊断会报
  `JOB_FFMPEG_MISSING`，作品库视频缩略图保持播放图标占位。
- 模型权重：**不随安装包分发**，默认从 Hugging Face 取得并放在 `~/.tela/models`；权重继承
  MiniMax-H3 Community License，与引擎协议相互独立。

### 其他第三方组件

| 组件 | 协议 |
| --- | --- |
| FastAPI / uvicorn / httpx / pywebview | 各自的 MIT / BSD 类协议 |
| React、TypeScript、Vite、Tailwind CSS v4、Radix Primitives、TanStack Query、Zustand、lucide-react | 各自的 MIT 协议 |
| Microsoft Edge WebView2 Runtime | Microsoft Edge WebView2 Runtime 许可条款 |
| llama.cpp | MIT（按需下载，未内置） |
| audio.cpp | Apache 2.0（按需下载，未内置；音频模型另行放置，未随应用分发） |
| FFmpeg | LGPL 2.1+ 核心 / GPL 构建（按需下载，未内置） |
| h3-prompt-writing 技能文本 | 随应用分发，来源见 `resources/skills/h3-prompt-writing/SOURCE.md` |

安装器会把上述组件的归属说明附在许可页末尾（`installer\LICENSE.txt`）。

## 版本记录

当前 `0.21.0`（2026-12-28）。最近几个版本的要点：

- **0.21.0** —— 新增「导演台」（`#/generate/director`）：一句话创意或已有剧本两条链共用
  `锁卡 → 大纲 → 剧本 → 资产 → 分镜 → H3 提示词 → 逐镜渲染 → 合成 → 投喂包` 流水线；
  资产图走 Ideogram 纯文生图 + 自动 RelayVSR ×2（含帧锚图）；分镜段 4–15 s，逐段
  `ref2va-multi`（默认 0.5 MP + SelfLift ×2，可改可关），截帧保留内嵌音轨并合成；
  阶段门 + `stale` 传播 + 阻断子集机检（`app/director_lint.py`）；投喂包三件套
  （`段NN_时长_标题.txt` / `图槽表.md` / `清单.json`）；`forest-laoli-h3` v3.3.1（MIT）随包分发；
  模型配置复用现有提示词助手。完整 H1–H42 机检接入留 P2。
- **0.20.0** —— 新增隐藏模式 `upscale`（图像 / 视频超分）：`#/tools/upscale` 整页，`render -i <source>
  --upscaler <model>[:x<scale>][:vae=…][:quant=…]… -o <out>`，只发超分白名单参数；视频保留帧率与音轨；
  规则 37（`V37_*`）；引擎能力 `capabilities.upscaler`（0.5.19+，`CAPABILITY_PROBE_VERSION=6`）；
  模型角色 `upscale`（`upscale_models/`）+ 下载中心 7 个可选清单条目，默认 RelayVSR x2；任务产物行
  与作品库详情的「超分」按钮、工具页第 6 张卡、资产角色标签「超分模型」。
- **0.19.1** —— 修复客户端自动更新报「无法启动更新程序（[WinError 2] 系统找不到指定的文件。）」：
  不再把裸名 `powershell.exe` 交给系统查找，改为先解析到绝对路径（System32 / `PATH` / pwsh），
  并在系统没有可用 PowerShell 时用 `cmd.exe` 批处理助手兜底；启动失败时错误详情会列出每个
  启动器与工作目录的失败原因。已在 0.19.0 及更早版本的用户需要手动安装一次本版本。
- **0.19.0** —— 新增 Ideogram 4.6 图像模式（`ideogram`：0 张参考图 = 文生图、1–3 张图片参考 =
  编辑，单帧 PNG，`snapback` / `followRefSize`，`euler` / 12 步 / CFG 1.0，`quant.dit` 仅
  `int8` / `bf16`）；模型扫描、doctor 与能力探测识别 `ideogram4` 家族；规则 36（`V36_*`）与
  Ideogram 专用命令白名单；推荐引擎基线升到 tela 0.6.1（`ideogram` 从 0.5.21 起可用），
  0.6.1 起 H3 故事板 `--shots` 上限 64 镜、模型根固定名问题降为 warn 并提示 `COMFYUI_MODELS` /
  Hugging Face 缓存回退；资产页新增 gated 权重手动下载指引；Ideogram 任务隐藏引擎尚不支持
  逐采样图预览的「采样预览」卡。未在真实 tela 0.6.1 与 Ideogram 权重上做真机验收。
- **0.18.2** —— 侧栏「设置」下方新增「使用教程」（`#/tutorials`）：按 `resources/tutorials/manifest.json`
  的顺序展示 8 集视频教程二维码，点击放大扫码，或用系统浏览器打开抖音链接；二维码通过需要登录的
  `GET /api/tutorials/{id}/qr` 提供，源文件随安装包分发。分镜生成期间切换页面不再丢失任务
  （MV 步骤/输入/草稿与生成状态迁入全局 store），切回「MV 制作」仍能看到进行中的生成，完成后直接
  进入分镜预览。
- **0.18.1** —— 工作台与故事板的 checkpoint / LoRA 改用共享选择弹窗：文件夹分类、按文件名自动标签
  （精度 / 用途 / 步数 / 加速）、搜索、来源筛选、排序与收藏（后端 `config/model-prefs.json` 持久化）；
  checkpoint 选中后仍自动对齐 `quant.dit`，旧草稿缺失值仍以「旧值，请重选」保留；修复故事板全局素材行
  操作按钮在侧栏内被裁切；任务队列与作品库支持批量删除（队列只删记录、作品库只移除索引，
  磁盘产物均保留）；作品库无内置预览类型改为系统保存框「导出」，音频预览支持应用内「播放」。
- **0.18.0** —— 支持 Turing（`sm_75`）并提示自编译引擎：官方包不含 75 内核，`sm_75` 禁用一键
  安装/更新、保留导入 zip；`no kernel image` 独立诊断；`sm_75` 的 `w4a4` / `int4` 解码与旧引擎
  版本校验补齐。
- **0.13.2** —— 修复采样预览卡顿后停在静帧且无法恢复：取帧改单飞循环，预览端点读入内存返回，
  SSE / 轮询按 `seq` 单调合并。
- **0.13.1** —— 资产页新增 tela 官方 / MiniMax H3 基础模型网盘链接；所有 AI 优化增加中文 / English
  输出语言与默认值；本地 llama.cpp 支持 mmproj 选择；加固本地模型中文提示词的格式归一化与重试。
- **0.13.0** —— 局部重绘 / FaceFix：`#/tools/inpaint` 整页、`app/inpaint.py`、规则 `V34`、
  `POST /api/inpaint/mask`；`inpaint` 退出工作台模式选择器。
- **0.12.x** —— SelfLift 潜空间放大（`V33`）；TAEH3 实时预览（ANSI / Kitty、可下载解码器、
  缺解码器回退线性）；未剪枝 Comfy-Org 检查点直接加载；`--dub` 配音规范与配音页 AI 优化。
- **0.11.0** —— 受管引擎升级到 tela 0.5.22，补齐故事板串接、`:prompt`、RenderSpec 复现 / 回放、
  `--guidance` / `--slg` / `--dial`、`--extend` 与 `--dub`。
- **0.10.x** —— 提示词库 C07、RefMod F05、任务详情采样预览、素材槽「从作品库选」、提示词助手素材理解。

更早的版本见 [`docs/releases/`](docs/releases/)；逐条交付记录与历史验证日志见
[`docs/history.md`](docs/history.md)。已发布包与资产校验值以
[GitHub Releases](https://github.com/yeesir99/tela-director/releases) 为准。

## 共建邀请

TelaDirector 是一个仍在快速成型的个人项目，欢迎任何人参与——无论你写代码、做设计、写文档，还是
只是把用得不顺手的地方讲清楚。

### 特别欢迎的方向

- **不支持硬件的验证**：阻断逻辑已经写好并有自动化测试（`sm_80` 上下文下启动阻断、引擎安装返回
  `ENGINE_GPU_UNSUPPORTED`、显存预估降级为 `block`），但开发者手上只有 RTX 5090。A100 / H100 等
  未验证机型的真实表现需要有人帮忙跑一遍，尤其是「真实硬件上不会冒出裸 CUDA 报错」这一条目前
  只有应用层入队校验兜底。`sm_75` 已纳入支持，但官方包不含 75 内核，需要自编译引擎（导入 zip）；
  RTX 20 / GTX 16 的真实运行结果同样欢迎反馈。
- **下载中心的边界**：已支持清单驱动下载、整文件断点续传、镜像切换与校验。多连接分段下载、限速与
  剩余时间**已明确不做**；欢迎用真实的大文件验证极端网络下的续传。
- **本地 LLM 提示词助手**：集成 llama.cpp 做提示词优化 / 扩写，与渲染任务互斥（渲染前卸载本地
  模型，`LLM_RENDER_BUSY`）。真实模型下的显存边界与生成质量仍需更多样本。
- **专业工具页**：故事板、提示词助手、RefMod、配音与局部重绘 / FaceFix 都已交付；画刷绘制与逐帧
  视频遮罩仍未做，量化向导按平台化排期。
- **真实引擎下的边界情况**：不同驱动版本、长视频、超大分辨率、显存不足的失败路径。

### 怎么参与

- 发现 bug 或有想法：开 [Issue](https://github.com/yeesir99/tela-director/issues)，尽量附上系统信息、
  `tela --version` 和复现步骤。诊断包（设置 → 诊断）会把 `token` / `secret` / `password` /
  `apikey` 这类键名替换成 `***`，但路径与日志原文仍会保留，分享前请自己扫一眼。
- 想改代码：先开 Issue 说一下方向，避免和正在进行的工作撞车；然后 Fork、在分支上改、提 Pull Request。
- 提交前请确认：
  - `python -m pytest -q` 全绿；
  - `cd web; pnpm exec tsc --noEmit` 通过；
  - 涉及后端 API 时，`docs/api.md` 与 `web/src/lib/api.ts`、`types.ts` 同步；
  - 没有把计划中的功能写成已实现。

仓库里的 [`AGENTS.md`](AGENTS.md) 记录了架构约定、必须保持的不变量（安全边界、引擎安装流水线、
进度不伪造等）和已知易踩坑点，动手前值得先读一遍。

### 关于 AI 辅助开发

本项目在开发过程中大量使用 AI 编码代理，`AGENTS.md` 就是为此写的。如果你也用 AI 工具参与，请让它
先读 `AGENTS.md`——里面的不变量都是踩过坑总结出来的，绕过去很容易引入回归。

## 赞助

一分也是爱！你的支持，是 TelaDirector 下一个版本的开发基石。

![赞助](docs/sponsor.png)
