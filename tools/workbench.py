"""Loopback-only workbench for a single initialized Studio history."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock
from zipfile import ZipFile, ZIP_DEFLATED

from revise import latest, checked, apply_patch, restore
from schema_check import finite, unique_object

STATIC = Path(__file__).resolve().parents[1] / "workbench"
ASSETS = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
          "style.css": "text/css; charset=utf-8"}
DOWNLOADS = {"deck.pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
             "deck.html": "text/html; charset=utf-8", "archive.zip": "application/zip"}
VERSION = r"v[0-9]{4,}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version_name(value):
    require(isinstance(value, str) and re.fullmatch(VERSION, value), "无效版本号")
    return value


def preview(folder, index, sid):
    png = folder / "dist/previews" / f"{index:02d}.png"
    return png if png.is_file() else folder / "dist/svg" / f"{sid}.svg"


def state(history, version=None):
    current = latest(history).name
    folder = history / version_name(version if version is not None else current)
    manifest = checked(folder)
    versions = sorted((p.name for p in history.iterdir() if re.fullmatch(VERSION, p.name)
                       and not p.is_symlink() and p.is_dir()), key=lambda name: int(name[1:]))
    def pages(kind):
        doc = json.loads((folder / "project" / (kind + ".json")).read_text("utf8"))
        return {slide["id"]: slide for slide in doc["slides"]}

    semantic, layout = pages("semantic"), pages("layout")
    slides = []
    for index, sid in enumerate(manifest["order"], 1):
        page = semantic[sid]
        regions = {r["id"]: r["box"] for r in layout[sid]["regions"]}
        elements = []
        for block in page["blocks"]:
            item = dict(id=block["id"], type=block["type"], box=regions[block["id"]])
            if block["type"] == "text":
                item["text"] = block["text"]
            elements.append(item)
        suffix = preview(folder, index, sid).suffix
        slides.append(dict(id=sid, title=page.get("title", sid), elements=elements,
                           preview=f"/preview/{folder.name}/{sid}{suffix}"))
    return dict(version=folder.name, latest=current, versions=versions, slides=slides, locks=manifest["locks"])


def validate_patch(patch):
    require(isinstance(patch, dict) and patch and patch.keys() <= {"order", "edits", "locks"},
            "工作台仅接受页序、文字、布局坐标和锁")
    edits = patch.get("edits", [])
    require(isinstance(edits, list), "edits 应为数组")
    for op in edits:
        require(isinstance(op, dict) and isinstance(op.get("slide"), str) and isinstance(op.get("id"), str),
                "缺少页面或元素 ID")
        if op.keys() == {"slide", "id", "content"}:
            data = op["content"]
            require(isinstance(data, dict) and data.keys() == {"text"} and isinstance(data["text"], str),
                    "仅允许修改文字")
        else:
            require(op.keys() == {"slide", "id", "layout"} and isinstance(op["layout"], dict)
                    and op["layout"].keys() == {"box"}, "仅允许修改区域框")
            box = op["layout"]["box"]
            require(isinstance(box, list) and len(box) == 4 and all(type(v) in (int, float) for v in box),
                    "区域框需要四个数值")


class Workbench(ThreadingHTTPServer):
    def __init__(self, history, port=8765, render=False):
        self.history = history.resolve()
        latest(self.history)
        self.render = render
        self.write_lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    def send(self, status, mime, data, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        if isinstance(data, bytes):
            length = len(data)
        else:
            length = data.seek(0, 2)
            data.seek(0)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if isinstance(data, bytes):
            self.wfile.write(data)
        else:
            shutil.copyfileobj(data, self.wfile)

    def reply(self, obj, status=200):
        self.send(status, "application/json; charset=utf-8", json.dumps(obj).encode())

    def dispatch(self, write):
        host = self.server.host
        origins = self.headers.get_all("Origin", [])
        if self.headers.get_all("Host") != [host] or (write or origins) and origins != ["http://" + host]:
            return self.reply({"error": "请从本机工作台访问"}, 403)
        try:
            if write:
                self.change()
            else:
                self.fetch()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, ValueError, TypeError, OSError, RecursionError) as error:
            self.reply({"error": str(error)}, 400)
        except subprocess.CalledProcessError:
            self.reply({"error": "构建失败，请检查文本长度、区域重叠和终端中的具体原因"}, 422)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def fetch(self):
        history = self.server.history
        asset = "index.html" if self.path == "/" else self.path.removeprefix("/")
        if asset in ASSETS:
            return self.send(200, ASSETS[asset], (STATIC / asset).read_bytes())
        query = re.fullmatch(rf"/api/state(?:\?v=({VERSION}))?", self.path)
        if query:
            return self.reply(state(history, query[1]))
        image = re.fullmatch(rf"/preview/({VERSION})/([A-Za-z][A-Za-z0-9_-]*)\.(svg|png)", self.path)
        if image:
            folder = history / image[1]
            manifest = checked(folder)
            index = manifest["order"].index(image[2]) + 1
            path = preview(folder, index, image[2])
            require(path.suffix == "." + image[3], "预览格式不符")
            return self.send(200, "image/png" if image[3] == "png" else "image/svg+xml", path.read_bytes())
        download = re.fullmatch(rf"/download/({VERSION})/([^/]+)", self.path)
        if download and download[2] in DOWNLOADS:
            return self.download(history / download[1], download[2])
        self.reply({"error": "未找到资源"}, 404)

    def download(self, folder, name):
        manifest = checked(folder)
        if name != "archive.zip":
            with (folder / "dist" / name).open("rb") as file:
                return self.send(200, DOWNLOADS[name], file, name)
        with tempfile.TemporaryFile() as temp:
            with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
                for path in sorted([*manifest["files"], "manifest.json", "manifest.sha256"]):
                    archive.write(folder / path, f"{folder.name}/{path}")
            checked(folder)
            self.send(200, DOWNLOADS[name], temp, f"{folder.name}.zip")

    def change(self):
        require(self.path in ("/api/apply", "/api/restore"), "未知操作")
        require(self.headers.get_content_type() == "application/json" and not self.headers.get("Transfer-Encoding"),
                "请求必须为 JSON")
        length = int(self.headers.get("Content-Length", "0"))
        require(0 < length <= 2**20, "请求大小应在 1 B 至 1 MiB 之间")
        body = json.loads(self.rfile.read(length).decode("utf8"), object_pairs_hook=unique_object,
                          parse_constant=finite, parse_float=finite)
        require(isinstance(body, dict), "请求必须为对象")
        expected = version_name(body.get("expected"))
        history = self.server.history
        with self.server.write_lock:
            if expected != latest(history).name:
                return self.reply({"error": "版本已更新，请刷新后再编辑"}, 409)
            if self.path == "/api/apply":
                require(body.keys() == {"expected", "patch"}, "需要 patch 与 expected")
                validate_patch(body["patch"])
                result = apply_patch(history, body["patch"], expected=expected, render=self.server.render)
            else:
                require(body.keys() == {"expected", "version"}, "需要 version 与 expected")
                result = restore(history, version_name(body["version"]), expected=expected)
            updated = state(history, result.name)
        self.reply(updated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    try:
        with Workbench(args.history, args.port, args.render) as server:
            print("工作台 http://" + server.host + "/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
