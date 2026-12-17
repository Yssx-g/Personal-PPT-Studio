"""Rank eligible anonymous candidates in storyboard order. No acceptance decisions."""

FIELDS = ("id", "token", "score", "visual", "layout", "density", "seconds")


def _penalties(previous, current):
    """Heuristics in blind-score points, charged to the incoming page."""
    costs = {}
    density = current["density"]
    # At full density allow 30 seconds, scaling down for lighter pages.
    if density * 30 > current["seconds"]:
        costs["shortExposure"] = 6 * (density - current["seconds"] / 30)
    if previous:
        same_visual = current["visual"] == previous["visual"]
        same_layout = current["layout"] == previous["layout"]
        if same_visual and same_layout:
            costs["repeatBoth"] = 12
        elif same_layout:
            costs["repeatLayout"] = 4
        elif same_visual:
            costs["repeatVisual"] = 2
        shared = min(density, previous["density"])
        if shared > 0.6:
            costs["consecutiveDense"] = 15 * (shared - 0.6)
    return {key: round(value, 3) for key, value in costs.items() if round(value, 3)}


def choose(groups):
    """Maximize total blind scores minus page and adjacent-page penalties.

    Each candidate needs only its best prefix since future costs depend on
    the last page alone. Equal totals favor input order from the last page
    backwards. Only allowlisted attributes reach the anonymous report.
    """
    if not groups or any(not group for group in groups):
        raise ValueError("每页至少需要一个合格候选")
    previous = [None]
    totals = [0]
    links = []
    for group in groups:
        if any(item["id"] != group[0]["id"] for item in group):
            raise ValueError("同页候选的页 ID 必须一致")
        row = []
        scores = []
        for item in group:
            options = [
                round(total + round(item["score"] - sum(_penalties(prev, item).values()), 3), 3)
                for prev, total in zip(previous, totals)
            ]
            best = max(range(len(options)), key=options.__getitem__)
            row.append(best)
            scores.append(options[best])
        links.append(row)
        previous, totals = group, scores

    index = max(range(len(totals)), key=totals.__getitem__)
    selected = []
    for group, row in zip(reversed(groups), reversed(links)):
        selected.append(group[index])
        index = row[index]
    selected.reverse()

    pages = []
    prior = None
    for group, item in zip(groups, selected):
        costs = _penalties(prior, item)
        pages.append({
            **{field: item[field] for field in FIELDS},
            "candidateCount": len(group),
            "bestBlindScore": max(c["score"] for c in group),
            "penalties": costs,
            "adjustedScore": round(item["score"] - sum(costs.values()), 3),
        })
        prior = item
    return [p["token"] for p in pages], {
        "advisoryOnly": True,
        "method": "全套盲评分之和减去节奏扣分，按页序动态规划。仍需独立目视复核。",
        "rules": "相邻页版式与布局均重复扣12，仅布局重复扣4，仅版式重复扣2。"
                 "相邻页较低密度超过0.6的部分乘15扣分。单页密度超过讲解秒数/30的部分乘6扣分。",
        "totalSeconds": sum(p["seconds"] for p in pages),
        "totalScore": max(totals),
        "pages": pages,
    }
