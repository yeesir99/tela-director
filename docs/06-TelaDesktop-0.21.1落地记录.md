# 06 · TelaDesktop 0.21.1 落地记录（六项改造）

> 日期：2026-12-30。对象：`G:\GitHub\TelaDesktop`（`mailzwj/TelaDesktop` 的 `feat/director-polish` 0.21.0 快照，baseline `4b75652`，落地 commit `a8f8da1`）。
> 原则：六项全部落地，不留半成品；每项都有测试或机检兜底。

## 改动总览

| 项 | 落地内容 |
|---|---|
| ① `h3_lint.py` 接入 compile 确认门 | `app/director_lint.py` 用 importlib 动态加载 `forest-laoli-h3/scripts/h3_lint.py`（不依赖子进程、兼容 PyInstaller），`lint_project` 合并 H1–H42 FAIL/WARN；`confirm_stage("compile")` 与 `export_feed` 都跑；中文项目注入 guard 句（`clean uncaptioned raw cinema footage, text-free visual frame. `）满足 H13 |
| ② 补挂 10 份未使用的 forest references | `app/director_prompt.py` 的 `_REFERENCE_FILES` 从 12 份补到 forest 22/22 全挂，并新挂两份 contract refs（`style-cards-h3.md`、`character-diversity-matrix-h3.md`），按 outline / shots / compile / feed / diagnose 分阶段加载 |
| ③ g0 六项锁补齐 | `DIRECTOR_MODES = T2VA / I2VA / L2VA / FL2VA / Ref2VA`；`MODEL_TIERS = H3 / H3-Highspeed / H3-Lite`，时长档按模型区分（H3/H3-Lite：4/5/8/10/12/15；Highspeed 另加 20/25/30）；`ASSET_MODES = M1 / M2`，资产出图后自动由 M1 升 M2；`normalize_g0` 校验 `styleCard` 01–24；`confirm_stage("g0")` 硬检查空间锚点四件套（`furniture` 非空、`positions` 至少 1 条 who+where、`directions` ≥3 条、`doors` 若存在须 name+state，否则 `DIRECTOR_SPACE_INCOMPLETE`）；`role=group` 默认 16:9 / 2.0MP；前端 `types.ts` / `Director.tsx` 补全锁 UI 与首尾帧锚点选择 |
| ④ 24 张影调美术卡 → H3 风格句 | 新增 `app/director_styles.py`：`STYLE_CARDS`（01–24）、`style_sentence`（可见要素短语，禁导演名/抽象词）、`style_card_choices`、`render_reference_markdown`；编译时把所选影调卡风格句注入首行；`resources/skills/director-contract/references/style-cards-h3.md` 与模块输出同步断言；24 张卡逐张过 `h3_lint` 0 FAIL |
| ⑤ 角色差异矩阵 / 群像卡 → H3 资产层 | 新增 `resources/skills/director-contract/references/character-diversity-matrix-h3.md`（角色视觉差异矩阵 + GRP-7 字段群像资产卡 + 人群调度卡 8 字段），随资产阶段参考加载；导演台支持 `role=group` 群像资产 |
| ⑥ 台词完整性对照接进确认门 | 新增 `app/director_dialogue.py`：4-gram 覆盖率，`THRESHOLD = 0.85`（PASS），`MISSING_THRESHOLD = 0.5`（<0.5 阻断，0.5–0.85 警告）；`extract_feed_lines` 只提取 `<d>` 台词并去语言标签；接入 `confirm_stage("compile")` 与 `export_feed`，问题定位到具体台词行 |

## 改动文件清单

新增：

- `app/director_styles.py`
- `app/director_dialogue.py`
- `resources/skills/director-contract/references/style-cards-h3.md`
- `resources/skills/director-contract/references/character-diversity-matrix-h3.md`
- `tests/test_director_h3_upgrade.py`（20 个用例）

修改：

- `app/__init__.py`（0.21.1）、`app/config.py`
- `app/director.py`、`app/director_lint.py`、`app/director_prompt.py`、`app/directorservice.py`、`app/directorspec.py`、`app/prompts.py`、`app/server.py`
- `tests/test_api_director.py`、`tests/test_config.py`、`tests/test_directorservice.py`、`tests/test_prompts_director.py`
- `web/src/lib/types.ts`、`web/src/pages/Director.tsx`、`web/package.json`
- `build.ps1`（默认 `-Version 0.21.1`）

提交统计：22 files changed, 3100 insertions(+), 213 deletions(-)。

## 验证结果

| 项 | 结果 |
|---|---|
| 导演相关 10 个测试文件 | 94 passed |
| 全量 pytest | **1710 passed**（263.04s，仅既有 Starlette 弃用 warning） |
| forest 自带测试 `scripts/tests/run_tests.py` | 41 / 41 全过 |
| 24 张影调卡逐张 `h3_lint` | 全部 0 FAIL |
| 前端 `pnpm build`（tsc --noEmit + vite build） | 通过（仅 chunk 体积 warning） |
| 0.21.1 安装包构建冒烟 | 通过（HTTP 健康、引擎可安装、V100 硬件识别） |

## 构建产物

| 产物 | 路径 / 值 |
|---|---|
| 安装包 | `G:\GitHub\TelaDesktop-release\TelaDesktop-Setup-0.21.1.exe`（19.5 MB，无内置引擎） |
| SHA256 | `AA8AD6C435B4AF81F5C845FE0B1E47B7380C9AC3C41A6F04164AA7C58F663296`（20,497,198 字节） |
| dist 副本 | `G:\GitHub\TelaDesktop\dist\TelaDesktop-Setup-0.21.1.exe` |
| 免安装目录 | `G:\GitHub\TelaDesktop\dist\TelaDesktop\TelaDesktop.exe`（`_internal\resources\skills\` 已核对含 h3_lint、gates.md、两份新 contract refs） |
| 补丁 | `G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch`（仓库说明 `patches/README.md`） |
| 补丁 SHA256 | `910905D7A6040518DBF741C56F5DB1DC9136407E4D93C7C07E060A976BBB05BB`（207,407 字节，4202 行） |

注意：`TelaDesktop-Setup-0.21.0.exe`（18,630,843 字节）是打补丁前的原始功能快照安装包，保留用于对比。

## 关键实现备注

- `h3_lint.py` 不在运行时当子进程跑，而是用 `importlib` 按文件路径加载为模块；这样打包进 PyInstaller 后也能工作，同时避免外部 Python 依赖。
- 中文项目文本若被 H13 判为「镜头/画面外文字」，在 compile 时统一前置 guard 句：`clean uncaptioned raw cinema footage, text-free visual frame. `（不改用户原文，只做前缀语境）。
- `DIRECTOR_CONTRACT` 已补三条：末镜 `the movement stops and the picture holds still`、方位用语 `screen-left / screen-right`、单段 45–70 词。
- 新增的两份 reference 属于 `director-contract/references/` 而不是 `forest-laoli-h3/references/`，因为 `tests/test_director_skill.py` 断言 forest references 恰好 22 份；两份文件内容与 H3 规则一致，随 contract 挂载。

## 应用补丁

```powershell
Set-Location 'G:\GitHub\TelaDesktop'
git status   # 确认 HEAD 为 4b75652（或已在其上）
git apply 'G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch'
```

若需从 commit 重生成补丁：

```powershell
Set-Location 'G:\GitHub\TelaDesktop'
git diff 4b75652 a8f8da1 --binary > 'G:\GitHub\tela-director\patches\TelaDesktop-0.21.1-h3-upgrade.patch'
```
