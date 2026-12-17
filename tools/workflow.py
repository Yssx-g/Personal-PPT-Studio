"""Compile a local evidence-backed storyboard with the original Studio CLI."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

from jsonschema import Draft202012Validator
from schema_check import check_data, finite, unique_object

ROOT = Path(__file__).resolve().parents[1]
KINDS = dict(measurement="实测", proposal="研究计划", simulation="模拟数据", document="文档")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_float=finite, parse_constant=finite)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(project, kind):
    data = read(project / f"{kind}.json")
    schema = read(ROOT / "schemas" / f"{kind}.schema.json")
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        raise ValueError(f"{kind}{error.json_path}: {error.message[:160]}")
    return data


def index(items, key):
    result = {}
    for item in items:
        name = item[key]
        if name in result:
            raise ValueError(f"duplicate {key}: {name}")
        result[name] = item
    return result


def resolve(project, evidence, out):
    sources = index(evidence["sources"], "id")
    records = {}
    for key, source in sources.items():
        path = (project / source["file"]).resolve()
        if not path.is_relative_to(project.resolve()) or not path.is_file():
            raise ValueError(f"{key}: 来源文件缺失或越界")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError(f"{key}: 来源已变化，请重新核验")
        snapshot = out / "sources" / f"{key}.json"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes(raw)
        source["file"] = f"sources/{key}.json"
        records[key] = json.loads(raw.decode(), object_pairs_hook=unique_object,
                                  parse_float=finite, parse_constant=finite)
    claims = index(evidence["claims"], "claim_id")
    for key, claim in claims.items():
        sid, loc = claim["evidence_id"], claim["locator"]
        if not isinstance(records.get(sid), dict) or not isinstance(records[sid].get(loc), dict):
            raise ValueError(f"{key}: 无法定位 {sid}/{loc}")
    return sources, claims, records


def snapshot_image(project, out, sid, record):
    name = record.get("image")
    if not isinstance(name, str) or not re.fullmatch(
            r"assets/[^/\\:\x00-\x1f]+\.(?i:png|jpe?g)", name
    ):
        raise ValueError(f"{sid}: 图片须为 assets/ 下的单层 PNG/JPEG 路径")
    path = project / name
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"{sid}: 图片缺失或为符号链接")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != record.get("image_sha256"):
        raise ValueError(f"{sid}: 图片摘要缺失或不匹配")
    dest = out / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if dest.read_bytes() != raw:
            raise ValueError(f"{sid}: 图片路径冲突")
    else:
        dest.write_bytes(raw)


def compose(brief, slide, number, source, record, citation):
    sid, visual = slide["id"], slide["visual"]
    blocks, regions = [], []

    def add(key, box, **fields):
        blocks.append(dict(id=key, **fields))
        regions.append(dict(id=key, box=box))

    def text(key, value, style, box, tone="ink"):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{sid}/{key}: 缺少文字")
        add(key, box, type="text", text=value, style=style, tone=tone)

    title = record.get("title")
    text("section", f'{brief["scenario"]}    /    {KINDS[source["kind"]]}    /    {number:02d}',
         "caption", [72, 42, 1100, 34], "accent")
    add("rule", [72, 96, 1136, 0], type="line", stroke=2, tone="accent")
    if visual == "cover":
        text("title", title, "hero", [72, 180, 1136, 194])
        text("detail", record.get("detail"), "subtitle", [72, 392, 1100, 140], "accent")
    else:
        text("title", title, "title", [72, 120, 1136, 68])
        if visual == "image":
            add("image", [72, 210, 640, 400], type="image", src=record["image"])
            text("detail", record.get("detail"), "subtitle", [752, 256, 456, 308])
        elif visual == "metric":
            text("figure", record.get("figure"), "metric", [72, 268, 520, 224], "accent")
            text("detail", record.get("detail"), "subtitle", [636, 266, 572, 258])
        else:
            keys = ["rows"] if visual == "table" else ["labels", "values", "unit", "max"]
            if visual == "chart":
                keys.extend(k for k in ("highlight", "reference") if k in record)
            add("data", [72, 215, 1136, 308], type=visual, **{k: record.get(k) for k in keys})
            text("detail", record.get("detail"), "body", [72, 544, 1136, 78])
    text("source", citation, "caption", [72, 645, 1136, 36], "muted")
    notes = "\n".join([slide["notes"], slide["transition"], citation])
    return dict(id=sid, title=title, notes=notes, blocks=blocks), dict(id=sid, regions=regions)


def prepare(project, out):
    brief, evidence, board = (load(project, k) for k in ("brief", "evidence", "storyboard"))
    sources, claims, records = resolve(project, evidence, out)
    slides = board["slides"]
    index(slides, "id")
    if len(slides) != brief["pages"] or sum(s["seconds"] for s in slides) > brief["seconds"]:
        raise ValueError("页数不符或超出总时长")
    semantic, layout = dict(title=brief["title"], slides=[]), dict(slides=[])
    trace = []
    for number, slide in enumerate(slides, 1):
        sid, cid = slide["id"], slide["claim_id"]
        claim = claims.get(cid)
        if not claim or claim["status"] != "verified":
            raise ValueError(f"{sid}: 未核验证据 {cid}")
        eid, loc = claim["evidence_id"], claim["locator"]
        source = sources[eid]
        record = records[eid][loc]
        if slide["visual"] == "image":
            snapshot_image(project, out, sid, record)
        citation = f'{source["origin"]}    /    {loc}'
        page, frame = compose(brief, slide, number, source, record, citation)
        semantic["slides"].append(page)
        layout["slides"].append(frame)
        write(out / "content" / f"{sid}.json", dict(page=page, evidence=claim))
        write(out / "wireframes" / f"{sid}.json", frame)
        trace.append(dict(slide=sid, **claim, elements=[b["id"] for b in page["blocks"]
                          if b["id"] not in ("section", "rule")], seconds=slide["seconds"]))
    for kind, data in dict(semantic=semantic, layout=layout).items():
        check_data(kind, data)
        write(out / f"{kind}.json", data)
    write(out / "inventory.json", evidence["sources"])
    write(out / "story.json", dict(narrative=brief["narrative"], questions=[s["question"] for s in slides]))
    write(out / "design-system.json", read(ROOT / "themes" / (brief["theme"] + ".json")))
    for key, data in dict(brief=brief, evidence=evidence, storyboard=board, trace=trace).items():
        write(out / f"{key}.json", data)
    return brief, trace


def build(project, target, render):
    if target.exists() or target.is_symlink():
        raise ValueError(f"输出已存在，请另选目录 {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".pps-") as tmp:
        stage = Path(tmp)
        brief, trace = prepare(project, stage)
        dist = stage / "dist"
        cmd = ["node", str(ROOT / "studio.cjs"), "--project", str(stage), "--theme",
               brief["theme"], "--out", str(dist)]
        if render:
            cmd.append("--render")
        subprocess.run(cmd, check=True, env={**os.environ, "PYTHON": sys.executable})
        report = read(dist / "verification.json")
        if not report["ok"] or report["rendered"] != render:
            raise ValueError("验证未通过")
        for item, page in zip(trace, report["slides"], strict=True):
            if item["slide"] != page["id"]:
                raise ValueError("导出页序异常")
            item["preview"] = page.get("preview")
        write(stage / "reviews" / "review.json", dict(rendered=render, pages=trace,
              warnings=report["warnings"], visual_review="pending" if render else "not_rendered"))
        from integrity import seal
        seal(stage, "workflow")
        stage.rename(target)
    print(f"发布完成 {target / 'dist/deck.pptx'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    try:
        build(args.project.resolve(), args.out.absolute(), args.render)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")
