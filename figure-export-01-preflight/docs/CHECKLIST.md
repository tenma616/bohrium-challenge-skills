# 交付前检查清单（CHECKLIST）

## 输入与契约

- [ ] 已读 `/input/task.md`（若存在）与 `/input/case.json`，确认 `case_id`、`output_contract`、requirements 与 figure 脚本的实际路径。
- [ ] 已解析 requirements 的全部键并确认单位（mm / in / px、MB / KB / bytes）。
- [ ] 图脚本提供 `make_figure()` 且可无交互运行（Agg 后端）。
- [ ] 没有假设隐藏数据或写死某个用例的数值。

## 导出

- [ ] 优先运行 `run_case.py --input-dir <in> --output-dir <out>`；或直接调用 `export_artwork.py <requirements.json> <figure_script.py> <output_dir>`（cwd 无关）。
- [ ] 已检查可用解释器（python3/python/conda 等）与 matplotlib 是否可用；缺 matplotlib 时先排查其他解释器/已安装位置/短超时 pip，再考虑降级。
- [ ] 输出文件名 = `file_name`（缺省 `figure.<ext>`），格式 = `format`/扩展名（支持 TIFF/PDF/EPS/PNG）。
- [ ] 物理尺寸 = width_mm × height_mm（换算自 in/px）。
- [ ] DPI 通过真实 savefig 路径写入，没有被事后改写标签。
- [ ] 像素尺寸 = round(mm/25.4×dpi)（±2px）。
- [ ] 颜色模式（RGB/RGBA/L/CMYK）与压缩（LZW/DEFLATE/none）按要求应用。
- [ ] 透明底按要求（PNG RGBA；TIFF；PDF transparent；EPS 如实说明不支持）。
- [ ] PDF/EPS 字体嵌入设置（pdf.fonttype=42 / ps.fonttype=42）。
- [ ] 科学内容未变：数据、坐标范围、图例/标签文字未修改（只应用技术参数）。

## 预检（真实度量）

- [ ] `preflight.json` 在 `<output_dir>`，含每个检查项 `{name, required, measured, pass, note}` 与 `all_pass`。
- [ ] 栅格：格式、像素宽高、dpi_x/dpi_y、width_mm/height_mm、color_mode、compression、transparency、file_size 均来自文件回读。
- [ ] PDF：页数 ≥1、MediaBox→mm、字体嵌入、颜色操作符（含解压内容流）、压缩、透明、文件大小。
- [ ] EPS：BoundingBox→mm、字体嵌入标记、颜色操作符、透明说明、文件大小。
- [ ] 未测量项标为 `pass=false` 或 `unknown` 并在 note 说明原因，不假定通过。
- [ ] `all_pass=false` 的失败项在 `result.json` 的 `uncertainty`/`errors` 中列出。

## 结果与健壮性

- [ ] `<output_dir>/result.json` 含 `case_id` + 全部 `output_contract` 字段（顶层）+ `status` + `sources` + `uncertainty` + `change_records` + `errors` + `warnings`。
- [ ] `status` 与 `all_pass` 一致：complete 仅当导出与预检都成功；partial/failed 诚实。
- [ ] 异常路径（缺 matplotlib、脚本报错、文件未生成）仍写出 result.json（和 preflight.json），进程 exit 0。
- [ ] 不做任何 dpi 标签造假或像素放大；记录所有技术性变更于 `change_records`。
- [ ] 所有输出是 UTF-8 文本 JSON；体积、路径正确。

## 提交包卫生（针对本 Skill 包自身）

- [ ] 仅文本文件（.md/.py/.json/.yaml/.txt），无二进制、无 .log/.jsonl、无 `__pycache__`/`.pyc`。
- [ ] 顶层 `SKILL.md` 有 YAML frontmatter（name, description）；顶层 `SUBMISSION.md`；`GITHUB_URL.txt` 第一行是仓库链接。
- [ ] 资源 ≤50 文件、单文件 ≤500KB、总 ≤2MB；无 symlink。
- [ ] examples 明确标注"示例，非官方数据/结果"。
