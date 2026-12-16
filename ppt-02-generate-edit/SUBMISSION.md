# 好作品

## 好任务

科研汇报不是一次成稿，而是**生成 + 多轮编辑**：同一份论文要按组会/答辩/评审的不同听众压缩或扩写、换语言、补一张论文原图，还要在改坏时能回到上一版、说清哪一版是交付版。这道题（学术 PPT 生成与编辑）聚焦“学术页面生成、内容编辑、图表插入、演示稿迭代、模板约束与导出渲染”，要求产物真实可打开、可编辑、图表引用与论文一致、修改可追溯可回退，高频、可核验，值得做成可复用的 Skill。

## 好作品

`ppt-academic-deck-generate-edit`（`SKILL.md` + `scripts/` + `docs/` + `environment/` + `examples/` + `evidence/`）覆盖生成与编辑两端：

- **输入**：运行时 `/input/case.json` + `task.md` 与案例提供的论文/素材/既有演示稿/模板/编辑指令（每次读取实际输入）。
- **生成**：抽取源材料 → 写带 `claim/source_locators/notes` 的页级大纲 → `build_deck.py` 继承模板母版/版式/占位符生成可编辑 `.pptx`（缺失占位符按版式几何框回退并记录；正文按 em 宽度估算自动降字号阶梯）。
- **编辑**：`edit_deck.py` 支持 9 类操作——`replace_text / delete_slide / duplicate_slide / reorder / set_title / set_notes / set_bullets / insert_image / append_slide`（另 `set_font_pair`），`--keep-previous` 保留上一版文件；`deck_tools.py diff` 逐页比对，确认未受指令影响的页面不变；每轮修改在 `change_records` 记录“指令→操作→旧文本→新文本→证据定位”，失败可回退上一版。
- **图表插入**：只从源论文/图表提取真实图件，等比 contain-fit（不裁坐标轴/图例），并保留图号与图注条件；不重绘/编造曲线。
- **审计**：`deck_tools.py inspect / audit / render / diff / text`，检查字号、越界、溢出估计、空占位符、图片宽高比、引用定位；渲染器可用时输出真实 PDF/PNG，不可用时如实 `partial`。
- **结构化结果**：`result_builder.py` 输出 `case_id` + 原 `output_contract` 全部字段在顶层 + `status/sources/uncertainty/change_records/verification`。

## 好效果

诚实说明：仅有 authoring 侧本地合成演示验证，**没有官方隐藏案例评分，也没有“加载 vs 未加载”对照实验数据**，不编造分数。

本地合成 demo（非官方输入）实测：
- 用合成 6 页大纲与模板生成 `v1.pptx`（模板继承、占位符写入、图片等比缩放）；`audit` 修复重复页 partname 缺陷后 `issues=[]`。
- 用 `edit_deck.py` 完成文本替换、删除页、改备注、复制页、改标题 5 类编辑生成 `v2.pptx`，`--keep-previous` 保留 `v1_previous.pptx`，`diff` 报告 changed=4 / unchanged=2（未受影响的页保持不变）。
- 本机无 LibreOffice/poppler，`render` 如实返回 `partial` 并给出结构检查，未伪造 PNG/PDF；`pdflite.py` 纯标准库 PDF 文本抽取路径验证通过；`result_builder.py` 产出合法 `result.json`。

预期增益（定性、待官方评测验证）：相比无 Skill 直接改稿，编辑更忠实于指令、未涉页不被误改、版本可回退、证据定位齐全、失败状态诚实可复核；不声称已获得某个分数。
