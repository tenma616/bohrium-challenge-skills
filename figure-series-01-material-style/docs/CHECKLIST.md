# CHECKLIST — 系列图统一交付前自检

逐项勾选；任一项不满足时，要么修好，要么在 `result.json.uncertainty` 中如实说明。

## A. 输入与契约

- [ ] 已通读 `/input/case.json` 和 `/input/task.md`（含全部叙述字段），未只看顶层 key。
- [ ] `case_map.json` 已生成并核对 figure id / 文件命名 / 输出路径。
- [ ] 已记录 `case_id` 与 `output_contract` 的全部字段名（原样）。
- [ ] 已确认任务类型：existing / new / replace 各有哪些图，哪些素材可用。
- [ ] 已探测并记录工具环境：图像生成工具（有/无）、PIL、matplotlib、SVG 渲染器。

## B. 风格配置

- [ ] `style/style_config.json` 存在且通过 `series_style.py validate`（STYLE CONFIG OK）。
- [ ] palette 全为 `#RRGGBB`；`palette.roles` 覆盖所有语义角色。
- [ ] 所有 `drawing_rules` 中的 `palette.<role>` 引用都在 palette 中存在。
- [ ] 字体、字号（含最小字号）、线宽（pt）、背景色、网格/画布比例、面板标签位置已定义。
- [ ] `icons` 列表列出所有对象类型，并给出造型/描边/填充/线宽。
- [ ] `image_style` 与 `negative_prompt` 已定义。
- [ ] `provenance` 标明了来源（case 显式 / 参考图抽样 / 推导）与置信度、未解决项。

## C. 素材与内容锁

- [ ] `asset_mapping.json` 列出 case 中每个素材的 id、文件、sha256、描述、使用位置/对象/数量。
- [ ] 无素材的对象记在 `objects_without_asset` 并给出 `drawing_rules` 依据。
- [ ] 每张图都有 content lock：朝向、对象类型×数量、连接线（含方向/标签）、逐字标签、数据。
- [ ] 标签包含单位、上下标、希腊字母、±、×、µ 等符号，未翻译、未省略、未新增。

## D. 生成与一致性

- [ ] 每张图的 prompt 由同一份 style_config 派生；`[STYLE TOKENS]` 跨图字节一致。
- [ ] existing/replace 图把原图作为参考图并写明"keep all content, change only style"。
- [ ] new 图套用同一 token 与图标词汇表。
- [ ] 生成路径（图像模型 / SVG 重绘 / 仅 prompt）逐图记录在 manifest。
- [ ] 若输出 SVG：确认有真实 `<text>` 与矢量图元，不是 PNG 包装；否则标 `editable:false`。
- [ ] 若未生成图片：manifest 标 `not_generated`，不伪造文件。

## E. 逐图核对（视觉）

- [ ] 对象类型与数量与内容锁一致。
- [ ] 连接线数量、方向、样式与内容锁一致。
- [ ] 面板顺序、布局朝向与原图/描述一致。
- [ ] 每个标签：拼写精确、未截断、未翻译、无多余标签。
- [ ] 同一对象在不同图里颜色/造型/线宽一致，符合 palette role。
- [ ] 字体族/字重/字号一致；marker 形状一致。
- [ ] 无渐变/阴影/3D/纹理/水印/签名/标题/装饰背景。
- [ ] 背景一致（白/透明按配置），无裁切，无标签重叠。
- [ ] 素材数量、方向、缩放符合 case 说明。

## F. 输出与结果

- [ ] 输出文件保存在契约指定路径/命名下（`figures/` 等）。
- [ ] `series_manifest.json` 覆盖所有图，字段完整，`add_replace_recipe` 可操作。
- [ ] `result.json` 为严格 JSON，包含 `case_id` 和全部 `output_contract` 字段于顶层。
- [ ] `result.json` 包含 `status`、`status_reason`、`sources`、`uncertainty`、`evidence`、
      `change_record`。
- [ ] `status` 诚实：`ok` 仅当所有图确实产出且校验通过；否则 `partial`/`failed`。
- [ ] `verify_outputs.py --strict` 输出 VERDICT: PASS（未通过则已修正或如实记入 uncertainty）。
- [ ] 不包含任何凭据/密钥；未声称未做过的软件校验（Illustrator/Word 等）。
