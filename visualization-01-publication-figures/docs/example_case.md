# EXAMPLE CASE — 示例（合成数据，非官方案例）

> 本文件与 `examples/` 下所有内容均为**示例 / 合成 demo**，用来说明流程与 `result.json` 的样子；
> 它们不是官方隐藏案例，也不是某个真实实验的数据或结果。

## 示例输入（`examples/example_case.json`）

- `case_id`: `demo-viz-example-0001`
- 任务：比较 Control 与 Drug 两组 expression（a.u.）水平，生成一张出版级图件 + 图注 + 规格 + 可复跑脚本。
- `output_contract`（顶层键）：`figure_file`、`caption`、`n_per_group`、`error_bar_definition`、
  `summary_statistics`、`results_summary`。
- 数据：`expression.csv`（group, expression, replicate；8 行）。
- 约束：PNG+SVG、宽 85 mm、300 dpi、7 pt 字体、色盲友好、描述统计必需、有 scipy 时可做检验；
  禁止编造 p 值、禁止静默丢行。

## 执行步骤（按 SKILL.md 的 8 步）

1. **inspect**：`python scripts/inspect_case.py --input-dir <dir> --case examples/example_case.json --out inspect.json`
   —— 列出数据与任务、探测可用库（本地 demo 环境：PIL 可用，matplotlib/scipy 不可用）。
2. **清洗**：4 行/组 = 8 行；无缺失、无重复；无需删除任何行。记录 `rows_before=8, rows_after=8`。
3. **统计**（示例取值，仅演示格式）：

   | group | n | mean | sd | sem | 95% CI |
   |---|---|---|---|---|---|
   | Control | 4 | 5.10 | 0.41 | 0.21 | [4.45, 5.75] |
   | Drug | 4 | 6.85 | 0.52 | 0.26 | [6.02, 7.68] |

   （95% CI 用 t₀.₉₇₅,₃ = 3.18；见 `viz_helpers.error_bar_stats`。上面的数字是演示用合成值，
   以脚本实际输出为准。）
4. **图型决策**：n=4/组 ≤30、比较两组 → 点图 + 均值 ± 95% CI 并叠加原始点（C1）。
   颜色用 Okabe-Ito：Control `#0072B2`，Drug `#D55E00`，用不同形状 ○/△ 冗余区分。
5. **渲染**：有 matplotlib 时用 `apply_publication_style()`；本机无 matplotlib → `viz_helpers.svg_bar_chart`
   或自绘 SVG 降级，`renderer: "stdlib-svg"`。
6. **导出**：宽 85 mm，若 matplotlib 可用输出 PNG(300 dpi)+SVG；降级时输出 SVG，并在 warnings 写明
   “matplotlib missing → PNG not produced by fallback”。
7. **图注**：
   > Figure 1. Expression (a.u.) in Control and Drug groups. Points are biological replicates
   > (n = 4 per group); error bars show mean ± 95% CI (t-based, df = 3). No inferential test
   > is reported (scipy unavailable in this run). Data: synthetic demo (expression.csv).
8. **QA**：`figure_qa.py` 检查 SVG viewBox/text/fonts、spec 字段、caption；写入 `qa.json`。

## 示例 `result.json`

```json
{
  "case_id": "demo-viz-example-0001",
  "status": "ok",
  "demo": true,
  "summary": "Point plot with mean ± 95% CI comparing Control vs Drug expression (synthetic demo).",
  "figure_file": "demo_figure.svg",
  "caption": "Figure 1. Expression (a.u.) in Control and Drug groups. n = 4 per group; error bars show mean ± 95% CI (t-based, df = 3). Synthetic demo data.",
  "n_per_group": {"Control": 4, "Drug": 4},
  "error_bar_definition": "95% CI (mean ± t(0.975, 3) * SEM)",
  "summary_statistics": {
    "Control": {"n": 4, "mean": 5.1, "sd": 0.41, "sem": 0.21, "ci95_low": 4.45, "ci95_high": 5.75},
    "Drug": {"n": 4, "mean": 6.85, "sd": 0.52, "sem": 0.26, "ci95_low": 6.02, "ci95_high": 7.68}
  },
  "results_summary": "Drug group mean expression is higher than Control in this synthetic demo; no inferential test was computed.",
  "figures": [{"file": "demo_figure.svg", "spec": "figure_spec.json", "script": "scripts/make_figures.py",
               "renderer": "stdlib-svg"}],
  "provenance": {"input_files": ["expression.csv"], "software": {"PIL": "present", "matplotlib": "missing", "scipy": "missing"}},
  "sources": ["examples/example_case.json", "expression.csv"],
  "warnings": ["matplotlib missing -> SVG fallback; PNG not produced", "scipy missing -> no p-value"],
  "uncertainty": ["Small synthetic demo (n=4/group); values are illustrative, not real measurements."],
  "changes": []
}
```

**注意**：上表中的 `summary_statistics` 数值是为展示 schema 形式而写的演示值；实际运行时以
`viz_helpers.error_bar_stats` 从数据计算出的值为准，二者不可混用。

## 本地真实 demo 输出

`examples/demo_output/` 保存了在作者本机（无 matplotlib、有 PIL）运行 `demo_viz.py` 与
`inspect_case.py` 的实际文本输出：`inspect.json`、`demo_data.csv`、`demo_figure.svg`、
`figure_spec.json`、`result.json`、`qa.json`（文件名以带目录前缀的扁平形式保存）。它们属于本地
合成自测证据，未进入任何官方评测。
