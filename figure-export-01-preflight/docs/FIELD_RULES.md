# 字段规则与单位换算（FIELD_RULES）

## 1. requirements 字段（规范名 → 常见别名）

| 规范名 | 别名 | 类型 | 规则 |
|---|---|---|---|
| `file_name` | `filename`, `name`, `output_name`, `file` | str | 目标文件名（含扩展名）；缺省 `figure.<ext>` |
| `format` | `file_format`, `filetype`, `ext`, `extension` | str | `TIFF`/`TIF`/`PDF`/`EPS`/`PNG`（脚本不支持 SVG）；缺省由 file_name 扩展名推断；TIF→TIFF |
| `width_mm` | `width`（mm 或带 mm 键）、`width_millimeters`、字符串 `"180 x 120 mm"`、列表 `[180, 120]`、嵌套 `{unit, width, height}` | number | 物理宽度 mm |
| `height_mm` | `height`、`height_millimeters` | number | 物理高度 mm |
| `width_in` / `height_in` | `width_inches` / `height_inches` | number | 英寸 → mm = ×25.4 |
| `width_px` / `height_px` | `width_pixels` / `height_pixels` | number | 像素；配合 dpi → mm = px/dpi×25.4 |
| `dpi` | `dpi_x`, `dpi_y`, `resolution`, `density` | number or [x,y] or {x,y} | 单值、二元列表/字典/字符串或对象；缺省 300 仅当需求未给 |
| `color_mode` | `colour_mode`, `color`, `colour`, `color_space`, `colorspace`, `colorspace_mode`, `mode`, `output_color_mode` | str | RGB / RGBA / L / CMYK / Gray / Grayscale；大小写与 `"RGB "` 等空白容错 |
| `compression` | `compress`, `compress_type`, `codec`, `tiff_compression` | str | LZW / deflate / zip / flate / adobe_deflate / tiff_adobe_deflate / jpeg / packbits / group4 / none / auto；TIFF 存为 `tiff_lzw` / `tiff_adobe_deflate` / `packbits` / `none`；PDF 为 `/FlateDecode` |
| `max_size_mb` | `max_file_size_mb`, `max_size`、`size_limit` | number or str | MB（×1024×1024 字节）；字符串 `"10 MB"` 自动识别单位 |
| `max_size_kb` | `max_file_size_kb` | number | KB（×1024 字节） |
| `max_bytes` | `max_size_bytes`, `max_file_bytes`, `file_size_max_bytes` | number | 字节 |
| `embed_fonts` | `embed`, `font_embedding`, `fonts_embedded` | bool | PDF/EPS 字体嵌入 |
| `font_family` | `font`, `fonts`, `font_name` | str | `rcParams['font.family']` |
| `font_size` | `fontsize`, `font_size_pt`, `fontsize_pt` | number | 若给出，按 pt 设置字号（排版技术参数） |
| `transparent` | `transparency`, `background`（'transparent'） | bool | 透明底；PNG→RGBA；TIFF→RGBA/透明；EPS 不支持 alpha；PDF `transparent=True` |
| `line_width` / `line_width_pt` | `linewidth`, `lw`, `line_width_mm` | number | 若给出，应用于已有 Line2D 并重绘（记录 change_records） |

键名匹配时忽略大小写、下划线、空格与连字符（`_norm` 归一化）；键值可为嵌套对象（`_find` 递归查找并优先浅层/带父级提示的键）；列表值（如 `"dpi": [300, 300]`）由解析器显式处理。

## 2. 单位换算

- `px = round(mm / 25.4 * dpi)`。
- TIFF/PNG 的物理尺寸验证：`measured_mm = px / dpi_metadata * 25.4`。
- PDF/EPS 的点单位：`mm = pt / 72 * 25.4`（MediaBox / BoundingBox）。
- 文件大小：MB = bytes / 1,048,576；KB = bytes / 1024。检查项以字节比较（严格 ≤）。

## 3. 容差

- 物理尺寸 ±0.6 mm（PDF/EPS 矢量 ±0.5 mm）
- DPI ±0.5
- 像素尺寸 ±2 px
- 文件大小严格 ≤ 上限（0 容差）
- 颜色模式、格式、压缩、透明、字体嵌入为精确匹配（归一化后比较；压缩名做别名归一）

## 4. 冲突处理优先级

1. 显式物理尺寸 + DPI → 决定像素尺寸；如果同时给了像素尺寸且不一致，以物理尺寸+DPI 为准，并在 `uncertainty` 记录冲突（实测像素/预期像素）。
2. 只有像素尺寸 + DPI → 物理尺寸由此推出。
3. 只有物理尺寸无 DPI → 使用 300 dpi 缺省（在 `change_records` 记录默认值）。
4. 颜色模式冲突（如 RGBA 但要求 opaque）→ 以要求为准；RGBA 的 alpha 全 1 视为 opaque 也可通过，但模式字符串仍按实测报告。

## 5. case.json 与 output_contract

- `/input/case.json` 若存在，脚本读取 `case_id` 与 `output_contract`（dict 或 list 形式均可）。
- `output_contract` 的每个字段**名**都原样出现在 `result.json` 顶层；若 contract 形如 `{"fields": ["export_file", ...]}` 或 `{"outputs": {...}}`，脚本会展开其字段名（见 `_contract_keys`）。若 contract 的字段值在需求中可推断（如 `file_name`），脚本填入对应实测值；否则保留需求原始值或 null，并说明。
- contracts 之外，`result.json` 固定包含 `case_id`、`status`、`outputs`、`preflight_summary`、`sources`、`uncertainty`、`change_records`、`errors`、`warnings`。
