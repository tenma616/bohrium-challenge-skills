---
name: figure-export-01-preflight
description: S06 规范导出与文件检查 — export a matplotlib figure to journal-grade TIFF/PDF/EPS/PNG from a technical requirements JSON, then run a real measured preflight (format, pixel size, DPI, colour mode, compression, font embedding, transparency, file size) and write preflight.json + result.json with honest status.
---

# 规范导出与文件检查（S06）

把一张由 `make_figure()` 生成、已画好的 matplotlib 图，按投稿/期刊技术规范导出成目标格式，并对**生成出的真实文件**做可复现的预检，写出 `preflight.json` 与 `result.json`。

## 何时使用

- 输入给出一个 requirements JSON（文件格式、物理尺寸、DPI、色彩模式、压缩方式、字体嵌入、透明底、线宽、文件大小上限等）和一个提供 `make_figure()` 的 matplotlib 图脚本。
- 需要判断"导出的文件是否真的满足规范"而不是"我以为满足"。
- 需要向自动化流程交付一致的 `preflight.json`（每项 required / measured / pass + all_pass）和 `result.json`（case_id + output_contract 字段 + 诚实状态）。

## 绝不改变科学内容

导出只改**技术参数**：画布物理尺寸、分辨率、字号/线宽（仅当要求中给出）、颜色空间、透明底、压缩、元数据、格式与字体。
**不要**重排数据、改坐标范围、增删标签、改图例或注释文字、重算任何数值。图的科学含义必须与 `make_figure()` 绘制的结果完全一致。如果要求中的"线宽/字号"会改变图形几何，仅当 requirements 明确要求时才整体应用，并记录在 change_records 中。

## 硬规则

1. **绝不造假分辨率**：DPI 和像素尺寸必须通过真实的 matplotlib→PIL 保存路径产生；预检从文件元数据回读。**禁止**事后修改 DPI 标签、用 PIL 放大像素来"凑"DPI、或把低分辨率图加 `dpi=` 标签伪装。若 DPI 与像素尺寸冲突（如 180mm@300dpi 但图片只有 800px），如实测出并在 preflight 中标记不通过。
2. **真实度量**：每个检查项都从生成出的实际文件读取：栅格用 PIL（格式、像素、dpi 元数据、模式、压缩、透明、文件大小），PDF/EPS 用标准库解析头部/字典/内容流（页数、MediaBox/BoundingBox、字体嵌入、色彩操作符、透明、大小）。缺失的库或无法测量的项标记为 `unknown`/`pass=false` 并在 notes 说明，**不要**假定通过。
3. **不丢失诚实性**：若 matplotlib 不可用、图脚本导入/运行失败、或保存后文件不存在，仍必须写出 `result.json`（`status: "failed"` 或 `"partial"`，含明确 `errors`）和 `preflight.json`（必要时空检查 + 说明），并让进程**退出码为 0**，因为自动化评估器会把非零退出码当成工具失败、掩盖已产出的结果。
4. **入口契约固定**：`python export_artwork.py <requirements.json> <figure_script.py> <output_dir>`。
5. 输出文件名取 requirements 中的 file_name（缺省 `figure.<ext>`），格式取 `format` 或文件扩展名；大小写不敏感。
6. 先读实际传入的 requirements.json 与脚本，**不要假设**任何隐藏字段名或已有输出。从 `/input/case.json`（若存在）取 `case_id` 和 `output_contract`，把所有 `output_contract` 字段原样提升到 `result.json` 顶层。
7. 所有写出的文件是 UTF-8 文本（JSON/报告），不要写二进制提交物。图文件按题目要求输出到 `<output_dir>`（如 `<file_name>`），不要改写到别的目录。

## 运行时布局（官方 DeepSeek Harness）

```
/skills/weekly-skill/             # 本 Skill 所在目录（含 scripts/、docs/）
/input/case.json                  # 运行用例（可能仅含 case_id / output_contract / 路径）
/input/task.md                    # 任务说明（以它为准，若存在）
/app/work/                        # 工作目录（可自由创建中间文件）
/app/output/                      # 最终结果目录（result.json 必须在这里）
```

可用资源：Python 3.8+；若容器提供 matplotlib / Pillow 则使用；否则优雅降级（见硬规则 3）。运行时边界：64 次模型请求、900s、16384 tokens；不要尝试联网安装大依赖作为唯一路径。

## 标准工作流

1. **读输入**：
   - 读 `/input/task.md`（若存在）与 `/input/case.json`。提取 `case_id`、`output_contract` 字段名、requirements 与 figure script 的实际路径。
   - 找到 requirements JSON 与图脚本文件。先打印/解析所有键（脚本 `parse_requirements` 会自动把 `width_mm/width/width_mm_...`、`dpi/dpi_x`、`max_size_mb/max_size_kb/max_bytes`、`compression/compress`、`font/embed_fonts`、`transparent/background` 等别名归一到规范字段）。
   - 若 requirements 是嵌套的（例如 `{"technical": {...}}`），先扁平化或在调用前确认脚本的 `_find` 能找到嵌套键；不确定时手工展开。
2. **检查环境**：`python -c "import matplotlib, PIL; print(matplotlib.__version__, PIL.__version__)"`。matplotlib 缺失时不要反复 pip 安装（耗时且可能离线）；直接走优雅降级或向 result.json 记录 `matplotlib_missing`。
3. **导出**：运行
   `python <skill>/scripts/export_artwork.py <requirements.json> <figure_script.py> <output_dir>`。
   脚本依次：设置 `Agg` 后端；设置 `rcParams`（`pdf.fonttype=42`、`ps.fonttype=42`、`savefig.bbox`、`figure.dpi`、`font.family` 等）；用 importlib 从脚本路径加载模块并调用 `make_figure()`；应用尺寸（`fig.set_size_inches(mm/25.4, ...)`）、DPI、线宽/透明等；`fig.savefig(path, format=..., dpi=..., transparent=...)`；栅格格式用 PIL 做最终的色彩模式转换（RGB/RGBA/L/CMYK）与压缩（LZW/DEFLATE/JPEG 等）；若目标要求 CMYK 而无 ICC 能力，用 PIL 的 CMYK 转换并在 `result.json` 的 `change_records`/`uncertainty` 如实注明。
4. **预检**：脚本对输出文件调用 `preflight_raster`（PIL）或 `preflight_pdf` / `preflight_eps`（标准库；PDF 会解压 FlateDecode 内容流扫描 `rg`/`RG`/`k`/`K` 颜色操作符与 `/DeviceRGB` 等），生成每项 `{name, required, measured, pass, note}` 与 `all_pass`，写到 `<output_dir>/preflight.json`。
5. **结果**：脚本写 `<output_dir>/result.json`，含 `case_id`、全部 `output_contract` 字段（原样提升到顶层）、`status`（`complete`/`partial`/`failed`）、`outputs`（实际生成的文件名/路径/大小/格式）、`preflight_summary`（all_pass、失败项名）、`sources`、`uncertainty`、`change_records`、`errors`、`warnings`。**始终 exit 0**。
6. **复核**：读 `preflight.json` 与 `result.json`：`all_pass` 为 true 才算导出合格；若为 false，在 `result.json` 的 `uncertainty`/`errors` 中列出失败项（例如 DPI 不达标、像素尺寸不符、字体未嵌入、透明底不匹配、文件超过上限），不要为了通过而修改检查结果。
7. **最多一次修复循环**：仅当失败原因是可确定的工程问题（如 requirements 键名别名没被识别、文件扩展名与 format 不一致、matplotlib 后端/字体设置顺序问题）时修复重跑；不要为了让检查通过去改科学图形或伪造元数据。修复记录写入 `change_records`。

## 需求字段解析（脚本已支持的主要别名）

| 规范字段 | 常见别名 | 说明 |
|---|---|---|
| file_name | filename, name, output_name | 目标文件名（含扩展名） |
| format | file_format, filetype, ext | TIFF/TIFF/TIF/PDF/EPS/PNG/SVG；缺省取扩展名 |
| width_mm / height_mm | width/height（若单位 mm 或键名带 mm）、width_in/height_in、width_px/height_px（配 dpi）、size | 物理尺寸优先 mm；英寸 = ×25.4；像素 = dpi×英寸 |
| dpi | dpi_x/dpi_y、resolution | 单值或 [x, y] |
| color_mode | colour_mode, color_space, colorspace, mode | RGB / RGBA / L / CMYK / Gray / Grayscale |
| compression | compress, codec | lzw / deflate / zip / none / jpeg 等 |
| max_size_mb | max_size_kb, max_bytes, max_file_size_mb | 限制字节数 |
| embed_fonts | font_embedding, embed | bool |
| font_family | font, fonts | 设置 `rcParams['font.family']` / `font.sans-serif`；缺字体时记录警告 |
| font_size | fontsize, font_size_pt | 若给定，作用于轴标签/刻度/图例（仅技术排版，不改文字内容） |
| transparent | transparency, background | bool |
| line_width / line_width_pt | linewidth, lw | 若给定，对已有 Line2D 设置线宽并重绘（记录 change_records） |

单位与像素换算：`px = mm / 25.4 × dpi`；预检容差默认 0.5 mm / 1% DPI / 1px（见脚本 `_close`）。若要求中同时给出物理尺寸与像素尺寸，两者必须自洽；矛盾时按物理尺寸+DPI 计算并如实报告实际值。

## 各格式的预检要点

- **TIFF/PNG**（PIL）：`im.format`、`im.size` 与 `im.info['dpi']`（注意 TIFF 的 dpi 可能以 `dpi` 元组或 `tiffinfo` 标签出现）、`im.mode`（RGB/RGBA/L/CMYK）、`im.info.get('compression')`、透明（RGBA 或 info['transparency']）、文件大小。TIFF 的压缩保存在 `im.info['compression']`（如 `lzw`、`tiff_deflate`、`packbits`），PIL 写出后回读验证。
- **PDF**（标准库）：`%PDF-` 头；`/Type /Page` 页数；`/MediaBox` 换算 mm（×72/25.4）；字体对象 `/Type /Font` 与嵌入字体流 `/FontFile`, `/FontFile2`, `/FontFile3`；颜色操作符（解压 Flate 内容流后找 `rg`/`RG` RGB、`k`/`K` CMYK、`g`/`G` Gray 或 `/DeviceRGB` 等）；压缩（`/FlateDecode`）；透明（`/ca`、`/CA` 非 1 或 `/SMask`）；大小。注意 PDF 的 DPI 不是元数据（矢量无限分辨率），要求 DPI 时以页面物理尺寸与嵌入图/预览为准并说明无法直接测量。
- **EPS**（标准库）：`%!PS-Adobe-`、`EPSF` 头；`%%BoundingBox`（pt→mm）；字体嵌入标记（`%%BeginResource: font`、`/FontType`、`/FontFile`）；PostScript 颜色操作符 `setrgbcolor`/`setcmykcolor`/`setgray`；EPS 无 alpha（透明要求时如实说明）。
- **SVG/其他**：若需求为 SVG，按文本检查 XML 头、viewBox/width/height（mm）、字体是否内嵌/转曲；脚本对 SVG 可称重与存在性检查，无法测量的项标记 unknown。

## 质量门槛（交付前自检）

- [ ] `<output_dir>/<file_name>` 实际存在且是请求的格式（PIL/头部验证）。
- [ ] 像素尺寸 = 物理尺寸(mm) × DPI / 25.4（±1px）。
- [ ] 文件内 DPI 元数据（栅格）等于要求值；没有事后改标签。
- [ ] 颜色模式/压缩/透明底/字体嵌入/文件大小逐项与要求比对，结果写入 `preflight.json`。
- [ ] `result.json` 在 `<output_dir>` 顶层，含 `case_id` + 全部 `output_contract` 字段 + `status` + `sources` + `uncertainty` + `change_records`。
- [ ] 任何未通过项在 `uncertainty`/`errors` 中有明确说明；`all_pass=false` 时不得声明 complete。
- [ ] 科学内容未变：数据、轴范围、标签文字与原图脚本一致（只应用了技术性尺寸/DPI/线宽/字号参数）。
- [ ] 进程退出码 0，即使失败也有 result.json（崩溃盾）。

## 常见失败与应对

| 现象 | 原因 | 应对 |
|---|---|---|
| `ModuleNotFoundError: matplotlib` | 容器无 matplotlib | 优雅降级：写 failed result.json + 空/说明性 preflight.json，exit 0；在 evidence/uncertainty 记录 |
| `make_figure` 缺失或脚本 import 报错 | 图脚本依赖缺失/语法错 | 捕获异常写入 errors；确保结果目录仍写出 result.json，exit 0 |
| `FileNotFoundError` | requirements/脚本路径不对 | 检查 /input、/app/work 与传入路径；写 result.json 记录 |
| DPI 测量为 0/None | 保存时没传 dpi 或元数据缺失 | 确认 savefig 传 dpi；不要事后改标签；如实报告 |
| 像素尺寸与物理尺寸不一致 | savefig 的 bbox_inches='tight' 缩放了画布 | 在保存后用 PIL 量实际尺寸并报告；必要时调整 rcParams 使用固定尺寸 |
| 字体未嵌入（PDF） | matplotlib 默认 Type3 | `rcParams['pdf.fonttype']=42`（TrueType 嵌入）；仍失败则记录 warning |
| PDF 颜色检查 false | 内容流被 Flate 压缩 | 脚本已用 zlib 解压扫描；若仍找不到说明图无颜色操作符或使用其它色彩空间，记录 measured 为 null 并诚实标注 |
| 透明底要求 RGBA | PIL/TIFF 支持；EPS/PDF 部分支持 | PNG 用 RGBA 保存；TIFF 用 RGBA 或 `transparency`；EPS 说明不支持；PDF 用 transparent=True |
| 文件过大 | 压缩/DPI过高 | 按要求的 compression（LZW/DEFLATE/JPEG 质量）保存；不要降低 DPI 除非要求允许 |

## 示例与文档

- `examples/example_case.json`：示例 requirements（TIFF/PDF/EPS/PNG 字段示例，标注为示例而非官方数据）。
- `examples/example_output.md`：示例 result.json / preflight.json 片段与说明（注明为示例）。
- `docs/METHOD.md`：方法学（真实度量、不造假分辨率、格式特性）。
- `docs/FIELD_RULES.md`：字段别名与单位换算规则。
- `docs/CHECKLIST.md`：导出与预检质量清单。
- `docs/example_case.md`：端到端示例讲解。
- `scripts/export_artwork.py`：实际入口脚本（含优雅降级与崩溃盾）。
- `evidence/authoring_evidence.md`：本地验证（PIL 合成 TIFF/PNG、合成压缩 PDF/EPS、缺 matplotlib 降级路径）的真实结果摘要，以及 matplotllib 缺失说明。
