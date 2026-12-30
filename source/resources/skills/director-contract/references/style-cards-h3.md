# 影调美术卡 · H3 风格句翻译层（24 张）

> 来源：manju-laoli-skill `short-drama-director/references/style-bible/`（MIT）
> 的 24 张可粘贴影调美术卡（`director-style-catalog-74.md` + `style-prefix-blocks.md`）。
> 每张卡的中文 7 行「影调美术」块在 H3 这边**只保留一条纯英文风格句**：
> 成像质感 / 影调 / 色彩 / 空气 / 材质；不含运镜、机位、焦段锁、帧率，
> 不含否定词，不含导演名 / 工作室名 / 片名，命中 h3_lint H13 风格句白名单。

## 用法（H3 编译层）

1. G0 锁卡的「影调美术卡」选定 01–24（可不选）。
2. 编译时把对应 `h3` 句原样放到 `detailed_description` 的 `[Shot 1]` **之前**（Ref2VA）；
   T2VA / I2VA / L2VA / FL2VA 三字段稿放到 `integrated_multimodal_description` 的 `[Shot 1]` 之前。
3. 只使用该条英文句，**不要**把中文 7 行块或否定词翻译进正文（H3 会把否定词画出来）。
4. 场景净化：卡片词若与当前场景冲突（如室内戏遇到「雨夜 / 湿沥青 / 霓虹」，
   或白天戏遇到「霓虹」），删掉冲突短语，替换成当前场景真实光源与材质后再用。
5. 每段只用一张卡；同一项目全片同一张卡，不中途换卡。

## 24 张卡

| ID | 名称 | 赛道 | 适配题材 | H3 风格句（原样复制） |
|---|---|---|---|---|
| 01 | 清俊古风国漫3D | T1 国漫 3D 赛道 | 国漫 / 修仙 / 古风 / 仙侠 | Stylized 3D Chinese animation, porcelain-clear subsurface skin, moon-white and sky-cyan silk robes with warm gold accents, bright natural daylight, soft rim light, faint mountain mist and luminous dust, shallow depth of field, fine film grain. |
| 02 | 东方奇幻仙侠国漫3D | T1 国漫 3D 赛道 | 仙侠 / 玄幻 / 神话 / 奇幻 | High-dynamic 3D Eastern fantasy, emerald jade green and vermilion gold palette, volumetric sunbeams through a cloud sea, floating spirit motes, gilded brocade and carved bronze sheen, shallow depth of field, fine film grain. |
| 03 | 暗黑诡修国漫3D | T1 国漫 3D 赛道 | 暗黑 / 诡修 / 黑神话 / 游戏CG | Dark realistic 3D CG, ink-black and cold steel-cyan palette with blood red and dim antique gold, hard side backlight, low-key shadows, black mist and drifting embers, scarred iron and coarse wet cloth, high contrast, fine film grain. |
| 04 | 国潮赛博机甲国漫3D | T1 国漫 3D 赛道 | 赛博 / 机甲 / 科幻 / 国潮 | Hard-surface mecha 3D, cold steel grey and deep indigo with cyan neon and vermilion warning lights, wet-night reflections, crisp specular highlights, brushed titanium and carbon fibre, electric arc sparks, high contrast, anamorphic flare. |
| 05 | 日系清新治愈2D | T2 2D 动漫与手绘赛道 | 日系 / 校园 / 治愈 / 甜宠 | Clean 2D cel animation, fine dark linework, clear sky blue, warm white and pale sakura pink palette, bright window daylight and warm backlit hair, soft bloom, drifting petals and sun dust, hand-painted watercolour backgrounds, shallow depth of field. |
| 06 | 唯美古风2.5D半厚涂 | T2 2D 动漫与手绘赛道 | 女性向 / 唯美 / 古风 / 言情 | 2.5D semi-impasto illustration, warm white daylight with cool grey shadows, pale smoke-cyan, soft red and light gold accents, translucent gauze curtains, drifting luminous dust, painted silk folds and porcelain sheen, shallow depth of field, fine film grain. |
| 07 | 暗黑热血硬派2D | T2 2D 动漫与手绘赛道 | 热血 / 战斗 / 漫改 / 都市异能 | Hard-edged 2D action animation, bold black ink lines and heavy shadow blocks, cold grey and charcoal with vivid crimson, bright yellow or electric cyan accents, harsh directional light, flying debris and dust burst, high contrast, rough thick-paint texture. |
| 08 | 东方水墨青绿写意 | T2 2D 动漫与手绘赛道 | 水墨 / 国画 / 武侠 / 志怪 | Ink-wash and blue-green landscape painting, rice-paper fibre texture, misty ink mountains, mineral azure and malachite with a cinnabar red accent, broad white negative space, wet ink diffusion, aged bronze and flowing ink silk, shallow depth of field. |
| 09 | 冷峻暗黑武侠实拍 | T3 古装武侠与年代实拍赛道 | 武侠 / 江湖 / 复仇 / 动作 | Widescreen wuxia realism, 35mm, cold blue-grey and ink-black palette with dark cinnabar and torch-warm orange, hard torch and candle rim light, cold rain streaks, bamboo dust, polished steel glint, wet stone, high contrast, fine film grain. |
| 10 | 厚重权谋古装实拍 | T3 古装武侠与年代实拍赛道 | 权谋 / 宫斗 / 历史 / 朝堂 | Historical court drama realism, 35mm, ink black, deep brown, dark crimson and aged gold palette, low-key window lattice light mixed with oil-lamp amber, thin incense smoke, brocade and carved lacquer wood sheen, high contrast, fine film grain. |
| 11 | 清雅宋明古偶实拍 | T3 古装武侠与年代实拍赛道 | 古偶 / 甜宠古装 / 言情 / 宋风 | Elegant Song-era period realism, moon white, lotus mauve and pale sky-cyan robe palette, soft diffused daylight through lattice windows, dappled tree shadows, drifting petals and fine water mist, translucent silk and celadon porcelain sheen, shallow depth of field. |
| 12 | 80/90年代怀旧实拍 | T3 古装武侠与年代实拍赛道 | 年代 / 80年代 / 90年代 / 怀旧 | 1980s-1990s nostalgic Chinese film, 35mm, warm yellow, old earth brown and faded army green palette, soft afternoon sunlight through wooden windows, floating room dust and kitchen steam, worn cotton and chipped enamel mug texture, fine film grain, low saturation. |
| 13 | 都市轻喜明快实拍 | T4 现代都市与情感实拍赛道 | 都市 / 轻喜剧 / 职场 / 现代言情 | Bright contemporary urban drama, clean high-key daylight, warm white and beige with light Morandi blue-green accents, soft window light, clear skin tone, polished wood, glass and crisp suiting, airy clean frame, shallow depth of field, fine film grain. |
| 14 | 韩系唯美都市豪门实拍 | T4 现代都市与情感实拍赛道 | 霸总 / 豪门 / 韩系 / 现代甜宠 | Luxury urban romance, creamy highlight roll-off, pale grey, champagne gold and ivory palette, soft floor-to-ceiling window side light, warm evening bokeh, cashmere, silk, polished marble and brushed champagne metal sheen, shallow depth of field, fine film grain. |
| 15 | 港风复古暖黄霓虹实拍 | T4 现代都市与情感实拍赛道 | 港风 / 文艺 / 复古都市 / 情感 | 1990s Hong Kong film, 35mm, tungsten warm yellow, dark teal and neon magenta palette, heavy film grain, deep shadow with neon highlights, humid haze and soft halation, wet reflective asphalt, green tile and fogged glass, high contrast. |
| 16 | 现实主义市井烟火实拍 | T4 现代都市与情感实拍赛道 | 现实 / 市井 / 美食 / 底层逆袭 | Naturalistic street-life realism, 35mm, honest neutral-warm palette with real street-food colours, available practical light, visible skin texture, steam and cooking smoke, worn wooden tables and weathered stone, fine film grain, low saturation, shallow depth of field. |
| 17 | 现代冷青刑侦悬疑实拍 | T5 悬疑怪谈与科幻实拍赛道 | 悬疑 / 刑侦 / 犯罪 / 商战 | Cold crime-thriller realism, teal-grey and steel blue palette with faint dark red warning accents, single hard practical light, deep hard shadows, wet asphalt reflections, stainless steel and frosted glass sheen, low saturation, high contrast, fine film grain. |
| 18 | 低照度规则怪谈实拍 | T5 悬疑怪谈与科幻实拍赛道 | 规则怪谈 / 恐怖 / 惊悚 / 中式恐怖 | Extreme low-light horror realism, sickly green-white fluorescent light with dim blood-red emergency glow, near-black shadows, dense damp mist, floating dust in beams, peeling mould-stained walls, rusted iron and stained tile, high contrast, coarse film grain. |
| 19 | 硬核冷调科幻废土实拍 | T5 悬疑怪谈与科幻实拍赛道 | 科幻 / 末日 / 废土 / 星际 | Hard science-fiction wasteland realism, anamorphic, cold steel-cyan and rust-orange industrial palette, hard overcast light through dust, volumetric haze, windblown sand grit, weathered steel plate, scratched visor and matte tactical nylon, fine film grain. |
| 20 | 赛博朋克雨夜霓虹实拍 | T5 悬疑怪谈与科幻实拍赛道 | 赛博朋克 / 未来都市 / 霓虹 / 暗黑都市 | Cyberpunk rain-night realism, anamorphic, deep black with cyan, magenta, violet and warning orange neon, high-saturation reflections on mirror-wet ground, rising steam, holographic glow, glossy leather and brushed metal, heavy film grain, high contrast. |
| 21 | 3D盲盒潮玩手办 | T6 潮玩 Q 版与风格化赛道 | 盲盒 / 潮玩 / Q版 / 可爱 | Clean 3D designer-toy render, pastel macaron palette of cream white, sky blue, bright yellow and coral pink, soft studio three-point light, matte PVC and frosted translucent resin, crisp rim light, shallow depth of field, high-key clean frame. |
| 22 | 温暖3D动画电影 | T6 潮玩 Q 版与风格化赛道 | 3D动画 / 合家欢 / 冒险 / 童话 | Warm 3D animated feature, golden-hour sunlight with cool sky fill, rich storybook colours, fluffy plush fur, soft subsurface scattering skin, knitted wool and warm wood grain, floating dust motes and gentle magic sparkles, shallow depth of field. |
| 23 | 定格粘土毛毡微缩 | T6 潮玩 Q 版与风格化赛道 | 定格 / 粘土 / 毛毡 / 微缩 | Macro stop-motion craft world, visible clay fingerprints and felt fibres, warm tabletop spotlight and paper-lantern glow, caramel brown, mustard yellow and olive green palette, handmade miniature set, shallow depth of field, film grain. |
| 24 | 美漫波普强对比 | T6 潮玩 Q 版与风格化赛道 | 美漫 / 超级英雄 / 波普 / 潮酷 | Bold pop-art comic hybrid, thick black ink contours, halftone dots, hard geometric shadow blocks, saturated yellow, magenta, electric cyan and pure black clash, neon rim light, graffiti splatter and graphic energy shapes, high contrast. |

## 机检注意

- 风格句放在 `[Shot 1]` 之前只做影调定调，不进镜行正文；`h3_lint` H13 会遮掉白名单术语后扫描。
- 风格句里出现的 `no / not / without / never` 会被 H13 当成硬词根判 FAIL——若改写本文件，先跑一遍
  `resources/skills/forest-laoli-h3/scripts/h3_lint.py` 的 41 条用例，确认 H13 仍绿。
