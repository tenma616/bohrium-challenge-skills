# 示例输出摘要（EXAMPLE ONLY — 合成数据）

> 本文件是 `examples/demo_output/result.json` 的可读摘要，用于说明结果如何被汇报。
> 数据为 `scripts/demo_stats.py` 生成的 30 行合成数据，**不是任何隐藏案例的结果**。

## 数据质量

- 30 行，3 组各 10 行；`score`、`dose` 无缺失、无非数值 token。
- 完全重复行：无。
- IQR 离群检查：组 A 无离群（详见 result.json 的 `outlier_checks.group_A_iqr`）。

## 描述统计（节选）

| 组 | n | mean | sd | median | min | max |
|---|---|---|---|---|---|---|
| A | 10 | 5.54 | 1.23 | 5.45 | 3.8 | 7.6 |
| B | 10 | 6.29 | 1.03 | 6.10 | 5.2 | 7.6 |
| C | 10 | 8.30 | 0.73 | 8.30 | 7.2 | 9.3 |

（精确数值以 `demo_output/result.json` 为准；表格为便于阅读的节选。）

## 假设检查（节选）

- 正态性：每组 D'Agostino-Pearson K² 近似检验（本机无 scipy）；结果（统计量、p、判定）
  见 `result.json.assumptions.normality`。n=10 时检验功效有限，因此同时报告稳健方法。
- 方差齐性（A vs B）：Brown-Forsythe 检验，结果见
  `result.json.assumptions.variance_homogeneity_A_B`。

## 推断

- 单因素 ANOVA：F=43.155，df=2,27，p<1e-6，η²=0.762，ω²=0.740（合成数据效应刻意较大）。
- 事后两两 Welch t（Holm 校正）：A vs B：t=-3.446，p≈0.0029，d=-1.54；A vs C、B vs C
  见 `inference.posthoc_welch_holm`。
- Welch A vs B：差值（A−B）≈−0.75，95% CI≈[−1.22, −0.28]，d≈−1.54。

## 关系

- `dose` 与 `score`：Pearson r、Spearman rho、OLS 系数表（含 SE、t、p、95% CI、R²、
  调整 R²）在 `result.json.relationships`。

## 分类

- 高分（≥7）按组计数：A:0/10，B:1/10，C:8/10；卡方检验（期望频数见 result.json）与
  Fisher 精确（若 2×2）见 `categorical`。本示例中期望频数不足 5，结果需谨慎解读——
  这正是 SKILL.md 要求标注假设状态的原因。

## 审计字段

- `sources`：合成数据生成脚本与行数（30 行）。
- `uncertainty`：合成数据、小样本、未做功效分析；p 值不对应任何真实系统。
- `change_records`：未做填补/删除；`dose` 为按 `0.5*score + 0.3*(i%3)` 生成，仅用于演示。

## 复现命令

```bash
python scripts/demo_stats.py --out examples/demo_output
python scripts/verify_result.py --case examples/demo_output/_auto_case.json --result examples/demo_output/result.json --output-dir examples/demo_output --json
```
