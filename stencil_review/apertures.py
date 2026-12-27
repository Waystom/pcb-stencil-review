"""Bounded geometric interpretation of Gerber aperture macros (no code execution)."""

import math
import re
from dataclasses import dataclass

from shapely import LineString, Point, Polygon, box, union_all
from shapely.affinity import rotate, translate


class ReviewError(ValueError):
    """Input cannot be compared without manual review."""


def _require(valid, message="光圈参数或图形无效"):
    if not valid:
        raise ReviewError(message)


def _finite(value):
    _require(math.isfinite(value) and abs(value) <= 1e6, "光圈参数越界")
    return value


def regular(n, x, y, diameter):
    _require(diameter > 0 and 3 <= n <= 12 and int(n) == n)
    return Polygon(
        [
            (
                x + diameter / 2 * math.cos(i * math.tau / n),
                y + diameter / 2 * math.sin(i * math.tau / n),
            )
            for i in range(int(n))
        ]
    )


def rectangle(w, h, x=0, y=0):
    _require(w > 0 and h > 0)
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def _circle(d, x=0, y=0):
    _require(d > 0)
    return Point(x, y).buffer(d / 2, quad_segs=64)


@dataclass(frozen=True)
class Aperture:
    geometry: object
    stroke_width: float | None = None

    def flash(self, x, y):
        return translate(self.geometry, x, y)


def standard(kind, values):
    _require(all(math.isfinite(v) and abs(v) <= 1e5 for v in values))
    if kind == "P" and len(values) in (2, 3):
        poly = regular(values[1], 0, 0, values[0])
        return Aperture(rotate(poly, values[2] if len(values) == 3 else 0, origin=(0, 0)))
    if kind == "C" and len(values) == 1:
        return Aperture(_circle(values[0]), values[0])
    if kind in ("O", "R") and len(values) == 2:
        w, h = values
        _require(min(w, h) > 0)
        if kind == "R":
            return Aperture(rectangle(w, h))
        if w == h:
            return Aperture(_circle(w))
        dx, dy = max(w - h, 0) / 2, max(h - w, 0) / 2
        return Aperture(LineString([(-dx, -dy), (dx, dy)]).buffer(min(w, h) / 2, quad_segs=64))
    raise ReviewError("不支持的光圈类型或孔参数")


# A small expression grammar. Variables refer only to local macro parameters.
_TOKEN = re.compile(r"\$[1-9]\d*|\d+(?:\.\d*)?|\.\d+|[+x/()-]")


def _value(expr, params):
    _require(0 < len(expr) <= 256, "光圈宏表达式过长或为空")
    tokens = _TOKEN.findall(expr)
    _require("".join(tokens) == expr and len(tokens) <= 96, "不支持的光圈宏表达式")
    tokens.reverse()

    def factor():
        _require(tokens)
        token = tokens.pop()
        if token in ("-", "+"):
            return (-1 if token == "-" else 1) * factor()
        if token == "(":
            v = expression()
            _require(tokens and tokens.pop() == ")")
            return v
        if token.startswith("$"):
            _require(token in params, "光圈宏引用了未提供的参数")
            return params[token]
        _require(token not in ("/", "x", ")"))
        return _finite(float(token))

    def product():
        v = factor()
        while tokens and tokens[-1] in ("x", "/"):
            op = tokens.pop()
            n = factor()
            _require(op != "/" or n != 0, "光圈宏除零")
            v = _finite(v * n if op == "x" else v / n)
        return v

    def expression():
        v = product()
        while tokens and tokens[-1] in ("+", "-"):
            v = _finite(v + (1 if tokens.pop() == "+" else -1) * product())
        return v

    result = expression()
    _require(not tokens)
    return result


def _primitive(code, a):
    if code == "1" and len(a) in (3, 4):
        geom = _circle(*a[:3])
        angle = a[3] if len(a) == 4 else 0
    elif code == "20" and len(a) == 6:
        width, x1, y1, x2, y2, angle = a
        _require(width > 0 and (x1, y1) != (x2, y2))
        geom = LineString([(x1, y1), (x2, y2)]).buffer(width / 2, cap_style="flat")
    elif code == "21" and len(a) == 5:
        geom = rectangle(*a[:4])
        angle = a[4]
    elif code == "4" and len(a) >= 10:
        n, angle = a[0], a[-1]
        _require(
            3 <= n <= 256 and len(a) == 2 * n + 4 and a[1:3] == a[-3:-1], "宏轮廓未闭合或顶点数不符"
        )
        geom = Polygon(list(zip(a[1:-1:2], a[2:-1:2])))
    elif code == "5" and len(a) == 5:
        geom = regular(*a[:4])
        angle = a[-1]
    elif code == "7" and len(a) == 6:
        x, y, outer, inner, gap, angle = a
        _require(0 < inner < outer and 0 < gap < outer / math.sqrt(2))
        ring = _circle(outer, x, y).difference(_circle(inner, x, y))
        geom = ring.difference(rectangle(outer, gap, x, y)).difference(rectangle(gap, outer, x, y))
    else:
        raise ReviewError(f"不支持的光圈宏图元或参数数目错误 {code[:24]}")
    _require(geom.is_valid and geom.area > 0)
    return rotate(geom, angle, origin=(0, 0)) if angle else geom


def macro(body, values):
    _require(len(body) <= 128 and len(values) <= 128, "光圈宏过大")
    params = {f"${i + 1}": _finite(x) for i, x in enumerate(values)}
    dark = []
    for row in body:
        if row == "0" or row.startswith("0 "):
            continue
        line = re.sub(r"\s+", "", row)
        if line.startswith("$"):
            var, sep, expr = line.partition("=")
            _require(sep and re.fullmatch(r"\$[1-9]\d*", var))
            params[var] = _value(expr, params)
            continue
        code, *args = line.split(",")
        _require(0 < len(args) <= 518)
        a = [_value(v, params) for v in args]
        exposure = 1 if code == "7" else a.pop(0)
        _require(exposure in (0, 1))
        shape = _primitive(code, a)
        if exposure:
            dark.append(shape)
        elif dark:
            dark = [union_all(dark).difference(shape)]
    shape = union_all(dark)
    _require(not shape.is_empty and shape.is_valid and shape.area > 0, "空白或退化光圈宏")
    return Aperture(shape)
