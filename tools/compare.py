"""Export a self-contained visual comparison after voting."""
import argparse
from base64 import b64encode
from html import escape
from pathlib import Path

from accept import digest, require
from workflow import read


def compare(run, final):
    report = read(final / "reviews/selection.json")
    require(read(run / "blind/packet.json")["run"] == report["run"], "评审批次不符")
    title = escape(read(final / "brief.json")["title"])
    html = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{font:16px/1.6 system-ui,sans-serif;color:#163343;background:#f4f6f7;margin:4%}
h1{line-height:1.3}h2{margin:2em 0 .5em;font-size:1.15rem}
section{display:flex;gap:18px;flex-wrap:wrap}
article{background:white;border:2px solid #dde5e8;flex:1;min-width:min(300px,90vw)}
img{width:100%;display:block}p{margin:.8rem 1rem}article b{float:right}
.win{border-color:#018666}.win b{color:#067453}.fail b{color:#af321f}
a{display:block;cursor:zoom-in}dialog{padding:0;width:min(94vw,1280px);border:0;cursor:zoom-out}
dialog::backdrop{background:#102133aa}
</style>""", f"<title>{title}</title><h1>{title}</h1>",
            "盲评后对照 · 点击图片放大，再次点击关闭。分数为单页盲评分，整套选稿同时考虑相邻版式和阅读负担。"]
    labels = {"baseline":"原版", "split":"分栏", "focus":"聚焦", "art1":"美术方向一", "art2":"美术方向二"}
    stability = {s["id"]: s for s in report["rhythm"].get("stability", [])}
    for i, (choices, pick, row) in enumerate(zip(report["candidates"], report["selected"],
                                               report["rhythm"]["pages"], strict=True), 1):
        caption = "普通页" if len(choices) == 1 else "关键页"
        if change := stability.get(row["id"]):
            caption += f' · 排除入选稿后整套低 {change["margin"]:g} 分'
            if change["close"]:
                caption += " · 分差小，需复核"
        if row["score"] < row["bestBlindScore"]:
            caption += " · 考虑相邻页节奏后改选"
        html.append(f'<h2>{i:02d}　{caption}　{row["seconds"]} 秒</h2><section>')
        for c in choices:
            vote = report["votes"][c["token"]]
            state, label = ("win", "入选") if c["token"] == pick["token"] else (
                ("", "备选") if vote["pass"] else ("fail", "退回"))
            name = labels[c["name"]]
            if c["name"] == "split" and c["visual"] in ("table", "chart"):
                name = "底栏结论"
            image = run / "blind" / (c["token"] + ".png")
            require(digest(image) == c["sha256"], "候选图片已变化")
            data = b64encode(image.read_bytes()).decode()
            html.append(f'<article class="{state}"><a href="#large"><img alt="第{i}页" src="data:image/png;base64,{data}"></a>'
                        f'<p><b>{label}</b>{name} · {vote["score"]} 分</p>'
                        f'<p>{escape(vote["reason"])}</p></article>')
        html.append("</section>")
    html.append("""<dialog id="large"><img alt="候选大图"></dialog><script>
const d=document.querySelector('dialog');
document.querySelectorAll('a').forEach(a=>a.onclick=e=>{
 e.preventDefault(); d.firstChild.src=a.firstChild.src; d.showModal()
});d.onclick=()=>d.close()</script></html>""")
    return "".join(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    data = compare(args.run, args.final)
    with args.out.open("x", encoding="utf-8") as output:
        output.write(data)
