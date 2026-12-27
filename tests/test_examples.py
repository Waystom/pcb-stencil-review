from pathlib import Path

import pytest

from stencil_review.gerber import ReviewError
from stencil_review.inputs import load
from stencil_review.review import compare

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name):
    return load(EXAMPLES / (name + ".json"))


def test_reordered_and_renumbered():
    result = compare(example("base"), example("renumbered"))
    assert result.unchanged == 30 and not result.changes


def test_revision_and_historical_adjustments_are_separate():
    old = example("base")
    design = compare(old, example("rev-b"))
    history = compare(old, example("factory-demo"), history=True)
    assert design.offset == (-10, -5)
    assert design.unchanged == 26
    assert {(c.label, c.kind, c.delta) for c in design.changes} == {
        ("R1.1", "moved", (0.65, -1.2)),
        ("R1.2", "moved", (0.65, -1.2)),
        ("TP1.1", "added", None),
        ("R2.2", "removed", None),
        ("C1.1", "reshaped", (0, 0)),
    }
    assert history.unchanged == 28
    assert {(c.label, c.kind) for c in history.changes} == {
        ("C1.2", "reshaped"),
        ("U1.9", "reshaped"),
    }


def test_conflicting_manifest():
    with pytest.raises(ReviewError, match="基准冲突"):
        compare(example("base"), example("conflict"))
