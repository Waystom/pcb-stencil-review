"""Loopback-only review workbench. No remote resources, persistence or filesystem API."""

import argparse
import base64
import json
import re
import tempfile
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import TimeoutExpired
from threading import Lock
from zipfile import BadZipFile

from shapely.errors import GEOSException

from .__main__ import _editor_default
from .editor import Editor
from .gerber import MAX_BYTES, ReviewError, parse
from .inputs import load
from .report import render, section, serialize
from .review import compare

FIXTURES = Path(__file__).with_name("fixtures")
MAX_REQUEST = 64 * 1024 * 1024
ALLOWED = {".gtp", ".gko", ".json", ".zip", ".eprj3", ".epcb2", ".esch2", ".ecfg"}


def evaluate(old, new, history=None, same_origin=False):
    design = section(compare(old, new, same_origin=same_origin), old, new)
    previous = None
    if history is not None:
        previous = section(
            compare(old, history, history=True, same_origin=same_origin), old, history
        )
    return design, previous


def sample(name):
    def fixture(stem):
        return load(FIXTURES / (stem + ".json"))

    if name == "geometry":
        return evaluate(fixture("geometry-A"), fixture("geometry-B"))
    if name == "silk":
        return evaluate(fixture("coupon-A"), fixture("coupon-S"))
    if name == "reverse":
        return evaluate(fixture("coupon-B"), fixture("coupon-A"))
    if name != "board":
        raise ReviewError("示例不存在")
    a, b = fixture("coupon-A"), fixture("coupon-B")
    history = fixture("simulated-factory")
    history.name = "模拟制作稿 · A"
    return evaluate(a, b, history)


def _upload(files, root, editor):
    if not isinstance(files, list) or not 1 <= len(files) <= 256:
        raise ReviewError("请分别选取旧版和新版，每版最多 256 个文件")
    root.mkdir()
    paths = []
    for item in files:
        name = item["name"]
        if not isinstance(name, str) or len(name) > 500 or re.search(r"[\\:\x00-\x1f]", name):
            raise ReviewError("文件路径无效")
        parts = name.split("/")
        if any(s in ("", ".", "..") for s in parts):
            raise ReviewError("文件路径必须在所选目录内")
        path = root.joinpath(*parts)
        if path.suffix.lower() not in ALLOWED or not path.resolve().is_relative_to(root):
            raise ReviewError("请仅选取 Gerber、清单或 EDA 工程所需文件")
        payload = base64.b64decode(item["content"], validate=True)
        if len(payload) > MAX_BYTES:
            raise ReviewError("单个文件不能超过 16 MiB")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise ReviewError("文件重名，请检查是否选入了两份设计")
        with path.open("xb") as f:
            f.write(payload)
        paths.append(path)

    def matching(ext):
        return [p for p in paths if p.suffix.lower() == ext]

    extensions = {p.suffix.lower() for p in paths}
    if ".zip" in extensions and len(paths) != 1:
        raise ReviewError("请单独选择一个 Gerber ZIP")
    project_types = {".eprj3", ".epcb2", ".esch2", ".ecfg"}
    if extensions & project_types and extensions - project_types:
        raise ReviewError("工程目录不能与 Gerber 或清单混选")
    if len(matching(".gko")) > 1 or len(matching(".gtp")) > 1:
        raise ReviewError("每版只能有一个顶层锡膏和一个板框")

    for ext in [".eprj3", ".zip", ".json", ".gtp"]:
        primary = matching(ext)
        if not primary:
            continue
        if len(primary) != 1:
            raise ReviewError(f"每版只能选一个 {ext} 主文件")
        if ext == ".eprj3" and not (primary[0].parent / "pcb").is_dir():
            raise ReviewError("请使用“选工程目录”，保留 .eprj3 及其同级 pcb 文件夹")
        board = load(primary[0], editor)
        if ext in (".gtp", ".json") and board.outline is None and matching(".gko"):
            board.outline = parse(matching(".gko")[0].read_bytes(), outline=True)[0]
        return board
    raise ReviewError("找不到顶层 .GTP、Gerber ZIP、清单或 .eprj3 工程")


def compare_uploads(request, eda_exe):
    if "sample" in request:
        return sample(request["sample"])
    groups = [request.get(k) or [] for k in ("old", "new", "history")]
    if not all(isinstance(items, list) for items in groups):
        raise ReviewError("每版应为文件列表")
    if sum(len(item["content"]) for items in groups for item in items) > 60 * 1024**2 + 2048:
        raise ReviewError("文件总大小不能超过 45 MiB")
    editor = Editor(eda_exe)
    with tempfile.TemporaryDirectory(prefix="stencil-input-") as tmp:
        root = Path(tmp).resolve()

        def board(key):
            try:
                return _upload(request.get(key), root / key, editor)
            except FileNotFoundError as exc:
                if exc.filename == eda_exe:
                    raise ReviewError("未找到嘉立创 EDA，请检查客户端路径") from exc
                raise ReviewError("缺少文件，请将清单与引用的 GTP、GKO 文件一起选中") from exc
            except (ReviewError, BadZipFile) as exc:
                label = {"old": "旧版", "new": "新版", "history": "制作稿"}[key]
                raise ReviewError(f"{label} · {exc}") from exc

        return evaluate(
            board("old"),
            board("new"),
            board("history") if request.get("history") else None,
            request.get("same_origin") is True,
        )


class Workbench(ThreadingHTTPServer):
    daemon_threads = False
    request_queue_size = 8

    def __init__(self, port, eda):
        super().__init__(("127.0.0.1", port), Handler)
        self.eda = eda
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.lock = Lock()


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def _send(self, code, body, kind="application/json"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status, message):
        self._send(status, json.dumps({"error": message}, ensure_ascii=False))

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self._error(403, "仅限本机")
        if self.path != "/":
            return self._error(404, "未找到页面")
        _, html = render(*sample("board"), interactive=True)
        self._send(HTTPStatus.OK, html, "text/html")

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != self.server.origin
            or self.headers.get_content_type() != "application/json"
        ):
            return self._error(403, "请在本机工作台内发起复核")
        if self.path != "/compare":
            return self._error(404, "未找到接口")
        if not self.server.lock.acquire(blocking=False):
            return self._error(409, "已有复核正在运行，请稍后重试")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST:
                return self._error(413, "请减少上传文件，总大小不能超过 45 MiB")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ReviewError("输入格式无效")
            payload = serialize(*compare_uploads(body, self.server.eda))
        except ReviewError as exc:
            return self._error(422, str(exc)[:420])
        except (
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            AttributeError,
            OverflowError,
            OSError,
            BadZipFile,
            NotImplementedError,
            TimeoutExpired,
            GEOSException,
        ):
            return self._error(422, "复核已停止，请检查文件格式、清单引用和编辑器状态")
        finally:
            self.server.lock.release()
        self._send(200, payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description="启动钢网开口复核本地工作台")
    parser.add_argument("--port", type=int, default=0, help="本地端口，默认自动分配")
    parser.add_argument("--no-browser", action="store_true", help="只启动服务")
    parser.add_argument("--eda", default=_editor_default(), help="嘉立创 EDA 专业版客户端路径")
    args = parser.parse_args(argv)
    with Workbench(args.port, args.eda) as server:
        print(f"钢网复核工作台  {server.origin}/    按 Ctrl+C 关闭", flush=True)
        if not args.no_browser:
            webbrowser.open(server.origin + "/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
