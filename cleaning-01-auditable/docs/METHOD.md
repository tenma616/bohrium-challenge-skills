# 方法说明（METHOD.md）

## 设计原则

1. **数据驱动的最小假设**：先读真实 `/input/case.json`（必要时 `task.md`）的字典、逐指标单位、
   QC 规则、清洗工单与输出契约，再决定动作；Skill 不预先写死任何指标、单位或期望输出。
2. **可审计**：原始输入逐字节快照（sha256），每个改动/丢弃行都有记录，规则单独落盘，
   质量报告由落盘后的表重算并断言一致。
3. **保守与诚实**：缺失不填补、异常值保留并打标、未知单位不猜、无法可逆修复的乱码保留并
   列为不确定；做不到的写在结果与报告里，而不是编造。

## 流水线（7 步）

| 步骤 | 动作 | 产出 |
|---|---|---|
| 0 | `snapshot.py`：复制原始输入并计算 sha256/大小/编码嗅探 | `evidence/original_input.*`、`evidence/input_manifest.json` |
| 1 | `inspect_case.py`：表结构地图（表路径/列名/样例/缺失 token/规则文本） | stdout 摘要 + `evidence/inspect.json`（可选） |
| 2 | 依据真实规则写 `/app/work/clean.py`（参考 `scripts/run_example.py`），逐列诊断 | 运行产生的 `evidence/` 与诊断 JSON |
| 3 | 按五类动作实现：缺失/无效 → `null`；异常值保留打标；主键去重；单位/格式规范化；报告重算 | 清洗后的表（CSV） |
| 4 | 从落盘表重算质量报告并断言一致 | `quality_report` 字段 |
| 5 | 组装 `result.json`：`case_id` + 契约字段（顶层）+ `status/sources/uncertainty/evidence_manifest` | `/app/output/result.json` |
| 6 | `verify.py --case /input/case.json --result /app/output/result.json --output-dir /app/output` | `VERDICT: PASS` 或明确失败原因 |

## 代码结构

- `scripts/dataclean.py`：可复用库（`Decimal` 数值解析 `D()`、规则驱动 `clean_table_in_memory`、
  单位换算、质量报告 `quality_report`、逐格变更记录、JSON 快速加载与自检 `self_test()`）。
- `scripts/snapshot.py`：原始输入快照 + sha256 清单。
- `scripts/inspect_case.py`：表结构地图。
- `scripts/quality_report.py`：从清洗结果文件独立重算报告（第二实现，用于交叉核对）。
- `scripts/verify.py`：提交前自检（严格 JSON、case_id、契约字段、证据 sha256）。
- `scripts/run_example.py`：合成示例的端到端模板（含"朴素基线"对照，仅用于演示）。

全部只依赖 Python 3.8+ 标准库（`decimal`、`json`、`hashlib`、`csv`、`argparse`、`datetime`、
`unicodedata`、`re`、`math`、`pathlib`）；无第三方包、无网络、无模型调用。

## 不变式（硬约束）

- 原始输入不被覆盖：清洗表是**新文件**，输入表只读。
- 数值换算不经二进制浮点：一律 `Decimal`。
- 报告与表一致：`verify.py` 要求 `quality_report` 存在且与表可重算一致（example 中由
  run_example.py 在写出表之后调用 `assert_report_consistent`）。
- `result.json` 必须是严格 JSON（无 NaN/Infinity），顶层含 `case_id` 与全部 `output_contract` 字段。
