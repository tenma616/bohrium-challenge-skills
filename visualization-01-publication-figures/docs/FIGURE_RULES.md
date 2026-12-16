# FIGURE_RULES — 字段级规则（图型 / 轴 / 颜色 / 标注 / 导出 / 图注）

下表每一条对应一个可检查的“字段—规则”，优先于自由发挥；若 task.md 与本文冲突，以 task.md 为准，
并在 `figure_spec.json.decisions` 中记录。

## A. 图型（chart_type）

| 编号 | 条件 | 规则 |
|---|---|---|
| C1 | 目的是比较 2+ 组均值且每组 n<30 | 点图 + 均值 ± CI 并叠加原始点；禁止只画均值柱 |
| C2 | 目的是比较 2+ 组（任意 n） | 可用柱状图但必须叠加原始点或说明用误差条；误差条需定义 |
| C3 | 分布展示 n>30 | 直方图/密度/箱线/小提琴；标注 n |
| C4 | 分布展示 n≤30 | 条带/抖动散点图；箱线优先叠点 |
| C5 | 时间序列 | 折线 + 点标记；禁止并列柱 |
| C6 | 配对观测 | 坡度图或配对点图；禁止独立柱比较 |
| C7 | 两连续变量关系 | 散点 + 拟合线；报告 r 或 ρ、n、p（若可得） |
| C8 | 构成比 | 堆叠柱/点图；饼图仅当类别 ≤4 且无 3D |
| C9 | 类别数 >12 或系列 >4 | 分面/小多图或排序点图；禁止挤在一个面板 |
| C10 | 数据是矩阵 | 单色顺序色阶热图 + 色标 + 单位 |
| C11 | 回归/标定 | 散点 + 回归线 + 置信带 + 方程/R² |

## B. 坐标轴（x_label / y_label / y_unit / scale）

| 编号 | 规则 |
|---|---|
| A1 | x_label、y_label 非空；标签格式 `量 (单位)`；无量纲写 `dimensionless` 或 `a.u.` |
| A2 | 数值轴刻度 4–8 个、易读；线性轴等距 |
| A3 | 柱状/面积图 y 轴必须从 0 开始 |
| A4 | 点图/箱线图可截断 y 轴，但 caption 必须写范围；不得夸大到误导 |
| A5 | 对数轴：刻度标 1、10、100 或 10⁰、10¹、10²；轴标签注明 `log10(...)`；不得线性标签配对数轴 |
| A6 | 同组比较的多个面板使用相同坐标范围（除非明确说明） |
| A7 | 时间轴日期格式统一，刻度间隔有意义（年/季/月） |

## C. 颜色与编码（palette / encoding）

| 编号 | 规则 |
|---|---|
| L1 | 分类颜色用 Okabe-Ito 顺序；同一类别跨图颜色一致 |
| L2 | 禁止红-绿唯一编码；加形状/线型/明度冗余 |
| L3 | 定量比较用位置（柱高/点）；不用面积/角度（饼图除外） |
| L4 | 连续色阶单调明度（viridis 类）；发散色阶以 0 居中；禁止 jet/rainbow |
| L5 | 系列 ≤8；超过则分面或归并“其他”（附计数） |
| L6 | 灰度可区分：相邻系列明度差明显，L2 保证不依赖颜色 |

## D. 误差线、统计与显著性（statistics / error_bar_definition）

| 编号 | 规则 |
|---|---|
| E1 | 只要画了误差条，`error_bar_definition` 必须明确 SD / SEM / 95% CI / IQR（四分位须用箱线） |
| E2 | 图中误差条与 `statistics` 数值一致；caption 重复定义 |
| E3 | 每组 n 写入 `n_per_group` 与 caption；缺失值剔除后的 n 也如此 |
| E4 | 显著性标记 * / ** / ns 必须给出检验方法、p 阈值、是否有校正（Holm/BH）；未检验不得标星 |
| E5 | 小样本（每组 n<5）不做显著性检验，只报告描述与区间，caption 说明 |
| E6 | 多个 p 值比较必须校正；报告校正方法 |
| E7 | 不编造 p 值或相关 r；缺 scipy 时计算描述统计 + 效应量并标注“p unavailable” |

## E. 导出（export）

| 编号 | 规则 |
|---|---|
| X1 | 按 task.md 的要求（格式、宽、DPI、字体）；未指定用 generic_single 85 mm/300 dpi |
| X2 | 线图/示意图优先矢量（SVG/PDF）；热图等连续数据可用高 DPI PNG |
| X3 | 有效分辨率：width_px ≥ width_mm/25.4 × dpi（±1 px 容差） |
| X4 | PDF/PS 字体嵌入（fonttype=42）；SVG 文本保留为 `<text>`（fonttype=none） |
| X5 | 字号在最终打印尺寸下 5–7 pt（单栏）或 8–10 pt（IEEE/报告）；所有文字 ≥5 pt |
| X6 | 中文图件使用 CJK 字体；无可用 CJK 字体时改英文标签并在 warnings 记录 |
| X7 | 文件命名清晰（fig1.png / fig1.svg），写入 /app/output，不在文件名中夹杂临时后缀 |

## F. 图注与规格（caption / figure_spec）

| 编号 | 规则 |
|---|---|
| T1 | caption 自包含：面板、内容、误差条、n、检验+校正+p、图例/颜色含义、单位/比例尺、数据来源与脚本 |
| T2 | `figure_spec.json` 含 chart_type、title、x_label、y_label、caption、error_bar_definition（如适用）、n_per_group、export、decisions |
| T3 | 每个图文件在 `result.json.figures[]` 有记录（file、caption、spec、script、renderer） |
| T4 | 图注不出现占位词（Chart/Title/Figure X）；不出现未定义缩写 |
| T5 | 说明作者使用的数据文件与生成脚本，使图可复算 |

## G. 结果与诚实性（result.json）

| 编号 | 规则 |
|---|---|
| R1 | `case_id` 与原 case.json 一致（类型保持原样） |
| R2 | `output_contract` 全部字段位于 result.json 顶层，名字与类型按契约；不嵌套、不改名 |
| R3 | `status` ∈ ok/partial/failed，`uncertainty`/`warnings`/`changes` 为列表，`sources` 列出实际读取的文件 |
| R4 | 任何降级（无 matplotlib、无 PIL、无 CJK 字体、无 scipy）必须在 warnings/provenance 中写明 |
| R5 | 运行异常→仍有 result.json（partial）；脚本退出码 0；不伪造输出 |
| R6 | 不以“示例/demo”冒充正式结果；本地合成 demo 在 result.json 中标 demo |

## H. 自查清单映射（与 CHECKLIST.md 一致）

- C1–C11 → §2 图型选择
- A1–A7 → §3 轴检查
- L1–L6 → §4 颜色与编码
- E1–E7 → §5 统计与标注
- X1–X7 → §6 导出检查
- T1–T5 → §7 图注
- R1–R6 → §8 结果文件
