# SUBMISSION — 科研数据可视化（Publication Figure Workflow）

作品目录：GitHub `visualization-01-publication-figures`（链接见 `GITHUB_URL.txt`）。
本包是 Skill 本体 + 说明 + 可运行脚本 + 示例资源；未包含正式测例答案或任何平台评测分数。

## 好任务

这道题解决的是科研制图里最常见、最费返工的断裂：数据口径、统计口径、图型选择、编码、标注和导出
分散在多次手工操作里，任何一环走偏，图看起来仍然"漂亮"，结论却已失真。现有 Agent 的典型失败是
图型与数据不匹配（时间序列画并列柱、小样本只画均值柱）、坐标轴处理不当（截断基线、对数刻度不标）、
编码不可读（红绿对比、类别堆叠）、标注缺失（无单位、误差线不写 SD/SEM/CI）、导出不合规（DPI 不足、
字体未嵌入、中文乱码）、过程不可复核。

把"从原始表到可投稿图件"的全链条固定为一个可被 Agent 调用的 Skill，并以可复跑脚本、图注规格
`figure_spec.json` 和 `result.json` 作为硬交付，能让同一数据在相同口径下产出可逐元素核对、可复算的图。
它值得做：这是高频率、可检查、能被"图上的每个数值是否等于源数据"直接验证的任务。

## 好作品

作品是一个名为 `publication-figure-workflow` 的 Skill（`SKILL.md` 含 YAML frontmatter）：

- **仓库结构**：`SKILL.md`、`SUBMISSION.md`、`scripts/`（4 个脚本）、`docs/`（4 份方法/规则/自查/
  示例文档）、`environment/`（依赖与运行时约定）、`examples/`（标明为"示例"的合成数据输入输出）、
  `evidence/authoring_evidence.md`（本地运行证据）、`GITHUB_URL.txt`。
- **用法（Agent 调用流程）**：先 `scripts/inspect_case.py` 读取 `/input/case.json` 与材料（输出
  `inspect.json`，记录 `output_contract`、数据字典、目标期刊/尺寸/DPI 与运行时可用库）；再按 SKILL.md
  的 8 步流程完成：数据画像与清洗规则（记录前后行数）→ 统计口径（均值/SD/SEM/95%CI、按需检验并报告
  假设与效应量）→ 图型决策（`viz_helpers.recommend_chart` 规则表）→ 渲染（matplotlib 出版级主题，缺失时
  自动降级为纯 stdlib SVG）→ 导出（Nature/Science/IEEE/通用单双栏预设、DPI、字体嵌入）→ 自包含图注与
  `figure_spec.json` → `figure_qa.py` QA → 写出 `result.json`（`case_id` + `output_contract` 全部字段
  在顶层 + status/warnings/uncertainty/changes）。
- **输入**：`/input/case.json` + 材料文件（CSV/TSV/XLSX/SQLite 等，运行时实际读取，不假设）。
- **输出**：`/app/output/` 下的图件（PNG/SVG/PDF 按任务要求）、绘图脚本文本、`figure_spec.json`、
  `qa.json`、`result.json`、清洗记录与统计表。
- **适用条件**：以数据表为输入、需要出图/图注/导出规格/可复核链路的科研数据可视化任务。
- **不适用**：纯文本总结、需要深度专业插画/美工的图像制作、以及要求给出病例答案或预置结果的场景。

## 好效果

**本地实测（非官方评测，无平台分数）**：用合成小数据（4 行 case.json + 2 行 CSV）运行了全部脚本：

- `inspect_case.py` 成功产出 `inspect.json`（识别 2 个输入文件、0 warnings）；
- `viz_helpers.py --demo` 输出推荐规则、误差统计与 SVG 生成结果；
- `demo_viz.py` 在本机没有 matplotlib 的环境下自动降级为纯 stdlib SVG，成功写出 `demo_data.csv`、
  `demo_figure.svg`、`figure_spec.json`、`result.json`（status=ok，renderer=stdlib-svg）；
- `figure_qa.py` 对 SVG 与 spec 校验通过，`caption_missing: []`，PIL 可用（尺寸/DPI 检查路径可用）。

**预期质量增益（定性，未声称已验证）**：相对"直接让基础 Agent 画图"，本 Skill 强制先读 `output_contract`
与数据字典、把清洗与统计规则写在 `figure_spec.json`/`result.json` 中、用规则表决定图型与编码、并以内置
QA 与导出预设减少重画与格式返工；运行时不依赖 matplotlib 也能产出可检查的 SVG。是否带来真实增益以及
增益大小以平台固定 3 案例的对照评测为准，本包不做任何分数承诺。

**边界与诚实声明**：本机环境缺 matplotlib/scipy，本地 demo 走的是 SVG 降级路径；PNG/PDF 导出与
显著性检验路径将在有 matplotlib/scipy 的运行时启用（脚本已做能力探测与降级记录）。未进行正式比赛
评测，未使用任何隐藏案例数据。
