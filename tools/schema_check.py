"""Validate a deck file offline with its bundled Draft 2020-12 schema."""
import argparse
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def finite(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"invalid number {token}")
    return value


def check_data(kind, data):
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / f"{kind}.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    error = next(validator.iter_errors(data), None)
    if error:
        if error.validator == "oneOf" and isinstance(error.instance, dict):
            tag = error.instance.get("type")
            for index, branch in enumerate(error.validator_value):
                if branch["$ref"].split("/")[-1] == tag:
                    error = next(e for e in error.context if e.schema_path[0] == index)
                    break
            else:
                raise ValueError(f"{error.json_path}: missing or unknown type {tag!r}")
        raise ValueError(f"{error.json_path}: {error.message[:240]}")

    key = {"semantic": "blocks", "scene": "elements", "layout": "regions"}[kind]
    slides = data["slides"]
    if len({s["id"] for s in slides}) != len(slides):
        raise ValueError("duplicate slide id")
    for slide in slides:
        seen = set()
        for item in slide[key]:
            location = f"{slide['id']}/{item['id']}"
            if item["id"] in seen:
                raise ValueError(f"{location}: duplicate id")
            seen.add(item["id"])
            if "rows" in item and len({len(row) for row in item["rows"]}) != 1:
                raise ValueError(f"{location}: inconsistent table row lengths")
            if "labels" in item and len(item["labels"]) != len(item["values"]):
                raise ValueError(f"{location}: chart label and value counts differ")
            if kind == "layout":
                x, y, w, h = item["box"]
            elif kind == "scene":
                x, y, w, h = (item[k] for k in "xywh")
                if item["type"] != "line" and min(w, h) == 0:
                    raise ValueError(f"{location}: zero dimension on non-line element")
            else:
                continue
            if w == h == 0 or x + w > 1280.000001 or y + h > 720.000001:
                raise ValueError(f"{location}: empty or out-of-bounds box")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["semantic", "layout", "scene"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                          parse_float=finite, parse_constant=finite)
        check_data(args.kind, data)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f"{args.path}: {error}\n")
    print(f"{args.path}: valid {args.kind}")


if __name__ == "__main__":
    main()
