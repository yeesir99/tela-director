# tela-director · TelaDesktop 导演台 H3 补充包

> 把「漫剧老李」生态里面向 Seedance 的 **manju-laoli-skill** 里模型无关的方法论拆出来，接到 **MiniMax H3（海螺 3.0）** 上；并给出 **TelaDesktop 导演台**（`feat/director-polish` 分支 0.21.0，未发布）可落地的接入清单与配套小工具。

**独立新建的资料 + 工具仓库（不是 fork）**：不复制上游源码、不绑定任何渲染端、不含模型权重。

## 结论速览

| # | 结论 |
|---|---|
| 1 | **manju-laoli-skill 不能整包搬**：七段式【栏名】、`@CHR/@SCN/@PRP`、`参考图N`、台词 `【…】`、整数秒时间轴、Hit-Stop 等，在 H3 里大批是 FAIL（H8 / H13 / H16） |
| 2 | **H3 已有对口规则库**：同作者的 [forest-laoli-h3](https://github.com/lixiaoxiao9888-create/forest-laoli-h3) v3.3.1（MIT，22 份 references + `h3_lint.py` H1–H42 + 41 用例） |
| 3 | **TelaDesktop 导演台已原样内置 forest-laoli-h3 v3.3.1**（72 个文件），但 `h3_lint.py` 未接线、22 份 references 只挂了 12 份、`director_lint.py` 仅 12 类阻断子集 |
| 4 | 真正的工作量 = **应用侧**（接 `h3_lint` / 补挂 10 份 references / 补 g0 锁）+ **增量侧**（从 manju 补 forest 没有的：编剧层、角色差异矩阵、24 影调卡、台词完整性对照、素材形态 M0、上下文治理） |

## 三个上游

| 仓库 | 版本 · 许可 | 定位 | 在本项目里的角色 |
|---|---|---|---|
| [mailzwj/TelaDesktop](https://github.com/mailzwj/TelaDesktop) `feat/director-polish` | 0.21.0 未发布 · Apache-2.0 | Windows 桌面工作台（串行 GPU 队列 + tela 推理引擎） | **落地宿主**：导演台 0.21.0 |
| [lixiaoxiao9888-create/manju-laoli-skill](https://github.com/lixiaoxiao9888-create/manju-laoli-skill) | V9.5.25 · MIT | 短剧全流程 Skill（Seedance 锁定） | **方法论来源**：编剧 / 资产 / 分镜 / 打戏 / 机检工程 |
| [lixiaoxiao9888-create/forest-laoli-h3](https://github.com/lixiaoxiao9888-create/forest-laoli-h3) | v3.3.1 · MIT | MiniMax H3 专用 Skill | **H3 语法与机检权威**（TelaDesktop 已内置） |

## 目录

```
docs/
  01-三库对照.md                    # TelaDesktop / manju / forest 定位与数字
  02-七段式到H3六段式映射.md         # 七段式 → 六段式 / 三字段 的字段级映射
  03-H3硬冲突清单.md                # manju 规则逐条对照 H3 机检门与处置
  04-TelaDesktop导演台接入清单.md     # 文件/函数级的接入待办
  05-manju增量补充计划.md            # forest 没有、值得从 manju 补的部分
references/
  character-diversity-matrix-h3.md   # H3 版「全剧角色视觉差异矩阵」草稿
scripts/
  dialogue_diff.py                   # 台词完整性 4-gram 对照（上游稿 ↔ H3 <d> 台词）
  test_dialogue_diff.py              # 最小自测（5 用例）
examples/
  script_sample.md                   # 示例：上游分镜稿（台词行）
  feed_sample.md                     # 示例：H3 六段式投喂稿
```

## 工具：`scripts/dialogue_diff.py`

思路来自 manju 的 `script_feed_diff.py`，改成读 H3 投喂稿的 `<d>…</d>`：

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
- [ ] TelaDesktop：接通 `h3_lint.py` 到 compile 确认门
- [ ] TelaDesktop：补挂 10 份未使用的 forest references
- [ ] TelaDesktop：g0 六项锁补齐（模式 5 种 / 素材形态 M1·M2 / 空间锚点卡）
- [ ] 增量：24 张影调美术卡 → H3 风格句翻译层
- [ ] 增量：角色视觉差异矩阵 / 群像卡 → H3 资产层
- [ ] 增量：台词完整性对照接进确认门

## 许可与来源

- 本仓库文档与代码为原创，MIT License（见 `LICENSE`）。
- 文中引用的规则编号（H1–H42 等）、概念与链接来自上游 MIT 仓库，版权归原作者；本仓库不复制其大段原文。
- 非 MiniMax 官方项目；与 MiniMax、TelaDesktop、漫剧老李无隶属关系。
