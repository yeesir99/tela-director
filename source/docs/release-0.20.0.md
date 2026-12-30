# Tela Desktop 0.20.0 — 图像 / 视频超分

**发布日期**：2026-12-27

**安装包**：`TelaDesktop-Setup-0.20.0.exe`

## 新功能：图像 / 视频超分

新增独立的超分工具页 `#/tools/upscale`（工具页第 6 张卡「图像 / 视频超分」）。选一张图片或一段
视频，选超分模型与倍率即可把产物放大：图像输出 `.png`；视频保留原帧率、帧数与音轨，输出 `.mp4`。
不需要提示词、采样器或尺寸。

**入口**

- 工具页 →「图像 / 视频超分」。
- 任务队列产物行（图片 / 视频）→「超分」。
- 作品库详情（图片 / 视频）→「超分」。
- 以上入口会把产物路径带入超分页（`#/tools/upscale?source=<路径>`），只预填源文件，不会自动提交。

**页面能力**

- 源图像 / 视频：文件选择（默认同时列出图像与视频）、素材探测与预览、「从作品库选」。
- 模型与参数：超分模型（如 RelayVSR x2 / x4、SeedVR2）、放大倍率、可选 VAE、量化（自动 / int8 /
  bf16）、高级项（detail / color-fix / noise / seed / tile / tile-overlap / batch / overlap /
  interval）。
- 实时校验、命令预览（可复制）、输出目录与文件名；校验不通过时按钮禁用。
- 任务提交后进入队列，和普通生成任务一样显示日志与产物。

**引擎与命令**

- 需要 **tela 0.5.19+**（`capabilities.upscaler`，`CAPABILITY_PROBE_VERSION=6`）；低版本给出
  `V37_ENGINE` 提示。
- 命令只走白名单：`tela render -i <source> --upscaler <model>[:x<scale>][:vae=..][:quant=..][:detail=..][:color-fix=..][:tile=..][:tile-overlap=..][:batch=..][:overlap=..][:interval=..][:noise=..][:seed=..] -o <out>`，
  可选 `--seed` / `--crf` / `--pix-fmt` / `--metadata none` / `--name`；绝不发送 checkpoint、
  提示词、参考素材、音频、宽高、帧数、采样器或 `--preview`。
- 引擎不支持采样预览，任务不会附加 `--preview`。

**模型**

- 新增模型角色「超分模型」（`upscale_models/`），资产页分组与标签同步。
- 下载中心新增 7 个可选条目：`upscale-relayvsr-x2`、`upscale-relayvsr-x4`、
  `upscale-relayvsr-vae-x2`、`upscale-relayvsr-vae-x4`、`upscale-seedvr2-3b`、
  `upscale-seedvr2-7b-sharp`、`upscale-seedvr2-vae`（全部不占「推荐包」）。
- 模型计划默认包含 RelayVSR x2 与其 VAE；页面也支持选择已下载的其它超分模型 / VAE。

**校验（规则 37）**

新增第 37 组校验：`V37_SOURCE_REQUIRED`、`V37_SOURCE_KIND`、`V37_SOURCE_MISSING`、
`V37_MODEL_REQUIRED`、`V37_MODEL_KIND`、`V37_MODEL_MISSING`、`V37_SCALE`、`V37_VAE`、
`V37_QUANT`、`V37_NOISE`、`V37_VIDEO_OUTPUT`、`V37_ENGINE`、`V37_CONFLICT`。同时跳过只适用于
H3 的帧数 / 尺寸 / 采样器等规则。

## 升级说明

- 已在 **v0.19.0 及更早版本** 的用户：这些版本的自动更新助手在部分机器上会报「无法启动更新程序
  （[WinError 2] 系统找不到指定的文件。）」，请**手动安装一次** `TelaDesktop-Setup-0.20.0.exe`
  （或从发布页下载）。本版本已包含 0.19.1 的更新助手修复，装好之后自动更新可正常使用。
- 从 v0.19.0 升级后首次打开应用，引擎需为 **tela 0.5.19+** 才显示超分入口并可提交超分任务。

## 验证

- `python -m pytest -q`：**1594 passed**。
- `pnpm exec tsc --noEmit`：0 error；`vite build` 通过。
- `build.ps1 -Version 0.20.0` 完整流水线通过（前端 → PyInstaller → 冒烟 → NSIS）；
  `python -m app.main --smoke-test` 的 `/api/health` 为 `version 0.20.0`。
- 真机验收（tela 0.6.1 + RelayVSR x2 + x2 VAE，RTX 5090）：图像 1400×400 → **2800×800 PNG**；
  视频 320×180 / 24 fps / 6 帧 / AAC → **640×360 / 24 fps / 6 帧 / AAC**（音轨保留）。

## 产物

| 文件 | 大小 | SHA256 |
| --- | --- | --- |
| `dist\TelaDesktop-Setup-0.20.0.exe` | 24,164,246 B | `2FE499329C4FF7BB779A59B4EE1774B43EDE3875B49E92AC8855723630ACFDB8` |

安装包同时同步到 `F:\TelaStudio-发布\TelaDesktop-Setup-0.20.0.exe`（SHA256 相同）。安装包未内置
tela 引擎，首次启动可在应用内下载。

## 已知限制

- SeedVR2 条目只有清单定义与命令行支持，未在真实权重上验收（本机只有 RelayVSR 权重）。
- 没有「一键下载超分模型包」；7 个超分条目都是可选单独下载。
- 超分是独立工具页与隐藏模式，不出现在工作台模式选择器中。
- 视频超分不做实时预览（引擎不输出采样预览帧），完成后在产物中查看。
