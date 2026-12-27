"""Generate portable JSON and a self-contained local review page."""

import json
from pathlib import Path

from .gerber import ReviewError
from .review import KINDS, Review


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
        "path": " ".join(
            "M" + "L".join(f"{x:.6f},{-y:.6f}" for x, y in ring.coords[:-1]) + "Z"
            for ring in [geom.exterior, *geom.interiors]
        ),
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
        "changes": [
            {
                "kind": c.kind,
                "title": KINDS[c.kind],
                "label": c.label,
                "manual": c.manual,
                "delta": c.delta,
                "before": before.get(id(c.before)),
                "after": after.get(id(c.after)),
            }
            for c in review.changes
        ],
    }


def write_report(folder, design, history=None):
    result = {"schema": 1, "unit": "mm", "design": design, "history": history}
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    page = template.replace("__REPORT_JSON__", payload.replace("<", r"\u003c"))
    folder.mkdir(parents=True, exist_ok=True)
    for dest in [folder / "review.json", folder / "review.html"]:
        if dest.is_symlink() or dest.exists():
            raise ReviewError(f"{dest} 已存在。请使用 --out 指定新的输出目录")
    (folder / "review.json").write_text(payload + "\n", encoding="utf-8")
    (folder / "review.html").write_text(page, encoding="utf-8")
