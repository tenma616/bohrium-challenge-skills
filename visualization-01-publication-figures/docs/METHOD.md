# METHOD — 从数据表到出版级图件

本文档给出本 Skill 使用的完整方法学、公式与决策表。SKILL.md 是执行手册，这里是被引用的参考。

## 1. 流程总览

```
case.json + 数据文件
  → inspect_case.py（清单、模块探测、output_contract 解析）
  → 数据画像（类型/缺失/重复/范围/类别/单位）
  → 清洗规则（每条规则可复现，记录前后行数）
  → 统计汇总（按图所需的 n/mean/SD/SEM/CI 或 median/IQR 或计数）
  → 图型与编码决策（规则表 + recommend_chart）
  → 渲染（matplotlib 出版级 / 纯 stdlib SVG 降级）
  → 导出（尺寸、DPI、字体、矢量/栅格）
  → figure_spec.json（图注、轴、误差线含义、n、统计检验）
  → figure_qa.py（机器检查）
  → result.json（case_id + output_contract 全部键 + 证据/不确定/变更）
```

## 2. 数据画像与清洗

对每张表统计：

- 行数 `n_rows`、列数 `n_cols`、每列非空数、缺失数与缺失率 = missing / n_rows。
- 数值列：min、q1、median、q3、max、mean、SD（样本）、IQR = q3 − q1。
- 类别列：唯一值个数、出现频次前 10、异常空白/大小写变体（strip 后 casefold 计数变化）。
- 重复：全行完全重复数、按 ID 列重复数（若给出 ID）。
- 类型：可解析为数值的比例；数值列中混入非数值字符串的样本。
- 日期/时间：解析失败数、范围。

**清洗规则（缺省策略，若 task.md 另有规定以 task.md 为准）**

| 情形 | 默认处理 | 必须记录 |
|---|---|---|
| 关键列缺失 | 删除该行（listwise） | n_dropped、原因列 |
| 非关键列缺失 | 保留行，该列按缺失处理 | n_missing |
| 完全重复行 | 删除重复，保留首次出现 | n_duplicates_dropped |
| ID 重复 | 不删；标记并报告冲突数和示例 | 冲突 ID 列表（截断） |
| 异常值 | 不删除；按规则标记（IQR×3 / z>3） | 标记行索引与数值 |
| 类别变体 | strip+casefold 归一，保留映射表 | old→new 映射 |
| 单位不一致 | 若数据字典给定换算，换算并记录 | 换算系数与涉及行数 |

清洗后数据另存为 CSV（UTF-8，无 BOM，必要时 `examples/` 外置），原文件只读不修改。

## 3. 统计口径与公式

**描述统计**（样本标准差，分母 n−1）：

- mean = Σx / n
- variance = Σ(x − mean)² / (n − 1)
- SD = √variance
- SEM = SD / √n
- 95% CI (t) = mean ± t_{0.975, n−1} · SEM；n ≥ 30 时 t ≈ 1.96；小样本用 t 分位数表：

| df | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 15 | 20 | 30 | ∞ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| t₀.₉₇₅ | 12.71 | 4.30 | 3.18 | 2.78 | 2.57 | 2.45 | 2.36 | 2.31 | 2.26 | 2.23 | 2.13 | 2.09 | 2.04 | 1.96 |

- median：排序后中间值；IQR = q3 − q1（四分位法：n+1 线性插值位置）。
- 偏度（样本）：g₁ = [n/((n−1)(n−2))] Σ((x−mean)/SD)³；|g₁| > 1 视为明显偏态。
- 变异系数 CV = SD / |mean|（仅在均值远离 0 时用于比较离散度）。

**推断统计（可选，需要 scipy；缺 scipy 时按公式手算或标注不可用）**

- 正态性：Shapiro–Wilk（n ≤ 5000）；p < 0.05 提示偏离正态。也看 QQ 图与偏度/峰度。
- 两组独立：Welch t = (x̄₁ − x̄₂) / √(s₁²/n₁ + s₂²/n₂)，df 由 Welch–Satterthwaite 公式：
  df = (s₁²/n₁ + s₂²/n₂)² / [(s₁²/n₁)²/(n₁−1) + (s₂²/n₂)²/(n₂−1)]。
  方差不齐或偏态 → Mann–Whitney U（报告 U、p、秩双列相关 r = 1 − 2U/(n₁n₂) 的绝对值）。
- 配对两组：d = x − y 的均值差；paired t = d̄ / (s_d/√n)；非正态 → Wilcoxon 符号秩。
- 多组：单因素方差分析 ANOVA，F = (SSB/(k−1)) / (SSW/(N−k))；事后 Tukey HSD；方差不齐 → Welch ANOVA / Kruskal–Wallis + Dunn（BH 校正）。
- 相关：Pearson r = Σ(x−x̄)(y−ȳ) / √(Σ(x−x̄)² Σ(y−ȳ)²)；Spearman ρ 为秩的 Pearson。报告 r、n、p，散点图上绘拟合线并注明是否线性。
- 回归：y = β₀ + β₁x，R² = 1 − SS_res/SS_tot，报告斜率、截距、R²、n；外推需谨慎。
- 分类：2×2 或 R×C 列联表 χ² = Σ (O−E)²/E，E = row_total·col_total/N；期望频数 < 5 的格子多时用 Fisher 精确检验（2×2）。
- 效应量：Cohen's d = (x̄₁ − x̄₂)/s_pooled，s_pooled = √((n₁−1)s₁² + (n₂−1)s₂²)/(n₁+n₂−2)；η² = SSB/SS_tot（ANOVA）；r（相关/秩双列）。
- 多重比较：测试数 m > 1 时必须校正。Holm：p 排序后 p_(i)·(m−i+1)，逐步取累计最大并截断于 1；Benjamini–Hochberg：p_(i)·m/i，从大到小取累计最小。
- 功率/样本量：小样本（每组 n < 5）时不做显著性结论，只报告描述统计与不确定区间，并在 caption 中说明。

**重要**：图上画的每个误差条必须能追溯到上面某个定义。常见错误是 caption 写 SD 但代码算了 SEM；本 Skill 要求 `figure_spec.json.error_bar_definition` 与代码一致，并在 `statistics` 中保存实际数值。

## 4. 图型选择决策表

| 数据形态 / 目的 | 推荐图型 | 注意事项 |
|---|---|---|
| 单变量分布，n>30 | 直方图 + 核密度或箱线/小提琴 | 分箱数 ≈ √n（Sturges 也可）；标注 n |
| 单变量分布，n≤30 | 抖动散点/条带图；箱线叠点 | 不隐藏原始点 |
| 两组或多组均值比较 | 点图 + 均值 ± 95%CI（或 SD/SEM） | 同时叠原始点；说明误差条类型 |
| 多组分布比较 | 箱线图或小提琴图（叠加抖动点） | 盒=Q1-Q3，须=中位，须=1.5IQR 以内极值 |
| 配对数据 | 坡度图或配对点图 | 不要用独立柱状图 |
| 变量相关 | 散点图 + 拟合线（带置信带）+ r/ρ | n 小不要给过度拟合线 |
| 时间趋势 | 折线 + 标记点 + 误差带 | 横轴等距时间；缺失时间点不插值除非说明 |
| 构成（占比） | 堆叠柱/点图；饼图仅 ≤4 类 | 不建议 3D 饼图、不建议环形图堆叠超过 2 层 |
| 多类别 (>12 或 >4 系列) | 分面/小多图，或排序点图 | 避免颜色超过 8 种 |
| 矩阵/网格数据 | 热图（单色调顺序色阶） | 色盲安全；标注色标与单位 |
| 多变量聚类 | 降维散点（PCA）或相关热图 | 标注解释方差或方法 |

`viz_helpers.recommend_chart(data_kind, purpose, n_categories, n_rows, n_groups)` 实现上述规则并返回
`{"chart": ..., "reason": ...}`；Agent 应把返回值和覆盖理由写入 `figure_spec.json.decisions`。

## 5. 视觉编码规则

- **色觉障碍友好**：分类色使用 Okabe–Ito（`#0072B2` 蓝、`#D55E00` 朱红、`#009E73` 绿、`#E69F00` 橙、
  `#CC79A7` 紫红、`#56B4E9` 天蓝、`#F0E442` 黄、`#000000` 黑）。不要红绿配对作为唯一区分；加上
  形状（○△□）或线型（实/虚/点）作为冗余编码。灰度打印下各系列明度应可区分（蓝、朱红、绿、黑
  的灰度值差异明显）。
- **定量编码用位置**：比较大小用柱高/点位置，不用面积或角度（饼图例外，且仅少量类别）。
- **顺序数据**：单一色相、明度单调渐变（如 viridis 类），不要彩虹/jet；发散数据用对称双向色阶并
  居中于 0。
- **轴**：柱状图/面积图必须从 0 开始；点图/箱线图可截断但图注中写明范围；对数轴标 `10^k` 或
  `0.1, 1, 10, 100`，不要对数刻度配线性标签；同组比较共享坐标范围。
- **文字**：轴标签 = 物理量 + (单位)，如 `Body mass (kg)`；刻度 5–7 个；字体 ≥ 5 pt（单栏 6–7 pt），
  字族统一；中文用 CJK 字体（Noto Sans CJK SC / SimHei / Microsoft YaHei / WenQuanYi Zen Hei），
  无中文字体时改用英文并记录限制。
- **图例**：直接标注优先于图例（系列少时）；图例外置或置空位不遮数据；顺序与图中一致。
- **多面板**：面板字母 A、B、C… 左上角加粗；同页面板尺寸/字体/色标一致。

## 6. 导出规格

`viz_helpers.EXPORT_PRESETS`：

| 预设 | 宽 (mm) | DPI | 字号 | 备注 |
|---|---|---|---|---|
| nature_single | 89 | 600 | 5–7 | 单栏；线图矢量优先 |
| nature_double | 183 | 600 | 5–7 | 双栏 |
| science_single | 55 | 600 | 6–8 | 三栏宽 55 mm |
| ieee_single | 88.9 | 300 | 8–10 | IEEE 模板 |
| generic_single | 85 | 300 | 7–9 | 通用单栏（缺省） |
| generic_double | 170 | 300 | 7–9 | 通用双栏 |
| slide / report | 254×142.9 | 150 | 12–16 | 演示 |

- 有效分辨率：`dpi_needed = width_px / (width_mm / 25.4)`；单栏 89 mm、300 dpi 要求至少 1051 px 宽。
- 矢量导出优先用于线图（SVG/PDF）；栅格（PNG/TIFF）用于热图/显微图；格式按 task.md 要求。
- PDF 需 `pdf.fonttype=42`、`ps.fonttype=42`（TrueType 嵌入，非 Type 3）；SVG 用
  `svg.fonttype="none"` 保留文本为 `<text>`，便于编辑与检查。
- 边距紧凑（`bbox_inches="tight"`，`pad_inches` 0.02–0.05 in），最终尺寸以目标宽为准。

## 7. figure_spec.json 与图注

每张图对应一个 `figure_spec.json`：

```json
{
  "figure_file": "fig1.png",
  "svg_file": "fig1.svg",
  "chart_type": "dot_plot_with_ci",
  "title": "Expression by treatment group",
  "x_label": "Treatment", "y_label": "Expression (a.u.)",
  "y_unit": "a.u.",
  "caption": "Figure 1. ... Mean ± 95% CI (n = ...). Groups compared by Welch t-test, p = ...; ...",
  "error_bar_definition": "95% CI (t-based, n-1 df)",
  "n_per_group": {"Control": 20, "Drug": 20},
  "statistics": {...},
  "palette": "Okabe-Ito",
  "export": {"width_mm": 89, "dpi": 300, "font_pt": 7, "formats": ["png", "svg"]},
  "decisions": [{"step": "chart", "choice": "dot_plot", "reason": "compare 2 groups, n<30"}]
}
```

图注自包含规则：读者只读图 + 图注就能理解（含 n、误差条含义、检验方法、校正、显著性标记、单位、
比例尺/对数说明、数据来源与生成脚本）。

## 8. QA 准则

`figure_qa.py` 检查项：

- 文件存在且非空（字节 > 0）；
- PNG/JPEG：若 PIL 可用 → 尺寸、色彩模式（RGB/RGBA）、DPI（PNG pHYs 元数据，需 ≥ 目标或按规格）、
  像素方差（非空白）；无 PIL → 记录跳过；
- SVG：`viewBox`/`width`/`height`、`<text>` 数量、`font-family`、占位符（"Chart"/"Title"）；
- PDF：`%PDF-` 头、页对象、字体嵌入标记（`/FontFile`/`/Ordering` 等）；
- figure_spec：caption/y_label/x_label/chart_type 非空、error_bar_definition 若存在误差条则必填、
  n_per_group 存在；
- 源数据一致性（人工/脚本）：图上数值 == statistics 表中的值。

退出码：默认永远 0（写 QA JSON）；`--strict` 时失败返回 2。

## 9. 纯 stdlib SVG 降级

matplotlib 不可用时 `viz_helpers.svg_bar_chart` 生成简单柱状图 SVG（mm 单位 viewBox、坐标轴、刻度、
标签、Okabe-Ito 配色）。复杂图（散点/箱线/分面）可用同样思路扩展：计算绘图区矩形，把数据映射到
像素/毫米坐标，输出 `<circle>`/`<line>`/`<rect>` + `<text>`。始终以 `result.json.provenance` 记录
实际使用的 renderer，不冒称 matplotlib。
