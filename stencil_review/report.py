"""Generate portable JSON and a self-contained local review page."""

import csv
import json
from io import StringIO
from pathlib import Path

from shapely import STRtree, get_parts, union_all

from .gerber import ReviewError
from .review import KINDS, Review, alignment, compare, difference, match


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


def _uncovered(opening, opposite):
    """Subtract the entire opposite layer, even for overlapping pads with different IDs."""
    if opening is None:
        return {"area": 0.0, "path": ""}
    geom = opening.geometry
    hits = opposite.query(geom, predicate="intersects")
    if len(hits):
        geom = geom.difference(union_all(opposite.geometries.take(hits)))
    return {"area": round(geom.area, 9), "path": _path(geom) if not geom.is_empty else ""}


def _change(c, before, after, old_index, new_index):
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
        "before_only": _uncovered(c.before, new_index),
        "after_only": _uncovered(c.after, old_index),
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
    old_index = STRtree([o.geometry for o in review.before])
    new_index = STRtree([o.geometry for o in review.after])
    changes = [_change(c, before, after, old_index, new_index) for c in review.changes]
    return {
        "files": [old.name, new.name],
        "basis": review.basis,
        "offset": review.offset,
        "unchanged": review.unchanged,
        "before": [_detail(o) for o in review.before],
        "after": [_detail(o) for o in review.after],
        "changes": changes,
        "before_only_area": round(sum(c["before_only"]["area"] for c in changes), 9),
        "after_only_area": round(sum(c["after_only"]["area"] for c in changes), 9),
        "outline": _path(old.outline) if old.outline is not None else None,
        "bounds": list(old.outline.bounds) if old.outline is not None else None,
    }


def evaluate(old, new, history=None, same_origin=False):
    """Use the old design as the single coordinate system for all three comparisons."""
    revision = compare(old, new, same_origin=same_origin)
    design = section(revision, old, new)
    if history is None:
        return design, None, None
    factory = compare(old, history, history=True, same_origin=same_origin)
    previous = section(factory, old, history)
    offset = difference(revision.offset, factory.offset)
    if (history.anchors and new.anchors) or (
        history.outline is not None and new.outline is not None
    ):
        _, direct = alignment(history, new, False)
        if direct != offset:
            raise ReviewError("制作稿与新版的共同基准和旧版对齐结果冲突")
    if not factory.after and not revision.after:
        raise ReviewError("制作稿和新版均无开口，请核实输入层")
    final = match(factory.after, revision.after, "统一到旧版坐标", offset)
    # Artwork and design already have old-frame coordinates. Use its outline as well.
    actual = section(final, old, new)
    actual["files"][0] = history.name
    actual["input_offsets"] = [factory.offset, revision.offset]
    actual["input_bases"] = [factory.basis, revision.basis]
    return design, previous, actual


def write_report(folder, design, history=None, production=None):
    payload, page = render(design, history, production)
    return _save(folder, payload, page, checklist(design, history, production))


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


def serialize(design, history=None, production=None):
    result = {
        "schema": 3,
        "unit": "mm",
        "design": design,
        "history": history,
        "production": production,
        "links": links(design, history),
    }
    return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def render(design, history=None, production=None, *, interactive=False):
    payload = serialize(design, history, production)

    def source(name):
        return Path(__file__).with_name(name).read_text(encoding="utf-8")

    page = source("report.html").replace("__LOCAL_MODE__", "true" if interactive else "false")
    page = page.replace("__STYLES__", source("workbench.css") + "\n" + source("layers.css"))
    scripts = ("geometry.js", "workbench.js", "evidence.js", "layers.js")
    page = page.replace("__SCRIPT__", "\n".join(source(name) for name in scripts))
    return payload, page.replace("__REPORT_JSON__", payload.replace("<", r"\u003c"))


def _cell(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\n", "\r")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def _area(view, c, key):
    group = c["old_group" if key == "before" else "new_group"]
    if group is not None:
        return group["area"]
    return view[key][c[key]]["area"] if c[key] is not None else None


def checklist(design, history=None, production=None):
    """Match the browser's CSV columns. Numeric cells stay numeric."""
    output = StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    columns = [
        "分组",
        "旧版",
        "对比版",
        "焊盘",
        "差异",
        "原开口数",
        "现开口数",
        "旧面积 mm²",
        "新面积 mm²",
        "面积变化 %",
        "ΔX mm",
        "ΔY mm",
        "人工核实原因",
        "已复核",
        "复核备注",
        "对照组关联项",
        "仅起始层 mm²",
        "仅对比层 mm²",
    ]
    writer.writerow(columns)
    crosslinks = links(design, history)
    for name, side, view, other in [
        ("本次改版", "design", design, history),
        ("历史制作", "history", history, design),
        ("制作稿 → 新版", "production", production, None),
    ]:
        if not view:
            continue
        prefix = [name, *map(_cell, view["files"])]
        if not view["changes"]:
            writer.writerow([*prefix, "", "未发现开口变化", *([""] * (len(columns) - 7)), 0, 0])
        refs = {}
        if other is not None:
            target = "history" if side == "design" else "design"
            for link in crosslinks:
                refs.setdefault(link[side], []).append(other["changes"][link[target]]["label"])
        for i, c in enumerate(view["changes"]):
            writer.writerow(
                [
                    *prefix,
                    _cell(c["label"]),
                    c["title"],
                    len(c["before_ids"]),
                    len(c["after_ids"]),
                    _area(view, c, "before"),
                    _area(view, c, "after"),
                    c["area_percent"],
                    *(c["delta"] or (None, None)),
                    _cell(c["manual"]),
                    "是" if c["reviewed"] else "否",
                    _cell(c["note"]),
                    _cell("、".join(refs.get(i, []))),
                    c["before_only"]["area"],
                    c["after_only"]["area"],
                ]
            )
    return "\ufeff" + output.getvalue()


def _save(folder, payload, page, table):
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        for name, contents in [
            ("review.json", payload + "\n"),
            ("review.csv", table),
            ("review.html", page),
        ]:
            dest = folder / name
            # Exclusive creation protects pre-existing reports and symlinks, even in concurrent runs.
            try:
                with dest.open("x", encoding="utf-8", newline="") as f:
                    created.append(dest)
                    f.write(contents)
            except FileExistsError as exc:
                raise ReviewError(f"{dest} 已存在。请使用 --out 指定新的输出目录") from exc
    except (OSError, ValueError):
        for created_file in created:
            created_file.unlink(missing_ok=True)
        raise
