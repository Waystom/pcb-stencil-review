from pathlib import Path

import pytest
from shapely import box

from stencil_review.inputs import load
from stencil_review.report import section
from stencil_review.review import Board, Pad, compare

FIXTURES = Path(__file__).resolve().parents[1] / "stencil_review" / "fixtures"


def coupon(rev):
    return load(FIXTURES / f"coupon-{rev}.json")


def test_silk_control():
    old, silk = coupon("A"), coupon("S")
    assert old.outline.bounds == (0, 0, 38.1, 25.4)
    assert len(old.pads) == 21
    result = compare(old, silk)
    assert result.unchanged == 21 and not result.changes
    assert all(o.key for o in result.before)


def test_revision_ground_truth():
    a, b = coupon("A"), coupon("B")
    result = compare(a, b)
    assert (len(result.before), len(result.after), result.unchanged) == (21, 24, 16)
    assert len(result.changes) == 6
    assert not any(c.manual for c in result.changes)
    items = {c["label"]: c for c in section(result, a, b)["changes"]}
    assert {k: v["kind"] for k, v in items.items()} == {
        "R1.1": "moved",
        "R1.2": "moved",
        "R2.2": "removed",
        "C1.1": "reshaped",
        "TP5.1": "added",
        "U1.11": "split",
    }
    for ref in ("R1.1", "R1.2"):
        assert items[ref]["delta"] == (0.508, -0.381)
    thermal = items["U1.11"]
    assert len(thermal["before_ids"]) == 1 and len(thermal["after_ids"]) == 4
    assert thermal["new_group"]["area"] == pytest.approx(4 * (94 * 0.0254) ** 2)
    assert thermal["area_percent"] == pytest.approx(-26.975)
    inverse = compare(b, a)
    assert [(c.label, c.kind) for c in inverse.changes if c.label == "U1.11"] == [
        ("U1.11", "merged")
    ]


def test_history_uses_original_board():
    a = coupon("A")
    simulated = load(FIXTURES / "simulated-factory.json")
    history = compare(a, simulated, history=True)
    assert {(c.label, c.kind) for c in history.changes} == {
        ("R1.1", "reshaped"),
        ("U1.11", "reshaped"),
    }


def test_ambiguous_window_touches_two_rectangles():
    b = Board(
        "b",
        [box(-0.1, 0.1, 0.1, 0.3)],
        [Pad("A", "1", (-1, 0), (3, 1)), Pad("B", "1", (1, 0), (3, 1))],
    )
    (o,) = compare(b, b, same_origin=True).before
    assert o.key is None and o.reason


def test_rotation_and_alignment_of_copper_rectangle():
    a = Board(
        "a",
        [box(-0.1, 1, 0.1, 1.2)],
        [Pad("R", "1", (0, 0), (4, 1), 90)],
        {"A": (0, 0), "B": (10, 10)},
    )
    b = Board(
        "b",
        [box(4.9, 1, 5.1, 1.2)],
        [Pad("R", "1", (5, 0), (4, 1), 90)],
        {"A": (5, 0), "B": (15, 10)},
    )
    c = compare(a, b)
    assert c.before[0].key == c.after[0].key == ("R", "1")
