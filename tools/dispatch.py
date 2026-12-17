"""Print independent review assignments for the Director. Never edits a build."""
import argparse
import json
from pathlib import Path
from accept import assignments

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(assignments(args.build), indent=2, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(1, f"无法分派：{exc}\n")
