"""Art-directed compositions layered over immutable slide facts and notes."""
from copy import deepcopy
from workflow import snapshot_image, read, write
from accept import require


def load_directions(project, base, outline):
    path = project / "directions.json"
    if not path.exists():
        return {}
    specs = read(path)
    keys = {s["id"] for s in outline if s["key"]}
    require(isinstance(specs, dict) and specs.keys() <= keys, "美术方向只能指定关键页")
    for sid, choices in specs.items():
        require(isinstance(choices, list) and len(choices) == 2, f"{sid}: 请提交两条美术方向")
        for spec in choices:
            require(isinstance(spec, dict) and spec.keys() <= {"concept", "boxes", "styles", "artwork"}
                    and isinstance(spec.get("concept"), str) and spec["concept"].strip()
                    and isinstance(spec.get("boxes"), dict) and spec["boxes"], f"{sid}: 缺少构图或设计意图")
            if "artwork" in spec:
                art = spec["artwork"]
                require(isinstance(art, dict) and set(art) == {"box","image","image_sha256","origin","kind"}
                        and art["kind"] in ("generated", "supplied")
                        and isinstance(art["origin"], str) and art["origin"].strip(),
                        f"{sid}: 配图须声明来源和性质")
                snapshot_image(project, base, sid, art)
        require(choices[0]["concept"].strip() != choices[1]["concept"].strip(), f"{sid}: 设计意图重复")
    write(base / "directions.json", specs)
    return specs


def compose_art(page, frame, spec):
    page, frame = deepcopy((page, frame))
    regions = {r["id"]: r for r in frame["regions"]}
    blocks = {b["id"]: b for b in page["blocks"]}
    for key, box in spec["boxes"].items():
        require(key in regions, f"未知版面区域 {key}")
        regions[key]["box"] = box
    styles = spec.get("styles", {})
    require(isinstance(styles, dict), "样式须按元素 ID 指定")
    for key, attrs in styles.items():
        require(key in blocks and blocks[key]["type"] == "text" and isinstance(attrs, dict)
                and attrs.keys() <= {"style", "align", "tone"}, f"不得改写内容 {key}")
        blocks[key].update(attrs)
    if art := spec.get("artwork"):
        require("artwork" not in blocks, "装饰图片 ID 冲突")
        page["blocks"].append(dict(id="artwork", type="image", src=art["image"]))
        frame["regions"].append(dict(id="artwork", box=art["box"]))
    return page, frame
