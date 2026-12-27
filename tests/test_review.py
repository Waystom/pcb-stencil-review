import pytest
from shapely import box

from stencil_review.gerber import ReviewError
from stencil_review.review import Board, Pad, compare


def rect(x, w=1):
    return box(x - w / 2, 0, x + w / 2, 1)


def board(dx=0):
    return Board(
        "A",
        [rect(dx + 1), rect(dx + 4)],
        [Pad("R1", "1", (dx + 1, 0.5)), Pad("R1", "2", (dx + 4, 0.5))],
        {"A": (dx, 0), "B": (dx + 10, 0)},
    )


def test_alignment_and_changes():
    old, new = board(), board(10)
    assert compare(old, new).unchanged == 2
    new.shapes = [rect(13), rect(18)]
    new.pads = [Pad("R1", "1", (13, 0.5)), Pad("D1", "A", (18, 0.5))]
    result = compare(old, new)
    assert result.offset == (-10, 0)
    assert [(c.kind, c.label, c.delta) for c in result.changes] == [
        ("moved", "R1.1", (2, 0)),
        ("removed", "R1.2", None),
        ("added", "D1.A", None),
    ]
    assert new.pads[0].xy == (13, 0.5)


def test_history_inherits_old_pad_map():
    old = board()
    history = Board("made", [rect(1, 0.9), rect(4)])
    (change,) = compare(old, history, history=True, same_origin=True).changes
    assert (change.kind, change.label, change.manual) == ("reshaped", "R1.1", "")


def test_conflict_cannot_be_overridden():
    new = board()
    new.anchors["B"] = (10, 0.001)
    with pytest.raises(ReviewError, match="基准冲突"):
        compare(board(), new, same_origin=True)


def test_frames_need_same_shape_not_only_same_bounds():
    old, new = board(), board()
    old.outline = box(0, 0, 6, 3)
    new.outline = old.outline.difference(box(2, 2, 4, 4))
    with pytest.raises(ReviewError, match="板框"):
        compare(old, new)


def test_ambiguous_mappings_are_not_guessed():
    old, new = board(), board()
    old.pads.append(Pad("R2", "2", (1.1, 0.4)))
    new.shapes[0] = rect(2)
    result = compare(old, new)
    assert [(c.kind, c.manual) for c in result.changes] == [
        ("removed", "覆盖多个焊盘中心"),
        ("added", "未覆盖焊盘中心"),
    ]


def test_missing_alignment_requires_explicit_same_origin():
    raw = Board("a", [rect(0)])
    with pytest.raises(ReviewError, match="same-origin"):
        compare(raw, raw)
    assert compare(raw, raw, same_origin=True).changes == []


def test_moved_and_resized():
    old, new = board(), board()
    new.shapes[0] = rect(1.1, 1.2)
    (c,) = compare(old, new).changes
    assert c.kind == "moved_reshaped"
    assert c.delta == (0.1, 0)


def test_two_empty_layers_are_inconclusive():
    with pytest.raises(ReviewError, match="均无开口"):
        compare(Board("a", []), Board("b", []), same_origin=True)
