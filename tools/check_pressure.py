"""Render a synthetic 30-page deck and check composition penalties."""
from pathlib import Path
from tempfile import mkdtemp

from accept import require
import composition
import visual
from workflow import ROOT, read, write


def main():
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    folder = Path(mkdtemp(prefix="pressure-", dir=build))
    print(folder, flush=True)
    pages, frames = [], []
    for i in range(1, 31):
        sid = f"page{i:02}"
        title = f"模拟压力测试 {i:02}"
        rows, cols = (13, 8) if i % 3 else (3, 3)
        cells = [[f"模拟第{j}列" for j in range(1, cols + 1)]]
        cells.extend([f"{i:02}{r:02}{j:02}" for j in range(1, cols + 1)]
                     for r in range(1, rows))
        pages.append(dict(id=sid, title=title, notes="模拟数据，每页展示五秒。", blocks=[
            dict(id="heading", type="text", style="title", text=title),
            dict(id="grid", type="table", rows=cells)]))
        frames.append(dict(id=sid, regions=[
            dict(id="heading", box=[80, 35, 1120, 85]),
            dict(id="grid", box=[80, 145, 1120, 520])]))

    result = visual.render(folder, "business", dict(title="模拟压力测试", slides=pages),
                           dict(slides=frames))
    dist = folder / "dist"
    groups = []
    for page, scene, check in zip(pages, read(dist / "scene.json")["slides"],
                                  result["slides"], strict=True):
        sid = page["id"]
        require(sid == scene["id"] == check["id"] and (dist / check["preview"]).is_file(),
                f"{sid} 渲染页不匹配")
        groups.append([dict(id=sid, token=sid, score=0, visual="table", seconds=5,
                            layout=composition.layout(scene), density=composition.density(scene))])
    _, report = composition.choose(groups)
    report["purpose"] = "工程诊断，每页单候选零分占位，未经盲评。"
    write(folder / "pressure.json", report)
    selected = report["pages"]
    require(len(selected) == 30 and report["totalSeconds"] == 150, "页数或时长错误")
    require(report["composition"]["distinctLayouts"] == 1, "布局发生变化")
    dense = min(p["density"] for i, p in enumerate(selected, 1) if i % 3)
    sparse = max(p["density"] for p in selected[2::3])
    require(dense > .6 >= sparse, "密疏表格未跨越高密度阈值")
    for i, page in enumerate(selected, 1):
        costs = page["penalties"]
        require(costs.get("shortExposure", 0) > 0, f"第{i}页缺少短时扣分")
        require((costs.get("consecutiveDense", 0) > 0) == (i % 3 == 2),
                f"第{i}页连续高密度扣分异常")
    print(f"30 页通过，密页最低 {dense}，疏页最高 {sparse}，报告 {folder / 'pressure.json'}")


if __name__ == "__main__":
    main()
