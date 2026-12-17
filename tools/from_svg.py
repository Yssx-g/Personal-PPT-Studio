"""把受控 SVG 按输入顺序导入新的 PPS 项目。格式见 docs/SVG.md。"""
import argparse
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from schema_check import check_data

THEMES = Path(__file__).resolve().parents[1] / "themes"
SVG = "{http://www.w3.org/2000/svg}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def attrs(node, allowed):
    extra = set(node.attrib) - set(allowed.split()) - {"id"}
    if extra:
        raise ValueError(f"{node.tag} 不支持属性 {sorted(extra)}")


def number(value):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", value or ""):
        raise ValueError(f"需要无单位数字，收到 {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("数值过大")
    return result


def children(node):
    if (node.text or "").strip() or any((c.tail or "").strip() for c in node):
        raise ValueError("容器中不支持裸文本")
    for child in node:
        if child.tag == SVG + "g":
            attrs(child, "")
            yield from children(child)
        else:
            yield child


def text_shape(node, theme):
    attrs(node, f"x y data-width text-anchor fill font-size font-weight font-family {SPACE}")
    size = number(node.get("font-size"))
    weight = node.get("font-weight", "400")
    bold = weight in ("700", "bold")
    styles = [key for key, px in theme["sizes"].items()
              if size == px and bold == (key in ("hero", "title", "heading", "metric"))]
    if (not styles or weight not in ("400", "normal", "700", "bold")
            or node.get("font-family", theme["font"]) != theme["font"]):
        raise ValueError("字体、字号或字重与主题不匹配")
    anchor = node.get("text-anchor", "start")
    if anchor not in ("start", "middle", "end") or node.get(SPACE, "default") not in ("default", "preserve"):
        raise ValueError("不支持的文字锚点或空格规则")
    if len(node):
        if (node.text or "").strip() or "x" in node.attrib or "y" in node.attrib:
            raise ValueError("多行文本仅在 tspan 上设置坐标")
        lines = list(node)
    else:
        lines = [node]
    x, y = (number(lines[0].get(k, "0")) for k in "xy")
    texts = []
    for i, line in enumerate(lines):
        if line is not node:
            attrs(line, "x y")
            if (line.tag != SVG + "tspan" or len(line) or (line.tail or "").strip()
                    or number(line.get("x")) != x
                    or abs(number(line.get("y")) - y - i * 1.4 * size) > .0001):
                raise ValueError("仅支持同一锚点、1.4 倍行距的 tspan")
        text = line.text or ""
        if node.get(SPACE) != "preserve":
            text = re.sub(r"[ \t\r\n]+", " ", text).strip(" ")
        elif text != text.rstrip() or any(ch in text for ch in "\t\r\n"):
            raise ValueError("保留空格时不支持尾空格、制表或换行")
        texts.append(text)
    align, factor = {"start": ("left", 0), "middle": ("center", .5), "end": ("right", 1)}[anchor]
    available = {0: 1280 - x, .5: 2 * min(x, 1280 - x), 1: x}[factor]
    width = number(node.get("data-width")) if "data-width" in node.attrib else available
    box = [x - factor * width, round(y - size * 1.2, 6), width, round(size * 1.4 * len(lines), 6)]
    return dict(text="\n".join(texts), style=styles[0], align=align), box


def read_page(path, theme, sid):
    with path.open("rb") as stream:
        data = stream.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("单页超过 2 MB")
    source = data.decode("utf-8-sig")
    if "\0" in source or re.search(r"<!|<\?(?!xml\s)", source):
        raise ValueError("不支持 DTD、注释、CDATA 或处理指令")
    root = ET.fromstring(source)
    attrs(root, "viewBox width height font-family")
    if (root.tag != SVG + "svg" or root.get("viewBox", "").split() != ["0", "0", "1280", "720"]
            or number(root.get("width", "1280")) != 1280 or number(root.get("height", "720")) != 720
            or root.get("font-family", theme["font"]) != theme["font"]):
        raise ValueError("需要使用主题字体和 1280 × 720 的 SVG 画布")
    tones = {theme[k].lower(): k for k in ("ink", "muted", "accent", "bg")}
    blocks, regions, meta = [], [], {}
    for node in children(root):
        kind = node.tag.removeprefix(SVG)
        if node.tag != SVG + kind or (len(node) and kind != "text"):
            raise ValueError(f"不支持 {node.tag} 或其子元素")
        if kind in ("title", "desc"):
            attrs(node, "")
            if kind in meta:
                raise ValueError(f"重复 {kind}")
            meta[kind] = (node.text or "").strip()
            continue
        if kind != "text" and (node.text or "").strip():
            raise ValueError("图形内不能包含文字")
        if kind == "rect":
            attrs(node, "x y width height fill")
            box = [number(node.get(k, "0")) for k in ("x", "y", "width", "height")]
            props = {}
        elif kind == "line":
            attrs(node, "x1 y1 x2 y2 stroke stroke-width opacity")
            a, b, c, d = [number(node.get(k, "0")) for k in ("x1", "y1", "x2", "y2")]
            if (a == c) == (b == d) or node.get("opacity", "1") != "1":
                raise ValueError("仅支持不透明的水平或垂直线")
            box = [min(a, c), min(b, d), abs(c-a), abs(d-b)]
            props = dict(stroke=number(node.get("stroke-width", "1")))
        elif kind == "text":
            props, box = text_shape(node, theme)
        else:
            raise ValueError(f"不支持元素 {kind}")
        color = node.get("stroke" if kind == "line" else "fill", "").lower()
        if color not in tones:
            raise ValueError(f"{kind} 需指定主题颜色，收到 {color!r}")
        bid = node.get("id", f"b{len(blocks)+1}")
        blocks.append(dict(id=bid, type=kind, tone=tones[color], **props))
        regions.append(dict(id=bid, box=box, background=kind == "rect"))
    return (dict(id=sid, title=meta.get("title", path.stem), notes=meta.get("desc", ""), blocks=blocks),
            dict(id=sid, regions=regions))


def convert(paths, theme_name, out):
    if theme_name not in ("academic", "technology", "business", "minimal"):
        raise ValueError("主题无效")
    theme = json.loads((THEMES / f"{theme_name}.json").read_text(encoding="utf-8"))
    slides, layouts = [], []
    for i, path in enumerate(paths, 1):
        try:
            slide, layout = read_page(path, theme, f"s{i}")
        except (ET.ParseError, ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
        slides.append(slide)
        layouts.append(layout)
    project = dict(semantic=dict(title=slides[0]["title"], slides=slides), layout=dict(slides=layouts))
    for kind, obj in project.items():
        check_data(kind, obj)
    out.mkdir(parents=True, exist_ok=False)
    for kind, obj in project.items():
        (out / f"{kind}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path, nargs="+")
    parser.add_argument("--theme", default="academic")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        convert(args.svg, args.theme, args.out)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
