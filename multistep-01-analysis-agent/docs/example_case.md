# example_case.md — 带标注的示例走查（示例数据，非官方结果）

本示例仅用于说明技能如何使用与输出长什么样；数据是 `scripts/demo_multistep.py`
生成的合成数据，**不是**隐藏固定案例，也不是官方答案。

## 输入（示例）
- `/input/case.json`：`case_id = demo-multistep-001`；`output_contract` 包含
  `cleaning_log, descriptive_statistics, group_comparison, figures, report, sources, uncertainty, changes`。
- `/input/task.md`：描述一个 3 列表格（`sample_id`, `group`, `score`，13 行）的清洗与
  分组比较任务。
- 数据特点（刻意设置）：1 个精确重复行、1 个缺失 `score`、1 个明显离群 `score`。

## 走查步骤
1. **侦察**：`inspect_case.py --input-dir … --case … --out inspect.json`
   → 识别 2 张表、列与样例；探测 `missing_libs=scipy,matplotlib,statsmodels`。
2. **清洗**：删除 1 个完全重复行（13→12 行）；`score` 1 个缺失保留并报告有效 n=11；
   数值列 `score` 用 1.5×IQR 标出 1 个离群（不删除）。
3. **统计**：`score` 描述统计 n=11, mean=15.68, sd=8.986, median=14.1, IQR=[11.15,15.05],
   min=9.8, max=42；`group` 分组比较：因 n 小/分组规模限制，仅对有效组比较；
   标识符列 `sample_id` 被自动排除（避免单值组）。
4. **图表**：无 matplotlib → 标准库 SVG 降级图 `figure.svg`（717 字节）。
5. **报告与契约**：写出 `report.md` 与 `result.json`（顶层含 case_id 与契约 8 个
   字段全部非空），status=ok；`provenance.json` 记录 25 条事件。
6. **验证**：`verify_result.py` → `{"ok": true, "problems": [], "warnings": []}`。

## 示例输出要点（摘自本地 demo，非官方）
```json
{
  "case_id": "demo-multistep-001",
  "status": "ok",
  "cleaning_log": "...",
  "descriptive_statistics": {"demo_data": {"score": {"n": 11, "mean": 15.68, "sd": 8.986}}},
  "sources": ["demo_data.csv"],
  "uncertainty": {"missing_libraries": ["scipy", "matplotlib", "statsmodels"]},
  "changes": ["..."],
  "report": "report.md",
  "figures": ["figure.svg"]
}
```
（实际 `result.json` 见 `examples/demo_output/result.json`；上面的片段为节选。）

## 常见变化与应对
- 契约是 `dict`/`list`/`str` 三种形态之一 → `inspect_case.py` 与 `pipeline.py` 均兼容。
- 表是 TSV 或带引号 CSV → 自动嗅探分隔符，必要时手动 `--delimiter`。
- 可选库存在时（如带 scipy 的运行环境）→ 自动使用 scipy 的 Welch t/ANOVA/matplotlib。
- 输入只有 case.json 没有数据文件 → 分析降级为说明性输出，`status=partial` 并写明原因。
