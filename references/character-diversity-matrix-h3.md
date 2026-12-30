# H3 版 · 全剧角色视觉差异矩阵（草稿）

> 来源理念：manju-laoli-skill `sd-asset-engine` Step 3 / `character-diversity-engine.md`（MIT）。
> 用途：assets 阶段写 `<Subject N>` 定义之前先填这张表，防"同性别角色一张脸 / 同一套造型"。
> 本文件是 H3 版改写：只输出**可见外观**；声线另走 `detailed_description` 的说话人短语。

## 一、四条同类排异硬检

| # | 检查 | 要求 |
|---|---|---|
| 1 | 同性别脸型骨相 | 不能同款；至少一项不同（圆脸 / 长脸 / 方帘 / 颧骨高 / 下颅窄 …） |
| 2 | 同性别发型剪影 | 轮廓要能"黑影认人"：长度、分缝、束法、刘海各不同 |
| 3 | 全剧面部记忆点 | 互斥且**全剧唯一**：疤 / 痣 / 眼镜 / 雀斑 / 缺耳环 / 眉断 … 不能两人共用 |
| 4 | 同框服装廓形 + 主色相 | 廓形 A–D（H 型 / X 型 / A 型 / O 型）与主色相错开；同框不得撞色撞廓形 |

黑名单（禁用均值套话）：瓜子脸、剑眉星目、黑色短发、黑色西装、皮肤白晰、身材高挑……（至少给出可替换的**具体**词）

## 二、填写表

| 角色 | 性别 / 年龄感 | 脸型骨相 | 发型剪影 | 面部记忆点（全剧唯一） | 服装廓形 / 主色 | 声线（→ 说话人短语，不进定义） |
|---|---|---|---|---|---|---|
| 苏念 | 女 / 28 | 窄长脸、下颅线清晰 | 齐肩黑直发、左分缝 | 右眉尾一道浅疤 | H 型灰亚麻衬衫 / 灰 | low, flat, cool voice; slow pace |
| 陈默 | 男 / 33 | 方帘、颧骨高 | 短寸 | 左眉尾一颗小痣 | 深灰立领夹克 / 深灰蓝 | low, gravelly, quiet; even pace |
| … | | | | | | |

> 同框检查：把每场**同框角色**放在一起对第 4 条，撞色撞廓形就改。

## 三、转成 H3 `subject_definitions`（英文；只写可见外观）

模板：

```
<Subject 1> is the woman in Picture 1: late twenties, a narrow long face with a crisp jawline, shoulder-length straight black hair parted on the left, a faint pale scar at the tail of her right eyebrow, a grey linen shirt with the top button open, a thin silver chain on her right wrist. Image used to lock her appearance.
```

写法要点：

- 只写：发式 / 肤色 / 服装 / 体型 / 显著标记 / 随身物；**不写**性格、身世、心理、声纹。
- `Picture N` = 图槽序号（全片一次钉死，每段全挂、不省图）。
- 定义数 ≤9；定义了就必须在正文被引用。
- 标记 "Image used to lock her appearance / the space / the prop" 说清用途。
- 正文禁 `@`、禁 `【】`、禁坐标 / ASCII（H8）。
- 声线：写到 `detailed_description` 里 `(S1)` 前的英文说话人短语（音高 / 音质 / 语速 / 口音）。

## 四、自检清单

- [ ] 同性别两两对比过 1–4 条，无同款
- [ ] 全剧记忆点唯一
- [ ] 每个 `<Subject N>` 都能指到一张 `Picture N`
- [ ] 定义行里没有任何抽象词 / 声线 / 心理词
- [ ] 定义数和图槽数一致（≤9）
