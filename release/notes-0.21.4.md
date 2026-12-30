# TelaDirector 0.21.4 · 导演台稳定性与品牌升级版

本版本修复 Director 台词完整性和并发状态覆盖问题，并将桌面应用正式统一命名为 TelaDirector。

## 修复与改进

- 对 H3 `<d>` 台词标签按顺序逐条一对一匹配；重复台词使用有序 LCS 覆盖率，不再让单条 feed 台词重复满足多条剧本台词。
- 对 Director 项目读写、阶段切换、渲染/素材后台任务和用户编辑进行原子化状态更新，防止旧快照覆盖新数据。
- 统一桌面程序、安装程序、Web 界面、Windows 文件版本信息和更新包名称为 TelaDirector。
- 保留旧安装注册表身份，升级时沿用既有安装目录和用户数据；清理旧 TelaDesktop 程序文件与快捷方式。
- 更新程序内置更新器兼容旧版 TelaDesktop 安装包命名。
- 发布工作流限制为从 main 发布；源码归档只包含 Git 已跟踪文件，确保 tag、源码快照和安装包来自同一发布提交。

## 验证

- Windows 全量 pytest：**1727 passed**。
- 独立 dialogue CLI 测试：**11/11 passed**。
- Forest H3 lint fixtures：**41/41 passed**。
- 前端 TypeScript/Vite 构建：通过。
- PyInstaller 生成 `TelaDirector.exe`，Windows 文件版本 ProductName 校验为 `TelaDirector`。
- NSIS 生成 `TelaDirector-Setup-0.21.4.exe`；安装包构建流程包含打包产物 HTTP smoke test。

## 下载

- `TelaDirector-Setup-0.21.4.exe`：Windows 安装包
- `TelaDirector-0.21.4-source.zip`：Git 跟踪源码快照
- `SHA256SUMS.txt`：安装包和源码快照 SHA-256 校验值
