# 好任务 · 好作品 · 好效果

## 好任务（S06 规范导出与文件检查）

真实科研投稿里，图能画出来不等于能交出去：期刊要求 TIFF 300/600 dpi、指定物理尺寸（单栏 85mm / 双栏 180mm）、LZW 压缩、RGB、字体嵌入 PDF、透明底，文件不超过若干 MB。这些约束彼此耦合（尺寸×DPI=像素数；压缩影响大小；字体嵌入改变 PDF 结构），人工逐项核对极易出错，而且“我导出了 300 dpi”与“文件里真的是 300 dpi”之间经常有落差。

本 Skill 面向的场景：给定一份技术要求 JSON（`file_name`、格式 TIFF/PDF/EPS、物理尺寸、分辨率、颜色模式、压缩、字体嵌入、透明度、线宽、文件大小上限等）和一份提供 `make_figure()`（返回 matplotlib `Figure`）的作图脚本，按规范导出目标文件，并对**实际生成的文件**逐项测量，产出 `preflight.json` 与 `result.json`。适用对象是任何需要把 matplotlib 图稿按投稿规范导出的流程；不重新设计科研内容、不做数据分析，不声称在未实际运行的软件中验证过兼容性。

## 好作品（本 Skill 提交包）

- **一键入口 `scripts/run_case.py`**：自动扫描输入目录（`case.json`、`task.md`、独立 requirements JSON 或内嵌 requirements、含 `make_figure` 的作图脚本），自动选择可写输出目录（优先 `/app/output`，不可写则回退），调用底层入口 `export_artwork.py`，并补齐 `case_id` 与 `output_contract` 字段、回填 `all_pass` 等。支持 `--input-dir/--output-dir/--requirements/--script/--case/--work-dir` 显式覆盖。
- **导出与预检主脚本 `scripts/export_artwork.py`**（题目固定入口 `export_artwork.py <要求.json> <作图脚本.py> <输出目录>`）：
  - 字段解析覆盖常见别名与结构（含单位换算 mm/cm/in/pt/px、DPI 列表或字典、尺寸列表/字符串/嵌套对象、大小上限带单位、压缩别名等）；读取 JSON 使用 `utf-8-sig` 兼容 BOM；
  - 用 Agg 后端加载 `make_figure()`，在**调用作图脚本之前**先设 `rcParams`（`pdf.fonttype=42`、`ps.fonttype=42`、字体族/字号、线宽），再施加物理尺寸/DPI/线宽/透明设置，经 matplotlib 真实渲染后 `savefig(format=…, dpi=…)`；栅格格式随后用 Pillow 从副本读取完成颜色模式转换/压缩/DPI 元数据写回（避免 Windows 下 Pillow 读过的文件无法原地覆盖的问题）；
  - 真实测量：TIFF/PNG 用 Pillow 读格式、像素、DPI、模式、压缩（TIFF tag 259）、透明、大小；PDF/EPS 只用标准库解析（`%PDF-`/`%!PS-Adobe-` 头、`/MediaBox`/`%%BoundingBox`、字体对象与 `/FontFile*`、颜色操作符、Flate 解压后的内容流、透明 `/ca`/`/CA`/`/SMask` 等，并用 token 级路径扫描区分整页不透明背景与图例等局部 alpha，避免误报；兼容 matplotlib 生成的压缩对象流）；
  - 输出 `preflight.json`（每项 `required`/`measured`/`pass` + `all_pass`）与 `result.json`（`case_id` + 全部 `output_contract` 字段提升到顶层 + `status`/`sources`/`uncertainty`/`change_records`/`errors`/`warnings`）；`output_contract` 支持字段列表、字典、`{required|fields|properties}` 三种形态；
  - 真实分辨率：像素由 matplotlib 按目标物理尺寸与 DPI 渲染，不做像素放大、不伪造 DPI；`all_pass=false` 绝不写 `complete`；任何情况下退出码为 0 并写出 `result.json`。
- `SKILL.md` 提供可直接照做的步骤：读输入 → 探测可用解释器（多个 python 候选）与依赖 → 导出 → 预检 → 复核/最多 2 轮工程修复 → 交付前自检；缺 matplotlib 时先排查其他解释器/已安装位置/短超时 pip，才走诚实降级。
- 配有 `docs/`（方法、字段规则、清单、示例）、`environment/`、`examples/` 与 `evidence/`。

## 好效果（如实说明，不编造基准分数）

- 本地自测（bundled Python 3.12.14，Pillow 12.3.0；另在临时目录安装了 matplotlib 3.11.2 用于真实渲染验证）：
  - 合成 PNG RGBA 透明底预检通过；合成 TIFF/PDF/EPS 预检通过（修复过的问题包括：BOM 解析、DPI 列表、压缩别名映射、Pillow 原地覆盖失败、PDF 图例 frame alpha 误报整图透明、EPS 字体检查的判定等）；
  - 用真实 matplotlib 3.11.2 渲染的作图脚本端到端跑了 TIFF（300 dpi、RGB、LZW、不透明）、PDF（字体嵌入、RGB、Flate、不透明）、EPS（RGB、嵌入字体、不透明）三个夹具，`run_case.py` 与 `export_artwork.py` 均成功：TIFF `all_pass=true`、status `complete`，像素 1417×944、300 dpi、RGB、LZW、opaque，文件大小在限内；PDF `all_pass=true`；EPS `all_pass=true`。
  - 缺失 matplotlib 路径：exit 0、`result.json` 为诚实 failed/partial 并含明确错误与排查说明。
  - 合成 `case.json`（内嵌 requirements、`output_contract` 为字段列表）端到端通过，result.json 顶层含 `case_id`、`status`、`output_file`、`preflight`、`all_pass` 及 `output_contract` 全部字段。
- 已知限制（未回避）：EPS 无真正 alpha 通道；矢量 PDF/EPS 的 DPI 非文件元数据（按页面尺寸与位图有效分辨率处理并注明）；CMYK 转换取决于可用 ICC/色彩库路径，无法转换时如实标记 `pass=false` 并在 `warnings` 说明；matplotlib 缺失且无可用替代解释器时只能诚实降级。
- 未编造任何官方评分或 benchmark 数字；隐藏用例的通过情况以平台运行时为准。
