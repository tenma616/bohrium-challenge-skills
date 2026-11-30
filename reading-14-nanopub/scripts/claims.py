"""Candidate claim discovery and chunking.

The pipeline is deliberately extractive: the deterministic part finds the
passages that look like they *state something*, and only those passages are
sent to the model.  Everything else (page furniture, references, captions of
unrelated figures) never consumes a request.
"""

import re

from docmodel import normalise

CJK = re.compile(r"[\u3400-\u9fff]")

CLAIM_VERBS = (
    "show", "shows", "showed", "demonstrate", "demonstrates", "demonstrated",
    "find", "finds", "found", "suggest", "suggests", "suggested", "indicate",
    "indicates", "indicated", "conclude", "concludes", "concluded", "imply",
    "implies", "lead to", "leads to", "led to", "result in", "results in",
    "resulted in", "cause", "causes", "caused", "improve", "improves",
    "improved", "reduce", "reduces", "reduced", "increase", "increases",
    "increased", "decrease", "decreases", "decreased", "exceed", "exceeds",
    "outperform", "outperforms", "correlate", "correlates", "associated with",
    "depend on", "depends on", "predict", "predicts", "explain", "explains",
    "estimate", "estimates", "report", "reports", "observed", "observe",
    "measure", "measures", "measured", "we propose", "we present",
    "we develop", "we introduce", "this study", "our results",
    "use", "uses", "used", "log", "logged", "collect", "collected",
    "sample", "sampled", "compute", "computed", "apply", "applied",
    "train", "trained", "evaluate", "evaluates", "evaluated", "compare",
    "compared", "assume", "assumes", "require", "requires", "enables",
    "allows", "achieves", "achieved", "yield", "yields", "varies", "vary",
)

CJK_CLAIM = (
    "表明", "说明", "证明", "发现", "提示", "指出", "显示", "认为", "提出",
    "导致", "因此", "从而", "由于", "显著", "优于", "高于", "低于", "提高",
    "降低", "增加", "减少", "改善", "支持", "估计", "预测", "意味着",
    "本研究", "结果表明", "实验表明", "数据表明",
)

HEDGES = (
    "may", "might", "could", "can", "suggest", "suggests", "appear",
    "appears", "likely", "probably", "possibly", "seem", "seems", "tend",
    "tends", "approximately", "about", "up to", "in some", "partially",
    "可能", "或许", "也许", "提示", "初步", "倾向于", "大约", "约", "有待",
    "尚不", "据估计", "似乎",
)

CAUSAL = (
    "because", "due to", "therefore", "thus", "hence", "leads to",
    "results in", "as a result", "consequently", "causes",
    "因此", "由于", "导致", "从而", "所以", "以致", "结果",
)

COMPARE = (
    "higher", "lower", "greater", "smaller", "faster", "slower", "more than",
    "less than", "compared with", "compared to", "relative to",
    "高于", "低于", "优于", "相比", "显著", "更快", "更慢",
)

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

# roles that may carry a scientific claim
CLAIM_ROLES = {"body", "abstract", "caption", "table_cell"}

# sections that never carry claims worth extracting
SKIP_SECTIONS = re.compile(
    r"(references|bibliography|acknowledg|appendix|supplementary|"
    r"参考文献|致谢|附录|补充材料)", re.I,
)

MIN_UNIT_CHARS = 60


def _has_any(text, needles):
    low = text.lower()
    for needle in needles:
        if CJK.match(needle[0]) if needle else False:
            if needle in text:
                return needle
        elif needle in low:
            return needle
    return None


def signals(text):
    """Cheap, explainable evidence that a paragraph makes a claim."""
    low = text.lower()
    found = {
        "verb": _has_any(text, CLAIM_VERBS),
        "cjk_verb": _has_any(text, CJK_CLAIM),
        "number": bool(NUMBER.search(text)),
        "causal": _has_any(text, CAUSAL),
        "compare": _has_any(text, COMPARE),
        "hedge": _has_any(text, HEDGES),
    }
    score = 0
    if found["verb"] or found["cjk_verb"]:
        score += 3
    if found["number"]:
        score += 1
    if found["causal"]:
        score += 1
    if found["compare"]:
        score += 1
    if found["hedge"]:
        score += 1
    if len(text) < MIN_UNIT_CHARS:
        score -= 2
    found["score"] = score
    return found


def candidate_units(units, min_score=3, max_units=120):
    """Units that probably state something, in reading order."""
    picked = []
    for unit in units:
        if unit.get("role") not in CLAIM_ROLES:
            continue
        text = normalise(unit.get("text") or "")
        if len(text) < MIN_UNIT_CHARS:
            continue
        section = unit.get("section") or []
        if section and SKIP_SECTIONS.search(" ".join(str(x) for x in section)):
            continue
        info = signals(text)
        if info["score"] < min_score:
            continue
        picked.append((unit, info))
        if len(picked) >= max_units:
            break
    return picked


def _unit_line(unit):
    page = unit.get("page") or 0
    text = normalise(unit.get("text") or "").replace("\r", " ")
    text = " ".join(text.split("\n"))
    text = " ".join(text.split())
    return f"[p{page} {unit['unit_id']}] {text}"


def build_chunks(units, max_chars=1200, max_chunks=24, min_score=3):
    """Group candidate units into request-sized chunks, reading order preserved."""
    picked = candidate_units(units, min_score=min_score)
    chunks = []
    current = {"unit_ids": [], "units": [], "chars": 0}
    for unit, info in picked:
        line = _unit_line(unit)
        if current["units"] and current["chars"] + len(line) > max_chars:
            chunks.append(current)
            current = {"unit_ids": [], "units": [], "chars": 0}
        current["unit_ids"].append(unit["unit_id"])
        current["units"].append((unit, info))
        current["chars"] += len(line) + 2
    if current["units"]:
        chunks.append(current)

    out = []
    for i, chunk in enumerate(chunks[:max_chunks], start=1):
        unit_ids = chunk["unit_ids"]
        pages = sorted({int(u.get("page") or 0) for u, _ in chunk["units"]})
        sections = []
        for u, _ in chunk["units"]:
            path = u.get("section") or []
            label = " > ".join(str(x) for x in path) if path else (u.get("role") or "")
            if label and label not in sections:
                sections.append(label)
        text = "\n\n".join(_unit_line(u) for u, _ in chunk["units"])
        out.append({
            "chunk_id": f"c{i:03d}",
            "unit_ids": unit_ids,
            "block_ids": sorted({str(b) for u, _ in chunk["units"] for b in (u.get("spans") or []) if b}),
            "pages": pages,
            "sections": sections,
            "chars": len(text),
            "text": text,
            "signals": {u["unit_id"]: info for u, info in chunk["units"]},
        })
    return out


def stats(units, chunks):
    roles = {}
    for unit in units:
        roles[unit.get("role") or "unknown"] = roles.get(unit.get("role") or "unknown", 0) + 1
    return {
        "units": len(units),
        "by_role": roles,
        "candidates": sum(len(_["unit_ids"]) for _ in chunks),
        "chunks": len(chunks),
        "chunk_chars": [c["chars"] for c in chunks],
    }
