# 作者侧证据与自检记录（evidence）

> 本文件只记录**作者本机实际运行过**的测试与合成示例结果；不是正式案例成绩，
> 也不替代平台用固定案例与白板 Agent 对比的评估。所有命令可在包根目录复现。

## 1. 合成示例（EXAMPLE-ONLY-toy-001）

输入：`examples/example_case.json`（玩具汇总表，8 行原始记录）。

| 检查 | 结果 |
|---|---|
| `python scripts/dataclean.py` | 输出 `dataclean self-test OK` |
| `python scripts/run_example.py` | `final_rows=7, changes=14, missing=3, above_max=2`；`SELF-CHECK OK: quality report == recomputation from written table` |
| `python scripts/verify.py --case examples/example_case.json --result examples/demo_output/result.json --output-dir examples/demo_output` | `VERDICT: PASS`（`missing_contract_fields: []`，5 个示例 JSON 均严格可解析） |
| 包体积 | 去掉 `__pycache__` 后 20 个文本文件，约 117 KB；最大单文件 `scripts/dataclean.py` 22.4 KB |

示例输出文件：`examples/demo_output/result.json`、`tables/toy_aggregate_table.json`、
`quality/quality_report.json`、`change_record.json`、`comparison_baseline_vs_skill.json`。

## 2. 覆盖的清洗动作（合成示例内）

- 缺失/无效 token → `null`，不填补：3 格（`NA`、`-`、`-999`）
- 越界值保留并打标：2 格超过 QC 上限 10 mg/L
- 近似重复记录按规则主键识别：删除 1 行（原行保存在 `dropped_rows`）
- 拉丁-1 乱码单位修复（`Âµg/mL` / `Î¼g/mL` → `µg/mL`）与精确十进制换算（→ `mg/L`）
- 千分位逗号数值（`1,000.5`）精确解析
- 质量报告由落盘表重算并断言一致；14 条逐格变更记录

## 3. 明确未做的事

- 没有在三个正式固定案例（revision2 已发表汇总表转录故障案例）上运行本 Skill 的正式平台评估
  ——那由平台在提交后用固定案例 + 白板 Agent 对比完成，结果见平台评分。
- 没有编造基准分数或质量金标（题面未提供，且不要求）。
- 仅在 Python 3.9.10（Windows）上实测；脚本按 Python 3.8+ 标准库编写。
