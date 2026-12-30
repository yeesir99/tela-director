# Tela Desktop 0.19.1

## 修复：客户端自动更新报「无法启动更新程序（[WinError 2] 系统找不到指定的文件。）」

**现象**：更新弹窗点「立即重启并安装」后显示

```text
更新未完成
无法启动更新程序（[WinError 2] 系统找不到指定的文件。）
```

应用不退出，安装包也不运行。

**原因**：`app/updater.py` 的 `launch_apply()` 把裸名 `powershell.exe` 交给
`CreateProcess`。系统要靠 App Paths 注册表或 `PATH` 才能找到
`WindowsPowerShell\v1.0\powershell.exe`；精简版 / 被策略锁定过的 Windows
可能两者都缺失，于是 `Popen` 直接抛 `WinError 2`，而更新脚本本身已正常生成并通过校验。

**修复**（`app/updater.py` / `app/updateservice.py`）：

- 新增 `powershell_candidates()`：按 `TELA_POWERSHELL` → `%SystemRoot%\Sysnative\...` /
  `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` → `PATH` 上的
  `powershell.exe` → `pwsh.exe` → `%ProgramFiles%\PowerShell\7\pwsh.exe` 的顺序找出绝对
  路径并逐个尝试，不再把裸名交给系统解析。
- 新增 `apply-update.cmd` 兜底助手：一个 PowerShell 都找不到时，用 `cmd.exe`
  （`%ComSpec%`，否则 `%SystemRoot%\System32\cmd.exe`）运行；等待旧进程退出 →
  `安装包 /S` → 重新启动。`tasklist` 查询失败按「仍在运行」处理（不会在文件被占用时安装），
  120 秒超时中止。批处理文件本身保持纯 ASCII，setup / exe / log / pid / runId 通过命令行参数
  传入，兼容空格与中文路径。
- 安装目录不可用（UNC 路径、目录已消失）时，同一个启动器会改从 Windows 目录再试一次
  （助手只用绝对路径，不依赖工作目录）。
- 全部启动器都失败时，错误详情会列出每个「启动器 + 工作目录 + 错误」，便于排查。
- 启动握手不变：只有 `apply.log` 出现 `helper started run=<runId>` 才请求应用退出。
- 测试：`tests/test_updater.py` 覆盖 PowerShell 候选顺序、`pwsh` 回退、没有可用启动器、
  `cmd.exe` 回退、启动失败后换下一个启动器、失败详情、批处理生成等。

> **已在 0.19.0 及更早版本的用户**：这些版本的更新助手本身有缺陷，需要**手动安装一次**
> `TelaDesktop-Setup-0.19.1.exe`；装好之后，0.19.1 起的自动更新才能正常走通。也可以使用
> 「发布页」下载安装包手动升级。

## 验证

- `python -m pytest -q`：**1566 passed**（原 1559 + 本次新增 7 条更新助手测试）。
- `pnpm exec tsc --noEmit`：0 error（本次未改前端）。
- `build.ps1 -Version 0.19.1 -SkipWeb` 完整流水线通过（版本校验、PyInstaller、冒烟、NSIS）；
  `SkipWeb` 是因为沙箱内 `pnpm install` 无法写 `web\_tmp_*`，前端源码本次未改动，复用 `web\dist`。
- `python -m app.main --smoke-test`：`version 0.19.1`（RTX 5090 / 驱动 621.47、引擎 installable）。
- 0.19.1 自身的更新助手启动已验证：`launch_apply()` 解析出 PowerShell 绝对路径并真实启动
  `apply-update.ps1`，`apply.log` 出现本次 `runId` 的握手行并走到重启步骤；生成的
  `apply-update.cmd` 在真实 `cmd.exe` 下同样完成握手 → 调用假 setup → 重启（用真实 exe 验证）；
  单元测试覆盖找不到 PowerShell 时走 `cmd.exe` 回退。

## 产物

| 文件 | 大小 | SHA256 |
| --- | --- | --- |
| `dist\TelaDesktop-Setup-0.19.1.exe` | 24,148,735 B | `14D50879FB843F78689FF9F4E4BC9986F7E2688D5E46CE7441DDDC942B7AA7AE` |

安装包同时同步到 `F:\TelaStudio-发布\TelaDesktop-Setup-0.19.1.exe`（SHA256 相同）。安装包未内置
tela 引擎，首次启动可在应用内下载。
