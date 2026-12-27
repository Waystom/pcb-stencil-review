"""Explicit local inputs. Never extract archive members to disk."""

import json
from io import BytesIO
from math import isfinite
from pathlib import Path
from zipfile import ZipFile

from .gerber import MAX_BYTES, ReviewError, parse
from .review import Board, Pad


def _xy(x, y):
    if not all(type(t) in (int, float) and isfinite(t) and abs(t) <= 1e6 for t in (x, y)):
        raise ReviewError("定位点和焊盘坐标必须是有效的毫米数值")
    return (x, y)


def _identity(value):
    if value is None:
        return ""
    if type(value) not in (str, int):
        raise ReviewError("位号和焊盘号必须是文本或整数")
    return str(value).strip()


def _pads(rows):
    pads = []
    for p in rows:
        size = None
        if "width" in p or "height" in p:
            size = _xy(p["width"], p["height"])
            if min(size) <= 0:
                raise ReviewError("焊盘长宽必须为正")
        angle = _xy(p.get("angle", 0), 0)[0]
        pads.append(Pad(_identity(p["ref"]), _identity(p["pin"]), _xy(p["x"], p["y"]), size, angle))
    return pads


def _layer(archive, suffix, required):
    matches = [m for m in archive.infolist() if m.filename.lower().endswith(suffix)]
    if not required and not matches:
        return None
    if len(matches) != 1 or matches[0].file_size > MAX_BYTES or matches[0].flag_bits & 1:
        raise ReviewError(f"压缩包须提供唯一、未加密且不超过 16 MiB 的 {suffix} 文件")
    return archive.read(matches[0])


def from_zip(name, source, rows=None):
    with ZipFile(source) as archive:
        paste = _layer(archive, ".gtp", True)
        frame = _layer(archive, ".gko", False)
    outline = parse(frame, outline=True)[0] if frame is not None else None
    return Board(name, parse(paste), _pads(rows or []), outline=outline)


def _read(path):
    with path.open("rb") as f:
        return f.read(MAX_BYTES + 1)


def load(path: Path, editor=None):
    ext = path.suffix.lower()
    if ext == ".eprj3":
        if editor is None:
            raise ReviewError("缺少嘉立创 EDA CLI")
        raw, rows = editor.read(path.resolve(strict=True))
        return from_zip(path.name, BytesIO(raw), rows)
    if ext == ".zip":
        return from_zip(path.name, path)
    if ext == ".gtp":
        return Board(path.name, parse(_read(path)))
    if ext == ".json":
        try:
            m = json.loads(_read(path))
            paste = path.parent / m["paste"]
            if paste.suffix.lower() != ".gtp" or not paste.resolve().is_relative_to(
                path.parent.resolve()
            ):
                raise ReviewError("清单中的 paste 必须指向同目录或子目录的 .GTP")
            anchors = {k: _xy(*v) for k, v in m.get("anchors", {}).items()}
            outline = None
            if "outline" in m:
                frame = path.parent / m["outline"]
                if frame.suffix.lower() != ".gko" or not frame.resolve().is_relative_to(
                    path.parent.resolve()
                ):
                    raise ReviewError("清单中的 outline 必须指向同目录或子目录的 .GKO")
                outline = parse(_read(frame), outline=True)[0]
            return Board(path.name, parse(_read(paste)), _pads(m.get("pads", [])), anchors, outline)
        except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
            raise ReviewError(f"{path.name} 清单无效，请检查 paste、pads 和 anchors") from exc
    raise ReviewError("输入必须为 .eprj3、.zip、.GTP 或 .json")
