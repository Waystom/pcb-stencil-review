"""Metric Gerber reader for explicit, inspectable paste geometry."""

import math
import re

from shapely import LineString, Polygon, get_parts, set_precision, union_all

from .apertures import ReviewError, macro, standard

GRID = 1e-6
MAX_BYTES = 16 * 1024 * 1024
_N = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
_NAME = r"[A-Za-z_.][A-Za-z_.0-9]*"
_DEF = re.compile(rf"ADD([1-9]\d+)({_NAME})(?:,({_N}(?:X{_N})*))?")
_DRAW = re.compile(
    r"(?:G0?([123]))?(?:X([+-]?\d+))?(?:Y([+-]?\d+))?(?:I([+-]?\d+))?(?:J([+-]?\d+))?D0?([123])"
)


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
        marker = "*%" if extended else "*"
        stop = text.find(marker, start)
        if stop < 0:
            raise ReviewError("指令未闭合")
        command = text[start:stop].strip()
        pos = stop + len(marker)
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


def _arc(start, end, i, j, mode, resolution):
    cx, cy = start[0] + i, start[1] + j
    r = math.hypot(i, j)
    last = math.hypot(end[0] - cx, end[1] - cy)
    if not r or not last or abs(last - r) > max(2 * resolution, GRID):
        raise ReviewError("圆弧半径不一致或退化")
    a = math.atan2(-j, -i)
    b = math.atan2(end[1] - cy, end[0] - cx)
    sign = 1 if mode == "3" else -1
    sweep = (sign * (b - a)) % math.tau if start != end else math.tau
    if sweep == 0:
        raise ReviewError("圆弧角度无效")
    # At least 256 segments per circle, plus a chord error bound of 0.0005 mm.
    step = min(math.tau / 256, 2 * math.acos(max(-1, 1 - 0.0005 / r)))
    n = math.ceil(sweep / step)
    if n > 32768:
        raise ReviewError("圆弧离散规模过大")
    angles = (a + sign * sweep * k / n for k in range(1, n))
    return [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in angles] + [end]


class _Reader:
    def __init__(self, outline):
        self.outline = outline
        self.apertures = {}
        self.macros = {}
        self.selected = None
        self.metric = self.ended = self.g75 = False
        self.fmt = self.current = self.region = None
        self.interpolation = "1"
        self.border = []
        self.dark = True
        self.batch = []
        self.image = Polygon()
        self.vertices = 0

    def _flush(self):
        if self.batch:
            merged = union_all(self.batch, grid_size=GRID)
            self.image = self.image.union(merged) if self.dark else self.image.difference(merged)
            self.batch.clear()

    def _add(self, shape):
        clean = set_precision(shape, GRID)
        if (
            clean.is_empty
            or not clean.is_valid
            or clean.geom_type not in ("Polygon", "MultiPolygon")
        ):
            raise ReviewError("图形量化后出现空白或退化")
        if len(get_parts(clean)) != len(get_parts(shape)):
            raise ReviewError("图形量化后连通性变化")
        self.vertices += sum(
            len(g.exterior.coords) + sum(len(r.coords) for r in g.interiors)
            for g in get_parts(clean)
        )
        if self.vertices > 2_000_000:
            raise ReviewError("单层顶点数超过上限")
        self.batch.append(clean)

    def extended(self, cmd):
        if self.region is not None:
            raise ReviewError("区域内出现扩展指令")
        if cmd == "MOMM" and not self.metric:
            self.metric = True
        elif (spec := re.fullmatch(r"FSLAX([1-6])([1-6])Y\1\2", cmd)) and not self.fmt:
            self.fmt = tuple(map(int, spec.groups()))
        elif cmd in ("LPD", "LPC"):
            dark = cmd == "LPD"
            if self.dark != dark:
                self._flush()
                if not dark and (self.outline or self.image.is_empty):
                    raise ReviewError("缺少可扣除的正片区域或板框为负片")
                self.dark = dark
        elif cmd.startswith("AM"):
            name, *body = cmd[2:].split("*")
            if (
                not re.fullmatch(_NAME, name)
                or name in self.macros
                or name in ("C", "O", "R", "P")
                or not body
            ):
                raise ReviewError("光圈宏定义无效")
            rows = [row.strip() for row in body]
            # Validate the primitive layout even for unused aperture definitions.
            for row in rows:
                if row.startswith(("0 ", "$")) or row == "0":
                    continue
                fields = row.split(",")
                code = fields[0]
                arity = {"1": (5, 6), "20": (8,), "21": (7,), "5": (7,), "7": (7,)}
                if code == "4" and len(fields) >= 12 and len(fields) % 2 == 0:
                    continue
                if len(fields) not in arity.get(code, ()):
                    raise ReviewError("不支持或不完整的光圈宏图元")
            self.macros[name] = rows
        elif (definition := _DEF.fullmatch(cmd)) and self.metric:
            code, kind, raw = definition.groups()
            if code in self.apertures:
                raise ReviewError(f"重复定义光圈 D{code}")
            values = list(map(float, raw.split("X"))) if raw else []
            self.apertures[code] = (
                macro(self.macros[kind], values) if kind in self.macros else standard(kind, values)
            )
        elif cmd.startswith("TF.FileFunction,"):
            parts = cmd.split(",")
            if (self.outline and parts[1] != "Profile") or (
                not self.outline and parts[1:3] != ["Paste", "Top"]
            ):
                raise ReviewError("文件属性不属于目标图层")
        elif cmd == "TF.FilePolarity,Positive":
            return
        else:
            raise ReviewError(f"不支持的扩展指令或格式错误 %{cmd[:64]}*%")

    def _number(self, value):
        if len(value.lstrip("+-")) > sum(self.fmt):
            raise ReviewError("坐标位数超出 FS 格式")
        return int(value) / 10 ** self.fmt[1]

    def _mode(self, mode):
        if mode in ("2", "3") and not self.g75:
            raise ReviewError("圆弧需要 G75 多象限模式")
        self.interpolation = mode

    def draw(self, fields):
        mode, x, y, i, j, op = fields
        if mode:
            self._mode(mode)
        start = self.current
        if start is None and (x is None or y is None):
            raise ReviewError("首个坐标必须同时给出 X 和 Y")
        end = tuple(
            self._number(value) if value is not None else start[k] for k, value in enumerate((x, y))
        )
        self.current = end
        points = self.border if self.outline else self.region
        if (i is not None or j is not None) and (op != "1" or self.interpolation == "1"):
            raise ReviewError("非圆弧指令包含圆心参数")
        if op == "3":
            if not self.selected or points is not None:
                raise ReviewError("无光圈或非法闪绘")
            self._add(self.selected.flash(*end))
        elif op == "2":
            if points is not None:
                if points:
                    raise ReviewError("仅支持单轮廓区域及单一板框")
                points.append(end)
        else:
            if start is None or (points is not None and not points):
                raise ReviewError("绘制缺少起点")
            segment = [end]
            if self.interpolation != "1":
                if i is None or j is None:
                    raise ReviewError("圆弧缺少 I、J 参数")
                segment = _arc(
                    start,
                    end,
                    self._number(i),
                    self._number(j),
                    self.interpolation,
                    10 ** -self.fmt[1],
                )
            if self.region is not None or self.outline:
                if self.outline and self.selected is None:
                    raise ReviewError("缺少板框光圈")
                if len(points) + len(segment) > 500000:
                    raise ReviewError("轮廓顶点过多")
                points.extend(segment)
            else:
                if not self.selected or not self.selected.stroke_width:
                    raise ReviewError("区域外走线只支持圆形光圈")
                self._add(
                    LineString([start, *segment]).buffer(
                        self.selected.stroke_width / 2, quad_segs=64
                    )
                )

    def read(self, data):
        for extended, cmd in _commands(data):
            if self.ended:
                raise ReviewError("M02 之后仍有指令")
            if extended:
                self.extended(cmd)
                continue
            if cmd.startswith("G04 Layer:"):
                expected = "BoardOutlineLayer" if self.outline else "TopPasteMaskLayer"
                if cmd.split(":", 1)[1].strip() != expected:
                    raise ReviewError(f"Gerber 层名与目标层 {expected} 不符")
            if cmd.startswith("G04"):
                continue
            if not self.metric or not self.fmt:
                raise ReviewError("缺少毫米单位 MOMM 或绝对坐标格式 FSLAX…Y…")
            if cmd == "G75":
                self.g75 = True
            elif re.fullmatch("G0?[123]", cmd):
                self._mode(cmd[-1])
            elif cmd == "M02" and self.region is None:
                self.ended = True
            elif cmd == "G36" and self.region is None and not self.outline:
                self.region = []
            elif cmd == "G37" and self.region is not None:
                self._add(_contour(self.region))
                self.region = self.current = None
            elif (pick := re.fullmatch(r"(?:G54)?D([1-9]\d+)", cmd)) and self.region is None:
                if pick[1] not in self.apertures:
                    raise ReviewError(f"未定义光圈 D{pick[1]}")
                self.selected = self.apertures[pick[1]]
            elif draw := _DRAW.fullmatch(cmd):
                self.draw(draw.groups())
            else:
                raise ReviewError(f"不支持或顺序无效的指令 {cmd[:64]}")
        if not self.ended:
            raise ReviewError("缺少 M02 文件结束标记或区域未闭合")
        if self.outline:
            return [_contour(self.border)]
        self._flush()
        return sorted((g for g in get_parts(self.image) if not g.is_empty), key=lambda g: g.bounds)


def parse(data: bytes, *, outline=False) -> list[Polygon]:
    """Return connected paste openings or one GKO centerline polygon."""
    return _Reader(outline).read(data)
