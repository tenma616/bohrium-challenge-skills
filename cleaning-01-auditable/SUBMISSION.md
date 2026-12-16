# 科研数据清洗与处理 — 可审计清洗 Skill（research-data-cleaning-auditable）

## 好任务：为什么值得做

科研表格从仪器/论文导出到进入分析前，最常见的不是"算法难"，而是**可追溯性缺失**：
缺失值被均值/0 填掉、`-999`/`ND`/空白被当作数值、同一份样品的近似重复（大小写、空格、
单位写法不同）没被识别、单位换算丢精度、质量报告的数字与结果表对不上、改动没有日志。
这些问题单看都不难，但在真实课题里必须**按字段语义一次做对、反复做对，并且让别人能逐字段
复核**。本题的官方场景（revision2）是已发表汇总表转录时注入的存储/编码故障，附数据字典、
逐指标单位与 QC 规则、清洗工单——这正是把"清洗"做成可审计规则流水线的用武之地。

## 好作品：Skill 怎么用、关键流程与边界

**作品**：`SKILL.md` 定义的 `research-data-cleaning-auditable` Skill，配套纯标准库 Python
脚本（`scripts/`）、规则与边界说明（`docs/`）、合成样例（`examples/`）与运行环境说明
（`environment/`）。没有任何第三方依赖，不需要网络或模型。

**调用方式**（评估容器内；真实输入为 `/input/case.json`，有时含 `/input/task.md`）：

```bash
export PYTHONDONTWRITEBYTECODE=1
SKILL_DIR=/skills/weekly-skill
python3 "$SKILL_DIR/scripts/snapshot.py" --out /app/output/evidence --input /input/case.json /input/task.md
python3 "$SKILL_DIR/scripts/inspect_case.py" --case /input/case.json --out /app/work
# 按 SKILL.md Step 1–4 依据真实 case.json 的字典/规则/工单/表结构编写并运行 /app/work/clean.py（模板：scripts/run_example.py）
python3 "$SKILL_DIR/scripts/verify.py" --case /input/case.json --result /app/output/result.json --output-dir /app/output
```

**关键流程（字段级、可复算）**：

1. **先读真实输入**：从 `/input/case.json` 提取 `case_id`、`output_contract` 字段名、每张表路径与
   列名、数据字典、逐指标单位/QC 规则与工单；不凭标签假设内容，不把通用习惯凌驾于规则之上。
2. **原始快照 + 诊断**：`snapshot.py` 把原始输入逐字节复制并记录 sha256 / 大小 / 编码嗅探；
   `inspect_case.py` 输出表结构地图。随后按列统计缺失 token、非数值串、乱码候选、单位变体、
   候选主键重复与越界值，写入 `evidence/diagnosis.json`。
3. **五类固定处理**（默认动作，可被工单覆盖且逐条留证）：
   - **缺失/无效**：规则或字典声明的缺失 token → `null`，**不填补**（revision2 明确禁止推断
     缺失/无效源值；不把未检测/低于检出限当作 0）；无法解析的文本 → `null` + 不确定说明。
   - **异常值**：对照规则中的物理/QC 上下限，**保留数值并打标**（`below_qc_min`/`above_qc_max`），
     不清洗掉、不擅自盖帽；仅在工单明确要求时按工单动作处理并逐行记录。
   - **重复记录**：按规则给定的真实主键（样品号/时间戳/受试者等），在规范化（去空白、修乱码、
     单位统一、规则要求的键规范化）之后分组；默认保留首条，被删行的原始内容与理由写入日志。
   - **格式与单位**：`Decimal` 精确解析与换算（不经过二进制浮点）；乱码仅在可往返验证时修复；
     单位因子/公式、原始值→新值逐条记录；未知或量纲不兼容的单位不猜，值置 `null` 并记不确定。
   - **质量报告**：在结果表落盘后，从最终行重新计算 `n_rows / n_present / n_missing /
     pct_missing / n_invalid / n_below_min / n_above_max / min / max` 及重复组统计，并断言
     "落盘表重算结果 == 报告"。
4. **逐格日志**：每个改动（表、行、列、原值、新值、操作、规则出处）与每个丢弃行都写入
   `change_record.json`；规则表落盘到 `evidence/rules.json`。
5. **结构化输出**：`result.json` = `case_id` + `output_contract` 全部字段（顶层，不丢不改名）+
   `status/sources/uncertainty/evidence_manifest`；部分结果会诚实写明限制。
6. **自检**：`verify.py` 做严格 JSON 解析（重载时拒绝 NaN/Infinity）、`case_id` 核对、
   `output_contract` 顶层字段核对、证据 sha256 核对，输出 `VERDICT: PASS/FAIL`。

**输入/输出**：输入为 case.json（+ task.md）中的表格、字典、规则/工单；输出为
`result.json`、清洗表、字段级质量报告、变更记录、原始快照与诊断证据、日志。

**适用条件 / 不适用**：
- 适用于带显式表结构 + 字典 + 规则/工单的表格数据清洗与 QC（JSON/CSV 表格）。
- 不做：统计建模/假设检验、出版级图表、实验设计、以及**对缺失/无效源值的推断填补**；
  也不做 PDF/OCR 抽取。未知单位、无法往返的乱码、损坏输入都会显式列为不确定并保留原始值。

## 好效果：可复现的对照（合成示例，非正式案例成绩）

仓库自带**合成示例**（`case_id: EXAMPLE-ONLY-toy-001`，`examples/example_case.json`，仅为
文档演示，不是任何正式案例的答案）。`scripts/run_example.py` 用同一份输入分别运行"朴素基线"
（去空白 + 整行精确去重 + 均值填补）与"本 Skill 流程"，输出在 `examples/demo_output/`：

| 指标（合成示例，8 行原始记录） | 朴素基线 | 本 Skill |
|---|---|---|
| 清洗后行数 | 8（近似重复未识别） | 7（按真实主键去重 1 行） |
| 缺失值处置 | 用均值填 3 格，掩盖缺失 | 3 格置 `null`，不填补，报告可核对 |
| 单位/编码 | 保留 `Âµg/mL`/`Î¼g/mL` 等乱码，不换算 | 规范化单位为 `mg/L`，逐格记录换算与因子 |
| 越界值 | 不检查 | 2 个值超 QC 上限，保留并打标 |
| 质量报告一致性 | 手写描述，与表对不上 | 由落盘表重算，断言一致（SELF-CHECK OK） |
| 变更可追溯 | 无 | 14 条逐格变更记录 |

复现命令（本地 Python 3.9.10 已实测通过）：

```bash
python3 scripts/dataclean.py                    # dataclean self-test OK
python3 scripts/run_example.py                  # final_rows=7, changes=14, missing=3, above_max=2
python3 scripts/verify.py --case examples/example_case.json \
        --result examples/demo_output/result.json --output-dir examples/demo_output   # VERDICT: PASS
```

**声明**：以上数字来自合成玩具示例，仅用于证明流水线可运行与基线差异，**不冒充**平台三个
固定案例的得分或质量增益；平台会用固定案例与白板自行对比基础 Agent 与加载本 Skill 的 Agent。

## 包内文件

- `SKILL.md` — Skill 入口与强制流程（含硬规则、五类处理表、边界、异常处理、接口）。
- `scripts/` — `dataclean.py`（库+自检）、`snapshot.py`、`inspect_case.py`、
  `quality_report.py`、`verify.py`、`run_example.py`（合成示例模板）。
- `docs/` — 规则语义与默认值（`FIELD_RULES.md`）、方法说明（`METHOD.md`）、
  核对清单（`CHECKLIST.md`）、示例说明（`example_case.md`）。
- `examples/` — 合成玩具案例、示例输出、基线对照（全部标注 EXAMPLE）。
- `environment/` — 依赖与运行要求（Python 标准库，无网络/模型）。
- `evidence/` — 作者侧静态证据（自检记录、示例校验结果）；真实案例的运行证据由执行时生成。
- `GITHUB_URL.txt` — 公开作品链接。
