# 好任务（为什么这是好任务）

「统计分析与结果解读」要求智能体在固定数据、字段、单位与真实数据细节下完成完整链路：
先读懂输入与输出契约，再做数据质量审计，选择正确检验，给出效应量与置信区间，修正多重
比较，并把结果写成可追溯的 `result.json`。它考的不是背公式，而是：会不会先验证数据、
会不会在缺失/重复/离群/非正态/方差不齐时做出有依据的决策、会不会把"显著"翻译成有边界
的结论、会不会每个数字都能追到数据行与代码。这些正是科研数据分析的真实工作。

# 好作品（本 Skill 做了什么）

- **领域化的操作手册**：SKILL.md 给出硬规则、7 个必做步骤、检验选择决策树、公式与
  阈值、质量闸门与常见失败表；不是"请写一个统计脚本"的空泛提示。
- **真实可运行、纯标准库的引擎**：`scripts/stats_calc.py` 实现描述统计、IQR/MAD
  离群检测、D'Agostino K² 正态性（有 scipy 时自动用 Shapiro-Wilk）、Welch/Student/
  配对 t、单因素 ANOVA + Holm 事后 Welch、Mann-Whitney/Wilcoxon/Kruskal-Wallis、
  Pearson/Spearman（Fisher-z CI）、OLS（SE/t/p/CI/R²/调整 R²）、卡方 + Fisher 精确、
  Wilson 区间、Bonferroni/Holm/BH，全部输出 JSON 安全数值并附带 43 项数值自检。
- **先侦察再分析**：`inspect_case.py` 只读地探测 `case.json` 的 `output_contract`
  字段（兼容 dict/list/string 多种形态）、输入文件类型（SQLite schema+行数、CSV/TSV/
  JSON/XLSX 表头与样例），避免对隐藏数据做任何假设。
- **契约自检**：`verify_result.py` 校验严格 JSON、`case_id`、契约字段顶层完整、引用
  路径存在与诚实字段，`VERDICT: PASS/FAIL` 明确。
- **可信度与可核验**：`result.json` 的 schema 要求 `status/sources/uncertainty/
  change_records`，每个检验需汇报检验名、n/df、统计量、p、效应量/CI、假设检查结果；
  禁止把 p 舍入成 0、禁止静默填补或删除、禁止把"不显著"写成"无差异"。
- **依赖缺失优雅降级**：全部脚本为 Python 3.8+ 标准库，numpy/scipy/pandas 仅作可选加
  速；上游异常必须被捕获并在 result.json 中如实记录，不让 traceback 成为唯一产出。

# 好效果（预期收益与本地验证，不编造分数）

- 预期收益：把"能跑出数字"提升为"能交付可审计、可复核、契约完整的统计解读"：先读
  `case.json` 与 task.md、先做质量审计再选检验、报告效应量与 CI、处理多重比较、对缺
  失/离群/非正态/方差不齐给出规则化决策，恰好覆盖题面 7 个场景与评分维度
  （完成度/正确性/完整性/可核验性、可靠体验）。
- 本地验证（2026-12-16，Windows，Python 3.12，无 scipy/matplotlib）：`stats_calc.py
  selftest` → `OK (43 checks)`；`demo_stats.py` 在 30 行合成数据上输出 ANOVA
  F=43.155（df=2,27，p<1e-6，η²=0.762）、Welch A vs B t=-3.446、p≈0.0029、d=-1.54；
  `verify_result.py` → `PASS, missing_contract_fields=[]`；`inspect_case.py` 正确提取
  示例契约全部 10 个字段并识别输入文件。详见 `evidence/authoring_evidence.md`。
- 明确未做：没有在三个隐藏固定案例上运行（平台提交后由官方评估），没有编造任何基准
  分数或金标；数值实现与 scipy 的对比未在本机做（本机缺 scipy），但内置自检覆盖了
  正则化不完全 Beta/Gamma、t/F/χ² 分位数与常见检验的已知解析值。
