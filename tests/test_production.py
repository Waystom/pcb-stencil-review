"""Regression cases for physical differences across three registered inputs."""

import pytest
from shapely import box, union_all

from stencil_review.gerber import ReviewError
from stencil_review.inputs import load
from stencil_review.report import evaluate
from stencil_review.review import Board, Pad
from stencil_review.ui import FIXTURES, sample


def test_equal_design_does_not_mean_equal_artwork():
    design, history, actual = sample("history-only")
    assert not design["changes"]
    assert {c["label"] for c in actual["changes"]} == {"U1.11", "R1.1"}
    assert actual["before_only_area"] == 0
    assert actual["after_only_area"] == history["before_only_area"] == 5.74309504
    assert actual["before"] == history["after"]
    assert actual["after"] == design["after"]


def test_unprovided_artwork_is_not_a_zero_result():
    design, history, actual = sample("silk")
    assert history is actual is None
    assert design["before_only_area"] == design["after_only_area"] == 0


@pytest.mark.parametrize("pair", [("coupon-A", "coupon-B"), ("geometry-A", "geometry-B")])
def test_regions_agree_with_independent_full_layer_difference(pair):
    old, new = (load(FIXTURES / (name + ".json")) for name in pair)
    forward, _, _ = evaluate(old, new)
    reverse, _, _ = evaluate(new, old)
    a, b = map(union_all, [old.shapes, new.shapes])
    assert forward["before_only_area"] == pytest.approx(a.difference(b).area, abs=0.000002)
    assert forward["after_only_area"] == pytest.approx(b.difference(a).area, abs=0.000002)
    assert reverse["after_only_area"] == forward["before_only_area"]
    assert reverse["before_only_area"] == forward["after_only_area"]


def test_different_origins_are_registered_once():
    def board(dx, width):
        return Board(
            str(dx),
            [box(dx - width / 2, 0, dx + width / 2, 1)],
            [Pad("R", "1", (dx, 0.5))],
            {"P": (dx, 0), "Q": (dx + 10, 1)},
        )

    _, _, result = evaluate(board(0, 4), board(10, 3), board(-5, 2))
    assert result["input_offsets"] == [(5, 0), (-10, 0)]
    assert result["offset"] == (-15, 0)
    assert result["before_only_area"] == 0 and result["after_only_area"] == 1
    assert result["changes"][0]["delta"] == (0, 0)


def test_third_edge_cannot_override_inconsistent_frame():
    old = Board("base", [box(0, 0, 1, 1)])
    a = Board("A", old.shapes, outline=box(0, 0, 2, 2))
    b = Board("B", old.shapes, outline=box(1, 0, 3, 2))
    with pytest.raises(ReviewError, match="制作稿"):
        evaluate(old, a, b, same_origin=True)


def test_entire_group_moved_added_or_deleted_once():
    def board(x):
        return Board(
            "x",
            [box(x - 1, 0, x - 0.1, 1), box(x + 0.1, 0, x + 1, 1)],
            [Pad("U", "9", (x, 0.5), (3, 2))],
        )

    a, b, empty = board(0), board(5), Board("empty", [])
    for first, second, label in [(a, b, "moved"), (a, empty, "removed"), (empty, a, "added")]:
        design, _, _ = evaluate(first, second, same_origin=True)
        (change,) = design["changes"]
        assert (change["label"], change["kind"]) == ("U.9", label)
        assert change["before_only"]["area"] == (0 if first is empty else 1.8)
        assert change["after_only"]["area"] == (0 if second is empty else 1.8)


def test_overlap_between_different_keys_is_not_double_counted():
    a = Board("a", [box(0, 0, 4, 1)], [Pad("R1", "1", (1, 0.5))])
    b = Board("b", [box(1, 0, 5, 1)], [Pad("D1", "1", (2, 0.5))])
    d, _, _ = evaluate(a, b, same_origin=True)
    assert len(d["changes"]) == 2
    assert d["before_only_area"] == d["after_only_area"] == 1


def test_equal_area_does_not_mask_shape_change():
    design, _, _ = sample("geometry")
    c = next(x for x in design["changes"] if x["label"] == "TP3.1")
    assert c["area_delta"] == 0 and c["before_only"]["area"] > 1
    assert c["before_only"]["path"] and c["after_only"]["path"]
