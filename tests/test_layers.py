"""Exercise the same JS projection code that ships in each self-contained report."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from shapely import box

from stencil_review.report import evaluate, render
from stencil_review.review import Board
from stencil_review.ui import sample

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "stencil_review" / "geometry.js").read_text(encoding="utf-8")


def run_js(body, data=None):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is needed only for projection tests")
    source = JS + "\nconst input = JSON.parse(require('node:fs').readFileSync(0,'utf8'));\n" + body
    out = subprocess.run(
        [node, "-e", source],
        input=json.dumps(data),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_camera_projects_all_corners_and_aligns_wipe():
    result = run_js("""
const box = [-5, 20, 33.1, 45.4];
const checks = [];
for (const yaw of [-1.7, -0.24, 0, 1.05, 2.1]) {
  for (const pitch of [0, 0.61, 1.12, 1.31]) {
    for (const gap of [0, 0.53, 1]) {
      const {matrix} = layerCamera(box, 463, 301, yaw, pitch, gap);
      const top = matrix(-1), bottom = matrix(1);
      for (const transform of [top, bottom]) {
        const [a,b,c,d,e,f] = transform;
        for (const x of [box[0],box[2]]) for (const y of [box[1],box[3]]) {
          checks.push(Math.abs(a*x-c*y+e) <= 231.500001 && Math.abs(b*x-d*y+f) <= 150.500001);
        }
        checks.push(a*d-b*c > 0);
      }
      checks.push(top.every((v,i) => i === 5 && gap && pitch ? v < bottom[i] : v === bottom[i]));
    }
  }
}
console.log(JSON.stringify(checks.every(Boolean)));
""")
    assert result


@pytest.mark.parametrize("case", ["board", "reverse", "geometry", "history-only"])
def test_selected_window_extents_include_both_revisions(case):
    for group in sample(case):
        if not group:
            continue
        selections = run_js(
            """
const result = input.changes.map((_, i) => layerSelection(input, i));
if (!result.length) result.push(layerSelection(input, -1));
console.log(JSON.stringify(result));
""",
            group,
        )
        if not group["changes"]:
            assert selections == [{"box": None, "left": [], "right": []}]
            continue
        for c, focus in zip(group["changes"], selections, strict=True):
            bounds = []
            for side, items, face in [("left", "before", "old"), ("right", "after", "next")]:
                members = [group[items][i] for i in c[items + "_ids"]]
                assert focus[side] == c[items + "_ids"]
                if members:
                    assert focus[face]["area"] == pytest.approx(sum(o["area"] for o in members))
                    bounds.extend(item["bounds"] for item in members)
                else:
                    assert face not in focus
            assert focus["box"] == [
                fn(coords) for fn, coords in zip((min, min, max, max), zip(*bounds), strict=True)
            ]


@pytest.mark.parametrize("reverse", [False, True])
def test_raw_paste_with_empty_side_has_finite_display_frame(reverse):
    pair = (Board("empty", []), Board("raw", [box(-7, 10, 3, 11)]))
    group, _, _ = evaluate(*(pair[::-1] if reverse else pair), same_origin=True)
    frame = run_js("console.log(JSON.stringify(layerBounds(input)));", group)
    assert frame == pytest.approx([-7.6, 9.4, 3.6, 11.6])
    assert group["outline"] is None and group["bounds"] is None


def test_offline_layer_inspection_does_not_modify_export():
    case = sample("board")
    case[0]["files"][0] = case[1]["files"][0] = "</script><img src=x>"
    payload, offline = render(*case)
    interactive_payload, local = render(*case, interactive=True)
    assert interactive_payload == payload
    for html in (offline, local):
        assert JS in html and 'id="inspector"' in html and 'id="wipe"' in html
        assert "</script><img src=x>" not in html
        assert "<script src=" not in html
        assert html.index("function layerCamera(") < html.index("initInspector();")


def test_aperture_hit_test_inverts_both_rotated_projections():
    group = sample("board")[0]
    worst = run_js(
        """
let worst = 0;
for (const yaw of [-2.4, -0.24, 0.51, 1.57]) {
  const cam = layerCamera(layerBounds(input), 680, 405, yaw, 1.12, .53);
  for (const side of [-1, 1]) {
    const m = cam.matrix(side), [a,b,c,d,e,f] = m;
    for (const {center: [x,y]} of side < 0 ? input.after : input.before) {
      const [xx,yy] = layerPoint(m,a*x-c*y+e,b*x-d*y+f);
      worst = Math.max(worst,Math.abs(xx-x),Math.abs(yy+y));
    }
  }
}
console.log(JSON.stringify(worst));
""",
        group,
    )
    assert worst < 1e-10
