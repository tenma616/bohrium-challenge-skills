# 示例说明（EXAMPLE ONLY — 非官方结果）

`examples/example_case.json` 是一个**人造玩具契约**，用于演示本 Skill 的输出结构与工作
流；`examples/demo_output/` 由 `scripts/demo_stats.py` 用 30 行合成数据生成，不来自任何
隐藏案例，也不是平台评分依据。

## 示例任务（虚构）

给定三组（A/B/C，各 10 条）的分数 `score` 与剂量 `dose`，要求：

1. 各组描述统计与数据质量检查（缺失/重复/离群）；
2. 三组均值差异检验（含假设检查、效应量、事后两两比较与多重比较校正）；
3. 剂量与分数的相关与线性回归；
4. 按组统计"高分（≥7）"比例的类别关联；
5. 全部结果写入 `result.json`，并附 `status/sources/uncertainty/change_records`。

`example_case.json` 的 `output_contract` 列出示例字段名：`status`, `descriptives`,
`assumptions`, `inference`, `relationships`, `categorical`, `outlier_checks`, `sources`,
`uncertainty`, `change_records`。

## 示例流程

```bash
python scripts/demo_stats.py --out examples/demo_output
python scripts/inspect_case.py --case examples/demo_output/_auto_case.json --input-dir examples/demo_output --out examples/demo_output/inspect.json
python scripts/verify_result.py --case examples/demo_output/_auto_case.json --result examples/demo_output/result.json --output-dir examples/demo_output --json
```

## 示例结果（合成数据，仅演示）

- 描述统计：A 组均值 5.54 (SD 1.23)，B 组 6.29，C 组 8.30（详见 `result.json`）。
- 正态性：各组 D'Agostino-Pearson 近似检验结果均记录在 `assumptions.normality`。
- 方差齐性（A/B）：Brown-Forsythe 结果记录在 `assumptions.variance_homogeneity_A_B`。
- ANOVA：F=43.155，df=2,27，p<1e-6，η²=0.762 → 组间均值差异有证据。
- 事后（Holm 校正）：A vs B Welch t=-3.446，p≈0.0029，d=-1.54；其余对见
  `inference.posthoc_welch_holm`。
- 相关/回归：`dose` 与 `score` 的 Pearson r、Spearman rho 与 OLS 系数表在
  `relationships`（合成数据中故意带轻微非线性，示例只展示流程）。
- 分类：高分（≥7）按组计数 → 卡方检验结果在 `categorical`。
- 离群：`outlier_checks.group_A_iqr` 记录 IQR 规则下离群情况。

## 隐藏案例上如何使用

在真实案例中**不要**照搬示例字段名或数值。先运行 `inspect_case.py` 读取实际
`case.json` 的 `output_contract` 与任务描述，按真实字段名组装 `result.json`，并
用 `verify_result.py` 检查。示例仅说明"长什么样、怎么走流程"。
