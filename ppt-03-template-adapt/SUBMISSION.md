# 好作品

## 好任务

把一篇论文或一份既有学术演示稿搬进单位/会议指定的 PPT 模板，真正难的不是“换配色”，而是**在真实母版、版式、占位符约束下重新排布**：版式要真继承、长标题/多图/大表要在版心内排得下、字号有可解释的阶梯、中英文字体与主题色一致、图片等比缩放不裁坐标轴、页脚/页码/边距整册一致，导出后字体与图片不丢。这道题（学术 PPT 模板与格式适配）把模板套用、版式约束、字体颜色、图表适配、批量一致性、导出渲染固定在同一组约束下，真实、高频、可复核，值得做成可复用的 Skill。

## 好作品

`ppt-academic-template-adaptation`（`SKILL.md` + `scripts/` + `docs/` + `environment/` + `examples/` + `evidence/`）：

- **输入**：运行时 `/input/case.json` + `task.md` 与案例提供的论文/源演示稿、**目标模板**、格式规范、图件（每次读取实际输入）。
- **模板检查**：`deck_tools.py inspect` 列出母版/版式/占位符类型与几何/主题色/字体/尺寸（`inspect_template.json`），`text` 读取源稿内容。
- **映射与替代**：内容类型（title/section/bullets/two_content/picture/table/blank）→ 模板最接近的真实版式；占位符缺失时用该版式几何框回退并记录 `placeholder_substitution` / `layout_substitution`，不改母版。
- **排版适配**：`build_deck.py` 用 python-pptx 从模板打开并删除示例页，**写入版式/占位符**而非覆盖母版；正文按 em 宽度估算（CJK≈1em、Latin≈0.5em）自动降字号阶梯（20→18→16→14→12pt，下限 min_pt），标题独立阶梯；`font_pair` 设置中英文字体搭配，主题色继承模板；图片 contain-fit 等比缩放不裁图；页脚/页码仅模板已定义时保留。
- **编辑与版本**：`edit_deck.py` 支持 10 类操作（`replace_text / delete_slide / duplicate_slide / reorder / set_title / set_notes / set_bullets / insert_image / append_slide / set_font_pair`），`--keep-previous` 保留上一版；`diff` 逐页比对；`change_records` 记录每轮改动。
- **验证**：`deck_tools.py inspect / audit / render / diff / text`——检查字体/字号、越界、溢出估计、空占位符、图片宽高比、引用定位；渲染器可用时输出真实 PDF/PNG，不可用时如实 `partial` 并给出结构检查。
- **结构化结果**：`result_builder.py` 输出 `case_id` + 原 `output_contract` 全部字段在顶层 + `status/sources/uncertainty/change_records/verification`。

## 好效果

诚实说明：仅有 authoring 侧本地合成演示验证，**没有官方隐藏案例评分，也没有“加载 vs 未加载”对照实验数据**，不编造分数。

本地合成 demo（非官方输入）实测：
- 用自制 `template.pptx` + 合成 6 页大纲生成 `v1.pptx`：模板版式/占位符继承生效、图片等比 contain-fit；`inspect` 输出母版/版式/占位符/主题字体。
- 首次运行发现复制页重复 partname 缺陷，已修复 `edit_deck.py`，重跑通过；`audit` `issues=[]`。
- `edit_deck.py` 应用替换文本/删除页/改备注/复制页/改标题 5 类编辑生成 `v2.pptx`，旧版 `v1_previous.pptx` 保留，`diff` 报告 changed=4 / unchanged=2。
- 本机无 LibreOffice/poppler，`render` 如实返回 `status: partial`（未伪造 PDF/PNG）；`pdflite.py` 纯标准库 PDF 文本抽取路径验证通过；`result_builder.py` 产出合法 `result.json`。

预期增益（定性、待官方评测验证）：相比无 Skill 直接换模板，版式继承可查、字号/越界可自动检查、字体与图片规则一致、替代方案有记录、失败状态诚实可复核；不声称已获得某个分数。
