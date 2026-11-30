# Self report — demo-f09-cjk-mixed

- status: `ok` (交付状态；文档层面的缺口在 `quality` 里，没有被隐藏)
- 来源文件: `paper.pdf` · 2 pages · text_layer=present · encrypted=false
- 数字: 22 blocks · 0 tables (0 cells) · 0 formulas · 1242 characters · 22 traced source anchors

## What was parsed
`中英混排双栏文献 标题` — 1 个章节、22 个块写入 `document.md`；每段带 `[p<page> <block_id>]` 锚点，表格/公式单独标 id。

## What is uncertain
- abstract：材料里没有 Abstract/摘要 标题（abstract 角色块数 0）；前几段只作为正文保留，没硬标成摘要
- tables：页面上没有检测到向量网格或可重建的表格线（tables=0）；可能只是图或散排文字，没有编造表格
- equations：没有检测到数学字体或上下标跨行块（formulas=0），未把普通文字升级成公式
- references：材料里没有 References/Bibliography 段落（reference 角色块数 0），未把正文误当参考文献

## What could not be read
- 没有无文本页或解析错误；仍建议抽查 layout_p1.svg 与任一锚点。

## Contract
- 4/8 个字段已填；缺口: abstract, tables, equations, references（见 quality.unresolved）
