---
name: figure-export-01-preflight
description: S06 规范导出与文件检查 — export a matplotlib figure to journal-grade TIFF/PDF/EPS from a technical requirements JSON, then run a real measured preflight (format, physical size, pixel size, DPI, colour mode, compression, font embedding, transparency, line width, file size) and write preflight.json + result.json with honest status. Use when a figure script provides make_figure() returning a matplotlib Figure and a requirements JSON/uie specifies the target export.
---

# 规范导出与文件检查（S06）

输入是一份**技术要求 JSON**（目标格式、`file_name`、物理尺寸、分辨率、颜色模式、压缩方式、字体、透明度、线宽、文件大小上限等）和一份提供 `make_figure()`（返回 matplotlib `Figure`）的 Python 作图脚本。本 Skill 负责：按规范导出目标文件（TIFF / PDF / EPS，兼容 PNG），并对**实际生成的文件**做真实测量，输出 `preflight.json` 与 `result.json`。

## 快速开始（先做这一步）

进入运行目录后，先看 `/input/case.json`、`/input/task.md` 和输入目录里的其他文件（requirements JSON、作图脚本），然后**一条命令**完成全流程：

```bash
python3 <skill>/scripts/run_case.py --input-dir /input --output-dir /app/output
```

- 自动定位 `case.json`、requirements（独立 JSON 文件或 `case.json` 内嵌对象/路径）、作图脚本（`make_figure`）。
- 也可以显式指定：`python3 run_case.py --requirements <req.json> --script <figure_script.py> --output-dir <out>`。
- 脚本内部调用 `export_artwork.py <要求.json> <作图脚本.py> <输出目录>`（本题固定的入口契约），写出 `preflight.json`、`result.json` 和目标图文件，**任何情况下退出码都是 0**。
- 若容器里的 `python3` 没有 matplotlib，先检查其他解释器（`which -a python3 python`、`/opt/conda/bin/python`、`/usr/local/bin/python3`、常见 venv/conda 目录），用带 matplotlib 的解释器运行：

```bash
PY=python3; for c in python /usr/local/bin/python3 /opt/conda/bin/python; do
  command -v $c >/dev/null 2>&1 && $c -c "import matplotlib" 2>/dev/null && PY=$c && break; done
echo "using $PY"; $PY <skill>/scripts/run_case.py --input-dir /input --output-dir /app/output
```

- 若确实找不到 matplotlib：不要只记录失败就结束。先尝试在其环境里定位已安装的 matplotlib（如 `pip list 2>/dev/null | grep -i matplotlib`、搜索 `site-packages`、已缓存 wheel），再尝试 `pip install matplotlib`（可能离线，超时设短）；只有确认无法获得时才走降级路径（见下文「降级」），并在 `uncertainty`/`errors` 中写明已尝试的排查步骤。
- 也可以直接调用底层脚本：`python3 <skill>/scripts/export_artwork.py <requirements.json> <figure_script.py> <output_dir>`。`run_case.py` 只是自动定位输入/输出并兜底写 `result.json`，推荐优先使用。

## 绝不改变科学内容

导出只改**技术参数**：画布物理尺寸、分辨率、字号/线宽（仅当要求中明确给出）、颜色空间、透明底、压缩、元数据、格式与字体设置。**不要**重排数据、改坐标范围、增删标签、改图例或注释文字、重算数值。若 requirements 明确要求线宽/字号，按给定值整体应用，并把改动写入 `result.json` 的 `change_records`。

## 硬规则

1. **真实分辨率**：像素必须由 matplotlib 按目标物理尺寸与 dpi 真实渲染得到（`fig.set_size_inches(mm/25.4, …)` + `savefig(dpi=…)`），不要用低分辨率图放大像素或只改 DPI 标签来冒充。若物理尺寸×DPI 与图中给定位图分辨率冲突，如实测出并在 `preflight.json` 标记不通过。
2. **真实度量**：每项检查都从真实文件回读。栅格（TIFF/PNG）用 Pillow 读格式、像素尺寸、DPI、颜色模式、压缩、透明与大小；PDF/EPS 用标准库解析头部/字典/解压后的内容流（页数、MediaBox/BoundingBox、字体嵌入、颜色操作符、透明、大小）。无法测量的项标记 `unknown`/`pass=false` 并在 `note` 说明，**不要**默认通过。
3. **诚实状态**：`result.json` 的 `status` 取值 `complete`（`preflight.all_pass == true`）/ `partial`（有可交付文件但预检未全通过）/ `failed`（没有可交付文件或脚本崩溃）。`all_pass=false` 时绝不能写 `complete`。预检失败不可通过修改检查结果来"修复"。
4. **入口契约固定**：`export_artwork.py <要求.json> <作图脚本.py> <输出目录>`。
5. 输出文件名取 requirements 的 `file_name`（缺省 `figure.<ext>`），格式取 `format` 或扩展名，大小写不敏感。
6. 先读实际传入的 requirements 与作图脚本，**不要假设**隐藏字段名或已有输出。`case_id` 优先取自 requirements 的 `case_id`，否则取 `/input/case.json` 的 `case_id`/`id`，否则取 requirements 文件名（去扩展名）。`run_case.py` 会把 `case_id` 与全部 `output_contract` 字段写到 `result.json` 顶层。
7. `output_contract` 可能是：字符串列表（字段名）、字典（字段→说明）、或 `{required|fields|properties: […]}` 形式；脚本均会把每个字段提升到 `result.json` 顶层并尽量填入对应值（如 `case_id`、`status`、`preflight`、`output_file`、`format`、`all_pass` 等），无法推断的字段以 `null` 保留键名。不要删除这些字段。
8. 写出的报告是 UTF-8 JSON（不带 BOM）；读取 requirements/case JSON 时使用 `utf-8-sig` 兼容带 BOM 的文件。

## 运行时布局

```
<skill>/                         # 本 Skill 所在目录（含 SKILL.md、scripts/、docs/）
/input/case.json                 # 运行用例（可能含 case_id / output_contract / 路径 / 内嵌 requirements）
/input/task.md                   # 任务说明（以它为准，若存在）
/input/*.json, /input/*.py       # requirements 与作图脚本（具体文件名以实际为准）
/app/work/                       # 工作目录（中间文件）
/app/output/                     # 最终结果目录（result.json 必须在这里）
```

实际路径以平台/用例为准：`/input`、`/app/output` 只是最常见约定。若 `case.json` 里的路径或实际文件位置不同，以实际文件为准，并通过 `--input-dir`/`--output-dir` 传给 `run_case.py`。

## 标准工作流

1. **读输入**：查看 `/input/task.md`（若存在）、`/input/case.json`、输入目录全部文件。确认 `case_id`、`output_contract`、requirements（可能是 `requirements.json`、`spec.json`、`export_config.json` 或内嵌在 `case.json` 中）与作图脚本（含 `make_figure` 的 `.py`）。打印 requirements 内容核对字段。
2. **检查环境**：确认所选解释器版本（Python 3.8+，推荐 3.9+）、matplotlib 与 Pillow 是否可用，并记录版本。若缺 matplotlib 按「快速开始」中的排查顺序处理。
3. **导出**：运行 `run_case.py`（或直接 `export_artwork.py`）。流程：设置 Agg 后端 → `rcParams`（`pdf.fonttype=42`、`ps.fonttype=42`、字体族/字号、线宽）→ 用 importlib 从脚本路径加载模块并调用 `make_figure()` → 应用物理尺寸/DPI/线宽/透明 → `fig.savefig(out_file, format=…, dpi=…, transparent=…)` → 栅格用 Pillow（从副本读取，写回前关闭源文件）完成模式转换/压缩/DPI 元数据 → 平台 `result.json`/`preflight.json`。
4. **预检**：`preflight.json` 含 `checks` 数组，每项 `{name, required, measured, pass, note?}`，并含 `all_pass`；文件/像素/DPI/模式/压缩/透明/大小等实测值也直接列出。PDF/EPS 检查页数、物理尺寸（MediaBox/BoundingBox）、字体嵌入、色彩操作符、压缩、透明、大小。
5. **结果**：`result.json` 含 `case_id`、`status`、`format`、`output_file`、`outputs`（实际产出的图/preflight/result 路径）、`preflight_summary`（`all_pass`、通过/失败计数）、`sources`、`uncertainty`、`change_records`、`errors`、`warnings` 以及全部 `output_contract` 顶层字段。始终 exit 0。
6. **复核与修复**：读 `preflight.json`/`result.json`。若 `all_pass=false`：
   - 先判断原因：键名/单位未被识别（对照下方别名表，必要时在 requirements 副本中展开/补充明确键名，不要改动原文件）、`file_name` 扩展名与 `format` 冲突、字体缺失、颜色模式未转换、透明判定误报、压缩不匹配等。
   - 对可确定的工程问题在 `<output_dir>` 重新运行修复（最多 2 轮），记录到 `change_records`；**不要**为通过检查而改科学图形或伪造元数据。
   - 若失败是能力边界（如 EPS 不支持真透明、要求 CMYK 但当前无 ICC/转换路径、矢量 PDF 的 DPI 不可直接测量），保留 `all_pass=false` 和 `status: "partial"`，在 `uncertainty`/`warnings` 写明原因。
7. **交付前自检**：`<output_dir>/<file_name>` 存在且能被读取；`preflight.json` 的 `required`/`measured`/`pass` 来自真实文件；`result.json` 有 `case_id`、`status` 与全部 `output_contract` 字段；退出码为 0（失败也有 `result.json`）。

## 需求字段解析（脚本支持的别名）

| 规范字段 | 常见别名/形式 | 说明 |
|---|---|---|
| file_name | filename, output_name, name | 目标文件名（含扩展名）；缺省 `figure.<ext>` |
| format | file_format, filetype, ext | TIFF/TIF、PDF、EPS、PNG；缺省取扩展名 |
| width_mm / height_mm | width/height（mm 或键名带单位）、width_in/height_in、width_cm、width_px/height_px（配 dpi）、单值 `size`、字符串 `"180 x 120 mm"`、列表 `[w,h]`、嵌套 `{unit, width, height}` | 物理尺寸；像素=mm/25.4×dpi |
| dpi | dpi_x/dpi_y、resolution、x_dpi/y_dpi；单值/字符串/列表 `[x,y]`/字典 `{x,y}` | 缺省 300 |
| color_mode | colour_mode, color_space, colorspace, mode、color | RGB / RGBA / L / Gray / Grayscale / CMYK / 1-bit |
| compression | compress, codec | lzw / deflate / zip / flate / adobe_deflate / tiff_adobe_deflate / jpeg / packbits / group4 / none / auto 等 |
| max_size_mb / max_size_kb / max_bytes | max_file_size_mb、max_size、size_limit、file_size_max_bytes 等 | 支持带单位字符串如 `"10 MB"`；换算成字节上限 |
| embed_fonts | font_embedding, embed_font, embedded_fonts | bool |
| font_family | font, fonts, family | 设置 `rcParams["font.family"]` / `font.sans-serif`；缺字体记录 warning |
| font_size | fontsize, font_size_pt | 作用于轴标签/刻度/图例字号（仅当要求给出） |
| transparent | transparency, alpha, background | bool 或 `"transparent"`/`"white"` |
| line_width / line_width_pt | linewidth, lw | 作用于线条/轴脊/刻度等；记录 change_records |

单位换算：`px = mm / 25.4 × dpi`；容差：DPI 0.5、物理尺寸 0.6mm、像素 ±2px（详见脚本）。

## 各格式的预检要点

- **TIFF / PNG**（Pillow）：格式、像素尺寸、`im.info["dpi"]`（或 TIFF tag 282/283）、颜色模式（RGB/RGBA/L/CMYK）、压缩（TIFF tag 259 映射：none/lzw/deflate/jpeg/packbits/group3/group4；PNG 原生 deflate）、透明（RGBA/LA/PA 或 `info["transparency"]`）、文件大小。TIFF 的 DPI 以实际写入的像素数和物理尺寸自洽为准。
- **PDF**（标准库）：`%PDF-` 头；若存在 `/Type /Page` 计页数；`/MediaBox` 换算 mm（×72/25.4）；字体 `/Type /Font` 与嵌入流 `/FontFile`、`/FontFile2`、`/FontFile3`；颜色操作符（解压 FlateDecode 内容流后找 `rg`/`RG`、`k`/`K`、`g`/`G` 或 `/DeviceRGB` 等）；压缩 `/FlateDecode`；透明（`/ca`、`/CA` 非 1 或 `/SMask`，脚本用 token 级路径扫描区分整页不透明背景与图例等局部 alpha，避免误报）；文件大小。PDF 为矢量格式，DPI 不是文件元数据；若要求给 DPI，检查页面物理尺寸与嵌入位图的实际有效分辨率并注明。
- **EPS**（标准库）：`%!PS-Adobe-` / `EPSF` 头；`%%BoundingBox`（或 HiResBoundingBox，pt→mm）；字体嵌入标记（`BeginResource: font`、`FontDefinition`、`BeginFont`、`/FontType`）；颜色操作符 `setrgbcolor`/`setcmykcolor`/`setgray`；EPS 无 alpha 通道（透明要求时如实说明）；文件大小。matplotlib 的 EPS 后端可能把文字转为路径（此时内容流无文字绘制操作符），字体检查需结合 `/FontType` 与文本操作符综合判断，并在 `note` 说明。

## 质量门槛（交付前自检）

- [ ] `<output_dir>/<file_name>` 实际存在、格式正确、可读取。
- [ ] 像素尺寸 = 物理尺寸(mm) × DPI / 25.4（±2px）。
- [ ] 栅格 DPI 元数据等于要求值，像素来自真实渲染。
- [ ] 颜色模式/压缩/透明/字体嵌入/文件大小逐项与要求比对，写入 `preflight.json`。
- [ ] `result.json` 在 `<output_dir>` 顶层（同时镜像到存在的 `/app/output`），含 `case_id` + 全部 `output_contract` 字段 + `status` + `sources` + `uncertainty` + `change_records`。
- [ ] 失败项在 `uncertainty`/`warnings`/`errors` 中有明确说明；`all_pass=false` 时 `status` 不为 `complete`。
- [ ] 科学内容未变。
- [ ] 进程退出码 0，失败也有 `result.json`。

## 降级（仅在所有排查失败后）

- 无 matplotlib：写 `status: "failed"` 的最小 `result.json`（`case_id`、`errors`、`uncertainty` 说明已尝试的解释器/pip 排查），`preflight.json` 为空检查 + `all_pass=false`，退出码 0。
- 缺 Pillow：栅格导出仍可由 matplotlib 完成；`_finalize_raster` 跳过并在 `warnings` 说明，预检中 DPI/压缩/模式等需 Pillow 的项标记 `unknown`/`pass=false`。
- 作图脚本 import/make_figure 报错：捕获异常写入 `errors`，仍写 `result.json`，退出码 0。
- 未知字段名：检查 requirements 实际键名，必要时在副本中展开嵌套结构/补充标准字段后重跑；不要修改原输入。

## 示例与文档

- `scripts/export_artwork.py`：导出 + 预检 + `result.json` 主脚本。
- `scripts/run_case.py`：自动发现输入并调用 `export_artwork.py` 的一键入口。
- `examples/example_case.json`、`examples/example_output.md`：示例（非官方数据）。
- `docs/METHOD.md`、`docs/FIELD_RULES.md`、`docs/CHECKLIST.md`、`docs/example_case.md`：方法、字段规则、质量清单与端到端示例。
- `evidence/authoring_evidence.md`：本地真实验证记录（含真实 matplotlib 3.11.2 渲染 TIFF/PDF/EPS 的结果）。
