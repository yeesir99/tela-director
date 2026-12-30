# TelaDesktop 0.21.2 · H3 导演台完整版

基于 `mailzwj/TelaDesktop`（`feat/director-polish` 0.21.0 快照，commit `2ada9f0`）+ 本仓库 0.21.1 六项 H3 改造 + 0.21.2 更新源切换构建。

## 本版内容

- `h3_lint.py` 接入 compile / export 确认门（H1–H42）
- forest 22/22 references 全挂 + 两份 director-contract references（影调卡、角色差异矩阵）
- G0 六项锁：5 种模式（T2VA/I2VA/L2VA/FL2VA/Ref2VA）、3 档模型（H3/H3-Highspeed/H3-Lite）、素材形态 M1/M2、影调卡 01–24、空间锚点四件套硬门
- 24 张影调卡 → H3 风格句翻译层
- 角色视觉差异矩阵 / 群像卡（`role=group`）→ H3 资产层
- 台词完整性 4-gram 对照接入确认门
- **0.21.2 更新源**：自动更新检查指向 `yeesir99/tela-director`，本地版本收到新版本提醒

## 下载

- `TelaDesktop-Setup-0.21.2.exe`：Windows 安装包（不内置推理引擎，首次启动可在应用内安装引擎）
- `TelaDesktop-0.21.2-source.zip`：完整源码快照，可直接在本地构建
- `TelaDesktop-0.21.2.patch`：相对上游 `2ada9f0` 的完整补丁

安装后，应用内“检查更新”将读取本仓库最新 Release；新版本发布时会提示更新。
