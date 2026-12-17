"""Alternative native layouts for pages produced by workflow.compose."""
from copy import deepcopy


def variant(page, frame, visual, name):
    if name not in ("split", "focus"):
        raise ValueError(f"未知版式 {name}")
    page, frame = deepcopy((page, frame))
    blocks = {b["id"]: b for b in page["blocks"]}
    regions = {r["id"]: r for r in frame["regions"]}

    def place(key, box, **style):
        regions[key]["box"] = box
        blocks[key].update(style)

    def field(box, tone):
        page["blocks"].insert(0, dict(id="field", type="rect", tone=tone))
        frame["regions"].insert(0, dict(id="field", box=box, background=True))

    split = name == "split"
    if visual == "cover" and split:
        field([0, 0, 722, 720], "ink")
        place("section", [72, 48, 600, 36], tone="bg")
        place("title", [72, 255, 628, 294], tone="bg")
        place("source", [72, 645, 600, 36], tone="bg")
        place("rule", [784, 210, 88, 0], stroke=6)
        place("detail", [784, 258, 424, 306], tone="ink")
    elif visual == "cover":
        field([0, 0, 1280, 400], "ink")
        place("section", [72, 76, 1136, 36], align="center", tone="bg")
        place("title", [72, 172, 1136, 198], align="center", tone="bg")
        place("rule", [568, 400, 144, 0], stroke=8)
        place("detail", [72, 472, 1136, 140], align="center", tone="ink")
        place("source", [72, 645, 1136, 36], align="center")
    elif visual in ("chart", "table") and split:
        # Keep all columns and annotation space. The lower band isolates
        # the conclusion without rebuilding the data block or its metadata.
        field([0, 524, 1280, 100], "ink")
        place("data", [72, 196, 1136, 312])
        place("detail", [72, 538, 1136, 78], align="center", tone="bg")
    elif visual in ("chart", "table"):
        # Read the interpretation before the full-width data.
        place("title", [72, 116, 1136, 68], align="center")
        place("detail", [72, 194, 1136, 78], align="center", tone="muted")
        place("data", [72, 280, 1136, 334])
    elif visual == "metric" and split:
        field([740, 198, 540, 410], "accent")
        place("figure", [762, 348, 496, 168], align="center", tone="bg")
        place("detail", [72, 310, 636, 268])
    elif visual == "metric":
        field([0, 212, 1280, 154], "accent")
        place("title", [72, 120, 1136, 68], align="center")
        place("figure", [72, 232, 1136, 116], align="center", tone="bg")
        place("detail", [72, 414, 1136, 216], align="center")
    elif visual == "image" and split:
        place("image", [568, 210, 640, 400])
        place("detail", [72, 256, 456, 308])
    elif visual == "image" and len(blocks["detail"]["text"]) <= 60 and "\n" not in blocks["detail"]["text"]:
        # A short caption can sit below the photograph. Keep the larger
        # side panel for longer copy and intentional line breaks.
        place("title", [72, 120, 1136, 68], align="center")
        place("image", [72, 194, 1136, 328])
        place("detail", [72, 536, 1136, 94], align="center")
    elif visual == "image":
        field([0, 196, 590, 428], "ink")
        place("detail", [72, 256, 476, 308], tone="bg")
        place("image", [622, 196, 586, 428])
    else:
        raise ValueError(f"未知页面类型 {visual}")
    return page, frame
