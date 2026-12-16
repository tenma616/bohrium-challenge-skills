# S06 方法与实现说明（METHOD）

## 1. 问题拆解

任务有两个不可分割的部分：

1. **规范导出**：把一张 matplotlib 图按技术规范 JSON 导出为 TIFF/PDF/EPS/PNG 之一；
2. **真实文件预检**：对导出后的**实际文件**重新读取并核对每一项技术规范，写出 `preflight.json`（`checks[]` 每项 `{name, required, measured, pass, note}` + `all_pass`）和 `result.json`（`case_id` + `output_contract` 全部字段 + 诚实状态/来源/不确定性/变更记录）。

为什么"真实度量"是关键：常见失效模式是用代码里的变量（`dpi=300`）作为检查值，而不是从文件读回（`im.info['dpi']`）。如果 `savefig` 时 `bbox_inches='tight'` 缩放了画布、或 PIL 转换色彩模式时丢了 dpi 元数据、或 PDF 用 Type3 字体未嵌入，变量值与文件实际值就不一致。本 Skill 的所有检查项都从生成出的文件对象读取。

## 2. 导出流水线（`scripts/export_artwork.py`）

```
requirements.json ──parse_requirements──▶ spec
figure_script.py ──importlib──▶ make_figure() ──▶ Figure
Figure + spec ──apply──▶ rcParams / size / dpi / linewidth / fonts
Figure ──fig.savefig(path, format, dpi, transparent)──▶ 文件
文件 ──preflight_raster / preflight_pdf / preflight_eps──▶ preflight.json
result.json（case_id + output_contract + 状态/来源/证据）
```

- **后端**：`matplotlib.use("Agg")`，无显示环境。
- **字体**：`rcParams['pdf.fonttype'] = 42`、`rcParams['ps.fonttype'] = 42`（TrueType 嵌入，避免 Type3）；`font.family` / `font.sans-serif` 按需求设置。
- **尺寸**：`fig.set_size_inches(width_mm/25.4, height_mm/25.4)`；若需求给像素且无 DPI，则用 `dpi=300` 缺省并记录。
- **保存**：`fig.savefig(out_path, format=fmt, dpi=dpi, transparent=transparent)`；`bbox_inches` 不用 tight 以避免像素尺寸不可预期（如需求未要求裁剪）。
- **栅格后处理**：TIFF/PNG 用 PIL 打开并按需求转换 `mode`（RGB/RGBA/L/CMYK）、按需求以 `compression`（tiff_lzw / tiff_adobe_deflate / packbits / tiff_deflate 等）重存，保留 `dpi` 元数据；**不改变像素尺寸、不修改 DPI 标签、不放大像素**。
- **异常处理**：`try/except` 包覆整个主流程；任何阶段失败都会在 `<output_dir>` 写出 `result.json`（status `failed` 或 `partial`，`errors` 有明确原因）与 `preflight.json`（有文件则真实度量，无文件则空 checks + 说明），进程 **exit 0**。

## 3. 预检方法

| 格式 | 检查器 | 关键度量 |
|---|---|---|
| TIFF / PNG | `preflight_raster`（PIL） | 格式（`im.format`）、像素（`im.size`）、DPI（`im.info['dpi']`）、物理尺寸（px/dpi×25.4 mm）、颜色模式（`im.mode`）、压缩（`im.info['compression']`）、透明（RGBA / `info['transparency']`）、文件大小（`os.path.getsize`） |
| PDF | `preflight_pdf`（标准库 + zlib） | 头 `%PDF-`；页数（`/Type /Page`）；MediaBox(pt)→mm；字体对象与嵌入流（`/Type /Font`、`/FontFile[23]?`）；颜色操作符（字典 + zlib 解压 FlateDecode 内容流后找 `/DeviceRGB`、`rg`/`RG`、`k`/`K`、`/DeviceGray`、`g`/`G`）；压缩（`/FlateDecode`）；透明（`/ca`、`/CA` 非 1 或 `/SMask`）；文件大小 |
| EPS | `preflight_eps`（标准库） | 头 `%!PS-Adobe`、`EPSF`；`%%BoundingBox`(pt)→mm；字体嵌入标记（`%%BeginResource: font`、`/FontType`、`/FontFile`）；颜色操作符（`setrgbcolor`/`setcmykcolor`/`setgray`）；EPS 无 alpha 的如实说明；文件大小 |

容差：物理尺寸 ±0.5 mm；DPI ±1；像素 ±1px；文件大小严格 ≤ 上限。CMYK 在 TIFF/PNG 由 PIL `convert('CMYK')` 实现（记录 `change_records` 说明由 PIL 转换）；PDF/EPS 颜色检测为启发式（标准库扫描），`measured` 为检测到的模式列表，找不到时 `pass=false` 并在 note 说明。

## 4. 边界与诚实性

- 若容器缺 matplotlib：不伪造图；`result.json` 的 `status=failed`、`errors=["matplotlib is not available: ..."]`，`preflight.json` 写出空 checks，exit 0。
- 若缺 Pillow：栅格预检标 `unavailable`（pass=false，note 说明缺 PIL），仍可写 PDF/EPS 检查。
- 若图脚本要求交互后端/网络/随机种子：由脚本自身决定；错误会被捕获并如实记录。
- 不修改科学内容：只应用技术性参数；线宽/字号若被要求，记录在 `change_records`。
- `uncertainty` 字段显式列出所有启发式/未测量项（如 PDF DPI 为矢量不适用、颜色扫描启发式、缺字体）。

## 5. result.json 结构建议

```json
{
  "case_id": "…",
  "status": "complete | partial | failed",
  "outputs": [{"path": "figure3.tiff", "format": "TIFF", "bytes": 12345}],
  "preflight_summary": {"all_pass": true, "failed_checks": []},
  "sources": [{"name": "requirements.json", "role": "technical spec"}, {"name": "figure_script.py", "role": "figure source"}],
  "uncertainty": ["…"],
  "change_records": [{"what": "applied dpi=300, size 180x120mm, compression=LZW"}],
  "errors": [],
  "warnings": [],
  "<every output_contract field from case.json>": "…"
}
```

其中 `output_contract` 的每个字段名原样出现在 `result.json` 顶层（例如若 contract 要求 `export_file`、`preflight_report`、`dpi` 等，脚本会把它们提升为顶层键）；`case_id` 来自 requirements 或 `/input/case.json`。
