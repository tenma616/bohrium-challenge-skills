# Authoring Evidence — 科研数据可视化（visualization-01-publication-figures）

本地自测环境：Windows，pwsh，bundled Python `C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（Python 3.12.14）。
模块探测：`PIL 12.3.0` 可用；`numpy`/`pandas` 可用；`matplotlib`、`scipy` **缺失**（因此本地 demo 实际走的是纯 stdlib SVG 降级路径，PNG/PDF 导出与 scipy 检验路径未在本机实跑）。

## 1. 合成输入（localtest/input，不在 submission 内）

- `case.json`（128 B）：`case_id: "demo-viz-001"`，任务为画一张分组柱状图并写 result.json；`output_contract` 含 `chart_file`、`caption`、`summary`。
- `data.csv`（44 B）：

```
group,value
A,10.5
A,12.3
B,8.9
B,9.6
```

## 2. 运行结果摘要（localtest 实际输出）

| 命令 | 退出码 | 输出 | 关键字段 |
|---|---|---|---|
| `python scripts/inspect_case.py --input-dir localtest\input --case localtest\input\case.json --out localtest\output\inspect.json` | 0 | `inspect.json`（944 B） | `case_id: demo-viz-001`；列出 2 个输入文件；`warnings: []` |
| `python scripts/viz_helpers.py --demo` | 0 | stdout | 推荐规则、误差统计与 SVG 生成自检通过 |
| `python scripts/demo_viz.py --out localtest\output\demo` | 0 | `demo_data.csv`（189 B）、`demo_figure.svg`（1937 B）、`figure_spec.json`（659 B）、`result.json`（3642 B） | `result.json`: `status: "ok"`, `renderer: "stdlib-svg"`，warnings 记录 matplotlib 不可用 |
| `python scripts/figure_qa.py --figure localtest\output\demo\demo_figure.svg --spec localtest\output\demo\figure_spec.json --json localtest\output\qa.json` | 0 | `qa.json`（1820 B） | `figures`: 1；`caption_missing: []`；`pil: true`（PNG 检查路径未触发，本机 demo 无 PNG） |

补充 QA 路径实测：PIL 在本机可用，PNG 尺寸/色彩模式/DPI/空白检测分支已实现但本次合成 demo 只产出了 SVG（matplotlib 缺失）；SVG 检查（viewBox、`<text>`、字体、占位符）与 spec 字段检查为实际执行结果。

## 3. 从 demo 输出中摘录（文本证据）

`localtest\output\inspect.json`（节选）：

```json
{"case_id": "demo-viz-001", "input_dir": "...\\localtest\\input", "files": ["case.json", "data.csv"], "case_json_keys": [...], "warnings": []}
```

`localtest\output\demo\result.json` 顶层键（节选）：`case_id`, `status`(=ok), `summary`, `figures`, `provenance`(renderer=stdlib-svg), `warnings`(含 "matplotlib not available; using pure-stdlib SVG fallback"), `uncertainty`, `changes`。

`localtest\output\qa.json` 顶层键：`figures`(列表长度 1，含 `svg` 的 viewBox/text/fonts 检查)，`caption_missing: []`，`pil: true`，`status`。

完整文本输出已复制到 `examples/demo_output/`（文件名为 `inspect.json`、`qa.json`、`demo_demo_data.csv`、`demo_demo_figure.svg`、`demo_figure_spec.json`、`demo_result.json`，均为纯 UTF-8 文本）。

## 4. SKILL.md 与文件统计

- SKILL.md 约 14–15 KB（UTF-8），含 YAML frontmatter（name: publication-figure-workflow, description 单行）。
- 文件数 < 50；单文件 < 500 KB；无二进制、无 symlink、无 `__pycache__`。
- 本地自测产生的 `__pycache__` 位于 localtest 目录（不在 submission 内）；上传脚本会跳过 `__pycache__`/`.pyc`。

## 5. 未在本机验证的路径（诚实声明）

- 无 matplotlib：PNG/PDF 导出、`apply_publication_style()` 实际 rcParams 生效、matplotlib 渲染的视觉效果未实跑（代码为通用写法，已在脚本中做 import 探测与降级）。
- 无 scipy：显著性检验路径（t/ANOVA/Mann-Whitney 等）未实跑，SKILL.md 要求缺 scipy 时如实标注不可用。
- 中文 CJK 字体路径：本机未检测字体可用性，代码中给出字体回退列表并在无字体时用英文标签 + warnings。
- 未进行任何官方平台评测，无分数数据。
