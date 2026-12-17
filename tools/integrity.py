"""Build-time checksums for local corruption detection, not a digital signature."""
import hashlib
from workflow import read, write


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    files = {}
    for folder in ("dist", "handoffs", "reviews", "sources", "assets"):
        for path in (root / folder).rglob("*"):
            if path.is_symlink():
                raise ValueError(f"不支持符号链接 {path}")
            if path.is_file() and path != root / "reviews/critic.json":
                files[str(path.relative_to(root))] = digest(path)
    for path in root.glob("*.json"):
        if path.name != "integrity.json":
            files[path.name] = digest(path)
    return files


def seal(root, mode):
    write(root / "integrity.json", dict(mode=mode, sha256=inventory(root)))


def verify(root):
    if not (root / "integrity.json").is_file():
        raise ValueError("缺少构建时摘要，请在新目录重建并重新审查")
    record = read(root / "integrity.json")
    mode = record["mode"]
    if mode not in ("visual", "team", "workflow", "revision"):
        raise ValueError("未知构建模式")
    expected = record["sha256"]
    actual = inventory(root)
    changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
    if changed:
        raise ValueError(f"文件与构建摘要不匹配：{changed[0]}")
    if mode in ("visual", "team"):
        for role in ("director", "researcher", "strategist", "editor", "art_director",
                     "designer", "illustrator"):
            if f"handoffs/{role}.json" not in actual:
                raise ValueError(f"缺少交接 {role}")
    if (mode == "visual") != ("reviews/selection.json" in actual):
        raise ValueError("选稿与构建模式不匹配")
    return record
