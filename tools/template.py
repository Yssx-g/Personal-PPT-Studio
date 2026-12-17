"""Inspect a PowerPoint template and optionally apply its master to a Studio deck."""
import argparse
import hashlib
import json
import posixpath
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, BadZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
PRES = "ppt/presentation.xml"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
MASTER = "ppt/slideMasters/slideMaster1.xml"
THEME = "ppt/theme/theme1.xml"
LAYOUT = "ppt/slideLayouts/slideLayout1.xml"
TYPES = "[Content_Types].xml"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def xml(z, part, tag=None):
    data = z.read(part)
    check(b'<!DOCTYPE' not in data and b'\x00' not in data, f"仅支持无 DTD 的 UTF-8 XML：{part}")
    root = ET.fromstring(data)
    if tag:
        prefix, name = tag.split(":")
        check(root.tag == f"{{{NS[prefix]}}}{name}", f"部件类型不符：{part}")
    return root


def package_xml(root):
    # LibreOffice expects the OPC namespace as the default on package metadata.
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return (data.replace(b"xmlns:ns0=", b"xmlns=")
            .replace(b"<ns0:", b"<").replace(b"</ns0:", b"</"))


def relpart(part):
    folder, name = posixpath.split(part)
    return f"{folder}/_rels/{name}.rels"


def targets(z, part, kind):
    return {e.attrib["Id"]: resolve(part, e) for e in xml(z, relpart(part))
            if e.get("Type") == REL + "/" + kind}


def resolve(part, e):
    check(e.get("TargetMode", "Internal") == "Internal", "不支持外部模板关系")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(part), e.attrib["Target"]))
    return path.lstrip("/")


def linked(z, part, root, kind):
    links = targets(z, part, kind)
    tag = kind.replace("slide", "sld") + "Id"
    return [links[e.attrib[f"{{{REL}}}id"]] for e in root.findall(f"p:{tag}Lst/p:{tag}", NS)]


def size(z):
    names = z.namelist()
    check(len(names) == len(set(names)), "存在重名部件")
    check(sum(i.file_size for i in z.infolist()) <= 256 * 1024**2, "解压后超过 256 MiB")
    node = xml(z, PRES, "p:presentation").find("p:sldSz", NS)
    check(node is not None, "缺少幻灯片尺寸")
    dims = [int(node.attrib[k]) for k in ("cx", "cy")]
    check(min(dims) > 0, "幻灯片尺寸无效")
    return dims


def rgb(node):
    if node is not None:
        value = node.get("lastClr", node.get("val", ""))
        if re.fullmatch("[A-Fa-f0-9]{6}", value):
            return "#" + value.upper()


def describe(root, part):
    common = root.find("p:cSld", NS)
    check(common is not None, f"缺少 cSld：{part}")
    slots = [{"type": ph.get("type", "obj"), "idx": ph.get("idx", "0")}
             for ph in common.findall(".//p:ph", NS)]
    return dict(part=part, name=common.get("name", ""), type=root.get("type"), placeholders=slots)


def inspect_master(z, part):
    root = xml(z, part, "p:sldMaster")
    item = describe(root, part)
    themes = list(targets(z, part, "theme").values())
    check(len(themes) == 1, "母版需关联唯一主题")
    theme = xml(z, themes[0], "a:theme")
    palette = {}
    for entry in theme.findall("a:themeElements/a:clrScheme/*", NS):
        color = rgb(entry.find("*"))
        if color:
            palette[entry.tag.split("}")[-1]] = color
    fonts = {}
    for role in ("majorFont", "minorFont"):
        fonts[role] = {n.get("script", n.tag.split("}")[-1]): n.get("typeface")
                       for n in theme.findall(f"a:themeElements/a:fontScheme/a:{role}/*", NS)
                       if n.get("typeface")}
    mapping = root.find("p:clrMap", NS)
    layouts = [describe(xml(z, path, "p:sldLayout"), path)
               for path in linked(z, part, root, "slideLayout")]
    bg = root.find("p:cSld/p:bg/p:bgPr/a:solidFill/*", NS)
    if bg is None:
        bg = root.find("p:cSld/p:bg/p:bgRef/*", NS)
    item.update(theme=dict(part=themes[0], name=theme.get("name"), palette=palette, fonts=fonts),
                colorMap=mapping.attrib if mapping is not None else {}, layouts=layouts,
                background=rgb(bg) or (bg.get("val") if bg is not None else None))
    return item


def style(master, warnings):
    base = json.loads((ROOT / "themes/minimal.json").read_text())
    palette = master["theme"]["palette"]
    for key, token, default in [("bg", master["background"] or "bg1", "lt1"),
                                ("ink", "tx1", "dk1"), ("muted", "tx2", "dk2"),
                                ("accent", "accent1", "accent1")]:
        value = token if token.startswith("#") else palette.get(master["colorMap"].get(token, token), palette.get(default))
        if value and re.fullmatch("#[0-9A-F]{6}", value):
            base[key] = value
        else:
            warnings.append(f"{key} 无可用颜色，使用 minimal 默认值")
    if base["ink"] == base["bg"]:
        warnings.append("文字与背景同色，请调整主题后再构建")
    fonts = master["theme"]["fonts"]["minorFont"]
    available = set()
    try:
        for line in subprocess.check_output(["fc-list", ":lang=zh-cn", "family"], text=True).splitlines():
            available.update(line.split(","))
    except (OSError, subprocess.CalledProcessError):
        warnings.append("无法检查本机字体")
    for name in ("Hans", "ea", "latin"):
        if fonts.get(name) in available:
            base["font"] = fonts[name]
            break
    else:
        warnings.append("未匹配到本机简体中文正文字体，使用 " + base["font"])
    return base


def preserve_parts(src, master, layout):
    """Copy only reachable master resources. Never import slides or document metadata."""
    paths = {item["part"] for item in master["layouts"]}
    check(master["part"] == MASTER and master["theme"]["part"] == THEME and
          all(re.fullmatch(r"ppt/slideLayouts/slideLayout[0-9]+\.xml", p) for p in paths),
          "保留模式需标准部件命名")
    check(layout in paths, "缺少可用布局，请指定 --layout")
    copies = {}
    for part in sorted(paths | {MASTER, THEME}):
        copies[part] = src.read(part)
        root = xml(src, part)
        references = {value for node in root.iter() for attr, value in node.attrib.items()
                      if attr.startswith("{" + REL + "}") and value}
        if part == THEME and relpart(part) not in src.namelist():
            check(not references, "缺少主题关系")
            continue
        rels = xml(src, relpart(part))
        ids = {e.attrib["Id"] for e in rels}
        check(len(ids) == len(rels) and references <= ids, f"部件关系缺失或重复：{part}")
        if part in paths:
            check(list(targets(src, part, "slideMaster").values()) == [MASTER], "布局未指回母版")
        for e in rels:
            target = resolve(part, e)
            kind = e.get("Type")
            if kind == REL + "/image":
                check(re.fullmatch(r"ppt/media/[\w.-]+\.(png|jpeg|jpg)", target, re.I),
                      "母版图片仅支持 PNG/JPEG")
                data = src.read(target)
                ext = Path(target).suffix.lower()
                check(data.startswith(b"\x89PNG\r\n\x1a\n" if ext == ".png" else b"\xff\xd8"),
                      "模板图片格式不符")
                name = "ppt/media/template-" + hashlib.sha256(data).hexdigest() + ext
                copies[name] = data
                e.set("Target", "../media/" + Path(name).name)
            else:
                allowed = ({REL + "/slideLayout": paths, REL + "/theme": {THEME}} if part == MASTER
                           else {REL + "/slideMaster": {MASTER}} if part in paths else {})
                check(target in allowed.get(kind, set()), f"不支持的母版依赖：{target}")
                e.set("Target", posixpath.relpath(target, posixpath.dirname(part)))
        copies[relpart(part)] = package_xml(rels)
    return copies


def write_deck(deck, output, dims, copies, layout):
    with ZipFile(deck) as z, ZipFile(output, "x", ZIP_DEFLATED) as dest:
        check(size(z) == dims, "模板与生成稿尺寸不同")
        check(linked(z, PRES, xml(z, PRES), "slideMaster") == [MASTER] and
              linked(z, MASTER, xml(z, MASTER), "slideLayout") == [LAYOUT],
              "需要未经手动编辑的 Studio 生成稿")
        types = xml(z, TYPES)
        layout_type = next(e for e in types if e.get("PartName") == "/" + LAYOUT)
        types.remove(layout_type)
        for path in copies:
            if path.startswith("ppt/slideLayouts/") and path.endswith(".xml"):
                ET.SubElement(types, layout_type.tag, PartName="/" + path, ContentType=layout_type.attrib["ContentType"])
            if path.startswith("ppt/media/"):
                check(path not in z.namelist(), "生成稿已含同名母版图片")
                mime = "image/png" if path.endswith(".png") else "image/jpeg"
                ET.SubElement(types, layout_type.tag, PartName="/" + path, ContentType=mime)
        replacements = dict(copies)
        replacements[TYPES] = package_xml(types)
        slides = linked(z, PRES, xml(z, PRES), "slide")
        check(slides, "生成稿无幻灯片")
        for slide in slides:
            check(list(targets(z, slide, "slideLayout").values()) == [LAYOUT], "生成稿布局不兼容")
            rels = xml(z, relpart(slide))
            for e in rels:
                if e.get("Type") == REL + "/slideLayout":
                    e.set("Target", "../slideLayouts/" + Path(layout).name)
            replacements[relpart(slide)] = package_xml(rels)
            # Preserve original namespace prefixes (e.g. mc:Ignorable) on Studio slides.
            data = re.sub(rb"<p:bg>.*?</p:bg>", b"", z.read(slide), count=1, flags=re.S)
            check(ET.fromstring(data).find("p:cSld/p:bg", NS) is None, "无法移除独立页面背景")
            replacements[slide] = data
        for path in z.namelist():
            if path not in replacements and path not in (LAYOUT, relpart(LAYOUT)):
                dest.writestr(path, z.read(path))
        for path, data in replacements.items():
            dest.writestr(path, data)


def run(source, out, master=1, mode="style", deck=None, layout=None):
    check(not out.exists() and not out.is_symlink(), "请使用新的输出目录")
    check(mode in ("style", "preserve") and (mode == "preserve") == bool(deck),
          "仅 preserve 模式需要 --deck")
    warnings, blockers = [], []
    with ZipFile(source) as src:
        dims = size(src)
        masters = [inspect_master(src, p) for p in linked(src, PRES, xml(src, PRES), "slideMaster")]
        check(1 <= master <= len(masters), "母版编号无效")
        selected = masters[master - 1]
        theme = style(selected, warnings)
        if len(masters) != 1:
            blockers.append("保留模式仅支持单母版")
        if dims != [12192000, 6858000]:
            blockers.append("尺寸与 Studio 宽屏画布不同")
        layouts = selected["layouts"]
        if layout is None:
            layout = next((i for i, item in enumerate(layouts, 1) if item["type"] == "blank"), None)
            if layout is None:
                layout = next((i for i, item in enumerate(layouts, 1) if not item["placeholders"]), None)
        else:
            check(1 <= layout <= len(layouts), "布局编号无效")
        chosen = layouts[layout - 1]["part"] if layout else None
        try:
            copies = preserve_parts(src, selected, chosen)
        except (ValueError, KeyError, ET.ParseError) as exc:
            blockers.append(str(exc))
        if mode == "preserve":
            check(not blockers, "；".join(blockers))
    report = dict(mode=mode, master=master, layout=layout, sizeEMU=dims, masters=masters,
                  compatibility=dict(warnings=warnings, preserveBlockers=blockers))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        result = Path(tmp) / "result"
        result.mkdir()
        if deck:
            write_deck(deck, result / "preserved.pptx", dims, copies, chosen)
        for name, obj in (("template", report), ("theme", theme)):
            (result / (name + ".json")).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
        result.rename(out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["style", "preserve"], default="style")
    parser.add_argument("--deck", type=Path)
    parser.add_argument("--master", type=int, default=1)
    parser.add_argument("--layout", type=int)
    try:
        print(json.dumps(run(**vars(parser.parse_args()))["compatibility"], ensure_ascii=False))
    except (ValueError, KeyError, OSError, ET.ParseError, BadZipFile, RuntimeError, StopIteration) as error:
        parser.error(f"模板或生成稿不兼容：{error}")
