# 好任务 · 好作品 · 好效果

## 好任务（S06 规范导出与文件检查）

真实科研投稿里，图能画出来不等于能交出去：期刊要求 TIFF 300/600 dpi、指定物理尺寸（单栏 85mm / 双栏 180mm）、LZW 压缩、RGB、字体嵌入 PDF、透明底 PNG、文件不超过若干 MB。这些约束彼此耦合（尺寸×DPI=像素数；压缩影响大小；字体嵌入改变 PDF 结构），人工逐项核对极易出错，而且"我导出了 300 dpi"与"文件里真的是 300 dpi"之间经常有落差。本任务提供了一个可自动化、可复现、且必须对真实文件负责的规范导出与预检场景。

## 好作品（本 Skill 提交包）

- **完整可运行的导出器 `scripts/export_artwork.py`**（唯一入口 `export_artwork.py <requirements.json> <figure_script.py> <output_dir>`）：
  - 灵活解析 requirements 字段别名（file_name/format/width_mm/dpi/color_mode/compression/max_size_mb/font embedding/transparency/line_width），支持 mm/in/px 单位换算；
  - 用 Agg 后端加载 `make_figure()`，按需求设置 rcParams（`pdf.fonttype=42`、`ps.fonttype=42`、尺寸/字号/线宽）后真实保存为 TIFF/PDF/EPS/PNG；栅格格式用 PIL 做最终的色彩模式与压缩处理；
  - 对**生成出的真实文件**做预检：TIFF/PNG 用 PIL 读格式、像素、DPI 元数据、色彩模式、压缩、透明、大小；PDF 用标准库解析页数、MediaBox、字体嵌入（`/FontFile*`）、颜色操作符（含 zlib 解压 FlateDecode 内容流）、透明与大小；EPS 检查头部、BoundingBox、字体嵌入标记与颜色操作符；
  - 写出 `<output_dir>/preflight.json`（每项 required/measured/pass + all_pass）与 `<output_dir>/result.json`（`case_id` + 全部 `output_contract` 字段提升到顶层 + `status`/`sources`/`uncertainty`/`change_records`/`errors`/`warnings`）；
  - **绝不造假分辨率**：不做 DPI 标签事后改写、不做像素放大；
  - **永不崩溃**：matplotlib 缺失、脚本报错、文件缺失都会写 honest result.json（status failed/partial）并 exit 0。
- 带完整方法论与清单的 `docs/`、环境声明 `environment/`、示例 `examples/`、以及本地验证证据 `evidence/`。

## 好效果（如实说明，不编造基准分数）

- 本地自测（bundled Python 3.12 + Pillow 12，环境**缺少 matplotlib**）：
  - 合成 TIFF 300 dpi 180×120 mm RGB LZW 预检 `all_pass=True`（11 项全过）；
  - 合成 PNG RGBA 100 dpi 透明底预检 `all_pass=True`；
  - 合成 Flate 压缩 PDF（MediaBox 180×120 mm、字体嵌入、RGB 操作符）预检 `all_pass=True`；
  - 合成 EPS（BoundingBox 180×120 mm、字体嵌入标记、RGB）预检 `all_pass=True`；
  - matplotlib 缺失路径：CLI exit 0、`result.json` status=failed 且含明确错误、`preflight.json` 已写出。
- 预期效果：对任意满足契约的隐藏用例，给出与真实文件一致的逐项预检与诚实状态，可直接被自动化流程消费；不依赖任何外部 PDF 引擎（纯标准库即可完成 PDF/EPS 度量），只对栅格与绘图依赖 PIL/matplotlib（缺失时优雅降级）。
- 未编造任何官方评分或 benchmark 数字；实际隐藏用例的通过情况以运行时为准。
