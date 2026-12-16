# METHOD.md — 多步骤数据分析的方法学手册

本文档把 SKILL.md 的流程展开为可复核的步骤、公式与决策规则。所有公式都是纯标准库可实现
的，标注了 scipy 可选加速点；运行时以 `/input/case.json` 的 `output_contract` 为准。

## 1. 输入侦察（Inspect）

1. 读取 `/input/case.json` 全文，提取 `case_id`、`output_contract` 及其他字段。
   `output_contract` 可能是 dict（字段→说明）、list（字段名）或 string（逗号/分号分隔）；
   `scripts/inspect_case.py` 三种都兼容。
2. 读取 `/input/task.md`，把任务拆成必须完成的步骤与必须出现的输出文件。
3. 列出 `/input` 下所有文件：记录路径、大小、扩展名、行数、表头/字段、样例前几行。
   常见格式：
   - `csv`/`tsv`：stdlib `csv` 读取，自动嗅探分隔符（`,`、`;`、`\t`）；
   - `json`：json.load / JSON Lines；
   - `xlsx`：openpyxl 可选，缺失时记录 `uncertainty` 并跳过，不要崩溃；
   - `sqlite`：stdlib `sqlite3` 列出表名与行数；
   - 其他（pdf、txt、图片）：只记录元信息，分析请求若依赖它们则如实标注未处理。
4. 探测可选库（numpy、pandas、scipy、matplotlib、openpyxl、statsmodels），结果写入
   `inspect.json` 与 `result.uncertainty.missing_libraries`。

## 2. 清洗（Clean）与变更记录

按顺序执行，每一步都写入 `cleaning_log` 和 `changes`（规则、影响的计数、前/后行数）：

1. **空行/表头规范化**：去除完全空行；统一列名空白；重复列名加后缀（记录）。
2. **类型推断**：若一列中 ≥80% 的非空字符串可解析为有限数字，则视为数值列，其余视为
   类别/文本列；转换失败的单元格按缺失处理并计数，**不静默丢弃整行**。
3. **精确重复行**：只删除完全相同的整行（`set(rows)`/`csv` 元组比较），记录删除数量与
   所在表；不做近重复模糊删除。
4. **缺失值**：统计每列缺失数（空串、`NA`、`NaN`、`null`、`None`、`N/A` 视为缺失）。
   缺失值保留在数据中；分析时各统计量报告其有效 n。默认按可用值计算（pairwise
   complete），并在报告中说明；若任务要求插补，必须写明方法与假设。
5. **离群值**：用 1.5×IQR 与 3×IQR 规则标记（不自动删除）：
   - Q1 = 第 25 百分位（线性插值），Q3 = 第 75 百分位，IQR = Q3 − Q1；
   - 轻度离群：[Q1 − 1.5·IQR, Q3 + 1.5·IQR] 之外；极端离群：[Q1 − 3·IQR, Q3 + 3·IQR] 之外。
   离群值默认保留，报告时给出敏感性（含/不含离群值的结果差异）如果有第二组成对结果。
6. **标准化/变换**：仅当任务明确要求（如 log 变换、z-score）才做，并记录公式。

清洗后的表写入 `/app/output/data/cleaned_<name>.csv`（或 .tsv），便于复核。

## 3. 描述统计

对每个数值列报告：n（有效值）、missing、mean、sd（样本标准差，分母 n−1）、median、
Q1、Q3、IQR、min、max、outliers_1.5iqr、outliers_3iqr。
对类别列报告：n_categories 与前 10 个频数。也可计算偏度、峰度（若需要）。

## 4. 推断统计（决策规则）

### 4.1 两组比较（独立样本）
- 选 Welch t 检验（不假设方差齐性）为默认；同时可报告 Student t 的方差齐性检查
  （Levene / F 方差比 >4 提示方差不齐，优先 Welch）。
- 统计量：t = (x̄1 − x̄2) / √(s1²/n1 + s2²/n2)；
  Welch–Satterthwaite 自由度
  ν = (s1²/n1 + s2²/n2)² / [ (s1²/n1)²/(n1−1) + (s2²/n2)²/(n2−1) ]。
- 效应量：Hedges g = (x̄1 − x̄2) / s_pooled × J，J = 1 − 3/(4(n1+n2)−9)；
- 95% CI：均值差 ± t_{0.975,ν}·SE。
- 若某组 n<2 或有效样本不足，标注 `not computed` 并说明原因。

### 4.2 多组比较（≥3 组独立样本）
- 单因素 ANOVA：F = MSB/MSW，df1 = k−1，df2 = N−k；效应量 η² = SSB/SST，
  偏 η²；p = P(F_{df1,df2} ≥ F)。
- 方差齐性检查（Levene/Bartlett 若可用）；不齐时优先 Welch ANOVA 或 Kruskal-Wallis。
- 事后检验：仅当总体检验提示差异时，做 Holm 校正的两两 Welch t 检验，报告原始与
  校正后 p。
- 非参数替代：Kruskal-Wallis（多组）+ Dunn 事后（或 Mann-Whitney + Holm）。

### 4.3 配对/重复测量
- 检查数据结构：同一对象的多行用 ID 列区分；若任务按重复测量处理，用配对 t（差值
  d = x_after − x_before，报告均值差与 CI）或 Wilcoxon 符号秩检验；不可当作独立样本。

### 4.4 正态性
- 小样本（n<50）可用 Shapiro-Wilk（scipy），大样本用偏度/峰度或 D'Agostino K²；
  图形检查（QQ 图/直方图）作为辅助。正态性不满足时优先非参数检验或稳健方法，
  并在报告中注明。若 scipy 不可用，可用纯标准库实现 D'Agostino-Pearson（见
  `docs/DOMAIN_RULES.md`），或如实说明正态性检查未做。

### 4.5 关联
- 连续×连续：Pearson r（线性、敏感于离群）与 Spearman ρ（单调、稳健）；
  r = Σ(xi−x̄)(yi−ȳ) / √(Σ(xi−x̄)²·Σ(yi−ȳ)²)；Fisher z 变换给出 95% CI：
  z = atanh(r)，SE = 1/√(n−3)，CI = tanh(z ± 1.96·SE)。报告 n 与 p。
- 类别×类别：卡方检验（期望频数 <5 时用 Fisher 精确检验）；效应量 Cramér's V = √(χ²/(n·(min(r,c)−1)))。
- 相关不代表因果；时间序列相关注意自相关与趋势。

### 4.6 回归（OLS）
- 单变量/多变量最小二乘：β = (XᵀX)⁻¹Xᵀy；报告斜率、截距、SE、t、p、R²、调整 R²
  （可用纯标准库或 numpy；statsmodels 可选）。
- 检查残差：正态性（简化检查）、异方差（残差与拟合值相关）；若样本量小或共线性
  （VIF>10）要说明。不推断超出数据范围的预测。

### 4.7 多重比较与 p 值精度
- 同时做多个假设检验时，用 Holm-Bonferroni（首选，控制 FWER）或 Benjamini-Hochberg
  （FDR）校正，报告原始与校正 p。
- p 值保留为数值（<1e-4 用科学计数法），不要写成 0；不显著写"未检测到显著差异
  （样本量 n=…）"，不写"无差异/证明了"。

## 5. 图表与报告

- 图表：优先 matplotlib 输出 SVG/PNG（≥300 dpi 概念，矢量优先），设置公平的展示范围、
  坐标轴与单位；缺失库时输出标准库 SVG 降级图（`figure.svg`）并在 `uncertainty` 注明
  "matplotlib unavailable: figure rendered as a simple stdlib SVG fallback"。
- 每个图记录其来源数据与所表达内容，并放入 `result["figures"]`（路径列表或含 path/title 的对象列表，以契约要求为准）。
- `report.md` 必须包含：数据来源与验证、清洗决策、统计结果（方法、n、统计量、p、
  效应量、CI）、图表说明、局限与缺失库、可复现的脚本命令。

## 6. 可追溯性与结果契约

- 每一步通过 `provenance` 记录：步骤名、状态、输入、输出、备注；写入 `provenance.json/.md`。
- `result.json` 顶层必须含 `case_id` 与 `output_contract` 的每个字段；额外字段允许。
- `status`：全部必需字段已填且校验通过 → `ok`；存在缺失/降级但已有真实产出 → `partial`；
  无法产出任何有意义结果 → `failed`。
- `uncertainty` 包含：缺失的库、做的假设、不可读的输入、样本量限制。
- `changes` 按顺序记录每一次变换与影响计数。

## 7. 验证

运行 `scripts/verify_result.py`，确保：
- JSON 可解析且无 NaN/Inf；
- `case_id` 与输入一致；
- 契约字段顶层存在且非空；
- `status` 合法；`sources`/`uncertainty`/`changes` 存在；
- 引用的输出文件存在；
- 发现问题则修复或如实写入 `partial` 原因。
