"""Compare physical regions first, then attribute only defensible changes."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from shapely import MultiPolygon, Point, Polygon, STRtree, box, set_precision, union_all
from shapely.affinity import rotate, translate

from .gerber import GRID, ReviewError

XY = tuple[float, float]
Key = tuple[str, str]
KINDS = {
    "moved": "移动",
    "reshaped": "形状变化",
    "moved_reshaped": "移动及形状变化",
    "added": "新增",
    "removed": "删除",
    "split": "分窗",
    "merged": "合窗",
    "repartitioned": "分窗调整",
}


@dataclass(frozen=True)
class Pad:
    ref: str
    pin: str
    xy: XY
    size: XY | None = None
    angle: float = 0

    def surface(self):
        if self.size is None:
            return None
        w, h = self.size
        x, y = self.xy
        return rotate(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), self.angle, origin=(x, y))


@dataclass
class Board:
    name: str
    shapes: list[Polygon]
    pads: list[Pad] = field(default_factory=list)
    anchors: dict[str, XY] = field(default_factory=dict)
    outline: Polygon | None = None


@dataclass(frozen=True)
class Opening:
    geometry: Polygon | MultiPolygon
    key: Key | None
    reason: str = ""

    @property
    def center(self) -> XY:
        x1, y1, x2, y2 = self.geometry.bounds
        return round((x1 + x2) / 2, 7), round((y1 + y2) / 2, 7)


@dataclass
class Change:
    kind: str
    before: Opening | None
    after: Opening | None
    before_members: tuple[Opening, ...] = ()
    after_members: tuple[Opening, ...] = ()

    @property
    def manual(self):
        return "、".join(
            dict.fromkeys(o.reason for o in (self.before, self.after) if o and o.reason)
        )

    @property
    def label(self):
        keys = dict.fromkeys(o.key for o in (self.before, self.after) if o and o.key)
        return " → ".join(".".join(k) for k in keys) or "归属待核"

    @property
    def delta(self):
        if self.before and self.after:
            return difference(self.after.center, self.before.center)
        return None


@dataclass
class Review:
    before: list[Opening]
    after: list[Opening]
    changes: list[Change]
    unchanged: int
    basis: str
    offset: XY


def difference(a, b):
    return round(a[0] - b[0], 7), round(a[1] - b[1], 7)


def offset_shape(shape, delta):
    return set_precision(translate(shape, *delta), GRID)


def alignment(old, new, same_origin):
    """All provided registration evidence must agree. No inferred rotation."""
    checks = {}
    if old.anchors and new.anchors:
        if old.anchors.keys() != new.anchors.keys() or len(set(old.anchors.values())) < 2:
            raise ReviewError("定位基准冲突，至少需要两个同名且位置不同的基准点")
        for key in sorted(old.anchors):
            checks["基准点 " + key] = difference(old.anchors[key], new.anchors[key])
    if old.outline is not None and new.outline is not None:
        shift = difference(old.outline.bounds[:2], new.outline.bounds[:2])
        if not set_precision(old.outline, GRID).equals(offset_shape(new.outline, shift)):
            raise ReviewError("板框轮廓冲突，平移后仍不重合")
        checks["闭合板框"] = shift
    if same_origin and not checks:
        checks["手动指定同原点"] = (0.0, 0.0)
    if not checks:
        raise ReviewError("缺少共同定位基准。核实两层同原点、同方向后可指定 --same-origin")
    if len(set(checks.values())) > 1:
        raise ReviewError(f"定位基准冲突，平移量不一致（mm）{checks}")
    return " / ".join(checks), next(iter(checks.values()))


def _annotate(shapes, pads):
    if not pads:
        return [Opening(s, None, "无焊盘表") for s in shapes]
    centers = STRtree([Point(pad.xy) for pad in pads])
    surfaces = STRtree([pad.surface() for pad in pads])
    identities = Counter((p.ref, p.pin) for p in pads)
    openings = []
    for shape in shapes:
        # A split thermal pad can have no paste over its centre. Trust only
        # explicit copper rectangles, and never ignore contrary centre evidence.
        hits = set(centers.query(shape, predicate="covers"))
        reason = "覆盖多个焊盘中心" if len(hits) > 1 else "符合多个焊盘范围"
        hits.update(surfaces.query(shape, predicate="covered_by"))
        if len(hits) != 1:
            openings.append(Opening(shape, None, reason if hits else "未覆盖焊盘中心"))
            continue
        p = pads[hits.pop()]
        key = (p.ref, p.pin)
        if not all(key) or identities[key] != 1:
            openings.append(Opening(shape, None, "位号或焊盘号缺失或重复"))
        else:
            openings.append(Opening(shape, key))
    return openings


def _groups(openings, remaining, key):
    groups = defaultdict(list)
    for i in sorted(remaining):
        value = key(openings[i])
        if value is not None:
            groups[value].append(i)
    return groups


def _compare(a: Opening, b: Opening):
    if a.center == b.center:
        return Change("reshaped", a, b)
    shifted = offset_shape(b.geometry, difference(a.center, b.center))
    return Change("moved" if a.geometry.equals(shifted) else "moved_reshaped", a, b)


def compare(old: Board, new: Board, *, same_origin=False, history=False) -> Review:
    if not old.shapes and not new.shapes:
        raise ReviewError("两份文件均无开口，请确认输入层")
    basis, shift = alignment(old, new, same_origin)
    after_shapes = [offset_shape(g, shift) for g in new.shapes]
    pads = [
        Pad(p.ref, p.pin, (p.xy[0] + shift[0], p.xy[1] + shift[1]), p.size, p.angle)
        for p in new.pads
    ]
    if history and not pads:
        pads = old.pads  # historical artwork is interpreted in the old design frame
    before = _annotate([set_precision(g, GRID) for g in old.shapes], old.pads)
    after = _annotate(after_shapes, pads)
    return match(before, after, basis, shift)


def match(before: list[Opening], after: list[Opening], basis: str, shift: XY) -> Review:
    """Compare two already registered sets without reassigning pads or moving them twice."""
    left, right = set(range(len(before))), set(range(len(after)))
    changes = []
    # Physical equality takes priority over component renumbering.
    index = _groups(after, right, lambda o: o.center)
    common = defaultdict(list)
    for i, a in enumerate(before):
        for j in index[a.center]:
            if j in right and a.geometry.equals(after[j].geometry):
                left.remove(i)
                right.remove(j)
                if a.key is not None and a.key == after[j].key:
                    common[a.key].append((i, j))
                break
    unchanged = len(before) - len(left)
    # Use the full window set on each affected pad for area and window counts.
    # Physically unchanged members stay in the unchanged count. Do not pull in
    # equal shapes that changed pad ID when components were renumbered.
    lkeys = _groups(before, left, lambda o: o.key)
    rkeys = _groups(after, right, lambda o: o.key)
    for key in sorted(lkeys.keys() | rkeys.keys()):
        matched = common.get(key, ())
        i = sorted(lkeys[key] + [a for a, _ in matched])
        j = sorted(rkeys[key] + [b for _, b in matched])
        if max(len(i), len(j)) < 2:
            continue
        old_members = tuple(before[k] for k in i)
        new_members = tuple(after[k] for k in j)
        a = Opening(union_all([o.geometry for o in old_members]), key) if i else None
        b = Opening(union_all([o.geometry for o in new_members]), key) if j else None
        if not i or not j:
            kind = "added" if j else "removed"
        elif len(i) == len(j) and _compare(a, b).kind == "moved":
            kind = "moved"
        else:
            kind = "split" if len(i) == 1 else "merged" if len(j) == 1 else "repartitioned"
        changes.append(Change(kind, a, b, old_members, new_members))
        left.difference_update(i)
        right.difference_update(j)
    # A moved aperture needs a stable pad ID. Without it we can only pair
    # unambiguous concentric shapes, never two nearest neighbours.
    for key in [lambda o: o.key, lambda o: o.center]:
        lgroup = _groups(before, left, key)
        rgroup = _groups(after, right, key)
        for k, ids in lgroup.items():
            if len(ids) != 1 or len(rgroup[k]) != 1:
                continue
            i, j = ids[0], rgroup[k][0]
            a, b = before[i], after[j]
            if a.key and b.key and a.key != b.key:
                continue
            changes.append(_compare(a, b))
            left.remove(i)
            right.remove(j)
    changes.extend(Change("removed", before[i], None) for i in sorted(left))
    changes.extend(Change("added", None, after[j]) for j in sorted(right))
    return Review(before, after, changes, unchanged, basis, shift)
