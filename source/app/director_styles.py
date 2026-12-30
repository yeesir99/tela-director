"""24 张影调美术卡 → H3 风格句翻译层。

来源：manju-laoli-skill `short-drama-director/references/style-bible/`
(`director-style-catalog-74.md` 的 24 张可粘贴卡与 `style-prefix-blocks.md`，
MIT)。每张卡的中文 7 行「影调美术」块在这里翻译成**一条纯英文视觉风格句**：
- 只写成像质感 / 影调 / 色彩 / 空气 / 材质，不写运镜、机位、焦段锁或帧率；
- 不用否定词、不用导演名 / 工作室名 / 片名；
- 命中 `h3_lint.py` H13 风格句白名单（film grain / shallow depth of field /
  high contrast / low-key / 35mm / anamorphic 等）。

编译阶段选中的 `g0.styleCard` 会由 `director_prompt.compile_plan` 把这里的
`h3` 句原样注入投喂稿的 `detailed_description` 首行（Ref2VA）或指令行之后
（T2VA / 关键帧三字段稿的 `integrated_multimodal_description` 首行），
不再让模型自由"翻译"造成漂移。
"""

from __future__ import annotations

from typing import Any

STYLE_CARDS: tuple[dict[str, str], ...] = (
    {
        "id": "01",
        "name": "清俊古风国漫3D",
        "track": "T1 国漫 3D 赛道",
        "fit": "国漫 / 修仙 / 古风 / 仙侠",
        "h3": (
            "Stylized 3D Chinese animation, porcelain-clear subsurface skin, moon-white and "
            "sky-cyan silk robes with warm gold accents, bright natural daylight, soft rim light, "
            "faint mountain mist and luminous dust, shallow depth of field, fine film grain."
        ),
    },
    {
        "id": "02",
        "name": "东方奇幻仙侠国漫3D",
        "track": "T1 国漫 3D 赛道",
        "fit": "仙侠 / 玄幻 / 神话 / 奇幻",
        "h3": (
            "High-dynamic 3D Eastern fantasy, emerald jade green and vermilion gold palette, "
            "volumetric sunbeams through a cloud sea, floating spirit motes, gilded brocade and "
            "carved bronze sheen, shallow depth of field, fine film grain."
        ),
    },
    {
        "id": "03",
        "name": "暗黑诡修国漫3D",
        "track": "T1 国漫 3D 赛道",
        "fit": "暗黑 / 诡修 / 黑神话 / 游戏CG",
        "h3": (
            "Dark realistic 3D CG, ink-black and cold steel-cyan palette with blood red and dim "
            "antique gold, hard side backlight, low-key shadows, black mist and drifting embers, "
            "scarred iron and coarse wet cloth, high contrast, fine film grain."
        ),
    },
    {
        "id": "04",
        "name": "国潮赛博机甲国漫3D",
        "track": "T1 国漫 3D 赛道",
        "fit": "赛博 / 机甲 / 科幻 / 国潮",
        "h3": (
            "Hard-surface mecha 3D, cold steel grey and deep indigo with cyan neon and vermilion "
            "warning lights, wet-night reflections, crisp specular highlights, brushed titanium "
            "and carbon fibre, electric arc sparks, high contrast, anamorphic flare."
        ),
    },
    {
        "id": "05",
        "name": "日系清新治愈2D",
        "track": "T2 2D 动漫与手绘赛道",
        "fit": "日系 / 校园 / 治愈 / 甜宠",
        "h3": (
            "Clean 2D cel animation, fine dark linework, clear sky blue, warm white and pale "
            "sakura pink palette, bright window daylight and warm backlit hair, soft bloom, "
            "drifting petals and sun dust, hand-painted watercolour backgrounds, shallow depth of field."
        ),
    },
    {
        "id": "06",
        "name": "唯美古风2.5D半厚涂",
        "track": "T2 2D 动漫与手绘赛道",
        "fit": "女性向 / 唯美 / 古风 / 言情",
        "h3": (
            "2.5D semi-impasto illustration, warm white daylight with cool grey shadows, pale "
            "smoke-cyan, soft red and light gold accents, translucent gauze curtains, drifting "
            "luminous dust, painted silk folds and porcelain sheen, shallow depth of field, fine film grain."
        ),
    },
    {
        "id": "07",
        "name": "暗黑热血硬派2D",
        "track": "T2 2D 动漫与手绘赛道",
        "fit": "热血 / 战斗 / 漫改 / 都市异能",
        "h3": (
            "Hard-edged 2D action animation, bold black ink lines and heavy shadow blocks, cold "
            "grey and charcoal with vivid crimson, bright yellow or electric cyan accents, harsh "
            "directional light, flying debris and dust burst, high contrast, rough thick-paint texture."
        ),
    },
    {
        "id": "08",
        "name": "东方水墨青绿写意",
        "track": "T2 2D 动漫与手绘赛道",
        "fit": "水墨 / 国画 / 武侠 / 志怪",
        "h3": (
            "Ink-wash and blue-green landscape painting, rice-paper fibre texture, misty ink "
            "mountains, mineral azure and malachite with a cinnabar red accent, broad white "
            "negative space, wet ink diffusion, aged bronze and flowing ink silk, shallow depth of field."
        ),
    },
    {
        "id": "09",
        "name": "冷峻暗黑武侠实拍",
        "track": "T3 古装武侠与年代实拍赛道",
        "fit": "武侠 / 江湖 / 复仇 / 动作",
        "h3": (
            "Widescreen wuxia realism, 35mm, cold blue-grey and ink-black palette with dark "
            "cinnabar and torch-warm orange, hard torch and candle rim light, cold rain streaks, "
            "bamboo dust, polished steel glint, wet stone, high contrast, fine film grain."
        ),
    },
    {
        "id": "10",
        "name": "厚重权谋古装实拍",
        "track": "T3 古装武侠与年代实拍赛道",
        "fit": "权谋 / 宫斗 / 历史 / 朝堂",
        "h3": (
            "Historical court drama realism, 35mm, ink black, deep brown, dark crimson and aged "
            "gold palette, low-key window lattice light mixed with oil-lamp amber, thin incense "
            "smoke, brocade and carved lacquer wood sheen, high contrast, fine film grain."
        ),
    },
    {
        "id": "11",
        "name": "清雅宋明古偶实拍",
        "track": "T3 古装武侠与年代实拍赛道",
        "fit": "古偶 / 甜宠古装 / 言情 / 宋风",
        "h3": (
            "Elegant Song-era period realism, moon white, lotus mauve and pale sky-cyan robe "
            "palette, soft diffused daylight through lattice windows, dappled tree shadows, "
            "drifting petals and fine water mist, translucent silk and celadon porcelain sheen, "
            "shallow depth of field."
        ),
    },
    {
        "id": "12",
        "name": "80/90年代怀旧实拍",
        "track": "T3 古装武侠与年代实拍赛道",
        "fit": "年代 / 80年代 / 90年代 / 怀旧",
        "h3": (
            "1980s-1990s nostalgic Chinese film, 35mm, warm yellow, old earth brown and faded "
            "army green palette, soft afternoon sunlight through wooden windows, floating room "
            "dust and kitchen steam, worn cotton and chipped enamel mug texture, fine film grain, "
            "low saturation."
        ),
    },
    {
        "id": "13",
        "name": "都市轻喜明快实拍",
        "track": "T4 现代都市与情感实拍赛道",
        "fit": "都市 / 轻喜剧 / 职场 / 现代言情",
        "h3": (
            "Bright contemporary urban drama, clean high-key daylight, warm white and beige with "
            "light Morandi blue-green accents, soft window light, clear skin tone, polished wood, "
            "glass and crisp suiting, airy clean frame, shallow depth of field, fine film grain."
        ),
    },
    {
        "id": "14",
        "name": "韩系唯美都市豪门实拍",
        "track": "T4 现代都市与情感实拍赛道",
        "fit": "霸总 / 豪门 / 韩系 / 现代甜宠",
        "h3": (
            "Luxury urban romance, creamy highlight roll-off, pale grey, champagne gold and ivory "
            "palette, soft floor-to-ceiling window side light, warm evening bokeh, cashmere, "
            "silk, polished marble and brushed champagne metal sheen, shallow depth of field, "
            "fine film grain."
        ),
    },
    {
        "id": "15",
        "name": "港风复古暖黄霓虹实拍",
        "track": "T4 现代都市与情感实拍赛道",
        "fit": "港风 / 文艺 / 复古都市 / 情感",
        "h3": (
            "1990s Hong Kong film, 35mm, tungsten warm yellow, dark teal and neon magenta "
            "palette, heavy film grain, deep shadow with neon highlights, humid haze and soft "
            "halation, wet reflective asphalt, green tile and fogged glass, high contrast."
        ),
    },
    {
        "id": "16",
        "name": "现实主义市井烟火实拍",
        "track": "T4 现代都市与情感实拍赛道",
        "fit": "现实 / 市井 / 美食 / 底层逆袭",
        "h3": (
            "Naturalistic street-life realism, 35mm, honest neutral-warm palette with real "
            "street-food colours, available practical light, visible skin texture, steam and "
            "cooking smoke, worn wooden tables and weathered stone, fine film grain, low "
            "saturation, shallow depth of field."
        ),
    },
    {
        "id": "17",
        "name": "现代冷青刑侦悬疑实拍",
        "track": "T5 悬疑怪谈与科幻实拍赛道",
        "fit": "悬疑 / 刑侦 / 犯罪 / 商战",
        "h3": (
            "Cold crime-thriller realism, teal-grey and steel blue palette with faint dark red "
            "warning accents, single hard practical light, deep hard shadows, wet asphalt "
            "reflections, stainless steel and frosted glass sheen, low saturation, high "
            "contrast, fine film grain."
        ),
    },
    {
        "id": "18",
        "name": "低照度规则怪谈实拍",
        "track": "T5 悬疑怪谈与科幻实拍赛道",
        "fit": "规则怪谈 / 恐怖 / 惊悚 / 中式恐怖",
        "h3": (
            "Extreme low-light horror realism, sickly green-white fluorescent light with dim "
            "blood-red emergency glow, near-black shadows, dense damp mist, floating dust in "
            "beams, peeling mould-stained walls, rusted iron and stained tile, high contrast, "
            "coarse film grain."
        ),
    },
    {
        "id": "19",
        "name": "硬核冷调科幻废土实拍",
        "track": "T5 悬疑怪谈与科幻实拍赛道",
        "fit": "科幻 / 末日 / 废土 / 星际",
        "h3": (
            "Hard science-fiction wasteland realism, anamorphic, cold steel-cyan and rust-orange "
            "industrial palette, hard overcast light through dust, volumetric haze, windblown "
            "sand grit, weathered steel plate, scratched visor and matte tactical nylon, fine film grain."
        ),
    },
    {
        "id": "20",
        "name": "赛博朋克雨夜霓虹实拍",
        "track": "T5 悬疑怪谈与科幻实拍赛道",
        "fit": "赛博朋克 / 未来都市 / 霓虹 / 暗黑都市",
        "h3": (
            "Cyberpunk rain-night realism, anamorphic, deep black with cyan, magenta, violet and "
            "warning orange neon, high-saturation reflections on mirror-wet ground, rising "
            "steam, holographic glow, glossy leather and brushed metal, heavy film grain, high contrast."
        ),
    },
    {
        "id": "21",
        "name": "3D盲盒潮玩手办",
        "track": "T6 潮玩 Q 版与风格化赛道",
        "fit": "盲盒 / 潮玩 / Q版 / 可爱",
        "h3": (
            "Clean 3D designer-toy render, pastel macaron palette of cream white, sky blue, "
            "bright yellow and coral pink, soft studio three-point light, matte PVC and frosted "
            "translucent resin, crisp rim light, shallow depth of field, high-key clean frame."
        ),
    },
    {
        "id": "22",
        "name": "温暖3D动画电影",
        "track": "T6 潮玩 Q 版与风格化赛道",
        "fit": "3D动画 / 合家欢 / 冒险 / 童话",
        "h3": (
            "Warm 3D animated feature, golden-hour sunlight with cool sky fill, rich storybook "
            "colours, fluffy plush fur, soft subsurface scattering skin, knitted wool and warm "
            "wood grain, floating dust motes and gentle magic sparkles, shallow depth of field."
        ),
    },
    {
        "id": "23",
        "name": "定格粘土毛毡微缩",
        "track": "T6 潮玩 Q 版与风格化赛道",
        "fit": "定格 / 粘土 / 毛毡 / 微缩",
        "h3": (
            "Macro stop-motion craft world, visible clay fingerprints and felt fibres, warm "
            "tabletop spotlight and paper-lantern glow, caramel brown, mustard yellow and olive "
            "green palette, handmade miniature set, shallow depth of field, film grain."
        ),
    },
    {
        "id": "24",
        "name": "美漫波普强对比",
        "track": "T6 潮玩 Q 版与风格化赛道",
        "fit": "美漫 / 超级英雄 / 波普 / 潮酷",
        "h3": (
            "Bold pop-art comic hybrid, thick black ink contours, halftone dots, hard geometric "
            "shadow blocks, saturated yellow, magenta, electric cyan and pure black clash, neon "
            "rim light, graffiti splatter and graphic energy shapes, high contrast."
        ),
    },
)

STYLE_CARD_IDS: tuple[str, ...] = tuple(card["id"] for card in STYLE_CARDS)
STYLE_CARD_MAP: dict[str, dict[str, str]] = {card["id"]: dict(card) for card in STYLE_CARDS}


def style_card(card_id: Any) -> dict[str, str] | None:
    """Return one style card by two-digit id ("01".."24") or None."""
    key = str(card_id or "").strip()
    return STYLE_CARD_MAP.get(key)


def style_sentence(card_id: Any) -> str:
    card = style_card(card_id)
    return str(card.get("h3") or "") if card else ""


def style_card_choices() -> list[dict[str, str]]:
    """Compact list for the API options payload."""
    return [
        {"id": card["id"], "name": card["name"], "track": card["track"], "fit": card["fit"], "h3": card["h3"]}
        for card in STYLE_CARDS
    ]


def render_reference_markdown() -> str:
    """Render the bundled `director-contract/references/style-cards-h3.md` text."""
    lines = [
        "# 影调美术卡 · H3 风格句翻译层（24 张）",
        "",
        "> 来源：manju-laoli-skill `short-drama-director/references/style-bible/`（MIT）",
        "> 的 24 张可粘贴影调美术卡（`director-style-catalog-74.md` + `style-prefix-blocks.md`）。",
        "> 每张卡的中文 7 行「影调美术」块在 H3 这边**只保留一条纯英文风格句**：",
        "> 成像质感 / 影调 / 色彩 / 空气 / 材质；不含运镜、机位、焦段锁、帧率，",
        "> 不含否定词，不含导演名 / 工作室名 / 片名，命中 h3_lint H13 风格句白名单。",
        "",
        "## 用法（H3 编译层）",
        "",
        "1. G0 锁卡的「影调美术卡」选定 01–24（可不选）。",
        "2. 编译时把对应 `h3` 句原样放到 `detailed_description` 的 `[Shot 1]` **之前**（Ref2VA）；",
        "   T2VA / I2VA / L2VA / FL2VA 三字段稿放到 `integrated_multimodal_description` 的 `[Shot 1]` 之前。",
        "3. 只使用该条英文句，**不要**把中文 7 行块或否定词翻译进正文（H3 会把否定词画出来）。",
        "4. 场景净化：卡片词若与当前场景冲突（如室内戏遇到「雨夜 / 湿沥青 / 霓虹」，",
        "   或白天戏遇到「霓虹」），删掉冲突短语，替换成当前场景真实光源与材质后再用。",
        "5. 每段只用一张卡；同一项目全片同一张卡，不中途换卡。",
        "",
        "## 24 张卡",
        "",
        "| ID | 名称 | 赛道 | 适配题材 | H3 风格句（原样复制） |",
        "|---|---|---|---|---|",
    ]
    for card in STYLE_CARDS:
        h3 = str(card["h3"]).replace("|", "\\|")
        lines.append(f"| {card['id']} | {card['name']} | {card['track']} | {card['fit']} | {h3} |")
    lines.extend(
        [
            "",
            "## 机检注意",
            "",
            "- 风格句放在 `[Shot 1]` 之前只做影调定调，不进镜行正文；`h3_lint` H13 会遮掉白名单术语后扫描。",
            "- 风格句里出现的 `no / not / without / never` 会被 H13 当成硬词根判 FAIL——若改写本文件，先跑一遍",
            "  `resources/skills/forest-laoli-h3/scripts/h3_lint.py` 的 41 条用例，确认 H13 仍绿。",
            "",
        ]
    )
    return "\n".join(lines)