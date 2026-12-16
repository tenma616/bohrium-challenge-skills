# METHOD — 系列图素材复用与风格统一 (G01)

> 教学说明，配合 `../SKILL.md` 使用。所有输入以实际 `/input/case.json` 与 `/input/task.md` 为准。

## 0. 为什么这样设计

系列图统一的核心矛盾有两个：

1. **一致性**：每张图如果分别给图像模型"画好看点"，调色板、线宽、字体、图标造型必然漂移，
   整组图看起来像不同人画的。因此必须先抽出一份**机器可读的风格配置**，让每张图的
   prompt/渲染都从同一份 token 派生。
2. **内容不可变**：风格统一的代价绝不能是科学内容被重画改掉。图像模型一旦重新生成整张图，
   很容易漏箭头、少一个对象、把标签翻译或改写。因此每张图必须先有一个**内容锁定**
   （content lock），并且原图/素材作为参考图传入，生成后逐项核对。

由此得到流水线：**读题 → 风格配置 → 资产映射 → 内容锁 → 统一 prompt/重绘 → 逐图校验
→ 系列清单 → result.json**。

## 1. 读题与契约抽取

- `inspect_case.py` 输出完整的 key 路径树（`case_map.json`），避免只看顶层几个 key 漏掉
  嵌套的 figure/style/asset 描述。
- `output_contract` 的名称集合要原样保留；`result.json` 中这些字段必须在**顶层**，不能被
  包进 `data`/`outputs` 子对象里。
- 先把 case 里的 figure id、output 文件命名、图数、素材 id 原样抄成 `plan.json`。

## 2. 风格配置（style_config.json）

- **显式值优先**：case 给了调色板 hex、字体、线宽数值，直接采用。
- 只有参考图没有数值时，可用 `series_style.py palette` 抽样（需 PIL），把抽出的颜色按
  明度/饱和度分配为 background / neutral / accent 角色；不能解码就不猜精确 hex，改用 case
  中最近的命名颜色，并把 `provenance.confidence` 标为 `low`。
- **语义角色**（`palette.roles`）比"好看的颜色"重要：input/process/output、正常/异常、
  实验组/对照组等角色在每张图里必须对应同一组颜色，即使对象名不同。
- `icons` 条目把"对象类型"绑到资产 id 或可复现的画法描述；**同一种对象在所有图里只能有
  一种图标造型**。
- `negative_prompt` 明确排除 photorealistic、3D、阴影、渐变、水印、额外文字、对象数量变化。
- 用 `series_style.py validate` 自检，必须得到 `STYLE CONFIG OK`：
  - 所有 `drawing_rules` 里的 `palette.<role>` 引用都真实存在；
  - 每个 palette 值是 `#RRGGBB`；
  - 线宽是正数 pt；字体、网格、negative_prompt 非空。

## 3. 素材映射（asset_mapping.json）

- 对 case 中每个素材记录：asset_id、原文件、sha256、文字描述、用在哪些图/位置/对象/
  数量/缩放/旋转。
- 对 case 中需要但无素材的对象，在 `objects_without_asset` 记 `"asset": null` 和它依据的
  `drawing_rules` 条目，不要假装用了素材。
- 同一 asset 在不同图里同一对象必须同造型、同方向、同色；比例与位置只能按图规格变。

## 4. 内容锁（content_lock.json）

对每张图记录：figure_id、是否 existing/new/replace、源图、标题、朝向/布局方向、
objects（type, count, 可选坐标）、connectors（from, to, label）、labels（逐字）、data
（数字/单位/轴标签逐字）。没有给出坐标就写 `position: null`，prompt 允许模型排版，但必须
保持 case 指定的相对顺序与方向。**labels 不翻译、不增删、不改大小写、不省略单位/上下标**。

## 5. prompt 骨架

`series_style.py prompts` 按固定顺序拼接：`[ROLE]` → `[STYLE TOKENS]`（**跨图字节一致**）
→ `[CONTENT LOCK]` → `[ASSETS TO USE]` → 可选 `[SOURCE IMAGE]` → `[OUTPUT]` → `[NEGATIVE]`。
图像模型只改内容块，不改风格块。existing/replace 图必须把原图作为参考图传入并强调
"keep all content, change only style"。

## 6. 三条生成路径

| 路径 | 何时 | 产物 |
|---|---|---|
| A 图像模型 | harness 提供 PlotFig/seedream/generate 工具 | 图片文件（优先 SVG，否则 PNG） |
| B 矢量重绘 | 图是流程/方框/箭头/简单图标 | 手写 SVG 或 `svg_compose.py`，`<text>` 保存文字 |
| C 仅 prompt | 两者都不可用 | `/app/output/prompts/<fig>.txt`，manifest 标 `not_generated` |

路径 B 的 `svg_compose.py` 是**示意性**渲染：按网格摆节点、画连接线箭头、放标签，保证颜色/
线宽/字体/文字一致且不丢标签，但它不是插画质量的替代品；在 manifest 中如实写
`tool: svg_compose.py`。

## 7. 逐图校验

- 脚本校验：`verify_outputs.py` 检查契约字段、风格配置、manifest 文件存在性、SVG 可解析、
  每个内容锁标签在 SVG 文本节点中出现。
- 视觉校验（有图时必做）：对象类型/数量、箭头数量和方向、面板顺序/朝向、标签完整精确、
  配色对应语义角色、字体字重、线宽、marker、背景、无裁切无重叠、无多余元素。
- 发现缺标签/多对象：**带具体缺陷重新生成一次**或按 token 手工修 SVG，并把缺陷与修复写入
  `change_record.json`；不得悄悄删掉冲突的对象或标签来"通过检查"。

## 8. 系列清单与增量复用

`series_manifest.json` 是系列的长期状态：每张图的源→输出、prompt 文件、工具/模型、
`editable`、期望/已查标签、内容锁与风格检查结果，以及 `add_replace_recipe`。

- **加图**：保持 `style_config.json` 冻结；新对象先在 `asset_mapping.json`/`drawing_rules`
  里定好造型，再套 prompt 骨架生成，跑同一套校验。
- **换图**：同加图，但要传入旧图作为参考并做内容锁 diff，确保只换图不换风格/不丢内容。

## 9. result.json

顶层必须有 `case_id` 与 `output_contract` 的每个字段（保持原名）；再加 `status`、
`status_reason`、`sources`、`uncertainty`、`evidence`、`change_record`。写完后运行
`verify_outputs.py --strict`，非 PASS 时把未解决问题写入 `uncertainty`，不要谎报成功。
