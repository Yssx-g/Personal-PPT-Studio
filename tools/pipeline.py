"""Persistent, resumable production stages. No model calls or automatic votes."""
import argparse
from pathlib import Path
import subprocess
import shutil
import secrets
import tempfile

import accept
import art_review
import blind
import compare
import revise
import visual
from workflow import read, write


def start(project, job):
    accept.require(not job.exists() and not job.is_symlink(), "请为本轮选择新目录")
    job.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=job.parent) as tmp:
        root = Path(tmp)
        visual.run(visual.explore, project, root / "explore")
        blind.export(root / "explore", root / "anonymous")
        art_review.prepare(root / "anonymous", root / "chatgpt")
        root.rename(job)


def status(job):
    if (job / "release/acceptance.json").is_file():
        return "已归档交付，编辑分支另行审查"
    if (job / "final/reviews/critic.json").is_file():
        return "终审有待修问题" if accept.assignments(job / "final") else "已有终审记录，待验收"
    if (job / "final").exists():
        return "待独立整套终审"
    if (job / "anonymous/ballot.json").is_file():
        packet = read(job / "anonymous/packet.json")
        votes = read(job / "anonymous/ballot.json")["votes"]
        if any(not any(votes[t]["pass"] for t in page["tokens"]) for page in packet["pages"]):
            return "有页面全部退回，修订上游后另开新轮"
        return "已收票，待选稿"
    accept.require((job / "chatgpt/task.md").is_file(), "没有找到本轮任务")
    return "待 ChatGPT 匿名美术评审"


def resume(job, reply=None):
    run, anonymous, final = job / "explore", job / "anonymous", job / "final"
    if reply:
        art_review.import_review(anonymous, job / "chatgpt", reply)
    accept.require((anonymous / "ballot.json").is_file(), "缺少评审回复，请使用 --reply")
    if "全部退回" in status(job):
        raise ValueError(status(job))
    if (job / "snapshot").exists():
        return review_version(job)
    if not (run / "blind/ballot.json").exists():
        blind.collect(run, anonymous)
    if not final.exists():
        visual.run(visual.select, run, final)
    if not (job / "comparison.html").exists():
        html = compare.compare(run, final)
        with (job / "comparison.html").open("x", encoding="utf8") as file:
            file.write(html)


def branch(job, history):
    final = job / "final"
    from integrity import verify
    accept.require(verify(final)["mode"] == "visual", "需要已选稿的视觉项目")
    deps = {p["slide"]: [f"sources/{p['evidence_id']}.json"] for p in read(final / "trace.json")}
    with tempfile.TemporaryDirectory() as tmp:
        sources = Path(tmp) / "deps.json"
        write(sources, deps)
        return revise.initialize(history, final, theme_file=final / "design-system.json",
                                 sources=sources, render=True)


def resubmit(job, version, context):
    """A locked revision is reviewed as-is. Never reflow or reselect it."""
    manifest = revise.checked(version)
    report = read(version / "dist/verification.json")
    accept.require(report["ok"] and report["rendered"], "需要 --render 的版本")
    tasks = read(context)
    visual.fields(tasks, "audience rubric", "复审")
    accept.require(set(tasks["pages"]) == set(manifest["order"]), "复审任务与页 ID 不匹配")
    accept.require(not job.exists() and not job.is_symlink() and
                   not job.resolve().is_relative_to(version.resolve()), "需要独立的新任务目录")
    job.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=job.parent) as tmp:
        root = Path(tmp)
        snapshot = root / "snapshot"
        shutil.copytree(version, snapshot)
        revise.checked(snapshot)
        packet = dict(audience=tasks["audience"], rubric=tasks["rubric"], pages=[])
        folder = root / "anonymous"
        folder.mkdir()
        for i, sid in enumerate(manifest["order"], 1):
            task = tasks["pages"][sid]
            visual.fields(task, "question beat", sid)
            token = secrets.token_hex(5)
            packet["pages"].append(dict(question=task["question"], beat=task["beat"], tokens=[token]))
            shutil.copyfile(snapshot / f"dist/previews/{i:02}.png", folder / (token + ".png"))
        packet["run"] = visual.signature([manifest, packet])
        write(folder / "packet.json", packet)
        art_review.prepare(folder, root / "chatgpt")
        root.rename(job)


def review_version(job):
    from integrity import seal
    snapshot = job / "snapshot"
    manifest = revise.checked(snapshot)
    packet, images, _, task = art_review.materials(job / "anonymous")
    art_review.check_pack(job / "chatgpt", images, task)
    ballot = read(job / "anonymous/ballot.json")
    accept.require(set(ballot["votes"]) == set(images), "复审票不完整")
    run = packet.pop("run")
    accept.require(run == ballot["run"] == visual.signature([manifest, packet]), "复审版本不匹配")
    for i, page in enumerate(packet["pages"], 1):
        token, = page["tokens"]
        accept.require(ballot["votes"][token]["pass"] is True, f"第 {i} 页退回，请修订后重审")
        accept.require(accept.digest(job / "anonymous" / (token + ".png")) ==
                       accept.digest(snapshot / f"dist/previews/{i:02}.png"), "复审画面已变更")
    def build(source, target):
        shutil.copytree(source / "project", target)
        shutil.copytree(source / "dist", target / "dist")
        write(target / "reviews/art.json", ballot)
        write(target / "revision.json", manifest)
        revise.checked(source)
        seal(target, "revision")
    if not (job / "final").exists():
        visual.run(build, snapshot, job / "final")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("start","status","resume","branch","resubmit","release"):
        cmd = subs.add_parser(name)
        cmd.add_argument("job", type=Path)
        if name == "resubmit":
            cmd.add_argument("version", type=Path)
            cmd.add_argument("context", type=Path)
        if name == "start":
            cmd.add_argument("project", type=Path)
        if name == "resume":
            cmd.add_argument("--reply", type=Path)
        if name == "branch":
            cmd.add_argument("history", type=Path)
    args = parser.parse_args()
    job = args.job
    try:
        if args.action == "start":
            start(args.project, job)
        elif args.action == "resubmit":
            resubmit(job, args.version, args.context)
        elif args.action == "resume":
            resume(job, args.reply)
        elif args.action == "branch":
            print(branch(job, args.history))
        elif args.action == "release":
            accept.deliver(job / "final", job / "release")
        print(status(job))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"阶段未通过：{exc}\n")


if __name__ == "__main__":
    main()
