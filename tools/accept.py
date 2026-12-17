"""Check a Critic report against one rendered build before handing it over."""
import argparse
from integrity import digest, verify
from selection_check import validate
from pathlib import Path
import tempfile
import shutil

from workflow import read, write


def require(condition, message):
    if not condition:
        raise ValueError(message)


def assignments(root):
    """Return open issues grouped by responsible role for a team build."""
    review = read(root / "reviews/critic.json")
    require(review["reviewer"] == "critic", "需要独立 Critic")
    require(review["deck_sha256"] == digest(root / "dist/deck.pptx"), "审查与 PPTX 不匹配")
    elements = {page["id"]: {b["id"] for b in page["blocks"]} | {"notes"}
                for page in read(root / "semantic.json")["slides"]}
    grouped = {}
    for issue in review["issues"]:
        role = issue["owner"]
        require(role in ("researcher", "strategist", "art_director", "designer",
                         "illustrator", "editor"), "修复责任角色无效")
        require(issue["element"] in elements.get(issue["slide"], set()), "问题定位无效")
        require(issue["problem"].strip() and issue["fix"].strip(), "修复说明不完整")
        grouped.setdefault(role, []).append(issue)
    return grouped


def check_selection(root, ids):
    selection = read(root / "reviews/selection.json")
    require(selection["deck_sha256"] == digest(root / "dist/deck.pptx"), "选稿与最终 PPTX 不符")
    outline = read(root / "handoffs/strategist.json")["slides"]
    validate(selection, outline)
    require(ids == [s["id"] for s in outline], "选稿页序不符")
    for i, picked in enumerate(selection["selected"], 1):
        require(digest(root / f"dist/previews/{i:02d}.png") == picked["sha256"], "预览与选稿不符")


def check(root):
    record = verify(root)
    dist = root / "dist"
    verification = read(dist / "verification.json")
    require(verification["ok"] and verification["rendered"] and not verification["errors"],
            "需要已渲染并通过验证的构建")
    critic = read(root / "reviews/critic.json")
    require(critic["deck_sha256"] == digest(dist / "deck.pptx"), "审查与 PPTX 不匹配")
    require(isinstance(critic["reviewer"], str) and critic["reviewer"].strip(), "缺少审查者")
    slides = read(root / "semantic.json")["slides"]
    ids = [page["id"] for page in slides]
    require(ids and ids == [p["id"] for p in verification["slides"]]
            == [p["slide"] for p in critic["pages"]], "审查未覆盖所有页面或页序不符")
    require(all(isinstance(p["note"], str) and p["note"].strip() for p in critic["pages"]),
            "缺少逐页观察")
    for i in range(len(ids)):
        require((dist / f"previews/{i+1:02d}.png").is_file(), "缺少预览")
    if record["mode"] in ("visual", "revision"):
        require(isinstance(critic.get("rhythm_review"), str) and critic["rhythm_review"].strip(),
                "缺少整套节奏复核结论")
    if record["mode"] == "visual":
        check_selection(root, ids)
    if record["mode"] == "revision":
        require(critic["reviewer"] == "critic" and (root / "reviews/art.json").is_file(), "缺少修订审查")
    if (root / "handoffs").is_dir():
        require(not assignments(root), "仍有待修复任务，按 owner 分派后重审")
    require(critic["issues"] == [], "仍有审查问题，请修订并重新送审")
    require(not verification["warnings"] or str(critic.get("warning_review") or "").strip(),
            "请记录验证警告的复核结论")
    return critic


def deliver(root, target):
    require(not (target.exists() or target.is_symlink()), "交付目录已存在")
    critic = check(root)
    sealed = verify(root)["sha256"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)
        for name in ("deck.pptx", "deck.pdf", "overview.png"):
            shutil.copyfile(root / "dist" / name, stage / name)
        if (root / "reviews/selection.json").is_file():
            shutil.copyfile(root / "reviews/selection.json", stage / "selection.json")
        if "dist/deck.html" in sealed:
            shutil.copyfile(root / "dist/deck.html", stage / "deck.html")
            (stage / "svg").mkdir()
            for page in read(root / "semantic.json")["slides"]:
                name = f"svg/{page['id']}.svg"
                require(f"dist/{name}" in sealed, "缺少独立 SVG")
                shutil.copyfile(root / "dist" / name, stage / name)
        hashes = {str(f.relative_to(stage)): digest(f) for f in stage.rglob("*") if f.is_file()}
        for name, sha in hashes.items():
            source = "reviews/" if name == "selection.json" else "dist/"
            require(sha == sealed[source + name], f"交付期间文件已变化 {name}")
        require(hashes["deck.pptx"] == critic["deck_sha256"], "交付文件已变化")
        write(stage / "acceptance.json", dict(sha256=hashes, review=critic,
              warnings=read(root / "dist/verification.json")["warnings"]))
        stage.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        deliver(args.build, args.out)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(1, f"未交付：{exc}\n")
    print(args.out / "deck.pptx")
