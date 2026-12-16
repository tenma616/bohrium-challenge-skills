# 示例（EXAMPLE ONLY — 非真实赛题、非官方答案）

`examples/example_case.json` 是一个合成的双图玩具系列 `EXAMPLE-ONLY-series-001`，只用于演示
脚本接线，**不是**任何真实赛题的答案，也不代表官方评分样例。

## 输入概要（合成）

- fig1（existing）：两细胞、一个 process 框、一个 output 框，左→右箭头，面板标签 A/B；
  标签 `Cell` / `Process` / `Output`。
- fig2（new）：DNA 螺旋图标 → 蛋白质球形图标（左→右），标签 `DNA` / `Protein`。
- 素材：`a1` cell、`a2` dna、`a3` protein（均为合成描述）。
- 风格：显式给出 palette `#2E5EAA #E07B39 #3C8D5A #222222 #8A8A8A #E9EDF2`、Arial、
  线宽 1.2 pt、flat 2D 白底面板无渐变。
- `output_contract`: `figure_files`、`style_config`、`asset_mapping`、`series_manifest`。

## 运行

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/run_example.py
# 或指定输出目录：
PYTHONDONTWRITEBYTECODE=1 python3 scripts/run_example.py --out examples/demo_output
```

脚本做四件事：
1. 由 examples/example_case.json 生成 `style/style_config.json` 并通过 `validate_style`；
2. 生成 `asset_mapping.json`、`content_lock.json`、`prompts.json`、`series_manifest.json`；
3. 用 `svg_compose.py` 为 fig1、fig2 各产出**示意性** SVG（节点/箭头/文字），真实 `<text>` 标签；
4. 写 `result.json`（`status: partial_example`）并调用 `verify_outputs.py --strict`。

本地实测输出（bundled Python 3.12.14）：`VERDICT: PASS (fails=0 warns=0)`，fig1 text nodes=5
labels=3，fig2 text nodes=2 labels=2，style_config OK，asset_mapping parse ok。产物见
`examples/demo_output/`（`style/style_config.json`、`asset_mapping.json`、`content_lock.json`、
`prompts.json`、`series_manifest.json`、`result.json`、`figures/fig1.svg`、`figures/fig2.svg`）。

## 演示了什么 / 没演示什么

演示了：契约字段读取、风格配置校验、内容锁 → 统一 prompt 生成、SVG 示意渲染、标签存在性
校验、结果自检、增量复用说明。

**没有**演示（也在 evidence 中如实写明）：真实图像模型调用与插画质量、真实参考图色板抽样、
真实 PNG 预览、真实赛题输入；`examples/demo_output/` 中所有内容都是合成玩具数据。
