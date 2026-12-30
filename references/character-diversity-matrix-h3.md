# H3 版 · 角色视觉差异矩阵 + 群像资产卡 + 人群调度卡

> 来源理念：manju-laoli-skill `sd-asset-engine`（`character-diversity-engine.md`、`continuity-and-crowd.md` §三，MIT）。
> 用途：assets 阶段写 `<Subject N>` 定义之前先填「差异矩阵」与「群像卡」，防"同性别角色一张脸 / 同一套造型 / 群演每段换脸 / 背景人站桩"。
> 本文件是 H3 版改写：只输出**可见外观**；声线另走 `detailed_description` 的说话人短语；群像走 TelaDesktop 资产的 `group` 角色（一个群像 = 一个图槽）。

## 一、四条同类排异硬检（角色）

| # | 检查 | 要求 |
|---|---|---|
| 1 | 同性别脸型骨相 | 不能同款；至少一项不同（圆脸 / 长脸 / 方颌 / 颧骨高 / 下颌窄 …） |
| 2 | 同性别发型剪影 | 轮廓要能"黑影认人"：长度、分缝、束法、刘海各不同 |
| 3 | 全剧面部记忆点 | 互斥且**全剧唯一**：疤 / 痣 / 眼镜 / 雀斑 / 缺耳环 / 眉断 … 不能两人共用 |
| 4 | 同框服装廓形 + 主色相 | 廓形 A–D（H 型 / X 型 / A 型 / O 型）与主色相错开；同框不得撞色撞廓形 |

黑名单（禁用均值套话）：瓜子脸、剑眉星目、黑色短发、黑色西装、皮肤白皙、身材高挑……（至少给出可替换的**具体**词）

## 二、角色差异矩阵填写表

| 角色 | 性别 / 年龄感 | 脸型骨相 | 发型剪影 | 面部记忆点（全剧唯一） | 服装廓形 / 主色 | 声线（→ 说话人短语，不进定义） |
|---|---|---|---|---|---|---|
| 苏念 | 女 / 28 | 窄长脸、下颌线清晰 | 齐肩黑直发、左分缝 | 右眉尾一道浅疤 | H 型灰亚麻衬衫 / 灰 | low, flat, cool voice; slow pace |
| 陈默 | 男 / 33 | 方颌、颧骨高 | 短寸 | 左眉尾一颗小痣 | 深灰立领夹克 / 深灰蓝 | low, gravelly, quiet; even pace |
| … | | | | | | |

> 同框检查：把每场**同框角色**放在一起对第 4 条，撞色撞廓形就改。

## 三、转成 H3 `subject_definitions`（角色；英文，只写可见外观）

模板：

```
<Subject 1> is the woman in Picture 1: late twenties, a narrow long face with a crisp jawline, shoulder-length straight black hair parted on the left, a faint pale scar at the tail of her right eyebrow, a grey linen shirt with the top button open, a thin silver chain on her right wrist. Image used to lock her appearance.
```

写法要点：

- 只写：发式 / 肤色 / 服装 / 体型 / 显著标记 / 随身物；**不写**性格、身世、心理、声纹。
- `Picture N` = 图槽序号（全片一次钉死，每段全挂、不省图）。
- 定义数 ≤9；定义了就必须在正文被引用；群像也占一个图槽（建议全片群像 ≤2 组）。
- 标记 "Image used to lock her appearance / the space / the prop" 说清用途。
- 正文禁 `@`、禁 `【】`、禁坐标 / ASCII（H8）。
- 声线：写到 `detailed_description` 里 `(S1)` 前的英文说话人短语（音高 / 音质 / 语速 / 口音）。

## 四、群像资产卡（`role = group`；★ 第四族资产）

> 在 TelaDesktop 里「群像」= 一个 `role: "group"` 的资产条目（`name` 写群体名，如 `宋府家丁`，`definition` 写下列 7 字段的可见版，`prompt` 写 3 格并排群像参考图的出图提示）。

**触发门（命中任一即建群像 `group` 资产）**：① 同一群体**跨 ≥2 段**出现；② 群体承担**叙事功能**（侍卫护驾 / 家族列席 / 百官朝拜）；③ 群体在**特写或中近景**里入画（景别越紧，长相越要锁）。纯远景、无固定形象、无个体动作的路人不建 `group`，改用第五节「人群调度卡」密度句。

**7 字段（缺一即不合格，写进该资产的 `definition` 英文版）**：

```
【群像资产 GRP-〔编号〕】〔群体名，如：宋府家丁〕
① 统一制式：服装/甲胄/发式/配饰的统一规格（逐项写清，禁"统一着装"这类空话）
② 年龄与性别构成：如"25~40 岁男性为主，混 1~2 名中年女性"
③ 体态与身高带：如"170~180cm，体格偏壮；无过瘦/过高者"
④ 可辨识度分级：A 级（有个体脸，须逐个拆成 character 4 View）/ B 级（统一制式无个体脸，一张群像图即可）
⑤ 数量与密度基准：默认同框人数带 + 允许的稀疏/密集档
⑥ 场景绑定：常出现于哪些场景（对应 scene 资产）
⑦ 状态轨迹：有无换装/受伤/溃散等跨段状态变化（→ 连写，无变化写"无状态变化"）
```

**出图规范（B 级主力；与角色 4 View 同源）**：

- **一张群像参考图 = 3 格横向并排**：① **制式细节格**（甲胄/服装正面特写）② **3~5 人合影格**（交代体态带与年龄构成）③ **远景群像格**（交代密度与遮挡关系）。
- **B 级群体**：②③ 格内**不刻画个体五官**（统一制式、脸部弱化），避免模型"发明"个体脸 → 下一段变脸。
- **A 级群体**：先把其中**有台词 / 有特写 / 出戏的个体**拆成 `character` 资产（逐个 4 View）——**禁用一张群像图硬扛有台词的个体**。
- 构图：横版（16:9），三格等宽并排，白底或干净中性背景，平视、50mm 等效无畸变；**禁**在群像图里出现主角（主角走自己的 `character` 资产）。
- 群像资产 `prompt` 必须写清：`three-panel horizontal character reference sheet`、三格内容、B 级 `faces kept uniform and understated, no individual facial detail`、主色/制式逐项可见词，且不含否定词（H3 规则同样适用于出图提示的正面描述，必要时改用 `uniform, plain, understated`）。

**转成 H3 `subject_definitions`（群像）**：

```
<Subject 4> is the household servant group in Picture 4: men aged 25 to 40, 170 to 180 cm, sturdy builds, matching slate-grey short jackets with dark cloth belts and topknots, plain faces kept uniform, shown in a three-panel reference sheet of uniform detail, group line-up and distant crowd. Image used to lock this recurring group.
```

- 正文引用：`a household servant group in grey short jackets (Picture 4)`，不写个体名、不给群演加台词；群演动作只能写制式允许的集体动作（护在门两侧 / 齐齐低头 / 沿廊下散开）。
- A 级群像里出了名的个体，正文用他/她自己的 `Picture N`（character 资产），群像图只做背景补充。

## 五、人群调度卡（仅无辨识度背景人群 · 投喂层密度句）

**何时启用**：公共空间、街道、商场、车站、学校、医院、营业餐厅等需要路人真实感的场景，且没有建 `group` 资产。

H3 编译稿里**不出现"人群卡001 / 同上一段人群 / 保持之前人流"这类管理说明**，必须翻成模型能直接读的可见密度句（写在 `detailed_description` 的相应镜头里）：

```
Foreground: two out-of-focus passers-by crossing left to right. Midground: five customers walking between the tables, carrying trays. Background: a dozen seated diners. Foot traffic flows from frame-left to frame-right and never blocks the lead's face. Ambient murmur of a busy teahouse.
```

**调度卡 8 字段（写给你自己核对，转成上面这类英文句子）**：

```
① 绑定信息：对应哪个场景（Picture N）
② 密度等级：稀疏/中等/密集
③ 景深层次分布：前景几人、中景几人、远景几人
④ 人群类型：路人/顾客/学生/乘客……（与场景匹配）
⑤ 移动与遮挡规则：人流方向、是否遮挡主体
⑥ 声音与氛围：环境人声层次（进 overall_soundscape）
⑦ 禁止项：不允许出现的元素（翻成正面可见物，不写 no/without）
⑧ 行为字段（★ 必填 · 治「背景人僵尸化」）：每人/每层正在做的事——
   前景写具体事务（动词+宾语），中景写事务+穿画方向，远景只写整体倾向；
   禁「站着/看着/在旁/围观」等状态词，必须落到手上动作
```

- **无路人需求时**：不写人群句，也不新增任何"人群字段"；画面只描述在场角色与场景里的固定物。
- 群像组（`group` 资产，有图槽）用 `<Subject N>` + `(Picture N)` 锚定；纯背景人流（无图槽）只用密度句，不写成 `<Subject>`，也不使用正脸特写。

## 六、自检清单

- [ ] 同性别两两对比过 1–4 条，无同款
- [ ] 全剧记忆点唯一
- [ ] 每个 `<Subject N>` 都能指到一张 `Picture N`
- [ ] 定义行里没有任何抽象词 / 声线 / 心理词
- [ ] 定义数和图槽数一致（≤9）
- [ ] 跨 ≥2 段 / 有叙事功能 / 中近景入画的群体已建 `group` 资产（7 字段齐全、B 级不画个体五官）
- [ ] 有台词 / 有特写 / 出戏的群像个体已拆成 `character` 资产
- [ ] 纯路人只用密度句，且含 ⑧ 行为字段（动词+宾语），无"站着/看着/围观"式状态词
- [ ] 无路人需求时，没有新增多余人群描述
