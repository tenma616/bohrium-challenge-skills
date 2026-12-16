# 示例输出说明（示例 / demo，不是官方结果）

本目录的 `example_case.json` 是一份合成示例 case。按 SKILL.md 流程处理它，预期产生：

1. `/app/output/inspect.json` — 输入清单、`output_contract` 解析、可用模块探测。
2. `/app/output/clean/expression_clean.csv` + 清洗报告 JSON（本例 8 行、无缺失、无重复，规则表记录）。
3. `/app/output/figure_data.json` — 每组的 n、mean、SD、SEM、95% CI（由 `viz_helpers.error_bar_stats` 计算）。
4. `/app/output/fig1.svg`（+ `fig1.png` 当 matplotlib 可用时）— 点图 + 均值 ± 95% CI + 原始点；
   Okabe-Ito 配色（Control `#0072B2`、Drug `#D55E00`），不同点形冗余编码；宽 85 mm。
5. `/app/output/figure_spec.json` — chart_type、轴标签与单位（`Expression (a.u.)`）、caption、
   error_bar_definition、n_per_group、export、decisions。
6. `/app/output/qa.json` — figure_qa 结果（SVG viewBox/text/fonts、spec 字段、caption）。
7. `/app/output/result.json` — 顶层包含 `case_id` 与 `example_case.json.output_contract` 的六个键
   （见 `docs/example_case.md`），外加 figures/provenance/warnings/uncertainty/status。

真实数值以运行时脚本计算为准；`docs/example_case.md` 里的表格是**演示用**，不要照抄进真实案例。
`examples/demo_output/` 存放作者本机实际运行 `demo_viz.py`（另一组合成数据）得到的文本输出。

## 最小结果骨架

```json
{
  "case_id": "demo-viz-example-0001",
  "status": "partial",
  "figure_file": "fig1.svg",
  "caption": "",
  "n_per_group": {},
  "error_bar_definition": "",
  "summary_statistics": {},
  "results_summary": "",
  "sources": ["input/case.json", "input/expression.csv"],
  "warnings": [],
  "uncertainty": [],
  "changes": []
}
```
