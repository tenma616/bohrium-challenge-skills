# 中英混排双栏文献 标题

- pages: 2
- text_layer: present

![page 1 reading order](layout_p1.svg)

*Page 1 in reading order: the number in each box is its `order` in blocks.jsonl, colours are roles, dashed grey boxes are furniture the parser removed from the body (running head / footer).*

Reading order as a chain (first 12 blocks, page-major):

```mermaid
graph TD
  n1["p1 p0001_b002 heading"]
  n2["p1 p0001_b003 body"]
  n3["p1 p0001_b005 body"]
  n4["p1 p0001_b007 body"]
  n5["p1 p0001_b009 body"]
  n6["p1 p0001_b011 body"]
  n7["p1 p0001_b004 body"]
  n8["p1 p0001_b006 body"]
  n9["p1 p0001_b008 body"]
  n10["p1 p0001_b010 body"]
  n11["p1 p0001_b012 body"]
  n12["p2 p0002_b002 heading"]
  n1 --> n2
  n2 --> n3
  n3 --> n4
  n4 --> n5
  n5 --> n6
  n6 --> n7
  n7 --> n8
  n8 --> n9
  n9 --> n10
  n10 --> n11
  n11 --> n12
  %% 10 further blocks continue in blocks.jsonl order
```

> Reading order follows the page layout (columns left-to-right, top-to-bottom inside a column). Every paragraph ends with its anchor `[p<page> <block_id>]` so it can be verified in place.


<!-- page 1 -->

# 中英混排双栏文献 标题  [p1 p0001_b002#f0]

Z01L00 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 0.  [p1 p0001_b003#f1]

Z01L01 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 1.  [p1 p0001_b005#f3]

Z01L02 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 2.  [p1 p0001_b007#f5]

Z01L03 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 3.  [p1 p0001_b009#f7]

Z01L04 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 4.  [p1 p0001_b011#f9]

Z01R00 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 0.  [p1 p0001_b004#f2]

Z01R01 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 1.  [p1 p0001_b006#f4]

Z01R02 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 2.  [p1 p0001_b008#f6]

Z01R03 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 3.  [p1 p0001_b010#f8]

Z01R04 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 4.  [p1 p0001_b012#f10]


<!-- page 2 -->

## 中英混排双栏文献 标题  [p2 p0002_b002#f0]

Z02L00 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 0.  [p2 p0002_b003#f1]

Z02L01 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 1.  [p2 p0002_b005#f3]

Z02L02 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 2.  [p2 p0002_b007#f5]

Z02L03 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 3.  [p2 p0002_b009#f7]

Z02L04 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 4.  [p2 p0002_b011#f9]

Z02R00 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 0.  [p2 p0002_b004#f2]

Z02R01 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 1.  [p2 p0002_b006#f4]

Z02R02 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 2.  [p2 p0002_b008#f6]

Z02R03 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 3.  [p2 p0002_b010#f8]

Z02R04 本文提出一种方法，用于
解析双栏文献的阅读顺序。
English text mixed in line 4.  [p2 p0002_b012#f10]
