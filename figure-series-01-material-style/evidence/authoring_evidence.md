# Authoring evidence — 图系列素材与风格统一 (G01)

## 1. 本地运行环境

- Windows (pwsh), bundled Python: `C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`,
  Python 3.12.14. 本地运行均设置 `PYTHONDONTWRITEBYTECODE=1`，submission 中无 `.pyc`/`__pycache__`。
- 未安装/未调用任何图像生成模型；本次作者环境没有真实赛题输入（只有任务说明），
  因此所有本地验证均使用**合成的示例数据** `examples/example_case.json`。

## 2. 本地实际运行的检查

命令：

```bash
PYTHONDONTWRITEBYTECODE=1 python scripts/run_example.py
```

实测输出摘要（逐字关键行）：

```
running: ... scripts/verify_outputs.py --case ...\examples\demo_output\demo_case.json
         --result ...\examples\demo_output\result.json --output-dir ...\examples\demo_output --strict
style_config OK: ...\examples\demo_output\style\style_config.json
manifest figures: 2
  fig1: svg ok, text nodes=5, labels=3
  fig2: svg ok, text nodes=2, labels=2
asset_mapping.json: parse ok
VERDICT: PASS (fails=0 warns=0)
```

覆盖的行为：
- `series_style.validate_style` 对玩具风格配置通过（palette hex、roles 引用、线宽、fonts、icons、layout、negative_prompt）。
- `series_style.build_prompt` 生成 2 张图的 prompt，[STYLE TOKENS] 块跨图一致。
- `svg_compose.compose_figure` 生成 2 个可解析 SVG，图形用 palette/线宽/字体 token，标签为真实 `<text>`。
- `verify_outputs.py --strict` 验证 `result.json`（case_id + 全部 output_contract 字段 + status/sources/uncertainty/evidence/change_record）、manifest 文件存在、SVG 可解析、内容锁标签齐全、asset_mapping 可解析 → VERDICT: PASS。

## 3. 明确未做的事 / 局限

- 未在真实赛题隐藏输入上运行；未提交任何"准备答案"。
- 未调用图像生成模型（PlotFig/seedream 等），所以图像模型路径只写入方法说明，未实测出图质量。
- `series_style.py palette` 需要 PIL；本机 PIL 存在（12.3.0），但示例中未实际对参考图抽样（合成示例没有真实参考图），因此该子命令未被本次 demo 覆盖。
- `svg_compose.py` 仅为示意性节点/箭头/标签渲染，不是插画级替代；其产物在示例中标记为 `example_composed` / `status: partial_example`。
- 未生成 PNG 预览（无 SVG 光栅化器被调用）；`cairosvg`/`rsvg-convert` 仅作为可选路径在文档中说明。
- 未在 Illustrator/Word 等软件中做人工检查，不在结果中声称做过。
- 真实字体替换情况（Arial 缺失）未在本机图像模型中验证；`uncertainty` 字段规范要求如实记录。

## 4. 包统计（自检）

- 文本文件数、单文件大小、总大小均满足 Skill 资源限制（≤50 文件、单文件 ≤500KB、总计 ≤2MB）。
- 仅含 `.md`/`.py`/`.json`/`.yaml`/`.txt`/`.svg` 文本文件，无二进制、无凭据、无软链接。
