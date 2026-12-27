"""Generate portable JSON and a self-contained local review page."""

import json
from pathlib import Path

from shapely import get_parts

from .gerber import ReviewError
from .review import KINDS, Review


def _path(geom):
    return " ".join(
        "M" + "L".join(f"{x:.6f},{-y:.6f}" for x, y in ring.coords[:-1]) + "Z"
        for part in get_parts(geom)
        for ring in [part.exterior, *part.interiors]
    )


def _detail(opening):
    if opening is None:
        return None
    geom = opening.geometry
    bounds = [round(v, 6) for v in geom.bounds]
    return {
        "ref": opening.key[0] if opening.key else None,
        "pin": opening.key[1] if opening.key else None,
        "reason": opening.reason,
        "center": opening.center,
        "bounds": bounds,
        "area": round(geom.area, 9),
        "path": _path(geom),
    }


def _change(c, before, after):
    old = c.before_members or ((c.before,) if c.before else ())
    new = c.after_members or ((c.after,) if c.after else ())
    left = [before[id(o)] for o in old]
    right = [after[id(o)] for o in new]
    a = sum(o.geometry.area for o in old)
    b = sum(o.geometry.area for o in new)
    return {
        "kind": c.kind,
        "title": KINDS[c.kind],
        "label": c.label,
        "manual": c.manual,
        "reviewed": False,
        "note": "",
        "delta": c.delta,
        "area_delta": round(b - a, 9),
        "area_percent": round(100 * (b - a) / a, 3) if a else None,
        "before": left[0] if len(left) == 1 else None,
        "after": right[0] if len(right) == 1 else None,
        "before_ids": left,
        "after_ids": right,
        "old_group": _detail(c.before) if len(left) > 1 else None,
        "new_group": _detail(c.after) if len(right) > 1 else None,
    }


def section(review: Review, old, new):
    before = {id(o): i for i, o in enumerate(review.before)}
    after = {id(o): i for i, o in enumerate(review.after)}
    return {
        "files": [old.name, new.name],
        "basis": review.basis,
        "offset": review.offset,
        "unchanged": review.unchanged,
        "before": [_detail(o) for o in review.before],
        "after": [_detail(o) for o in review.after],
        "changes": [_change(c, before, after) for c in review.changes],
        "outline": _path(old.outline) if old.outline is not None else None,
        "bounds": list(old.outline.bounds) if old.outline is not None else None,
    }


def write_report(folder, design, history=None):
    payload, page = render(design, history)
    return _save(folder, payload, page)


def links(design, history):
    """Link both review lists only by their actual shared old geometry."""
    if not history:
        return []
    if design["before"] != history["before"] or design["files"][0] != history["files"][0]:
        raise ReviewError("制作稿和本次设计没有使用同一份旧版数据")
    owners = {old: j for j, c in enumerate(history["changes"]) for old in c["before_ids"]}
    matches = []
    for i, change in enumerate(design["changes"]):
        overlap = {}
        for old in change["before_ids"]:
            if old in owners:
                overlap.setdefault(owners[old], []).append(old)
        for j, ids in overlap.items():
            matches.append({"design": i, "history": j, "before_ids": ids})
    return matches


def serialize(design, history=None):
    result = {
        "schema": 2,
        "unit": "mm",
        "design": design,
        "history": history,
        "links": links(design, history),
    }
    return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def render(design, history=None, *, interactive=False):
    payload = serialize(design, history)

    def source(name):
        return Path(__file__).with_name(name).read_text(encoding="utf-8")

    page = source("report.html").replace("__LOCAL_MODE__", "true" if interactive else "false")
    page = page.replace("__STYLES__", source("workbench.css"))
    page = page.replace("__SCRIPT__", source("workbench.js"))
    return payload, page.replace("__REPORT_JSON__", payload.replace("<", r"\u003c"))


def _save(folder, payload, page):
    folder.mkdir(parents=True, exist_ok=True)
    for dest in [folder / "review.json", folder / "review.html"]:
        if dest.is_symlink() or dest.exists():
            raise ReviewError(f"{dest} 已存在。请使用 --out 指定新的输出目录")
    (folder / "review.json").write_text(payload + "\n", encoding="utf-8")
    (folder / "review.html").write_text(page, encoding="utf-8")
