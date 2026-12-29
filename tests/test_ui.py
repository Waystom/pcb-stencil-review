import base64
import json
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

import pytest

from stencil_review.gerber import ReviewError
from stencil_review.report import render
from stencil_review.ui import FIXTURES, Workbench, compare_uploads, sample

ROOT = Path(__file__).resolve().parents[1]


def file(name, raw=b""):
    return {"name": name, "content": base64.b64encode(raw).decode()}


def trio(rev):
    return [file(p.name, p.read_bytes()) for p in sorted(FIXTURES.glob(f"coupon-{rev}.*"))]


def zip_bytes(rev):
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for suffix in ("GTP", "GKO"):
            p = FIXTURES / f"coupon-{rev}.{suffix}"
            archive.write(p, p.name)
    return stream.getvalue()


def test_example_cases_and_offline_html():
    design, history, production = sample("board")
    assert len(design["changes"]) == 6
    assert len(history["changes"]) == 2 and "模拟" in history["files"][1]
    assert sample("silk")[0]["unchanged"] == 21
    assert sample("reverse")[0]["changes"][0]["kind"] == "merged"
    with pytest.raises(ReviewError):
        sample("unknown")
    design["files"][0] = history["files"][0] = "__LOCAL_MODE__<top>"
    payload, html = render(design, history, production)
    assert 'data-app="false"' in html and "__SCRIPT__" not in html and "__STYLES__" not in html
    assert "__LOCAL_MODE__" in html and "<top>" not in html
    assert json.loads(payload)["design"]["files"][0] == "__LOCAL_MODE__<top>"


def test_manifest_and_zip_import():
    design, history, production = compare_uploads(
        {"old": trio("A"), "new": trio("B"), "history": [file("old.zip", zip_bytes("A"))]},
        "unused",
    )
    assert design == sample("board")[0]
    assert production["changes"] == design["changes"]
    assert not history["changes"] and history["unchanged"] == 21


def test_manual_origin_must_be_explicit():
    a = [item for item in trio("A") if item["name"].endswith(".GTP")]
    with pytest.raises(ReviewError, match="共同定位"):
        compare_uploads({"old": a, "new": a, "same_origin": "false"}, "unused")
    result, _, _ = compare_uploads({"old": a, "new": a, "same_origin": True}, "unused")
    assert "手动" in result["basis"]
    with_frame = [item for item in trio("A") if not item["name"].endswith(".json")]
    result, _, _ = compare_uploads({"old": with_frame, "new": with_frame}, "unused")
    assert result["basis"] == "闭合板框" and result["unchanged"] == 21


@pytest.mark.parametrize(
    "path",
    ["/a.GTP", "../test.GTP", "a/../b.GTP", "C:/top.GTP", "a\\b.GTP", "a\x00.GTP", "bad.exe"],
)
def test_bad_file_names(path):
    with pytest.raises(ReviewError, match="旧版"):
        compare_uploads({"old": [file(path)]}, "unused")


@pytest.mark.parametrize(
    "files",
    [
        [file("old.json", b'{"paste":"missing.GTP"}')],
        [file("a.zip", b"invalid")],
        [file("test.eprj3")],
        [file("one.GTP"), file("two.GTP")],
        [file("one.GTP"), file("two.zip")],
        [file("one.GTP"), file("old.eprj3")],
        [file("a.GTP"), file("a.GTP")],
        [],
    ],
)
def test_invalid_groups_are_blocked(files):
    with pytest.raises(ReviewError):
        compare_uploads({"old": files, "new": trio("B")}, "unused")


def test_folder_import_preserves_relative_structure_and_cleans_up(monkeypatch):
    folder = ROOT / "hardware" / "A"
    uploads = [
        file("A/" + p.relative_to(folder).as_posix(), p.read_bytes())
        for p in folder.rglob("*")
        if p.is_file()
    ]
    saved = []

    def read(self, path):
        assert path.name == "Stencil-Coupon-A.eprj3"
        assert (path.parent / "pcb/PCB1.epcb2").is_file()
        saved.append(path)
        return zip_bytes("A"), []

    monkeypatch.setattr("stencil_review.ui.Editor.read", read)
    result, _, _ = compare_uploads({"old": uploads, "new": trio("S")}, "unused")
    assert result["unchanged"] == 21 and not saved[0].exists()


def test_loopback_server_origins_and_errors():
    with Workbench(0, "unused") as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()

        def call(method, path, body=None, **extra):
            conn = HTTPConnection(*server.server_address, timeout=4)
            headers = {"Origin": server.origin, "Content-Type": "application/json", **extra}
            conn.request(
                method, path, body=json.dumps(body) if body is not None else None, headers=headers
            )
            response = conn.getresponse()
            data = response.read().decode()
            conn.close()
            return response.status, data

        try:
            assert server.server_address[0] == "127.0.0.1"
            assert 'data-app="true"' in call("GET", "/")[1]
            assert call("GET", "/", Host="invalid.test")[0] == 403
            assert call("GET", "/files")[0] == 404
            assert (
                call("POST", "/compare", {"sample": "board"}, Origin="https://unrelated.invalid")[0]
                == 403
            )
            assert (
                call("POST", "/compare", {"sample": "board"}, **{"Content-Type": "text/plain"})[0]
                == 403
            )
            with server.lock:
                assert call("POST", "/compare", {"sample": "board"})[0] == 409
            status, msg = call("POST", "/compare", {"old": [], "new": trio("A")})
            assert status == 422 and "error" in json.loads(msg)
            status, data = call("POST", "/compare", {"old": trio("A"), "new": trio("B")})
            assert status == 200 and len(json.loads(data)["design"]["changes"]) == 6
        finally:
            server.shutdown()
            thread.join(timeout=1)


def test_links_use_shared_old_opening_not_names():
    from stencil_review.report import links

    d, h, _ = sample("board")
    matches = links(d, h)
    assert {d["changes"][x["design"]]["label"] for x in matches} == {"R1.1", "U1.11"}
    for x in matches:
        assert h["changes"][x["history"]]["label"] == d["changes"][x["design"]]["label"]
        assert len(x["before_ids"]) == 1
    assert not links(d, None)
    for c in h["changes"]:
        c["label"] = "other"
    assert links(d, h) == matches
    h["before"].reverse()
    with pytest.raises(ReviewError, match="旧版数据"):
        links(d, h)


@pytest.mark.parametrize(
    ("filename", "case"),
    [("demo", "board"), ("silk", "history-only"), ("geometry", "geometry")],
)
def test_published_examples_have_current_viewer_and_evidence(filename, case):
    """Catch stale embedded UI even when the changed viewer is only used offline."""
    html = (ROOT / "docs" / f"{filename}.html").read_text(encoding="utf-8")
    payload, fresh = render(*sample(case))
    marker = '<script type="application/json" id="data">'
    head, rest = html.split(marker)
    raw, tail = rest.split("</script>", 1)
    assert fresh.startswith(head + marker) and fresh.endswith("</script>" + tail)
    actual, expected = json.loads(raw), json.loads(payload)
    assert actual["schema"] == expected["schema"]
    assert actual["links"] == expected["links"]
    for key in ("design", "history", "production"):
        got, want = actual[key], expected[key]
        if want is None:
            assert got is None
            continue
        assert got["files"] == want["files"] and got["unchanged"] == want["unchanged"]
        for field in ("before_only_area", "after_only_area"):
            assert got[field] == pytest.approx(want[field], abs=2e-6)
        assert [(c["label"], c["kind"]) for c in got["changes"]] == [
            (c["label"], c["kind"]) for c in want["changes"]
        ]
