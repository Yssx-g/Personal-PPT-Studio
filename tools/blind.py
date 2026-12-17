"""Export a reviewer-only directory and import its matching ballot."""
import argparse
from pathlib import Path
import shutil
import tempfile

from visual import read, digest, require, eligible, validated_review, write


def export(run, folder):
    require(not folder.exists() and not folder.is_symlink(), "评审目录必须为新目录")
    require(not folder.resolve().is_relative_to(run.resolve()), "评审目录须独立于构建目录")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp)
        _, _, _, allowed = validated_review(run)
        for name, sha in allowed.items():
            src = run / "blind" / name
            shutil.copyfile(src, stage / name)
            require(digest(stage / name) == sha, "候选文件不匹配")
        stage.rename(folder)


def collect(run, folder):
    packet, groups, outline, allowed = validated_review(run)
    for name, sha in allowed.items():
        require(digest(folder / name) == sha, "送审材料已变化")
    ballot = read(folder / "ballot.json")
    require(ballot["run"] == packet["run"], "选票批次错误")
    eligible(groups, ballot, outline)
    target = run / "blind/ballot.json"
    # Publish the complete ballot atomically without replacing a concurrent winner.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / target.name
        write(staged, ballot)
        try:
            target.hardlink_to(staged)
        except FileExistsError:
            raise ValueError("选票已冻结") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "collect"])
    parser.add_argument("run", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        (export if args.action == "export" else collect)(args.run, args.folder)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(1, f"盲评交接失败：{exc}\n")
