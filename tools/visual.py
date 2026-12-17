"""V0.3: render anonymous candidates, then assemble a reviewed sequence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

from accept import digest, require
from integrity import seal
from selection_check import validate
from directions import compose_art, load_directions
from composition import layout as geometry, density, choose
from team import assemble, fields
from workflow import ROOT, prepare, read, write


def signature(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def content(page):
    # Only typographic attributes and decorative shapes may differ.
    return dict(page, blocks={b["id"]: {k: v for k, v in b.items()
                if k not in ("tone", "style", "align")} for b in page["blocks"]
                if b["type"] not in ("line", "rect")})


def render(folder, theme, semantic, layout):
    write(folder / "semantic.json", semantic)
    write(folder / "layout.json", layout)
    dist = folder / "dist"
    theme_args = ["--theme-file", str(folder / "design-system.json")] if (folder / "design-system.json").exists() else ["--theme", theme]
    subprocess.run(["node", str(ROOT / "studio.cjs"), "--project", str(folder),
                    *theme_args, "--out", str(dist), "--render"],
                   check=True, env={**os.environ, "PYTHON": sys.executable})
    result = read(dist / "verification.json")
    require(result["ok"] and result["rendered"] and not result["errors"], "实际渲染失败")
    return result


def explore(project, root):
    from variants import variant
    raw, base = root / "inputs", root / "base"
    parts = assemble(project, raw)
    brief, trace = prepare(raw, base)
    if (project / "theme.json").exists():
        from revise import load_style
        style = load_style(brief["theme"], project / "theme.json")
        require(style["font"] == parts["art_director"]["font"], "外部主题字体与设计不符")
        write(base / "design-system.json", style)
    for role, data in parts.items():
        write(base / "handoffs" / f"{role}.json", data)
    (base / "handoffs/request.md").write_text(parts["director"]["request"] + "\n", encoding="utf-8")
    semantic, layout = read(base / "semantic.json"), read(base / "layout.json")
    outline = parts["strategist"]["slides"]
    groups = {s["id"]: [] for s in outline}
    fields(parts["art_director"], "rubric", "art_director")
    for step in outline:
        fields(step, "beat", step["id"])
        if "comparison" in step:
            fields(step, "comparison", step["id"])
        require(type(step.get("key")) is bool, f'{step["id"]}: 缺少关键页标记')
    art = load_directions(project, base, outline)
    for name in ("baseline", "split", "focus"):
        pages, frames = [], []
        for step, page, frame in zip(outline, semantic["slides"], layout["slides"], strict=True):
            sid = step["id"]
            visual = parts["designer"][sid]["visual"]
            if name != "baseline":
                if not step["key"]:
                    continue
                if sid in art:
                    alt, frame = compose_art(page, frame, art[sid][int(name == "focus")])
                else:
                    alt, frame = variant(page, frame, visual, name)
                facts = content(alt)
                if sid in art and "artwork" in art[sid][int(name == "focus")]:
                    del facts["blocks"]["artwork"]
                require(content(page) == facts, f"{sid}: 候选改变内容")
                page = alt
            pages.append(page)
            frames.append(frame)
        if not pages:
            continue
        folder = root / "directions" / name
        if (base / "assets").exists():
            shutil.copytree(base / "assets", folder / "assets")
        write(folder / "design-system.json", read(base / "design-system.json"))
        result = render(folder, brief["theme"], dict(semantic, slides=pages), dict(slides=frames))
        dist = folder / "dist"
        scenes = read(dist / "scene.json")["slides"]
        for page, frame, scene, check in zip(pages, frames, scenes, result["slides"], strict=True):
            sid = page["id"]
            require(sid == scene["id"] == check["id"], "错页")
            png = dist / check["preview"]
            sha = digest(png)
            if any(c["sha256"] == sha for c in groups[sid]):
                continue
            token = secrets.token_hex(5)
            groups[sid].append(dict(token=token, sha256=sha, page=page, frame=frame,
                name=({"split":"art1", "focus":"art2"}.get(name, name) if sid in art else name), layout=geometry(scene), png=str(png.relative_to(root)), density=density(scene),
                visual=parts["designer"][sid]["visual"], id=sid))
    packet = dict(rubric=parts["art_director"]["rubric"], audience=brief["audience"], pages=[])
    blind = root / "blind"
    blind.mkdir()
    for step in outline:
        group = groups[step["id"]]
        require(len(group) >= (2 if step["key"] else 1), f'{step["id"]}: 独立候选不足')
        if step["id"] in art:
            require(len(group) == 3, f'{step["id"]}: 美术方向渲染重复')
        tokens = [c["token"] for c in group]
        secrets.SystemRandom().shuffle(tokens)
        packet["pages"].append(dict(question=step["question"], beat=step["beat"], tokens=tokens))
    for c in sorted((c for g in groups.values() for c in g), key=lambda c: c["token"]):
        shutil.copyfile(root / c["png"], blind / (c["token"] + ".png"))
    # Commit to the exact candidates and inputs without disclosing the mapping.
    manifest = dict(groups=list(groups.values()), files={
        str(f.relative_to(base)): digest(f) for f in base.rglob("*") if f.is_file()})
    packet["run"] = signature(manifest)
    write(root / "private.json", manifest)
    write(blind / "packet.json", packet)


def eligible(groups, ballot, outline):
    votes = ballot["votes"]
    tokens = {c["token"] for group in groups for c in group}
    require(set(votes) == tokens, "盲评候选不完整或含未知项")
    valid = []
    for group, step in zip(groups, outline, strict=True):
        options = []
        for c in group:
            token = c["token"]
            vote = votes[token]
            fields(vote, "reason", token)
            require(type(vote["pass"]) is bool and type(vote["score"]) in (int, float)
                    and 0 <= vote["score"] <= 100, "盲评分数或判定无效")
            if vote["pass"]:
                options.append(dict(token=token, id=c["id"], layout=c["layout"],
                                    visual=c["visual"], density=c["density"],
                                    score=vote["score"], seconds=step["seconds"],
                                    comparison=step.get("comparison")))
        require(options, f'{step["id"]}: 候选全部退回，须修复后重新盲评')
        valid.append(options)
    return valid


def validated_review(root):
    manifest = read(root / "private.json")
    packet_path = root / "blind/packet.json"
    require(not packet_path.is_symlink(), "盲评任务文件无效")
    packet_sha = digest(packet_path)
    packet = read(packet_path)
    require(digest(packet_path) == packet_sha, "盲评包已变化")
    require(set(packet) == {"rubric", "audience", "pages", "run"}, "盲评包字段异常")
    require(packet["run"] == signature(manifest), "盲评版本不匹配")
    base = root / "base"
    actual = {str(f.relative_to(base)): digest(f) for f in base.rglob("*") if f.is_file()}
    require(actual == manifest["files"], "交接或素材已变化，需要重新送评")
    groups = manifest["groups"]
    outline = read(base / "handoffs/strategist.json")["slides"]
    require(packet["rubric"] == read(base / "handoffs/art_director.json")["rubric"] and
            packet["audience"] == read(base / "brief.json")["audience"], "盲评标准已变化")
    allowed = {"packet.json": packet_sha}
    for group, task, step in zip(groups, packet["pages"], outline, strict=True):
        require(set(task) == {"question", "beat", "tokens"} and isinstance(task["tokens"], list),
                "盲评任务字段异常")
        require(all(task[key] == step[key] for key in ("question", "beat")), "盲评任务已变化")
        require(sorted(task["tokens"]) == sorted(c["token"] for c in group), "盲评页分组已变化")
        for c in group:
            require(re.fullmatch("[0-9a-f]{10}", c["token"]), "匿名编号无效")
            name = c["token"] + ".png"
            image = root / "blind" / name
            require(name not in allowed, "匿名编号重复")
            require(not image.is_symlink() and digest(image) == c["sha256"]
                    == digest(root / c["png"]), "盲评图已变化")
            allowed[name] = c["sha256"]
    return packet, groups, outline, allowed


def select(root, target):
    packet, groups, outline, _ = validated_review(root)
    ballot = read(root / "blind/ballot.json")
    require(ballot["run"] == packet["run"], "盲评版本不匹配")
    base = root / "base"
    tokens, report = choose(eligible(groups, ballot, outline))
    selected = [next(c for c in group if c["token"] == token)
                for group, token in zip(groups, tokens, strict=True)]
    shutil.copytree(base, target)
    semantic = read(target / "semantic.json")
    semantic["slides"] = [c["page"] for c in selected]
    layout = dict(slides=[c["frame"] for c in selected])
    result = render(target, read(target / "brief.json")["theme"], semantic, layout)
    trace = read(target / "trace.json")
    for c, item, verified in zip(selected, trace, result["slides"], strict=True):
        sid = c["id"]
        require(sid == verified["id"] == item["slide"], "成稿页序异常")
        item["preview"] = verified["preview"]
        require(digest(target / "dist" / verified["preview"]) == c["sha256"],
                f"{sid}: 成稿与盲评预览不一致")
        path = target / "content" / f"{sid}.json"
        write(path, dict(read(path), page=c["page"]))
        write(target / "wireframes" / f"{sid}.json", c["frame"])
    write(target / "reviews/review.json", dict(rendered=True, pages=trace,
          warnings=result["warnings"], visual_review="pending"))
    write(target / "reviews/selection.json", dict(run=packet["run"], rhythm=report, algorithm="geometry-1",
          deck_sha256=digest(target / "dist/deck.pptx"),
          candidates=[[dict(id=c["id"], token=c["token"], name=c["name"], sha256=c["sha256"],
                            visual=c["visual"], density=c["density"], layout=c["layout"])
                       for c in group] for group in groups],
          votes=ballot["votes"], selected=[{k:c[k] for k in ("id","token","name","sha256")}
                                         for c in selected]))
    validate(read(target / "reviews/selection.json"), outline)
    seal(target, "visual")


def run(action, project, out):
    require(not out.exists() and not out.is_symlink(), "目标已存在，请使用新目录")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / "result"
        action(project, stage)
        stage.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["explore", "select"])
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(explore if args.action == "explore" else select, args.input, args.out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"未发布：{exc}\n")
    print(args.out)
