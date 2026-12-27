"""Fail-closed reader for the positive, metric Gerber subset used by JLCEDA.

Coordinates are in mm. Aperture codes are local to a file. Resolve flashes
before merging connected paste, so changing drawing order is immaterial.
"""

import re
from dataclasses import dataclass
from math import isfinite

from shapely import LineString, Point, Polygon, box, get_parts, set_precision, union_all

GRID = 1e-6  # mm
MAX_BYTES = 16 * 1024 * 1024
_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)"
_DEFINITION = re.compile(rf"ADD([1-9]\d+)([CRO]),({_NUMBER})(?:X({_NUMBER}))?")
_DRAW = re.compile(r"(?:G0?1)?(?:X([+-]?\d+))?(?:Y([+-]?\d+))?D0?([123])")


class ReviewError(ValueError):
    """The input is insufficient to make a defensible comparison."""


@dataclass(frozen=True)
class Aperture:
    kind: str
    width: float
    height: float

    def flash(self, x, y):
        w, h = self.width / 2, self.height / 2
        if self.kind == "R":
            return box(x - w, y - h, x + w, y + h)
        if w == h:
            return Point(x, y).buffer(w, quad_segs=64)
        dx, dy = max(0, w - h), max(0, h - w)
        return LineString([(x - dx, y - dy), (x + dx, y + dy)]).buffer(min(w, h), quad_segs=64)


def _commands(data):
    if len(data) > MAX_BYTES:
        raise ReviewError("单层文件超过 16 MiB")
    text = data.decode("utf-8-sig")
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        extended = text[pos] == "%"
        start = pos + int(extended)
        stop = text.find("*", start)
        if stop < 0 or (extended and not text.startswith("*%", stop)):
            raise ReviewError("指令未闭合或使用了不支持的复合指令")
        command = text[start:stop].strip()
        pos = stop + 1 + int(extended)
        if not command:
            raise ReviewError("存在空指令")
        yield extended, command


def _contour(points):
    if len(points) < 4 or points[0] != points[-1]:
        raise ReviewError("轮廓未闭合")
    shape = Polygon(points)
    if not shape.is_valid or not shape.area:
        raise ReviewError("自交或退化轮廓")
    return shape


def parse(data: bytes, *, outline=False) -> list[Polygon]:
    """Return connected paste openings or one GKO centerline polygon."""
    apertures = {}
    selected = None
    metric = ended = False
    fmt = current = region = None
    shapes, border = [], []
    for extended, cmd in _commands(data):
        if ended:
            raise ReviewError("M02 之后仍有指令")
        if extended:
            if region is not None:
                raise ReviewError("区域内存在扩展指令")
            if cmd == "MOMM" and not metric:
                metric = True
            elif (spec := re.fullmatch(r"FSLAX([1-6])([1-6])Y\1\2", cmd)) and not fmt:
                fmt = tuple(map(int, spec.groups()))
            elif cmd == "LPD":
                continue
            elif (definition := _DEFINITION.fullmatch(cmd)) and metric:
                code, kind, width, height = definition.groups()
                if code in apertures or (kind == "C") != (height is None):
                    raise ReviewError(f"重复或不支持的光圈 D{code}")
                w, h = float(width), float(height or width)
                if not all(isfinite(v) and 2 * GRID <= v <= 1e5 for v in (w, h)):
                    raise ReviewError(f"光圈 D{code} 尺寸无效")
                apertures[code] = Aperture(kind, w, h)
            else:
                raise ReviewError(f"不支持的扩展指令或格式错误 %{cmd[:64]}*%")
            continue

        if cmd.startswith("G04 Layer:"):
            expected = "BoardOutlineLayer" if outline else "TopPasteMaskLayer"
            if cmd.split(":", 1)[1].strip() != expected:
                raise ReviewError(f"Gerber 层名与目标层 {expected} 不符")
        if cmd.startswith("G04") or cmd in {"G01", "G1", "G75"}:
            continue
        if not metric or not fmt:
            raise ReviewError("缺少毫米单位 MOMM 或前导零省略的绝对坐标格式 FSLAX…Y…")
        if cmd == "M02" and region is None:
            ended = True
        elif cmd == "G36" and region is None and not outline:
            region = []
        elif cmd == "G37" and region is not None:
            shapes.append(_contour(region))
            region = current = None
        elif (pick := re.fullmatch(r"(?:G54)?D([1-9]\d+)", cmd)) and region is None:
            if pick[1] not in apertures:
                raise ReviewError(f"未定义光圈 D{pick[1]}")
            selected = apertures[pick[1]]
        elif draw := _DRAW.fullmatch(cmd):
            coords = []
            for axis, field in enumerate(draw.groups()[:2]):
                if field is None:
                    if current is None:
                        raise ReviewError("首个坐标必须同时给出 X 和 Y")
                    coords.append(current[axis])
                else:
                    if len(field.lstrip("+-")) > sum(fmt):
                        raise ReviewError("坐标位数超出 FS 格式")
                    coords.append(int(field) / 10 ** fmt[1])
            current = tuple(coords)
            op = draw[3]
            if outline or region is not None:
                points = border if outline else region
                if (outline and selected is None) or op != ("1" if points else "2"):
                    raise ReviewError("只支持单个闭合直线板框或单轮廓直线区域")
                points.append(current)
            elif op == "3" and selected:
                shapes.append(selected.flash(*current))
            elif op != "2":
                raise ReviewError(f"无光圈闪绘或不支持的区域外走线 {cmd[:64]}")
        else:
            raise ReviewError(f"不支持或顺序无效的指令 {cmd[:64]}")

    if not ended:
        raise ReviewError("缺少 M02 文件结束标记或区域未闭合")
    if outline:
        return [_contour(border)]
    if not shapes:
        return []
    snapped = set_precision(shapes, GRID)
    if any(g.is_empty or g.geom_type != "Polygon" for g in snapped):
        raise ReviewError("有图形在量化时消失或断开")
    return sorted(get_parts(union_all(snapped)), key=lambda g: g.bounds)
