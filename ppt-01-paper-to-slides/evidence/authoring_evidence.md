# authoring_evidence — 本地验证记录（论文转学术 PPT，ppt-c7b80f0d）

> 本文档只记录 authoring 阶段在本机做过的真实验证，**不是**官方隐藏案例的运行结果，不代表任何评分。

## 1. 脚本静态检查
- 全部脚本用 bundled Python（`C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`，3.12）`py_compile` 编译通过。
- `--help` 正常输出（build_deck / edit_deck / deck_tools / extract_sources / result_builder / pdflite）。

## 2. 合成演示（local_demo，非官方输入）
用完全合成的 6 页大纲与自制 `template.pptx` 跑通：
1. `build_deck.py --template template.pptx --outline outline.json --out v1.pptx --slides-out slides.json --report build_report.json` → status ok，6 页，版式继承与占位符写入成功；图片 `figure.png` 等比 contain-fit。
2. 首次运行发现：编辑操作 `duplicate_slide` 复制后的 slide 出现重复 partname，导致 python-pptx 重新打开时报错。已在 `edit_deck.py` 中修复重复页部件命名，修复后重跑通过。
3. `deck_tools.py inspect --deck v2.pptx` → 输出母版/版式/占位符/slide/notes/图片清单。
4. `deck_tools.py audit --deck v2.pptx --slides slides.json` → 修复后 `issues=[]`，未发现越界/空占位符等硬伤（合成演示内容本身）。
5. `edit_deck.py --in v1.pptx --out v2.pptx --keep-previous --edits edits.json` → 应用替换文本、删除页、改备注、复制页、改标题 5 类操作；生成 `v1_previous.pptx`；`diff` 报告 changed=4 / unchanged=2。
6. `deck_tools.py render --deck v2.pptx --out-dir render` → 本机无 LibreOffice `soffice` 且无 poppler `pdftoppm`，返回 `status: partial`（原因：renderer_unavailable），未伪造 PNG/PDF。因此本地未做真实视觉渲染验证。
7. `pdflite.py` 对合成测试 PDF 抽取文本块成功（纯标准库回退路径验证；无 PyMuPDF/pdftotext 时仍可读取论文文本）。
8. `result_builder.py --out result.json` 写出合法 JSON：`case_id` 在顶层、`output_contract` 字段置顶、含 status/sources/uncertainty/change_records/verification。

## 3. 未验证 / 已知限制
- 未在真实官方隐藏案例上运行（本阶段不提供）。
- 未在容器内测试 LibreOffice / Poppler / PyMuPDF 路径（本机缺失）；脚本按可用性探测并在缺失时降级。
- 未测试超长标题、多图并排、大表格、中文缺字体等边界组合，仅验证了合成演示规模。
- 未做“加载 Skill vs 基础 Agent”对照实验，不声称分数或相对提升数值。
- 合成演示的 `result.json` 中个别示例字段（如 verification）为 null，仅作结构示意。

## 4. 复现方式（authoring 侧）
见 `docs/example_case.md` 的 8 步流程；本地 demo 脚本与产物保留在 authoring 目录 `local_demo/`（不属于提交包，因为含二进制 pptx/png）。
