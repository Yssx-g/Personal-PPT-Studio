"""Join independent role handoffs and render through the V0.2 workflow."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from accept import digest, require
from workflow import ROOT, build, index, load, read, snapshot_image, write

ROLES = ("director", "researcher", "strategist", "editor", "art_director",
         "designer", "illustrator", "critic")
MEDIA = {"cover": set(), "metric": set(), "chart": {"labels", "values", "unit", "max"},
         "table": {"rows"}, "image": {"image", "image_sha256"}}


def fields(obj, keys, where):
    for key in keys.split():
        require(isinstance(obj.get(key), str) and obj[key].strip(), f"{where}: 缺少 {key}")


def assemble(project, out):
    parts = {role: read(project / f"{role}.json") for role in ROLES[:-1]}
    director = parts["director"]
    require(director["roles"] == list(ROLES), "八角色名单不完整或顺序错误")
    request = (project / "request.md").read_text(encoding="utf-8").strip()
    require(request and request == director["request"], "需求与导演记录不符")
    research, story, art = (parts[k] for k in ("researcher", "strategist", "art_director"))
    fields(art, "theme font hierarchy spacing guidance", "art_director")
    brief = dict(director["brief"], narrative=story["narrative"])
    write(out / "brief.json", brief)
    load(out, "brief")
    require(brief["theme"] == art["theme"] and
            (read(project / "theme.json") if (project / "theme.json").exists() else
             read(ROOT / "themes" / (brief["theme"] + ".json")))["font"] == art["font"],
            "主题或字体与设计不符")
    order = index(story["slides"], "id")
    for role, data in [("researcher", research["records"])] + [
            (k, parts[k]) for k in ("editor", "designer", "illustrator")]:
        require(data.keys() == order.keys(), f"{role}: 交接页 ID 不一致")
    records, slides, claims = {}, [], []
    for sid, page in order.items():
        evidence = research["records"][sid]
        fields(evidence, "location finding", sid)
        require(evidence["status"] == "verified", f"{sid}: 证据未核验")
        fields(page, "point question transition", sid)
        copy, design, media = (parts[k][sid] for k in ("editor", "designer", "illustrator"))
        fields(design, "visual rationale", sid)
        visual = design["visual"]
        optional = {"highlight", "reference"} if visual == "chart" else set()
        require(visual in MEDIA and set(media) - optional == MEDIA[visual], f"{sid}: 版式与素材不符")
        fields(copy, "title detail notes" + (" figure" if visual == "metric" else ""), sid)
        if visual == "image":
            snapshot_image(project, out, sid, media)
        records[sid] = dict(title=copy["title"], detail=copy["detail"], **media,
                            evidence=evidence, point=page["point"])
        if visual == "metric":
            records[sid]["figure"] = copy["figure"]
        slides.append(dict(id=sid, claim_id=sid, question=page["question"], visual=visual,
                           seconds=page["seconds"], notes=copy["notes"], transition=page["transition"]))
        claims.append(dict(claim_id=sid, evidence_id="records", locator=sid, status=evidence["status"]))
    write(out / "source.json", records)
    source = dict(id="records", file="source.json", sha256=digest(out / "source.json"),
                  kind=research["kind"], origin=research["origin"])
    write(out / "evidence.json", dict(sources=[source], claims=claims))
    write(out / "storyboard.json", dict(slides=slides))
    return parts


def render_team(project, target):
    require(not target.exists() and not target.is_symlink(), "目标已存在")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp)
        require(not (project / "theme.json").exists(), "外部主题请用 visual.py 或 pipeline.py")
        parts = assemble(project, folder)
        result = folder / "result"
        build(folder, result, True)
        for name, data in parts.items():
            write(result / "handoffs" / f"{name}.json", data)
        (result / "handoffs/request.md").write_text(parts["director"]["request"] + "\n", encoding="utf-8")
        from integrity import seal
        seal(result, "team")
        result.rename(target)
    print(f"待独立审查 {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        render_team(args.project, args.out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"交接构建失败：{exc}\n")
