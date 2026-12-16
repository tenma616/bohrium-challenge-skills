# 示例输出说明（EXAMPLE ONLY — 合成示例，非官方结果）

以下描述对应 `examples/demo_output/` 中由 `scripts/run_example.py` 在合成输入
`examples/example_case.json` 上生成的文件，仅用于展示结构与字段，不是任何真实赛题的结果。

## 文件清单

- `style/style_config.json` — 玩具系列风格配置（palette/roles、fonts、line_widths、icons、
  layout grid、drawing_rules、image_style、negative_prompt、provenance）。
- `asset_mapping.json` — a1/a2/a3 三个合成素材的使用映射，`objects_without_asset: []`。
- `content_lock.json` — fig1、fig2 的对象/连接/标签/朝向锁定。
- `prompts.json` — 两张图共用同一 `[STYLE TOKENS]` 块的 prompt（fig1 含 source 参考图说明）。
- `series_manifest.json` — 2 张图状态均为 `example_composed`、`editable: true`，包含
  `labels_expected`、`labels_missing: []`、`reuse_guide`。
- `figures/fig1.svg`、`figures/fig2.svg` — 由 `svg_compose.py` 生成的示意 SVG，文字为 `<text>`。
- `result.json` — `case_id: EXAMPLE-ONLY-series-001`、`status: partial_example`、
  `figure_files`/`style_config`/`asset_mapping`/`series_manifest` 全部在顶层。

## 校验结果（本地实际运行）

```
style_config OK
manifest figures: 2
  fig1: svg ok, text nodes=5, labels=3
  fig2: svg ok, text nodes=2, labels=2
asset_mapping.json: parse ok
VERDICT: PASS (fails=0 warns=0)
```

## 不应误读的地方

- `example_composed` / `partial_example` 状态明确表示这是合成接线示例，不是真实交付。
- 示意图只是节点/箭头/标签，不是插画，也不代表风格统一后的真实视觉效果。
