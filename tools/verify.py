#!/usr/bin/env python3
"""Check a Personal PPT Studio build. Use --render to exercise LibreOffice."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import posixpath
import shutil
import subprocess
import tempfile
import unicodedata
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from zipfile import ZipFile


NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "svg": "http://www.w3.org/2000/svg",
}


def compact(text):
    """Normalize typographical variants and ignore line wrapping."""
    return "".join(unicodedata.normalize("NFKC", str(text)).split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_links(archive, report):
    names = set(archive.namelist())
    require(len(names) == len(archive.infolist()), "Duplicate ZIP member")
    broken = archive.testzip()
    require(broken is None, f"ZIP CRC check failed: {broken}")
    require("[Content_Types].xml" in names, "Missing [Content_Types].xml")
    docs = {name: ET.fromstring(archive.read(name))
            for name in names if name.endswith((".rels", ".xml"))}
    links = {}
    for name, root in docs.items():
        if not name.endswith(".rels"):
            continue
        base, filename = posixpath.split(name)
        require(posixpath.basename(base) == "_rels", f"Bad .rels path: {name}")
        folder = posixpath.dirname(base)
        owner = posixpath.join(folder, filename[:-5])
        require(not owner or owner in names, f"Missing relationship owner: {owner}")
        links[owner] = {}
        for rel in root:
            rid = rel.attrib["Id"]
            require(rid not in links[owner], f"Duplicate {rid} in {name}")
            target = rel.attrib["Target"]
            if rel.get("TargetMode") == "External":
                links[owner][rid] = None
                continue
            path = unquote(target.split("#", 1)[0])
            path = posixpath.normpath(posixpath.join(folder, path)).lstrip("/")
            require(path in names, f"Missing target {path} in {name}")
            links[owner][rid] = path
    for name, doc in docs.items():
        for element in doc.iter():
            for attr, rid in element.attrib.items():
                if attr.startswith("{" + NS["r"] + "}") and rid:
                    require(rid in links.get(name, {}), f"Unresolved {rid} in {name}")
    report["relationships"] = sum(map(len, links.values()))
    return docs, links


def check_text(items, actual, label, errors):
    # Count repeated labels too, even if they were split into several runs.
    haystack = compact(actual)
    for expected, count in Counter(map(compact, items)).items():
        if expected and haystack.count(expected) < count:
            errors.append(f"{label}: missing text or repetition {expected[:75]!r}")


def text_items(slide):
    for el in slide["elements"]:
        if el["type"] == "text":
            yield el["text"]
        elif el["type"] == "table":
            for row in el["rows"]:
                yield from row


def chart_labels(el):
    values = el["values"]
    fixed = (el.get("highlight") and any(float(v) % 1 for v in values)
             and all((float(v) * 10).is_integer() and abs(v * 10) < 2**53 for v in values))
    labels = [(f"{v:.1f}" if fixed else str(v)) + el["unit"] for v in values]
    if "reference" in el:
        labels.append(str(el["reference"]) + el["unit"])
    return labels


def check_svg(out, slide, errors):
    sid = slide["id"]
    require(Path(sid).name == sid, f"Invalid slide id {sid!r}")
    root = ET.parse(out / "svg" / f"{sid}.svg").getroot()
    require(root.tag == "{" + NS["svg"] + "}svg", f"{sid}: missing SVG root")
    viewport = list(map(float, root.attrib["viewBox"].replace(",", " ").split()))
    require(viewport == [0, 0, 1280, 720], f"{sid}: SVG viewBox {viewport}")
    visible = "".join("".join(t.itertext()) for t in root.findall(".//svg:text", NS))
    check_text(text_items(slide), visible, f"{sid} SVG", errors)
    images = root.findall(".//svg:image", NS)
    require(len(images) == sum(e["type"] == "image" for e in slide["elements"]),
            f"{sid}: missing or extra SVG images")
    for el in slide["elements"]:
        if el["type"] == "chart":
            check_text(el["labels"], visible, f"{sid} SVG chart", errors)
            check_text(chart_labels(el),
                       visible, f"{sid} SVG values", errors)


def check_chart(doc, element, label, errors):
    series = doc.findall(".//c:ser", NS)
    if len(series) != 1:
        errors.append(f"{label}: expected a single series")
        return

    def vector(key):
        points = series[0].findall(f"c:{key}//c:pt", NS)
        return [p.findtext("c:v", namespaces=NS)
                for p in sorted(points, key=lambda point: int(point.attrib["idx"]))]

    if list(map(compact, vector("cat"))) != list(map(compact, element["labels"])):
        errors.append(f"{label}: category data differs")
    if list(map(Decimal, vector("val"))) != [Decimal(str(n)) for n in element["values"]]:
        errors.append(f"{label}: numeric data differs")


def verify(out, slides, report):
    with ZipFile(out / "deck.pptx") as archive:
        docs, links = check_links(archive, report)
    main = "ppt/presentation.xml"
    require(main in links.get("", {}).values(), "Invalid main relationship")
    presentation = docs[main]
    refs = presentation.findall("./p:sldIdLst/p:sldId", NS)
    require(len(refs) == len(slides) > 0, f"Slide count mismatch: {len(refs)} vs {len(slides)}")
    size = presentation.find("p:sldSz", NS)
    require(size is not None and abs(int(size.get("cx")) / int(size.get("cy")) - 16/9) < 0.001,
            "Expected 16:9 slides")
    errors = report["errors"]
    for slide, ref in zip(slides, refs):
        sid = slide["id"]
        part = links[main][ref.attrib["{" + NS["r"] + "}id"]]
        doc = docs[part]
        check_svg(out, slide, errors)
        elements = slide["elements"]
        counts = Counter(el["type"] for el in elements)
        objects = {"chart": doc.findall(".//c:chart", NS),
                   "image": doc.findall(".//p:pic", NS),
                   "table": doc.findall(".//a:tbl", NS)}
        for kind, found in objects.items():
            if len(found) != counts[kind]:
                errors.append(f"{sid}: expected {counts[kind]} native {kind}, got {len(found)}")
        for picture in objects["image"]:
            blip = picture.find(".//a:blip", NS)
            require(blip is not None and links[part].get(blip.get("{" + NS["r"] + "}embed")),
                    f"{sid}: missing embedded image")
        expected_charts = [el for el in elements if el["type"] == "chart"]
        for chart_ref, expected in zip(objects["chart"], expected_charts):
            chart = docs[links[part][chart_ref.attrib["{" + NS["r"] + "}id"]]]
            check_chart(chart, expected, f"{sid}/{expected['id']}", errors)
        visible = "".join(t.text or "" for t in doc.findall(".//a:t", NS))
        check_text(text_items(slide), visible, f"{sid} PPTX", errors)
        if slide.get("notes"):
            note = next((p for p in links[part].values()
                         if p and p.startswith("ppt/notesSlides/")), None)
            require(note, f"{sid}: missing speaker notes")
            check_text([slide["notes"]], "".join(docs[note].itertext()), f"{sid} notes", errors)
        report["slides"].append({"id": sid, **{k: len(v) for k, v in objects.items()}})


def render(out, slides, report):
    try:
        import pymupdf as fitz
    except ModuleNotFoundError as exc:
        if exc.name != "pymupdf":
            raise
        import fitz  # Older PyMuPDF releases
    from PIL import Image, ImageDraw

    binary = shutil.which("soffice") or shutil.which("libreoffice")
    require(binary, "Install LibreOffice or run without --render")
    with tempfile.TemporaryDirectory() as tmp:
        profile = (Path(tmp) / "profile").as_uri()
        cmd = [binary, f"-env:UserInstallation={profile}", "--headless",
               "--convert-to", "pdf", "--outdir", tmp, str(out / "deck.pptx")]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        pdf = Path(tmp) / "deck.pdf"
        require(proc.returncode == 0 and pdf.exists(),
                f"LibreOffice conversion failed: {proc.stdout} {proc.stderr}")
        shutil.copyfile(pdf, out / "deck.pdf")
    previews = out / "previews"
    previews.mkdir(exist_ok=True)
    cols = min(3, len(slides))
    overview = Image.new("RGB", (cols * 400, ((len(slides)+cols-1)//cols)*246), "#dedfe3")
    draw = ImageDraw.Draw(overview)
    with fitz.open(out / "deck.pdf") as pdf:
        require(len(pdf) == len(slides), "PDF slide count differs from scene")
        for i, (page, slide) in enumerate(zip(pdf, slides)):
            sid = slide["id"]
            rect = page.rect
            pix = page.get_pixmap(matrix=fitz.Matrix(1280/rect.width, 720/rect.height),
                                  colorspace=fitz.csRGB, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if image.size != (1280, 720):
                image = image.resize((1280, 720), Image.Resampling.LANCZOS)
            path = previews / f"{i+1:02d}.png"
            image.save(path)
            x, y = (i % cols)*400+8, (i // cols)*246+6
            overview.paste(image.resize((384, 216), Image.Resampling.LANCZOS), (x, y))
            draw.text((x, y+217), f"{i+1:02d}", fill="#212735")
            report["slides"][i]["preview"] = path.relative_to(out).as_posix()
            # Some PDF exporters reorder runs. Missing glyphs are a stronger
            # signal than a lost substring, but cannot detect all clipping.
            text = compact(page.get_text())
            expected = list(text_items(slide))
            for el in slide["elements"]:
                if el["type"] == "chart":
                    expected.extend(el["labels"])
                    # Native chart numbers may be rounded or localized.
                    check_text(chart_labels(el),
                               text, f"{sid} PDF chart labels", report["warnings"])
            missing = Counter(compact("".join(expected))) - Counter(text)
            if missing:
                report["errors"].append(f"{sid}: PDF missing glyphs {''.join(missing.elements())[:60]!r}")
            else:
                check_text(expected, text, f"{sid} PDF extraction order", report["warnings"])
            bleed = rect + (-2, -2, 2, 2)
            for word in page.get_text("words", clip=fitz.INFINITE_RECT()):
                if not bleed.contains(fitz.Rect(word[:4])):
                    report["warnings"].append(f"{sid}: inspect edge text {word[4][:60]!r}")
                    break
    overview.save(out / "overview.png")
    report["rendered"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    out = args.outdir.resolve()
    if not out.is_dir():
        parser.error(f"Not a build directory: {out}")
    report = {"rendered": False, "slides": [], "errors": [], "warnings": []}
    try:
        slides = json.loads((out / "scene.json").read_text(encoding="utf-8"))["slides"]
        verify(out, slides, report)
        if args.render and not report["errors"]:
            render(out, slides, report)
    except Exception as exc:
        report["errors"].append(f"{type(exc).__name__}: {exc}")
    report["ok"] = not report["errors"]
    (out / "verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key in ("errors", "warnings"):
        for message in report[key]:
            print(f"{key}: {message}")
    print(f"{'PASS' if report['ok'] else 'FAIL'}: {len(report['slides'])} slides, "
          f"rendered={report['rendered']}, {len(report['warnings'])} warnings")
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
