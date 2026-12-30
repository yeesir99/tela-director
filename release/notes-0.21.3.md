# TelaDirector 0.21.3 · 修复版

在 0.21.2（H3 导演台完整版）基础上修复一个并发读写问题。

## 修复内容

- `DirectorStore.load/save` 串行化同一个项目文件的读写，并在 Windows 短暂文件占用时重试读取，避免后台资产出图写 `project.json` 时轮询误报「导演项目不存在或已损坏」。
- 版本号升至 0.21.3，更新检查继续指向 `yeesir99/tela-director`。

## 验证

- 全量 pytest：1710 passed。
- 并发回归用例连续 5 次通过。

## 下载

- `TelaDirector-Setup-0.21.3.exe`：Windows 安装包
- `TelaDirector-0.21.3-source.zip`：完整源码快照
- `TelaDirector-0.21.3.patch`：相对上游 `2ada9f0` 的完整补丁
