# METHOD — 论文转学术 PPT 的方法论

本文档说明 `SKILL.md` 工作流背后的方法。适用于：给定一篇论文（PDF/文本/摘要）与固定约束（目标模板、听众、时长、页数上限），产出可编辑、证据可追溯、可渲染检查的学术汇报。

## 1. 主线提取（不是按段落搬运）

1. 通读源材料，标出：研究问题（gap / question）、核心方法（1–3 个机制）、关键结果（主结论 + 支撑证据）、局限（作者自述 + 推断需标注）、贡献陈述。
2. 写一句 **thesis**（≤40 字）：整份汇报希望听众记住的唯一结论。
3. 构造叙事骨架（页序），每个节点写清 `narrative_role`（title / background / question / methods / results / limitations / conclusion / summary）与 `claim`（该页要证明的一句话）。
4. 判断主结论 vs 支撑细节：一张图只承担一个主张；支撑性实验可合并或放备注。

## 2. 页级主张与证据映射

- 每页一个 `claim`（完整陈述句，带限定条件），下面 3–5 条要点，每条要点最好对应一个可验证事实。
- 每页 `source_locators`：至少一条具体定位，格式如 `Fig. 3b`、`Table 2`、`Section 4.1, p.7`、`原文: "...exact quote..."`。不要写“文中提到”这类模糊定位。
- 证据映射表（写进大纲 JSON / `slides_out` 证据文件）列：slide、role、title、claim、layout、bullets、figure/table、notes、source_locators。

## 3. 数字与图表纪律

- 任何数字（百分比、样本量、显著水平、单位、误差）回查源文本；不得按印象取整或换算；单位一并保留。
- 图件：优先从源文件提取原图；引用图号必须与论文一致；示意图/概念图不得当实验数据展示。
- 无法提取图/表时：页面文字说明“图 X（源文件不可提取）”，写入 `uncertainty`，不编造图片。

## 4. 模板继承与版面

- 先 `inspect` 模板：母版、版式名、占位符类型与几何框、主题色、slide 尺寸。
- 内容类型 → 版式：标题页→Title Slide；章节→Section Header；要点→Title and Content；双栏→Two Content；图/表→Picture/object 占位符或自建框；纯图/留白→Title Only/Blank。
- 用 python-pptx 从模板文件打开并删除示例页，**写入占位符文本**而不是覆盖母版；占位符缺失才用同版式几何框的回退文本框，并记录日志。
- 字号阶梯：正文起始 20pt，空间不足按 18→16→14→12 阶梯下降；再小则改内容（合并/移备注）。宽度估算：CJK 字 ≈ 1em，拉丁 ≈ 0.5em，换行按行宽估算。
- 中英文字体搭配：`font_pair` 的 `east_asian` / `latin` 写入文本 run；若字体不可用，在 `uncertainty` 记录替换风险。主题色优先继承模板，不随意改配色。

## 5. 讲解备注（speaker notes）

备注不等于重复页面文字：写“这一页要听众带走什么、过渡到下一页、被提问时补充哪条证据/限制”，以及数据条件（sample size、误差条类型、基线）。

## 6. 导出与验证

- `python scripts/deck_tools.py render --deck out.pptx --out-dir /app/work/render`：若 `soffice` 可用，转 PDF 再 PDF→PNG（pdftoppm / PyMuPDF）；否则返回 `status: partial` 并说明缺渲染器，不伪造“视觉已验证”。
- `audit`：字体/字号、越界、溢出估计、空占位符、图片宽高比、引用定位。
- 模板版式一致性：所有页 `layout_used` 可回溯到模板；页码/页脚仅在模板已定义时保留。

## 7. 结构化结果

`result.json` 顶层必须包含 `case_id` 和原 `output_contract` 的**所有**字段（缺失也要显式为 null 并说明），再附 `status`、`sources`、`uncertainty`、`change_records`、`verification`。路径字段指向 `/app/output` 下真实存在的产物；若只做了部分，`status: partial` 并写清楚限制。
