# 提交说明 — G01 系列图的素材与风格统一

## 好任务

本 Skill 面向"给定一批科学插图、若干可复用素材/图标、一个参考风格，要求把整组图统一成
同一画风，并保留每张图原有科学内容"的任务，同时覆盖新增图与替换图。真实赛题变量包括图
的数量、对象数量、素材种类、参考风格（显式规则或参考图）以及输出契约字段，因此考察的是
"读题—建模风格 token—按 token 复现—逐图核对内容"的完整能力，而不是套用固定图片。难点
在于：风格一致性必须可复用、可审计，且科学性（对象数量、箭头方向、标签文字、单位符号、
布局朝向）绝不能因重绘而丢失。

## 好作品

包内包含：

- `SKILL.md` — 完整操作规范：何时使用、硬规则（先读真实 case、内容冻结、风格来自确认配置、
  素材按规格复用、token 化、诚实处理缺工具）、运行时目录、脚本说明、Step 0–8 强制流程、
  风格配置 schema、资产映射/内容锁/系列清单结构、prompt 固定骨架、三条渲染路径（图像模型 /
  SVG 重绘 / 仅 prompt）、逐图校验、增量加图/换图复用方法、result.json 契约与常见失败表。
- `scripts/inspect_case.py` — 导出 case.json 完整结构树。
- `scripts/series_style.py` — 风格配置校验、可选参考图取色（PIL）、确定性 prompt 生成、SVG 标签检查。
- `scripts/svg_compose.py` — 无图像模型时的示意性 SVG 渲染器（token 驱动、真实 `<text>`、不编造标签）。
- `scripts/verify_outputs.py` — 交付自检（契约字段、配置、manifest、SVG 解析、标签齐全）。
- `scripts/run_example.py` — 合成示例端到端接线。
- `docs/` — `METHOD.md`、`CHECKLIST.md`、`FIELD_RULES.md`、`example_case.md`。
- `environment/` — `resources.yaml`、`requirements.txt`（纯标准库，PIL/cairosvg 可选）。
- `examples/` — 合成示例输入/输出说明与 `demo_output/`（明确标记 EXAMPLE ONLY）。
- `evidence/authoring_evidence.md` — 本地实际验证记录与局限。

## 好效果

- **可复用的一致性**：风格配置把颜色、字体、线宽、图标、布局、绘制规则一次固化，加图/换图
  时冻结配置即可延续同一画风，`series_manifest.json` 的 `reuse_guide` 给出操作步骤。
- **科学性可审计**：内容锁 + 逐字标签清单 + `verify_outputs.py` 的标签存在性检查 + manifest
  的期望/已查标签字段，让"是否丢标签、是否改对象"能被自动核对。
- **诚实降级**：有图像模型时走统一 prompt；只有方框箭头类图时可用 SVG 重绘；都没有时交付
  prompt 并标 `not_generated`/`partial`，不伪造图片，不夸大验证。

本地实际验证（仅合成示例）：`run_example.py` 生成 2 张示意 SVG，`verify_outputs.py --strict`
输出 `VERDICT: PASS (fails=0 warns=0)`，风格配置校验通过、两张图标签齐全。**未**在真实赛题上
运行，**未**调用图像生成模型，**未**产生任何官方分数；这里不报告任何编造的基准成绩。
