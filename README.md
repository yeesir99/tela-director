# TelaDirector · MiniMax H3 导演台补充包

> 本仓库最初把「漫剧老李」生态里面向 Seedance 的 **manju-laoli-skill** 里模型无关的方法论拆出来，接到 **MiniMax H3（海螺 3.0）** 上，并集成到原 **TelaDesktop** 桌面宿主；该桌面程序现已更名为 **TelaDirector**。（`feat/director-polish` 分支 0.21.0 → **0.21.1**）可落地的接入清单、配套工具与已落地的补丁包。


> **产品改名说明：** TelaDirector 是原 TelaDesktop 程序的更名版本。历史上游仓库链接、旧安装包文件名和 0.21.1 落地记录保留原名，仅用于追溯来源，不代表当前程序仍使用 TelaDesktop 名称。

## 结论速览

| # | 结论 |
|---|---|
| 1 | **manju-laoli-skill 不能整包搬**：七段式【栏名】、`@CHR/@SCN/@PRP`、`参考图N`、台词 `【…】`、整数秒时间轴、Hit-Stop 等，在 H3 里大批是 FAIL（H8 / H13 / H16） |
| 2 | **H3 已有对口规则库**：同作者的 [forest-laoli-h3](https://github.com/lixiaoxiao9888-create/forest-laoli-h3) v3.3.1（MIT，22 份 references + `h3_lint.py` H1–H42 + 41 用例） |
| 3 | **TelaDirector 导演台已把 forest-laoli-h3 接通**（0.21.1）：`h3_lint.py` 接入 compile / export 确认门；22 份 forest references 全部按阶段挂载；`director_lint.py` 改为「h3_lint 权威 + 语义门」 |
| 4 | **六项改造全部落地**：5 种模式 / 3 档模型 / 空间锚点 / 24 张影调卡 H3 风格句 / 角色差异矩阵 + 群像卡 / 台词 4-gram 完整性门 |

## 三个上游

| 仓库 | 版本 · 许可 | 定位 | 在本项目里的角色 |
|---|---|---|---|
| [mailzwj/TelaDesktop](https://github.com/mailzwj/TelaDesktop) `feat/director-polish` | 0.21.0 未发布 → 本仓库补丁升至 0.21.1 · Apache-2.0 | Windows 桌面工作台（串行 GPU 队列 + tela 推理引擎） | **落地宿主**：导演台 |
| [lixiaoxiao9888-create/manju-laoli-skill](https://github.com/lixiaoxiao9888-create/manju-laoli-skill) | V9.5.25 · MIT | 短剧全流程 Skill（Seedance 锁定） | **方法论来源**：编剧 / 资产 / 分镜 / 打戏 / 机检工程 |
| [lixiaoxiao9888-create/forest-laoli-h3](https://github.com/lixiaoxiao9888-create/forest-laoli-h3) | v3.3.1 · MIT | MiniMax H3 专用 Skill | **H3 语法与机检权威**（TelaDirector 已内置） |

## 落地包（TelaDesktop 0.21.1）

| 项 | 值 |
|---|---|
| 安装包 | `G:\GitHub\TelaDesktop-release\TelaDesktop-Setup-0.21.1.exe`（19.5 MB，不内置引擎，首次启动可在应用内下载） |
| 安装包 SHA256 | `AA8AD6C435B4AF81F5C845FE0B1E47B7380C9AC3C41A6F04164AA7C58F663296` |
| 源码工作区 | `G:\GitHub\TelaDesktop`（baseline `4b75652` + commit `a8f8da1`） |
| 补丁 | [`patches/README.md`](patches/README.md)（本机完整补丁 `patches/TelaDesktop-0.21.1-h3-upgrade.patch`，22 个文件，+3100 / −213） |
| 验证 | 全量 pytest **1710 passed**；导演相关 **94 passed**；forest 41 用例全过；24 张影调卡逐张过 `h3_lint` **0 FAIL**；`pnpm build` 通过；0.21.1 构建冒烟测试通过 |
| 落地记录 | [`docs/06-TelaDesktop-0.21.1落地记录.md`](docs/06-TelaDesktop-0.21.1落地记录.md) |

应用补丁（在 TelaDesktop 源码根目录，对应 baseline `4b75652`）：

```bash
git apply patches/TelaDesktop-0.21.1-h3-upgrade.patch
```

## 目录

```
docs/
  01-三库对照.md                    # TelaDesktop / manju / forest 定位与数字
  02-七段式到H3六段式映射.md         # 七段式 → 六段式 / 三字段 的字段级映射
  03-H3硬冲突清单.md                # manju 规则逐条对照 H3 机检门与处置
  04-TelaDesktop导演台接入清单.md     # 文件/函数级的接入清单（含落地状态）
  05-manju增量补充计划.md            # forest 没有、值得从 manju 补的部分（含落地状态）
  06-TelaDesktop-0.21.1落地记录.md   # 0.21.1 六项改造的落地、验证与打包记录
references/
  character-diversity-matrix-h3.md   # H3 版「全剧角色视觉差异矩阵 + 群像资产卡 + 人群调度卡」
  style-cards-h3.md                  # 24 张影调美术卡 → H3 风格句翻译层（编译首行直接注入）
scripts/
  dialogue_diff.py                   # 台词完整性 4-gram 对照（上游稿 ↔ H3 <d> 台词）
  test_dialogue_diff.py              # 最小自测（5 用例）
patches/
  README.md                          # 完整补丁的本机路径、基线、应用与重生成说明
examples/
  script_sample.md                   # 示例：上游分镜稿（台词行）
  feed_sample.md                     # 示例：H3 六段式投喂稿
```

## 工具：`scripts/dialogue_diff.py`

思路来自 manju 的 `script_feed_diff.py`，改成读 H3 投喂稿的 `<d>…</d>`；TelaDesktop 0.21.1 已把同样的 4-gram 逻辑内置到 `app/director_dialogue.py`，并接入 compile / export 确认门：

```bash
python scripts/dialogue_diff.py --script examples/script_sample.md --feed examples/feed_sample.md
python scripts/dialogue_diff.py --script 上游稿.md --feed 投喂稿.md --json
```

- 逐句 4-gram 覆盖率：≥ 0.85 PASS；0.5–0.85 PARTIAL；< 0.5 MISSING。
- 退出码：0 全部 PASS / 1 有 PARTIAL 或 MISSING / 2 输入问题。
- 纯标准库，Python 3.9+。
- 自测：`python -m unittest discover -s scripts -p "test_*.py"`（5 用例）。

## 路线图

- [x] 三库对照、七段式→六段式映射、硬冲突清单
- [x] `dialogue_diff.py` 工具 + 示例
- [x] TelaDesktop：接通 `h3_lint.py` 到 compile 确认门（并同步到 export 确认门）
- [x] TelaDesktop：补挂 10 份未使用的 forest references（22/22 全挂）
- [x] TelaDesktop：g0 六项锁补齐（模式 5 种 / 模型档 3 种 / 画幅 / 时长档 / 画风 / 素材形态 M1·M2 / 空间锚点卡 / 影调卡）
- [x] 增量：24 张影调美术卡 → H3 风格句翻译层
- [x] 增量：角色视觉差异矩阵 / 群像卡 → H3 资产层
- [x] 增量：台词完整性对照接进确认门

## 许可与来源

- 本仓库文档与代码为原创，MIT License（见 `LICENSE`）。
- 文中引用的规则编号（H1–H42 等）、概念与链接来自上游 MIT 仓库，版权归原作者；本仓库不复制其大段原文。
- 补丁仅针对 TelaDesktop `feat/director-polish` 0.21.0 快照（baseline `4b75652`）；TelaDesktop 为 Apache-2.0。
- 非 MiniMax 官方项目；与 MiniMax、TelaDesktop、漫剧老李无隶属关系。
