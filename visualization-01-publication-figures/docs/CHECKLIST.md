# CHECKLIST — 科研数据可视化提交前自查

逐项勾选；未通过项写入 `result.json.warnings` 或修复后重跑。每项都对应 `FIGURE_RULES.md`。

## 0. 输入与契约

- [ ] 已运行 `scripts/inspect_case.py`，生成 `/app/output/inspect.json`。
- [ ] 已完整读取 `task.md` 与 `/input/case.json`，特别是 `output_contract` 的键名与类型。
- [ ] 已确认数据文件路径、列字典、目标期刊/尺寸/DPI/配色、输出文件名与格式。
- [ ] 未硬编码任何隐藏案例数据或预置答案。

## 1. 数据与清洗

- [ ] 记录了原始行数、列数、缺失率、重复行、类别数。
- [ ] 每条清洗规则都记录了 n_dropped / n_duplicates / 映射表。
- [ ] 没有静默删除异常值；异常值按规则标记并报告。
- [ ] 清洗后数据导出为 CSV（文本），与原数据可对照。
- [ ] 原始输入文件未被修改。

## 2. 统计口径

- [ ] 图上使用的每个统计量都在 `statistics`/`figure_data.json` 中。
- [ ] SD 用 n−1；SEM = SD/√n；95% CI = mean ± t·SEM（t 值按 df 表）。
- [ ] 若做检验：选择了与设计匹配的检验（独立/配对/多组/分类），并记录假设检查。
- [ ] 报告了 n、统计量、p 值（若可得）、效应量；多个检验已做多重比较校正。
- [ ] 分位数/中位数用于偏态数据时已说明原因。
- [ ] 小样本未虚报显著性。

## 3. 图型与编码

- [ ] 图型符合 FIGURE_RULES C1–C11；`recommend_chart` 结果已记录。
- [ ] 分类颜色为 Okabe-Ito；无红绿唯一编码；灰度可区分。
- [ ] 连续色阶单调明度；无 jet/rainbow；发散色阶居中。
- [ ] 系列数 ≤8 或已分面；类别 >12 已分面/排序点图。
- [ ] 误差条定义与 caption、spec、代码一致。
- [ ] 原始点已叠加或说明（小样本/比较类图）。

## 4. 坐标轴与文字

- [ ] x/y 轴标签含单位（或 dimensionless/a.u.）。
- [ ] 柱状图从 0 起；截断轴在 caption 注明范围。
- [ ] 对数轴刻度标注正确（10^k 或 1/10/100）。
- [ ] 刻度数 4–8；字体统一；最终字号 ≥5 pt。
- [ ] 中文图件有 CJK 字体；否则已改英文并在 warnings 中记录。
- [ ] 无明显重叠/截断文字（目视检查渲染结果）。

## 5. 导出

- [ ] 导出格式、宽度、DPI 符合 task.md（或采用预设默认）。
- [ ] 有效分辨率达标（width_px ≥ mm/25.4 × dpi）。
- [ ] PDF/PS 字体嵌入（fonttype=42）；SVG 文本为真实 `<text>`。
- [ ] 矢量/栅格选择合理；文件写入 `/app/output` 且命名清晰。
- [ ] 保存了绘图脚本（可复跑）。

## 6. 图注与 QA

- [ ] 每张图有自包含 caption（含 n、误差条、检验、校正、图例含义、来源与脚本）。
- [ ] `figure_spec.json` 字段完整（chart_type、labels、caption、error_bar_definition、n_per_group、export、decisions）。
- [ ] 已运行 `scripts/figure_qa.py`，通过或记录失败原因与降级。
- [ ] QA JSON 已保存，`caption_missing` 为空或已解释。

## 7. result.json

- [ ] 合法 JSON；`case_id` 与 case.json 一致。
- [ ] `output_contract` 的每个键都在顶层，名称/类型正确。
- [ ] 含 status、summary、figures、provenance、warnings、uncertainty、changes（及 sources）。
- [ ] status 反映真实完成度（ok/partial/failed）。
- [ ] 记录了实际使用的 renderer 和缺失库降级。
- [ ] 脚本在无 result 时出错也会写出 partial result 并退出 0。

## 8. 诚实性

- [ ] 无编造的统计数字、p 值、图表结果或官方评测分数。
- [ ] 本地合成示例均标注“示例/demo”。
- [ ] 未声称生成过实际不存在的 PNG/PDF。
- [ ] 未把示例数据当作隐藏案例的真实数据。

## 快速命令

```bash
python scripts/inspect_case.py --input-dir /input --case /input/case.json --out /app/output/inspect.json
python scripts/viz_helpers.py --demo
python scripts/demo_viz.py --out /app/work/demo
python scripts/figure_qa.py --figure /app/output/fig1.png --figure /app/output/fig1.svg \
    --spec /app/output/figure_spec.json --json /app/output/qa.json --dpi 300
```
