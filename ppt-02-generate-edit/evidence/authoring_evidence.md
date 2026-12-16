# authoring_evidence — 本地验证记录（学术 PPT 生成与编辑，ppt-6ad93034）

> 本文档只记录 authoring 阶段在本机做过的真实验证，**不是**官方隐藏案例的运行结果，不代表任何评分。

## 1. 脚本静态检查
- 全部脚本用 bundled Python（`C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`，3.12）`py_compile` 编译通过。
- `--help` 正常输出（build_deck / edit_deck / deck_tools / extract_sources / result_builder / pdflite）。

## 2. 合成演示（local_demo，非官方输入）
用完全合成的 6 页大纲与自制模板跑通生成 + 编辑链路：
1. `build_deck.py --template template.pptx --outline outline.json --out v1.pptx --slides-out slides.json --report build_report.json` → status ok，6 页，模板版式/占位符继承成功，图片 `figure.png` 等比 contain-fit。
2. 首次运行发现：`duplicate_slide` 复制后 slide 出现重复 partname，python-pptx 重新打开报错。已在 `edit_deck.py` 修复重复页部件命名，修复后重跑通过。
3. `edit_deck.py --in v1.pptx --out v2.pptx --keep-previous --edits edits.json`：应用 replace_text、delete_slide、set_notes、duplicate_slide、set_title 5 类操作；生成 `v1_previous.pptx` 旧版；`deck_tools.py diff` 报告 changed=4 / unchanged=2。
4. `deck_tools.py inspect --deck v2.pptx` → 输出母版/版式/占位符/slide/notes/图片清单。
5. `deck_tools.py audit --deck v2.pptx --slides slides.json` → `issues=[]`。
6. `deck_tools.py render --deck v2.pptx --out-dir render` → 本机无 LibreOffice `soffice` 且无 poppler `pdftoppm`，返回 `status: partial`（renderer_unavailable），未伪造 PNG/PDF；因此本地未做真实视觉渲染验证。
7. `pdflite.py` 对合成测试 PDF 抽取文本块成功（纯标准库回退路径验证）。
8. `result_builder.py --out result.json` 写出合法 JSON：`case_id` 顶层、`output_contract` 字段置顶、含 status/sources/uncertainty/change_records/verification；合成 demo 中个别字段（verification）为 null 仅作结构示意。

## 3. 未验证 / 已知限制
- 未在真实官方隐藏案例上运行（本阶段不提供）。
- 未在容器内测试 LibreOffice / Poppler / PyMuPDF 路径（本机缺失）；脚本按可用性探测并在缺失时降级。
- 未测试真实稿件的大规模编辑（换受众/换语言/长文压缩）的语义质量，仅验证了接口与操作链路。
- 未做“加载 Skill vs 基础 Agent”对照实验，不声称分数或相对提升数值。

## 4. 复现方式（authoring 侧）
见 `docs/example_case.md` 的 8 步流程；本地 demo 脚本与产物保留在 authoring 目录 `local_demo/`（不属于提交包，因为含二进制 pptx/png）。
