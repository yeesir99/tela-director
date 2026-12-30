# TelaDesktop 0.21.1 补丁包

完整补丁文件保存在本机（207 KB，超出 GitHub 连接器单次文本推送体积上限，未写入本仓库）：

- 路径：`G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch`
- 基线：`G:\GitHub\TelaDesktop` commit `4b75652`（upstream `feat/director-polish` 0.21.0 快照）
- 落地提交：`a8f8da1`
- 变更规模：22 个文件，+3100 / −213（含新增 20 项专项测试）
- 补丁文件 SHA256：`910905D7A6040518DBF741C56F5DB1DC9136407E4D93C7C07E060A976BBB05BB`（207,407 字节）

应用：

```bash
# 在 TelaDesktop 源码根目录（先确认 HEAD 是 4b75652）
git apply /path/to/TelaDesktop-0.21.1-h3-upgrade.patch
```

如需重新生成：

```powershell
Set-Location 'G:\GitHub\TelaDesktop'
git diff 4b75652 a8f8da1 --binary > 'G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch'
Get-FileHash 'G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch' -Algorithm SHA256
```

功能说明、改动文件清单与验证结果见 [`../docs/06-TelaDesktop-0.21.1落地记录.md`](../docs/06-TelaDesktop-0.21.1落地记录.md)。
