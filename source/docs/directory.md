# 目录与数据

> 本文由 README 的「目录与数据」章节移出（2026-12-27），记录源码结构、前端路由、安装后的数据布局与模型根 / 引擎读取规则。

## 源码结构

```text
app/                     Python 后端
  main.py                入口：参数、单实例、启动 uvicorn、WebView2 窗口
  server.py              FastAPI 工厂、鉴权中间件、REST、SSE、SPA、诊断 zip
  spec.py                模式元数据、默认值、归一化与自动吸附
  validate.py            37 组校验规则（V01–V37）、Issue 分级与修复建议
  command.py             Spec → tela argv（含 upscale 的 `--upscaler` token）、命令预览与 .ps1/.bat 格式化
  models.py / modelfiles.py   模型根扫描、角色分组、精度与布局探测、缺失检测
  manifest.py / modelplan.py  下载清单解析与「当前 spec 还缺哪些模型」
  downloader.py / downloads.py  断点续传与下载中心队列
  engine.py              引擎发现/下载/校验/解压/落位/激活/回滚/删除/doctor
  runner.py              串行 JobRunner：子进程 + Job Object、日志流、进度、取消
  preview.py             TAEH3 / ANSI 半块 / Kitty APC → PNG 的实时预览解码（标准库 zlib）
  jobs.py                任务索引（SQLite）+ job.json 快照 + run.log + 启动恢复
  library.py / thumbs.py 作品库索引、元数据旁车、缩略图缓存
  estimate.py            显存 / 耗时预估
  renderspec.py          从成品内嵌元数据还原参数，供 1:1 回放
  serve.py               tela serve 生命周期：启动 / /health 轮询 / 释放显存 / 停止 / 日志
  tools.py               故事板存储（config/storyboards/<id>.json）
  refmods.py             RefMod 产物扫描、元数据、重命名 / 回收站
  inpaint.py             局部重绘 / FaceFix 画布与蒙版探测、落盘、预检
  presets.py / promptlib.py   配方库与提示词库（内置只读 + 用户片段）
  prompts.py             提示词助手编排（云端 / 本地、修复重试、SSE）
  prompt_h3.py / prompt_dub.py / prompt_facefix.py   三种模式的提示词规范与校验
  prompt_language.py     AI 优化输出语言（中文 / English）
  director.py            导演台项目存储（DirectorStore）与资产 / 渲染归一化
  director_prompt.py     导演台阶段契约、JSON 解析、编译 brief、投喂包文本
  director_lint.py       导演台阻断子集机检
  directorspec.py        资产出图 / 超分 / 逐镜 ref2va-multi 的 spec 构建
  directorservice.py     导演台阶段门、资产出图、逐镜渲染与投喂包导出
  assetvision.py         参考素材理解：图片转码、视频抽帧、音频元数据、缓存
  llm_cloud.py / llm_local.py / llm_common.py    LLM 双通道与 llama-server 生命周期
  updater.py / updateservice.py  客户端自更新检查、下载、安装编排
  deps.py / depservice.py        llama.cpp / audio.cpp / FFmpeg 检测与一键安装
  audio.py / audiorunner.py      audio.cpp 模型解析、SRT 生成、音频任务串行执行
  hardware.py / netutil.py / nvsmi.py / pathalias.py   环境探测与兼容层
  config.py / paths.py / secrets.py / util.py          设置、数据目录、密钥、通用工具
tests/                   pytest（不依赖真实引擎或 GPU）
web/                     React 18 + TypeScript + Vite 前端
  src/pages/             Overview / Generate / AudioAsr / AudioClone / Queue / Library / Assets /
                         Presets / Tools / Storyboard / RefMod / Inpaint / Upscale / Dub / PromptAssistant /
                         Serve / Tutorials / Settings / Director / DirectorHome
  src/components/        AppShell、workbench/、queue/、library/、storyboard/、refmod/、
                         inpaint/、prompt/、audio/、assets/、settings/
  src/lib/               api、queries、spec、router、useEvents、theme、mask、promptLanguage
  src/stores/            Zustand：ui / live / toasts / workbench / update / mv / director（大纲流式状态）
resources/models/manifest.json   内置模型下载清单
resources/skills/h3-prompt-writing/   H3 提示词技能（含 SOURCE.md 来源与 sha256）
resources/skills/forest-laoli-h3/     随包分发的 forest-laoli-h3 v3.3.1（MIT，SOURCE.md 记录 commit / sha256）
resources/skills/director-contract/   导演台内置兜底契约（自写）
resources/tutorials/     内置视频教程清单 manifest.json 与每集抖音二维码 t01.png … t08.png
installer/               NSIS 脚本、许可证、图标、版本资源模板
docs/                    api.md（端点表）、usage.md（使用与排障）、history.md（交付日志）、
                         releases/（各版本发布说明）
build.ps1                构建流水线
TelaDirector.spec         PyInstaller 配置（onedir、windowed）
main.py                  PyInstaller 入口（窗口版异常落盘）
```

## 前端路由

手写 hash 路由，不引入 React Router：

| 路由 | 页面 |
| --- | --- |
| `#/` | 总览 |
| `#/generate/minimal` | 极简生成（固定 8 步 / euler / SelfLift 2×） |
| `#/generate/mv`、`#/generate/mv/<projectId>` | MV 制作（分镜 → 逐镜生成 → 合成） |
| `#/generate/director`、`#/generate/director/<projectId>` | 导演台（锁卡 → 大纲 / 剧本 → 资产 → 分镜 → 提示词 → 渲染 → 投喂包） |
| `#/generate/workbench`、`#/generate` | 生成工作台（旧 `#/generate` 兼容） |
| `#/queue`、`#/queue/<jobId>` | 任务队列 |
| `#/library`、`#/library/<itemId>` | 作品库 |
| `#/assets`、`#/assets/downloads` | 模型资产（后者展开下载中心） |
| `#/presets` | 配方库 |
| `#/audio/asr`、`#/audio` | 音频 · 语音识别（音频 / 视频 → 纯文本或 SRT） |
| `#/audio/clone` | 音频 · 音色克隆（参考音色 + 文本 → WAV） |
| `#/tools` | 工具页（故事板、提示词助手、RefMod、配音、局部重绘、超分均可用） |
| `#/tools/storyboard` | 故事板工具入口（新建 / 最近的故事板） |
| `#/tools/storyboard/new`、`#/tools/storyboard/recent` | 新建故事板 / 最近的故事板列表 |
| `#/tools/storyboard/<id>` | 故事板编辑器（打开指定故事板） |
| `#/tools/refmod` | RefMod 构建向导（三步 + 已有列表 + 批量 / 导入） |
| `#/tools/prompt` | 提示词助手全页 |
| `#/tools/dub` | 配音页（单视频 + 提示词，只重生成音频） |
| `#/tools/inpaint` | 局部重绘 / FaceFix（画布 / 遮罩 / 参数 / 前后对比） |
| `#/tools/upscale`（可带 `?source=<路径>`） | 图像 / 视频超分（源 / 模型 / 倍率 / 参数；隐藏模式 `upscale`） |
| `#/serve` | `tela serve` 控制台（启停 / `/health` / 释放显存 / 端点表 / 局域网开关） |
| `#/tutorials` | 使用教程（侧栏「设置」下方的视频教程二维码，点击打开抖音 / 浏览器） |
| `#/settings`、`#/settings/<tab>` | 设置：`general` / `paths` / `engine` / `tools`（依赖）/ `prompt` / `appearance` / `diagnostics` / `about` |
| `#/soon/<key>` | 旧链接兼容层，统一重定向到 `#/serve`（`#/soon/tools` → `#/tools`） |

快捷键 `Ctrl+1…8` 按侧栏顺序跳转：总览 / 生成 / 队列 / 作品库 / 资产 / 配方 / 工具 / 设置。

## 安装后的数据布局

按用户安装，新装默认 `%LOCALAPPDATA%\TelaDirector`（`APP_ID` 仍是 `TelaStudio`；旧 TelaDesktop 用户由注册表
沿用原安装目录原地升级，数据不迁移、不丢失）：

```text
TelaDirector.exe
TelaDirector.exe.config   WebView2 / CLR 加载配置（缺它时部分目录会降级到浏览器）
_internal\           运行时、web/dist
engines\tela\        受管引擎
  versions\<ver>\
  state.json
  .downloads\ .staging\ .trash\
config\              设置、实例锁、能力缓存
  settings.json      用户设置
  specs\<id>.json    生成工作台草稿
  storyboards\<id>.json  故事板（镜头列表 + 渲染 spec）
  presets\<id>.json  配方
  prompts\<id>.json  提示词库片段
  secrets.json       API Key（不进入设置导出与诊断包）
logs\                轮转日志
webview\             WebView2 用户数据
jobs\                任务快照与索引
  index.sqlite3      可重建的查询索引
  <jobId>\job.json   事实快照：spec、argv、状态、产物
          run.log    stdout + stderr 合并日志
          assets\    prompt.txt、prompt-neg.txt；故事板任务另写 storyboard.json
library\             作品库索引与缩略图缓存
downloads\           模型下载的 .part / .part.json / .state.json（不进模型根）
```

内置的模型下载清单随应用分发在 `resources\models\manifest.json`（`_internal\resources\models\`），
记录每个模型的仓库、仓库内路径、目标角色目录与可选 SHA256；下载落盘到 `<模型根>\<角色目录>\`，
未完成的 `.part` 留在 `downloads\`，所以半截文件不会被扫描成可用模型。

## 模型根与引擎读取规则

模型、输出、缓存默认位于用户目录（`~/.tela/models`、`~/.cache/h3`、`~/tela-output`），可通过
`TELA_MODELS`、`TELA_CACHE`、`TELA_OUTPUT_DIR` 覆盖。模型根可在「设置 → 路径」指向任意目录；
另外还能指定一个**只读的 ComfyUI 模型目录**（`~/ComfyUI/models`、`~/Documents/ComfyUI/models` 会
被自动探测，也可以手填）：该目录下的 DiT 与 LoRA 会并入工作台与故事板的模型选择器（可按文件夹
分类、按文件名自动打标签、搜索与收藏），选中后以**绝对路径**传给引擎，文件本身不会被复制或改写。

引擎的读取规则：

- `--checkpoint` / `--lora` / `--image-vae` 既接受绝对路径，也接受相对 `TELA_MODELS` 的文件名；
- **文本编码器与视频 VAE 按固定文件名读取**。0.5.22 及以前的引擎只从模型根读取，不递归子目录、
  也不跨根查找，应用会在入队前拦下缺失文件；从 0.6.1 起，引擎还会回退到 `COMFYUI_MODELS` 与
  Hugging Face 缓存查找，这类问题降为 V22 警告（仍推荐把固定名文件放在主模型根）。
  所以只把模型根指向 ComfyUI 目录通常会缺 `vae/minimax_h3_video_vae_int8_convrot.safetensors`
  这类文件：0.5.22 及以前会被校验直接拦下，0.6.1+ 只给警告并提示回退查找。

DiT 支持两种格式：剪枝检查点（含 `adaln_t_table`），以及 tela **0.5.21+** 可直接加载的未剪枝
Comfy-Org 检查点（`minimax_h3_{fl2va,ref2va}_{bf16,int8_convrot}.safetensors`）。后者在加载时把
AdaLN 投影成 rank-8，不增加运行时显存。选择 checkpoint 时应用会按文件名里的精度自动对齐
`quant.dit`；未剪枝文件在 0.5.21 以下会被校验拦下（`V22_CHECKPOINT_UNPRUNED_UNSUPPORTED`），
并且不支持 `--dwd-adapter`、ControlNet 与作用于 AdaLN 的 LoRA。

另一条模型线是 Ideogram 4.6：需要 `ideogram4` 检查点、`text_encoders/qwen3vl_8b_*` 文本编码器与
`vae/flux2-vae.safetensors`。主模型根里放这三类文件即可；tela 0.6.1+ 还会从 `COMFYUI_MODELS`
与 Hugging Face 缓存回退查找，固定文件名不匹配在 0.6.1 上只给警告。权重位于 gated 的
Hugging Face 仓库，需登录后手动下载，命令见 [`docs/usage.md`](usage.md) 的「Ideogram 4.6 图像」。

模型、输出与缓存都在安装目录之外，不随卸载删除。交互式卸载会询问是否保留
`config / jobs / library / logs`；静默卸载（`Uninstall.exe /S`）没有交互机会，**默认保留**这些
用户数据。引擎与 WebView 数据始终随应用删除。

所有配置写入都是「临时文件 + 原子替换」；设置结构变更时同步更新 `web/src/lib/types.ts` 的
`SettingsFile`。
