# 好作品

## 好任务

科研人员把一篇论文做成组会、答辩或评审用的 PPT，真正难的从来不是“生成幻灯片”，而是**结构重写**：把论文连续的叙述改写成页级主张，每页主张都要能回溯到论文里的某张图、某张表或某段结论，数字与单位不能搬运走样，还要在给定模板的母版/版式/占位符里排得下、讲得通、可编辑、可复核。这道题（论文转学术 PPT）把“主线提取 → 页结构 → 图表引用 → 讲解备注 → 模板约束 → 导出渲染”整条链固定在同一组约束下（固定听众/时长/页数、全源与不确定性规则），真实、高频、可核验，值得做成可复用的 Skill。

## 好作品

`ppt-paper-to-academic-deck`（`SKILL.md` + `scripts/` + `docs/` + `environment/` + `examples/` + `evidence/`）把上述链路规范化成可执行工作流：

- **输入**：运行时 `/input/case.json` + `task.md` 与案例提供的论文/材料/模板（每次读取实际输入，不套用题目标签）。
- **流程**：读取 `output_contract` → 抽取源材料 → 写出含 `claim/source_locators/notes` 的大纲 JSON → `build_deck.py` 用 python-pptx **继承模板母版/版式/占位符**生成可编辑 `.pptx`（占位符缺失时记录 `placeholder_substitution` 并回退到版式几何框；正文按 em 宽度估算自动降字号阶梯 `font_ladder`）→ `deck_tools.py inspect/audit/render` 检查并真实渲染（LibreOffice `soffice --headless` → PDF → PNG；无渲染器时如实记 `partial`，不伪造视觉验证）→ `edit_deck.py` 支持局部编辑与版本留档 → `result_builder.py` 输出 `result.json`（`case_id` + 原 `output_contract` 全部字段在顶层 + `status/sources/uncertainty/change_records/verification`）。
- **证据纪律**：每页 `source_locators` 写具体图号/表号/章节/页码/原句；数值与单位回查原文；图引用映射到论文图件；不确定处显式写 `uncertainty`；不能联网/无源图时如实记录缺口。
- **脚本**：`build_deck.py`（模板继承建稿/自动适配）、`edit_deck.py`（9 类编辑操作 + `--keep-previous` 留档）、`deck_tools.py`（inspect / audit / render / diff / text）、`extract_sources.py`（PDF/文本/表格源提取）、`result_builder.py`（result.json 生成）、`pdflite.py`（纯标准库 PDF 文本回退，无 PyMuPDF/poppler 时也能读论文）。依赖 python-pptx；缺失时所有脚本降级为写状态报告而非崩溃。

## 好效果

诚实说明：当前阶段只有 authoring 侧的本地合成演示验证，**没有官方隐藏案例评分，也没有“加载 vs 未加载”对照实验数据**，不编造 benchmark 分数。

本地合成 demo（`local_demo/`，与隐藏案例无关）实测：
- 6 页合成大纲经 `build_deck.py` 生成 `.pptx` 成功（标题页/背景/方法/结果图/结论/小结），模板版式与占位符继承生效，图片等比缩放；
- `deck_tools.py audit` 在修复重复页 partname 缺陷后 `issues=[]`；
- `edit_deck.py` 完成文本替换、删除、备注、复制、改标题等操作并生成 `v2.pptx`，旧版保留、diff 报告页级变化；
- 本机无 LibreOffice/poppler，`render` 如实返回 `partial` 并给出可执行的结构检查，`result.json` 照常落盘；
- `pdflite.py` 对合成 PDF 抽取到文本块（纯标准库回退路径验证通过）。

预期增益（定性、待官方评测验证）：相比无 Skill 直接生成，主线更一致、页级证据定位齐全、模板约束与字体阶梯可控、失败状态诚实可复核；不声称已获得某个分数。
