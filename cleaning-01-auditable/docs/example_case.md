# 合成示例说明（example_case.md）

**性质**：`examples/example_case.json` 是**作者为文档与自测构造的合成玩具案例**
（`case_id: EXAMPLE-ONLY-toy-001`），**不是任何正式案例的答案**，也不代表平台得分。
它的指标名、数值、规则与工单都是为覆盖五类清洗动作而手工设计的。

## 输入内容

- 一张表 `data/measurements.csv`，8 行原始记录，列：`record_id, subject, metric, value, unit`。
- 数据字典说明 `value` 为测量值、`unit` 为单位；规则给出缺失 token (`NA`, `N/A`, `null`, `-`)、
  无效编码 (`-999`, `9999`)、QC 上限 `mg/L <= 10`、目标单位 `mg/L`、换算因子 `µg/mL → mg/L = 0.001`。
- 清洗工单：不推断缺失；越界保留并打标；按 `subject + metric`（规则指定）去重保留首条；
  按规则规范化单位、修乱码；输出 `cleaned_table`、`quality_report`、`change_record`。

## 预期结果（由 run_example.py 实测）

| 项 | 朴素基线 | 本 Skill 流程 |
|---|---|---|
| 原始行数 | 8 | 8 |
| 清洗后行数 | 8 | **7**（去掉 1 条近似重复记录） |
| 缺失/无效格置 null | 3 格被均值填补 | **3 格**置 `null`，不填补；报告 `n_missing=3` |
| 超上限格 | 不检查 | **2 格** > 10 mg/L，保留并打标 `above_qc_max` |
| 单位 | 保留 `Âµg/mL` / `Î¼g/mL` 乱码 | 修复为 `µg/mL` 并换算到 `mg/L`（如 `2.500 µg/mL → 2.5 mg/L`、`1,000.5 µg/mL → 1000.5 mg/L`） |
| 报告一致性 | 手写描述 | 从落盘表重算，`SELF-CHECK OK` |
| 变更记录 | 无 | **14 条**逐格变更 |

## 复现

```bash
python3 scripts/run_example.py
python3 scripts/verify.py --case examples/example_case.json \
    --result examples/demo_output/result.json --output-dir examples/demo_output
```

`run_example.py` 同时写出 `examples/demo_output/comparison_baseline_vs_skill.json`（朴素基线与本 Skill 的对照摘要），
供 reviewer 对照。所有数字以实际重跑输出为准。

