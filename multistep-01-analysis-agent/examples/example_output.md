# 示例输出说明（Example output — 示例，非官方结果）

本目录中的 `example_case.json`、`example_data.csv`、`example_task.md` 与
`demo_output/` 均来自 `scripts/demo_multistep.py` 生成的**合成示例数据**，仅用于
展示该 Skill 的输入形态与输出结构。**不是**隐藏固定案例的答案，也不代表官方评分结果。

## 输出文件清单（`demo_output/`）
| 文件 | 说明 |
|---|---|
| `result.json` | 最终契约结果：顶层含 `case_id` + 全部 `output_contract` 字段 + `status/sources/uncertainty/changes/findings/figures/analysis` |
| `report.md` | 人类可读分析报告（清洗、描述统计、相关、图、局限） |
| `inspect.json` | 输入侦察结果（case.json 元信息、文件、表结构、缺失库） |
| `provenance.md` | 步骤级溯源的可读版本（`provenance.json` 不在示例中，格式同见脚本） |
| `verify_report.json` / `verify.json` | 契约验证结果 |
| `figure.svg` | 标准库降级 SVG 图（无 matplotlib 时生成） |
| `data/cleaned_demo_data.csv` | 清洗后数据（13→12 行，去除 1 个精确重复行） |

## 复现命令（示例，在本地 work 目录）
```bash
python /skills/weekly-skill/scripts/inspect_case.py \
  --input-dir /input --case /input/case.json --out /app/output/inspect.json
python /skills/weekly-skill/scripts/pipeline.py \
  --input-dir /input --case /input/case.json --output-dir /app/output
python /skills/weekly-skill/scripts/verify_result.py \
  --result /app/output/result.json --case /input/case.json \
  --output-dir /app/output --out /app/output/verify_report.json
```

## 官方运行时（真实案例）注意
- 以上路径是运行时约定：`/input/case.json`、`/input/task.md`、`/app/work`、`/app/output`。
- 真实案例的 `output_contract` 字段可能与本示例不同；脚本会自动读取并映射，但
  Agent 必须按 `docs/METHOD.md` 与 `docs/CHECKLIST.md` 补充任务要求的分析。
- 若示例数据与隐藏数据形态不同，应以隐藏输入为准，不要复用示例结论。
