# FIELD_RULES — 字段与取值规则

## result.json

| 字段 | 必填 | 取值/说明 |
|---|---|---|
| `case_id` | 是 | 从 case.json 实际读取的字符串，不得自造。 |
| `output_contract` 的每个字段 | 是 | 字段名**必须与 case 中一模一样**，放在顶层。值可为输出文件相对路径、路径列表或契约要求的结构。常见名：`figure_files`、`style_config`、`asset_mapping`、`series_manifest`；以实际 case 为准。 |
| `status` | 是 | `ok`（全部图产出且校验通过）\| `partial`（部分完成，如无图像模型/部分图未生成）\| `failed`。 |
| `status_reason` | 是 | 一句话说明状态原因；`partial` 必须写清缺什么。 |
| `sources` | 是 | 对象：`case`（路径/sha256）、`style`（显式规则或参考图路径）、`assets`（使用的素材文件）。 |
| `uncertainty` | 是 | 字符串列表；无则 `[]`。包含：参考图不可解码、字体缺失/替换、图像模型不可用、仅示意 SVG、未验证的标签等。 |
| `evidence` | 是 | 对象/列表：case_map、content_lock、prompts、env 探测结果、校验输出路径。 |
| `change_record` | 是 | 列表，每项：图 id、源→输出、改动内容、使用的工具/模型、执行的检查及结果。 |
| `style_config` / `asset_mapping` / `series_manifest` | 视契约 | 若契约字段名相同，直接放顶层；值按契约（对象或相对路径）。 |

**路径规则**：`result.json` 中引用的文件路径相对 `/app/output` 或绝对路径，且必须真实存在；
不要引用 `/app/work` 里未复制的临时文件。

## style_config.json

| 字段 | 必填 | 规则 |
|---|---|---|
| `schema_version` | 是 | `"1.0"` |
| `series_id` | 是 | 通常等于 case_id 或系列标识。 |
| `style_name` | 否 | 简短可读名称。 |
| `palette` | 是 | 至少含 `background`、`primary`，所有颜色 `#RRGGBB`；可选 `secondary`/`accent`/`neutral_*`。 |
| `palette.roles` | 是 | 非空对象：语义角色 → `#RRGGBB`；必须覆盖 `drawing_rules` 中所有 `palette.<role>` 引用。 |
| `background` | 是 | `{color: #RRGGBB, transparent: bool}`。 |
| `fonts` | 是 | 含 `family`、`label_pt`；建议 `cjk_family`、`title_pt`、`min_pt`、`panel_label_family`、`panel_label_weight`。字号为 pt 正数。 |
| `line_widths` | 是 | 非空对象，数值为 pt 正数（典型：outline 1.2, connector 1.0, thin 0.6）。 |
| `markers` | 是 | `{shapes: [...], size_pt, rules: {object: shape}}`。 |
| `icons` | 是 | 非空列表；每项含 `id`, `stroke`(#RRGGBB), `fill`(#RRGGBB), `stroke_pt`, `drawing`(可复现描述)；可带 `asset_id`。 |
| `layout` | 是 | `canvas_ratio`（如 `"4:3"`）、`grid`{columns, rows, margin_pct, gutter_pct}、`panel_label`{format, position, size_pt, weight}、`label_placement`。 |
| `drawing_rules` | 是 | 非空对象：`outline`、`fill`、`objects`（对象→shape/fill/stroke/stroke_pt）、`connectors`、`labels`、`z_order`。颜色值用 `palette.<role>` 或 `#RRGGBB`。 |
| `image_style` | 是 | 非空字符串，汇总视觉风格（用于 prompt 与图像模型）。 |
| `negative_prompt` | 是 | 非空字符串列表。 |
| `provenance` | 建议 | `{source, evidence[], confidence: high\|medium\|low, unresolved[]}`。 |

## asset_mapping.json

| 字段 | 说明 |
|---|---|
| `schema_version` | `"1.0"` |
| `case_id` | 同 result.json |
| `assets[]` | 每项：`asset_id`, `file`, `sha256`（若文件可读）, `description`, `used_in[]`（figure/stage/object/count/scale/rotation_deg） |
| `objects_without_asset[]` | `{figure, object, drawn_from}`；无素材可依时 `drawn_from` 指向 `drawing_rules.objects.<object>` |
| `rules[]` | 复用不变式，如"同一 asset 造型一致" |

## content_lock.json

`{figures: [...]}` 或列表；每项：`figure_id`, `title`, `orientation`, `source`, `objects[]`
（id/type/label/count/可选 position）, `connectors[]`（from/to/label/style）, `labels[]`（逐字）,
`data`（逐字或 `"none"`）, `assets[]`, 可选 `nodes[]`（供 `svg_compose.py` 示意渲染）,
`panels[]`。

## series_manifest.json

| 字段 | 说明 |
|---|---|
| `schema_version`, `case_id`, `series_id` | 标识 |
| `style_config`, `asset_mapping` | 相对路径 |
| `figures[]` | 每项：`figure_id`, `status`（`unified\|new\|replaced\|not_generated\|example_composed`）, `source`, `output_svg`, `output_png`, `prompt_file`, `tool`, `model`, `editable`, `labels_expected[]`, `labels_checked[]`, `labels_missing[]`, `text_nodes`, `content_lock_passed`, `style_checks_passed`, `add_replace_recipe` |
| `reuse_guide` | 增加/替换图的步骤说明 |

## 约束与禁止

- `labels` 保留原始大小写、空格、标点、单位、上下标写法；`Ca2+`、`Ca²⁺`、`H₂O` 等按 case
  原样抄录，改写要在 change_record 里说明理由。
- 不允许 `status: ok` 而 manifest 有 `not_generated` 或 `labels_missing` 非空。
- 不允许在 `uncertainty` 里漏掉"未用图像模型/仅示意 SVG/字体替换/参考图不可读"。
- 不允许在输出/日志/prompt 中写入凭据。
