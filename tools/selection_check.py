"""Validate archived blind ballots and replay the storyboard optimization."""
import json
import re

from rhythm import choose
import composition


def layout_family(candidate):
    name = candidate["name"]
    if name == "baseline":
        return "columns" if candidate["visual"] in ("metric", "image") else "left"
    if candidate["visual"] == "table":
        return "center"
    if candidate["visual"] == "image":
        return "reverse"
    return "columns" if name == "split" else "center"


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _vote(vote, token):
    score = vote["score"]
    _check(type(vote["pass"]) is bool and type(score) in (int, float)
           and 0 <= score <= 100, f"{token}: 盲评分数或判定无效")
    _check(isinstance(vote["reason"], str) and vote["reason"].strip(),
           f"{token}: 缺少盲评理由")


def _replay(selection, outline):
    algorithm = selection.get("algorithm", "legacy")
    _check(algorithm in ("legacy", "geometry-1"), "未知选稿算法")
    geometric = algorithm == "geometry-1"
    votes = selection["votes"]
    groups = selection["candidates"]
    _check(isinstance(outline, list) and isinstance(groups, list)
           and isinstance(votes, dict), "选稿结构无效")
    seen, ids = set(), set()
    eligible = []
    for step, group in zip(outline, groups, strict=True):
        sid, key, seconds = step["id"], step["key"], step["seconds"]
        _check(isinstance(sid, str) and sid.strip() and sid not in ids, "页 ID 无效或重复")
        ids.add(sid)
        _check(type(seconds) is int and seconds > 0, f"{sid}: 讲解时长无效")
        _check(type(key) is bool and isinstance(group, list)
               and (2 <= len(group) <= 3 if key else len(group) == 1), f"{sid}: 候选数量不符")
        hashes, names = set(), set()
        options = []
        for c in group:
            token, sha, name = c["token"], c["sha256"], c["name"]
            _check(c["id"] == sid, f"{sid}: 候选错页")
            _check(isinstance(token, str) and token.strip() and token not in seen,
                   f"{sid}: 候选 token 无效或重复")
            seen.add(token)
            _check(re.fullmatch("[0-9a-f]{64}", sha) and sha not in hashes,
                   f"{sid}: 候选预览哈希无效或重复")
            hashes.add(sha)
            _check(name in (("baseline", "split", "focus", "art1", "art2") if geometric else ("baseline", "split", "focus")) and name not in names,
                   f"{sid}: 候选名称无效或重复")
            names.add(name)
            _check(c["visual"] in ("cover", "metric", "image", "chart", "table")
                   and c["visual"] == group[0]["visual"] and (isinstance(c["layout"], str) and c["layout"].strip()
                       if geometric else c["layout"] == layout_family(c)),
                   f"{sid}: 候选版式不一致")
            _check(type(c["density"]) in (int, float) and 0 <= c["density"] <= 1,
                   f"{sid}: 候选密度无效")
            _check(token in votes, f"{sid}: 盲评候选不完整")
            vote = votes[token]
            _vote(vote, token)
            if vote["pass"]:
                options.append(dict(c, score=vote["score"], seconds=seconds,
                                    comparison=step.get("comparison")))
        if names & {"art1", "art2"}:
            _check(names == {"baseline","art1","art2"}, f"{sid}: 美术方向不完整")
        _check("baseline" in names, f"{sid}: 缺少基准候选")
        _check(options, f"{sid}: 候选全部退回")
        eligible.append(options)
    _check(set(votes) == seen, "盲评含未知候选")
    tokens, report = (composition.choose if geometric else choose)(eligible)
    selected = []
    for token, group in zip(tokens, eligible, strict=True):
        winner = next(c for c in group if c["token"] == token)
        selected.append({k: winner[k] for k in ("id", "token", "name", "sha256")})
    _check(selection["selected"] == selected, "选稿记录与节奏重算不一致")
    # JSON distinguishes booleans from 0/1, unlike Python container equality.
    _check(json.dumps(selection["rhythm"], sort_keys=True, allow_nan=False)
           == json.dumps(report, sort_keys=True, allow_nan=False), "节奏报告与重算不一致")


def validate(selection, outline):
    """Raise ValueError for malformed records or inconsistent selection results."""
    try:
        _replay(selection, outline)
    except (KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"选稿数据无效: {exc}") from exc
