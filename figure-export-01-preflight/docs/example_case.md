# 端到端示例讲解（example_case，示意非官方数据）

> 以下为**示例**输入与预期输出，用来展示工作流；不是官方隐藏用例，也不代表官方评分。

## 示例输入 1：TIFF 投稿图

`requirements.json`：

```json
{
  "case_id": "DEMO-S06-TIFF",
  "file_name": "figure3.tiff",
  "format": "TIFF",
  "width_mm": 180,
  "height_mm": 120,
  "dpi": 300,
  "color_mode": "RGB",
  "compression": "LZW",
  "max_size_mb": 20
}
```

`figure_script.py`：

```python
import matplotlib.pyplot as plt

def make_figure():
    fig, ax = plt.subplots()
    ax.plot([1, 2, 3], [1, 4, 2], label="series A")
    ax.set_xlabel("x"); ax.set_ylabel("y"); ax.legend()
    return fig
```

执行：

```
python /skills/weekly-skill/scripts/export_artwork.py requirements.json figure_script.py /app/output
```

预期导出：`/app/output/figure3.tiff`，像素 = round(180/25.4×300)=2126 × round(120/25.4×300)=1417，DPI 元数据 300，RGB，LZW 压缩，大小 ≤ 20MB。

`preflight.json`（节选，每项含 required/measured/pass）：

```json
{
  "file": "figure3.tiff",
  "format": "TIFF",
  "file_size_bytes": 123456,
  "checks": [
    {"name": "format", "required": "TIFF", "measured": "TIFF", "pass": true},
    {"name": "dpi_x", "required": 300.0, "measured": 300.0, "pass": true},
    {"name": "dpi_y", "required": 300.0, "measured": 300.0, "pass": true},
    {"name": "width_mm", "required": 180.0, "measured": 180.0, "pass": true},
    {"name": "height_mm", "required": 120.0, "measured": 119.97, "pass": true},
    {"name": "pixel_width", "required": 2126, "measured": 2126, "pass": true},
    {"name": "pixel_height", "required": 1417, "measured": 1417, "pass": true},
    {"name": "color_mode", "required": "RGB", "measured": "RGB", "pass": true},
    {"name": "compression", "required": "lzw", "measured": "lzw", "pass": true},
    {"name": "transparency", "required": "opaque", "measured": "opaque", "pass": true},
    {"name": "file_size_max_bytes", "required": 20971520.0, "measured": 123456, "pass": true}
  ],
  "all_pass": true,
  "warnings": []
}
```

`result.json`（节选）：

```json
{
  "case_id": "DEMO-S06-TIFF",
  "status": "complete",
  "outputs": [{"path": "figure3.tiff", "format": "TIFF", "bytes": 123456}],
  "preflight_summary": {"all_pass": true, "failed_checks": []},
  "sources": [{"name": "requirements.json", "role": "technical spec"}, {"name": "figure_script.py", "role": "figure source"}],
  "uncertainty": [],
  "change_records": [{"what": "size 180.0x120.0 mm at 300 dpi; RGB; compression=lzw"}],
  "errors": [],
  "warnings": []
}
```

## 示例输入 2：PDF 矢量图（字体嵌入）

```json
{"file_name": "figure3.pdf", "format": "PDF", "width_mm": 180, "height_mm": 120,
 "color_mode": "RGB", "embed_fonts": true, "compression": "deflate"}
```

预检会检查 `%PDF-` 头、页数 ≥1、MediaBox→180×120mm、字体嵌入（`/FontFile2` 等）、Flate 压缩（且解压内容流扫描 RGB 操作符 `rg`/`RG`）、透明与大小。若图脚本未设置 `pdf.fonttype=42`，导出器会设置以确保字体嵌入。

## 示例输入 3：EPS / PNG 透明底

- EPS：`{"format": "EPS", "width_mm": 85, "height_mm": 60, "color_mode": "RGB", "embed_fonts": true}` → `%%BoundingBox` 以 pt 表示 85×60mm；字体嵌入标记；EPS 不支持 alpha（若要求透明会如实标 pass=false 并说明）。
- PNG：`{"format": "PNG", "width_mm": 50.8, "height_mm": 50.8, "dpi": 100, "color_mode": "RGBA", "transparent": true, "max_size_kb": 500}` → 200×200 px RGBA，透明通道保留。

## 示例输入 4：缺 matplotlib 的降级

容器中缺少 matplotlib 时运行：

```
export_artwork.py requirements.json figure_script.py /app/output   → exit 0
```

`result.json`：

```json
{
  "case_id": "DEMO-S06-TIFF",
  "status": "failed",
  "outputs": [],
  "preflight_summary": {"all_pass": false, "failed_checks": []},
  "sources": [{"name": "requirements.json", "role": "technical spec"}, {"name": "figure_script.py", "role": "figure source"}],
  "uncertainty": ["matplotlib not available in runtime"],
  "change_records": [],
  "errors": ["matplotlib is not available: No module named 'matplotlib'"],
  "warnings": []
}
```

`preflight.json` 仍写出（空 checks + 说明），保证自动化流程能拿到结构化结果而不因非零退出而失败。

## 示例输出：`result.json` 的 output_contract 提升

若 `/input/case.json` 为：

```json
{"case_id": "DEMO-S06-TIFF", "output_contract": {"export_file": "figure3.tiff", "preflight_report": "preflight.json", "dpi": 300}}
```

则 `result.json` 顶层应同时出现 `export_file`、`preflight_report`、`dpi` 字段（脚本从 `output_contract` 提升；若 contract 是列表形式，同样展开）。详见 `FIELD_RULES.md` 第 5 节。
