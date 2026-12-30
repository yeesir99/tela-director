# 05 · manju 增量补充计划（forest 没有、值得搬的）

> forest-laoli-h3 的 README 致谢里写明：打戏与分镜方法论吸收自「漫剧老李」Short-Drama Director Suite **V7.4.26**。
> 而 manju 现在是 **V9.5.25**——V8 / V9 新增的很多能力 forest 并没有。下面按"值不值得搬 / 怎么搬成 H3 版"排。
>
> **落地状态（2026-12-30）**：P1 #1 角色差异矩阵 / #2 24 影调卡 / #3 台词完整性，P2 #6 群像卡已落地到 TelaDesktop 0.21.1；#4 M0、#5 剧本层深度、#7 上下文治理、#8 总检仍为后续可选。详见 [`06-TelaDesktop-0.21.1落地记录.md`](06-TelaDesktop-0.21.1落地记录.md)。

## 优先级 P1（直接增益）

### 1. 全剧角色视觉差异矩阵（防千人一面）（✅ 已落地）

- 来源：manju `sd-asset-engine` Step 3 / `references/character-diversity-engine.md`
- forest 现状：`asset-layer.md` 只有三清单 / 9 图预算 / 一致性三条，没有"全剧同类排异"的硬门。
- H3 改法：矩阵放在 assets 阶段提示词里；产出直接落到 `subject_definitions`（只写可见外观），不要生图模板那套"瓜子脸/剑眉星目"的黑名单套话。
- 本仓库已放正式版：`references/character-diversity-matrix-h3.md`（含群像资产卡 GRP 7 字段与人群调度卡 8 字段）。

### 2. 24 张影调美术卡 → H3 风格句翻译层（✅ 已落地）

- 来源：manju `short-drama-director/references/style-bible/`（24 张 = 6 赛道 × 4）
- forest 现状：G0 C 画风基底只有 4 类（真人 / 3D·半写实 / 手绘 / 水墨）。
- H3 改法：每张卡转成一句"可见要素短语"（质感 / 色温 / 光位 / 景深 / 空气介质），放在 `[Shot 1]` 之前；**不能带导演名 / 抽象词**。选定即冻结（和 g0 锁一致）。

### 3. 台词完整性 4-gram 对照（✅ 已落地）

- 来源：manju `sd-feed-engine` 步骤 7 / `script_feed_diff.py`
- 现状：H3 只有 H20 台词密度 / H39 单段字数；没有"上游台词是否漏句"的检查。
- H3 改法：比对 `script` 层台词 vs compile 稿里的 `<d>` 内容（本仓库 `scripts/dialogue_diff.py`）。

### 4. 素材形态 M0（纯文字档）

- 来源：manju `asset-delivery-modes.md`（M0 / M1 / M2）
- forest 只有 M1 / M2；TelaDesktop 有 `textOnly` 等价物。
- H3 改法：M0 = 不挂图、只写 `<Subject N>` 文字定义（不写 `Picture N`）。

### 5. 剧本层深度

- 来源：manju `sd-script-engine`：六阶段编剧链、五席圆桌审核、剧本体检、台词拟人化
- forest 的 `script-layer.md` 只有 7.3 KB（分集卡 / 分场 / 带刺台词 / 情绪节拍 / 拆段表）。
- H3 改法：作为 outline / script 阶段的"方法论参考"按需加载；台词密度仍以 forest 的 `dialogue-density.md` 为准。

## 优先级 P2（看需要）

### 6. 群像卡 `GRP-N`（✅ 已落地：`role=group` + GRP 7 字段 + 人群调度卡）

- 来源：manju `continuity-and-crowd.md`
- H3 改法：群像参考图 = 1 槽；`<Subject N>` 定义为群像；**同镜 ≤2 人物标签**（H30）仍要守。

### 7. 上下文治理

- `WIKI_INDEX.md` + `wiki_engine.py`（按需召回 3–5 份）、`slice_context.py`（按阶段切片）、`compile_episode_brief.py`（≤6000 字零分支执行指令）、"单批输出 ≤8k token、按结构切批、落盘即续"的预算铁律。
- 可作 TelaDesktop 章节参考加载策略 / `director_prompt.py` 的 charBudget 优化参考。

### 8. 11 项总检 `run_all_checks.py`

- 包完整性 / 锁凭证 / 契约核销 / 投喂闸门 / 剧本可拍性 / 看板编译 / 动态指令编译……
- 其中"H3 已有对应"的不用搬；**锁凭证 `src=user` 机检**、**契约核销** 两条理念值得抄进 TelaDesktop 的 g0 确认门。

## 不要搬（明确列出，防止误用）

- 七段式语法、`@` 锚点、`参考图N`、Seedance 时长 / 字数档、C 系 122 个检查码（`validate_prompt.py`）
- 打戏里的 Hit-Stop / 顿挫 / 蓄力 / 慢动作（H16 FAIL）
- 「硬切禁定格」「全景全员点名」（与 H27 / H30 相反）
- 段 7 极简禁项、真人脸红线（H3 无）

> 来源：manju-laoli-skill V9.5.25（MIT）
