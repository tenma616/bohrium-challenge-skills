# 好任务（为什么这是好任务）

「多步骤数据分析 Agent」要求智能体从一个 `case.json` 出发，自行侦察输入（表格/数据文件
形态未知、字段未知、任务描述未知），自主规划并执行清洗 → 描述统计 → 推断/建模 → 图表 →
报告 → 结果契约的完整多步骤链路，同时把每一步的数据来源、变更、假设、降级与不确定
性留下来。它考的是真实科研数据分析的核心能力：不假设数据、先看契约再动手、每一步
可追溯、依赖缺失时仍交付诚实的部分结果，而不是"跑一个统计脚本"。

# 好作品（本 Skill 做了什么）

- **领域化操作手册**：SKILL.md 给出 10 条硬规则、6 个阶段的工作流、每阶段的决策点与
  验收闸门、结果 schema 与诚实降级规则；配套 `docs/METHOD.md`（公式与检验选择决策
  规则）、`docs/DOMAIN_RULES.md`（适用边界与常见误用）、`docs/CHECKLIST.md`（提交前
  逐项核对）与 `docs/example_case.md`（带标注的示例走查）。
- **真实可运行的纯标准库引擎**（`scripts/`）：
  - `inspect_case.py`：只读侦察——解析 `case.json`（兼容 dict/list/string 三种
    `output_contract` 形态）、列出 `/input` 文件、嗅探 CSV/TSV 分隔符与表头、识别
    JSON/SQLite/XLSX、探测可选库；输出 `inspect.json`。
  - `pipeline.py`：端到端编排——发现数据表、清洗（去精确重复行、缺失值统计、数值
    类型推断、IQR 离群标记）、描述统计、Pearson/Spearman 相关、分组比较
    （Welch t / ANOVA，scipy 可用时优先，否则纯标准库 t 分布或如实降级）、SVG 图
    （matplotlib 可用时矢量图，否则标准库降级图）、`report.md`、`result.json`
    （顶层含 `case_id` + 契约全部字段 + status/sources/uncertainty/changes/findings/
    figures/analysis）、`verify.json`。任何步骤异常都被捕获记入 errors 并通过 status
    如实反映，不因依赖缺失崩溃。
  - `provenance.py`：步骤级溯源记录器，写 `provenance.json` 与可读的 `provenance.md`，
    也可作为 CLI 供其他脚本记录。
  - `verify_result.py`：结果契约验证器——检查 JSON 合法、`case_id` 一致、契约字段
    顶层齐全且非空、status 合法、sources/uncertainty/changes 存在、引用文件存在；
    输出 `{ok, problems, warnings}` 与 `verify_report.json`。
  - `demo_multistep.py`：带合成数据的本地端到端自测（可重复运行）。

# 好效果（预期收益与本地验证，不编造分数）

- 预期收益：把"跑出几个数字"提升为"可审计、可复核、契约完整的多步骤分析交付"：
  每个结论能追到步骤与数据，依赖缺失时有真实降级产物而非 traceback，输出字段严格
  对齐隐藏契约字段，最终 result.json 通过自动验证器的结构核对。
- 本地验证（2026-12-16，Windows，Python 3.12，无 scipy/matplotlib/statsmodels）：
  运行 `demo_multistep.py` 在 13 行合成数据（1 个精确重复行、1 个缺失值、1 个离群点）
  上走通全链路：`inspect_case.py` 返回 0 并识别 2 张表；`pipeline.py` 返回 0，
  `status=ok, errors=0`，输出 `result.json`、`report.md`、`figure.svg`、清洗后数据、
  `provenance.md` 等；`verify_result.py` 返回 `{"ok": true, "problems": [], "warnings": []}`；
  provenance 共 25 条事件。详见 `evidence/authoring_evidence.md`。
- 明确未做：没有在三个隐藏固定案例上运行（由平台评估），不编造任何基准分数或金标；
  本机缺少 scipy/matplotlib/statsmodels，因此 Welch p 值/回归/正态性检验等仅在有
  scipy 的运行时可用（降级路径已测试：缺失库被如实记入 uncertainty，不崩溃）；本地
  未与 scipy 数值做逐项对比（本机无 scipy）。
