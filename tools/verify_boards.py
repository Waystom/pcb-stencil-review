"""Re-export the public coupon projects with JLCEDA Pro and compare to packaged files."""

import argparse
from hashlib import sha256
from pathlib import Path

from stencil_review.__main__ import _editor_default
from stencil_review.editor import Editor
from stencil_review.inputs import load
from stencil_review.ui import FIXTURES, evaluate

ROOT = Path(__file__).resolve().parents[1] / "hardware"


def snapshot():
    return {path: sha256(path.read_bytes()).digest() for path in ROOT.rglob("*") if path.is_file()}


def verify(editor):
    boards = {}
    for revision in "ASB":
        name = "Stencil-Coupon-" + revision + ".eprj3"
        ref = load(FIXTURES / ("coupon-" + revision + ".json"))
        project = load(ROOT / revision / name, editor)
        check, _, _ = evaluate(ref, project)
        if check["changes"] or check["offset"] != (0, 0) or check["before"] != check["after"]:
            raise ValueError(name + " 与随包开口或归属不一致")
        if set(project.pads) != set(ref.pads) or len(project.pads) != len(ref.pads):
            raise ValueError(name + " 焊盘几何不一致")
        boards[revision] = project
        print(
            f"{name}  板框与 {check['unchanged']} 个开口一致，{len(project.pads)} 个焊盘一致",
            flush=True,
        )
    design, history, production = evaluate(
        boards["A"], boards["B"], load(FIXTURES / "simulated-factory.json")
    )
    control, _, _ = evaluate(boards["A"], boards["S"])
    if control["changes"] or control["unchanged"] != 21 or design["unchanged"] != 16:
        raise ValueError("不变开口数量与标注不符")
    if sorted((c["label"], c["kind"]) for c in design["changes"]) != [
        ("C1.1", "reshaped"),
        ("R1.1", "moved"),
        ("R1.2", "moved"),
        ("R2.2", "removed"),
        ("TP5.1", "added"),
        ("U1.11", "split"),
    ]:
        raise ValueError("A → B 与手工标注不符")
    if sorted(c["label"] for c in history["changes"]) != ["R1.1", "U1.11"]:
        raise ValueError("模拟制作稿与标注不符")
    if len(production["changes"]) != 6 or production["after_only_area"] != 5.709882171:
        raise ValueError("制作稿与新版直接对照结果异常")
    print(
        f"制作稿 → B  仅制作稿 {production['before_only_area']:.4f} mm²，仅新版 {production['after_only_area']:.4f} mm²"
    )
    print("通过  A → S 零差异，A → B 六项设计差异，模拟制作稿两项调整")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eda", default=_editor_default())
    args = parser.parse_args()
    originals = snapshot()
    try:
        verify(Editor(args.eda))
    finally:
        if originals != snapshot():
            raise ValueError("复核前后硬件文件内容不同")
        print("hardware/ 下的文件清单及内容均未改变")


if __name__ == "__main__":
    main()
