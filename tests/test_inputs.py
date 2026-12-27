import json
from zipfile import ZipFile

import pytest

from stencil_review.editor import Editor
from stencil_review.gerber import ReviewError
from stencil_review.inputs import load

HEADER = "%FSLAX45Y45*%%MOMM*%%ADD10C,0.1*%D10*"
PASTE = HEADER + "X100000Y100000D03*M02*"
FRAME = HEADER + "X0Y0D02*X200000D01*Y200000D01*X0D01*Y0D01*M02*"


def test_zip_reads_geometry_and_outline_without_unpacking(tmp_path):
    archive = tmp_path / "demo.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("a/Top.GTP", PASTE)
        z.writestr("a/Outline.GKO", FRAME)
    x = load(archive)
    assert len(x.shapes) == 1
    assert x.outline.area == 4
    assert not (tmp_path / "a").exists()
    with ZipFile(archive, "a") as z:
        z.writestr("b/Top.gtp", PASTE)
    with pytest.raises(ReviewError, match="唯一"):
        load(archive)


def test_manifest_confines_paths(tmp_path):
    path = tmp_path / "test.json"
    path.write_text(json.dumps({"paste": "../private.GTP"}))
    with pytest.raises(ReviewError, match="同目录"):
        load(path)


def test_editor_cleanup_on_error(tmp_path, monkeypatch):
    project = tmp_path / "board.eprj3"
    project.write_text("{}")
    (tmp_path / "pcb").mkdir()
    editor = Editor()
    editor.root = tmp_path
    calls = []

    def stub(*args):
        calls.append(args)
        if args[0] == "open":
            assert args[-1] != str(project)
            return {"sessionId": "mock"}
        if args[0] == "invoke":
            raise ReviewError("failed export")
        return {"status": "closed"}

    monkeypatch.setattr(editor, "_run", stub)
    with pytest.raises(ReviewError, match="failed export"):
        editor.read(project)
    assert calls[-1] == ("session", "close", "--session", "mock", "--destroy")
    assert not list(tmp_path.glob("stencil-review-*"))
    assert project.read_text() == "{}"


def test_null_pin_is_unassigned(tmp_path):
    from stencil_review.review import compare

    path = tmp_path / "data.json"
    (tmp_path / "a.GTP").write_text(PASTE)
    path.write_text(
        json.dumps({"paste": "a.GTP", "pads": [{"ref": "R1", "pin": None, "x": 1, "y": 1}]})
    )
    board = load(path)
    (opening,) = compare(board, board, same_origin=True).before
    assert opening.key is None and "缺失" in opening.reason
