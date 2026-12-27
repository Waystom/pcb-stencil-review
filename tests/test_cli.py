import json
from pathlib import Path

import pytest

from stencil_review.__main__ import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def run(tmp_path, other, *args):
    return main(
        [
            str(EXAMPLES / "base.json"),
            str(EXAMPLES / (other + ".json")),
            "--out",
            str(tmp_path),
            *args,
        ]
    )


def test_report_and_exit_code(tmp_path):
    assert (
        run(tmp_path, "rev-b", "--history", str(EXAMPLES / "factory-demo.json"), "--fail-on-change")
        == 1
    )
    report = json.loads((tmp_path / "review.json").read_text())
    assert len(report["design"]["changes"]) == 5
    assert len(report["history"]["changes"]) == 2
    change = next(c for c in report["design"]["changes"] if c["label"] == "R1.2")
    assert change["delta"] == [0.65, -1.2]
    assert report["design"]["before"][change["before"]]["ref"] == "R1"
    html = (tmp_path / "review.html").read_text()
    assert "__REPORT_JSON__" not in html and "R1.2" in html
    assert str(tmp_path) not in html


def test_history_does_not_trigger_design_failure(tmp_path):
    assert (
        run(
            tmp_path,
            "renumbered",
            "--history",
            str(EXAMPLES / "factory-demo.json"),
            "--fail-on-change",
        )
        == 0
    )


def test_conflict_leaves_no_false_clean_result(tmp_path, capsys):
    assert run(tmp_path, "conflict") == 2
    assert "冲突" in capsys.readouterr().err
    assert not (tmp_path / "review.json").exists()


def test_output_cannot_overwrite_input(tmp_path):
    path = tmp_path / "review.json"
    path.write_text("user input")
    assert run(tmp_path, "rev-b") == 2
    assert path.read_text() == "user input"


def test_untrusted_text_cannot_end_the_json_script(tmp_path):
    attack = "</script><script>alert(1)</script>"
    manifest = json.loads((EXAMPLES / "base.json").read_text())
    manifest["pads"][0]["ref"] = attack
    (tmp_path / "base.GTP").write_bytes((EXAMPLES / "base.GTP").read_bytes())
    alt = tmp_path / "alt.json"
    alt.write_text(json.dumps(manifest))
    assert main([str(alt), str(EXAMPLES / "rev-b.json"), "--out", str(tmp_path)]) == 0
    html = (tmp_path / "review.html").read_text()
    assert attack not in html
    assert html.count("</script>") == 2


@pytest.mark.parametrize("raw", [b"bad", b"%FSLAX45Y45*%%MOMM*%%LPC*%M02*"])
def test_bad_paste_blocks_both_reports(tmp_path, raw):
    path = tmp_path / "error.GTP"
    path.write_bytes(raw)
    assert main([str(path), str(path), "--same-origin", "--out", str(tmp_path)]) == 2
    assert not (tmp_path / "review.html").exists()
