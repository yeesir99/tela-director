# 04 · TelaDesktop 导演台接入清单（文件 / 函数级）

> 对象：`mailzwj/TelaDesktop` 分支 `feat/director-polish`（0.21.0，未发布，HEAD `2ada9f0` 2026-12-29）。
> 下面全是"要改哪里、怎么改"，按优先级 P0 → P2 排。
>
> **落地状态（2026-12-30）**：P0-1 / P0-2 / P0-3 / P1 已全部落地到 TelaDesktop **0.21.1**（commit `a8f8da1`）；完整改动与验证见 [`06-TelaDesktop-0.21.1落地记录.md`](06-TelaDesktop-0.21.1落地记录.md)。下文保留原始接入分析作为背景。

## 现状（2026-12-30 读码）

| 位置 | 现状 |
|---|---|
| `resources/skills/forest-laoli-h3/` | 已原样内置 upstream v3.3.1（72 个文件，`h3_lint.py` / 22 references / 41 用例都在） |
| `app/director_prompt.py` 29–33 行 | 五个阶段的 references 读取表只挂了 12 / 22 份 |
| `app/director_lint.py`（8.7 KB） | 手写 12 类阻断子集；**没调用 `h3_lint.py`** |
| `resources/skills/director-contract/` | 自写 6 条兜底契约 |
| `g0` | 只有 Ref2VA 一种模式；画幅 9:16 / 16:9；时长档；画风基底 4；段缝 3；语言；空间锚点 |
| `docs/superpowers/specs/2026-12-28-director-workbench-design.md` | 把「h3_lint 通」列在 P2 待办 |

## P0-1 · 接通 `h3_lint.py` 到 compile 确认门（✅ 已落地）

**目标**：compile 产出的 H3 稿在"确认/入队"前，跑一遍 `h3_lint.py`；有 FAIL 不进渲染队列。

**怎么做**

- 位置：`app/director_lint.py` 或 `app/directorservice.py` 的 compile 校验处。
- 调用（子进程，不 import——脚本在 resources 下且自带 main）：
  ```
  python resources/skills/forest-laoli-h3/scripts/h3_lint.py <稿.md> --duration <durationS> [--aspect 16:9] [--json]
  ```
  或对投喂清单数组跑 `h3_lint.py 清单.json --json`（自动读同目录 .txt、逐段查 H36）。
- 解析退出码：`0` 无 FAIL / `1` 有 FAIL / `2` 输入问题；把 FAIL 映射进现有 defects（`code: "H<n>"`），WARN 作为 warnings 展示。
- 多段合稿自动切段；单段稿加 `--duration`；横屏必须 `--aspect 16:9`。
- 单源化：`director_lint.py` 的 12 类阻断子集逐步下线，**H1–H42 以 h3_lint 为唯一权威**；director_lint 只留 h3_lint 没有的语义检查（台词完整性、阶段字段校验等）。

**验收**：`python resources/skills/forest-laoli-h3/scripts/tests/run_tests.py` 41 用例全绿；用一份现有 compile 产物跑 h3_lint，FAIL 能拦住入队。

## P0-2 · 补挂 10 份未使用的 references（✅ 已落地：22/22 全挂）

`app/director_prompt.py` 29–33 行的读取表，按阶段补：

| 阶段 | 新增 | 理由 |
|---|---|---|
| outline | `h3-director-mindset.md` | ★ v3.3.0「剧本前导演前置思考」：先问这段 15 秒装不装得下 |
| shots | `h3-director-mindset.md`、`camera-four-axis-h3.md`、`acting-facs.md`、`acting-listen.md` | 分镜前导演五步 / 四轴联动 / 四区肌肉 / 听戏反应 |
| compile | `gates.md`、`checklist.md` | 三级门禁 P0/P1/P2 + 62 项清洗清单 |
| feed / render 失败 | `delivery.md`；`diagnose.md` | 交付剥壳 / D01–D50 废片诊改症状码（映射到失败提示） |
| 可选 | `pipeline.md`、`examples.md` | 流程细则 / 只当结构骨架，不当题材样板 |

**注意**：references 有字符预算（`_read_ref` 一类逻辑），加挂要确认预算和阶段 system prompt 的总长；可只摘「★」小节。

## P0-3 · g0 六项锁补齐（✅ 已落地：5 模式 / 3 模型档 / 空间锚点四件套硬门）

> 落地实现：`normalize_g0` 强校验 T2VA / I2VA / L2VA / FL2VA / Ref2VA、H3 / H3-Highspeed / H3-Lite 及对应时长档、styleCard 01–24、M1/M2；`confirm_stage("g0")` / `shots` 增加空间锚点四件套校验；前端 G0 操作台补齐全部字段。

对照 forest G0：

| forest G0 | TelaDesktop g0 现状 | 动作 |
|---|---|---|
| A 模式：T2VA / I2VA / L2VA / FL2VA / Ref2VA | 只有 Ref2VA | 至少标注"模式=Ref2VA"；扩 T2VA 等另立需求 |
| B 时长档 4–15s | 有 | 对齐 forest 档位（4/5/8/10/12/15） |
| C 画风基底 4 类 | 有（4 类 styleBase） | 可扩 24 张影调卡（见 05） |
| D 资产形态 M1 文字档 / M2 已锁参考图 | 有 `textOnly` 等价物 | 与 forest 命名对齐，锁卡里显式声明 |
| E 段缝 3 种 | 有 seam 3 | 对齐：尾帧锚定 / 换机位硬切 / 空镜过渡 |
| F 空间锚点卡 | 有 anchors | 检查"未钉不许动手"是否硬门（当前 g0 是强规则） |

## P1 · 台词完整性对照接进确认门（✅ 已落地：4-gram ≥0.85 通过，<0.85 阻断）

- 新增一个小工具（本仓库 `scripts/dialogue_diff.py` 可直接用）：上游 `script` 层台词 ↔ compile 稿 `<d>` 台词，4-gram 覆盖率 < 0.5 → 阻断，0.5–0.85 → 警告。
- 位置：compile 确认门，与 h3_lint 同一次跑；问题定位到具体台词行。

## P2 · 其他

- 把 h3_lint 的 41 个用例当作 director 的单测基线（放 CI）。
- `delivery.md` 的"剥壳 .txt + 图槽表 + 清单 JSON"与现有 feed 三件套对齐（现在 feed 是 txt / 图槽表 / 清单）。
- `diagnose.md` 的 D 症状码做成渲染失败 UI 的「排查建议」链接。

## 改动文件速查

| 文件 | 改动 |
|---|---|
| `app/director_prompt.py` | 29–33 行 references 读取表（+10 份）；预算复核 |
| `app/director_lint.py` | 接入 h3_lint（实际用 importlib 动态加载，不依赖子进程，兼容 PyInstaller）；保留语义检查 |
| `app/directorservice.py` | compile 确认门串联 h3_lint + dialogue_diff |
| `web/src/pages/Director.tsx` | 失败/警告展示 H 码；g0 增补锁字段 UI |
| `resources/skills/forest-laoli-h3/` | 保持原样，随上游更新 |

> 备注：以上行号基于 2026-12-30 的 `feat/director-polish` 源码；分支后续有改动请以文件为准。
