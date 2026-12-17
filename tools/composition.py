"""Scene-based reading load and anonymous storyboard selection for V0.3.2."""
from collections import Counter
from itertools import groupby

from rhythm import FIELDS, _penalties

WIDTH, HEIGHT = 1280, 720


def _ink(value, size):
    # One full-width glyph occupies one em and 1.4 em of line height.
    return sum(.55 if c.isascii() else 1 for c in str(value)
               if not c.isspace()) * size ** 2 * 1.4


def density(scene):
    """Estimate reading load in canvas equivalents. Weights are heuristics."""
    area = 0
    for e in scene["elements"]:
        kind = e["type"]
        box = e["w"] * e["h"]
        if kind == "text":
            area += _ink(e["text"], e["size"])
        elif kind == "image":
            area += box
        elif kind == "table":
            rows = e["rows"]
            # Include grid area, scanning cost per cell and actual cell text.
            area += .45 * box
            for row in rows:
                area += len(row) * e["size"] ** 2 * 4
                area += sum(_ink(cell, e["size"]) for cell in row)
        elif kind == "chart":
            area += .45 * box
            for label, value in zip(e["labels"], e["values"], strict=True):
                area += 12 * e["size"] ** 2
                area += _ink(label, e["size"]) + _ink(value, e["size"])
            area += _ink(e["unit"], e["size"])
    return round(min(1, area / (WIDTH * HEIGHT)), 4)


def layout(scene):
    """Coarse content geometry, independent of names, wording and draw order."""
    boxes = []
    for e in scene["elements"]:
        if e["type"] in ("line", "rect"):
            continue
        kind = e["align"] if e["type"] == "text" else "media"
        x, y = round(e["x"] * 12 / WIDTH), round(e["y"] * 8 / HEIGHT)
        w, h = round(e["w"] * 12 / WIDTH), round(e["h"] * 8 / HEIGHT)
        boxes.append(f"{kind}@{x},{y},{w},{h}")
    return "|".join(sorted(boxes)) or "empty"


def _costs(previous, history, item):
    costs = _penalties(previous, item)
    group = item.get("comparison")
    if group and previous and previous.get("comparison") == group:
        for key in ("repeatBoth", "repeatLayout", "repeatVisual"):
            costs.pop(key, None)
    for prior, previous_group in history:
        if group and previous_group == group:
            if item["layout"] != prior:
                costs["comparisonShift"] = 4
            return costs
    for distance, (prior, _) in enumerate(history, 1):
        if item["layout"] == prior:
            if distance == 2:
                costs["twoBack"] = 3
            elif distance == 3:
                costs["threeBack"] = 2
            break  # Adjacent repetition is already charged by rhythm.
    return costs


def _summary(pages):
    layouts = [p["layout"] for p in pages]
    counts = Counter(layouts)
    return dict(layoutCounts=dict(counts), distinctLayouts=len(counts),
                adjacentRepeats=sum(a == b for a, b in zip(layouts, layouts[1:])),
                twoBackRepeats=sum("twoBack" in p["penalties"] for p in pages),
                threeBackRepeats=sum("threeBack" in p["penalties"] for p in pages),
                longestRun=max(len(list(run)) for _, run in groupby(layouts)))


def _solve(groups):
    """Exact DP. Retain the last candidate and three recent layouts.

    Minimize negative score, then reversed input indices for V0.3 tie order.
    For k options per page there are at most k³ states and k⁴ transitions.
    """
    if not groups or any(not group for group in groups):
        raise ValueError("每页至少需要一个合格候选")
    states = {(None, ()): (0, ())}
    for i, group in enumerate(groups):
        if any(item["id"] != group[0]["id"] for item in group):
            raise ValueError("同页候选的页 ID 必须一致")
        following = {}
        for (index, history), (negative, path) in states.items():
            previous = groups[i - 1][index] if i else None
            for j, item in enumerate(group):
                costs = _costs(previous, history, item)
                adjusted = round(item["score"] - sum(costs.values()), 3)
                key = j, ((item["layout"], item.get("comparison")), *history[:2])
                option = round(negative - adjusted, 3), (j, *path)
                if key not in following or option < following[key]:
                    following[key] = option
        states = following

    negative, path = min(states.values())
    pages = []
    previous, history = None, ()
    for group, index in zip(groups, reversed(path), strict=True):
        item = group[index]
        costs = _costs(previous, history, item)
        pages.append({
            **{field: item[field] for field in FIELDS},
            "candidateCount": len(group),
            "bestBlindScore": max(c["score"] for c in group),
            "penalties": costs,
            "adjustedScore": round(item["score"] - sum(costs.values()), 3),
        })
        previous, history = item, ((item["layout"], item.get("comparison")), *history[:2])
    return [p["token"] for p in pages], {
        "advisoryOnly": True,
        "method": "按页序动态规划，最大化全套盲评分减去节奏扣分的总和。仍需独立目视复核。",
        "rules": "相邻页版式与布局均重复扣12，仅布局重复扣4，仅版式重复扣2。"
                 "布局与前2页或前3页相同分别扣3或2，布局重复只计最近一次。"
                 "相邻页较低密度超过0.6的部分乘15扣分。单页密度超过讲解秒数/30的部分乘6扣分。",
        "totalSeconds": sum(p["seconds"] for p in pages),
        "totalScore": -negative,
        "composition": _summary(pages),
        "pages": pages,
    }


def choose(groups):
    """Re-optimize the whole sequence without each winner to measure sensitivity."""
    tokens, report = _solve(groups)
    if any(group[0].get("comparison") for group in groups):
        report["rules"] += "近三页内同组对照沿用最近同组构图免重复扣分，换构图扣4。"

    report["stability"] = []
    for i, group in enumerate(groups):
        others = [c for c in group if c["token"] != tokens[i]]
        if not others:
            continue
        alternative, runner = _solve([*groups[:i], others, *groups[i + 1:]])
        margin = round(report["totalScore"] - runner["totalScore"], 3)
        report["stability"].append(dict(id=group[0]["id"], alternative=alternative[i],
                                        margin=margin, close=margin <= 2))
    return tokens, report
