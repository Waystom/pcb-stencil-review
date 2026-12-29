"""CLI entry point for stencil-review."""

import argparse
import shutil
import sys
from pathlib import Path
from subprocess import TimeoutExpired
from zipfile import BadZipFile

from shapely.errors import GEOSException

from .editor import Editor
from .inputs import load
from .report import evaluate, links, write_report


def _editor_default():
    local = Path.home() / ".local" / "bin" / "lceda-pro"
    return shutil.which("lceda-pro") or (str(local) if local.is_file() else "lceda-pro")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="stencil-review", description="比较同一 PCB 改版前后的顶层钢网开口，输出离线复核报告。"
    )
    parser.add_argument(
        "old", type=Path, help="旧版 .eprj3 工程、Gerber ZIP、顶层 .GTP 或 JSON 清单"
    )
    parser.add_argument("new", type=Path, help="新版，支持与旧版相同的格式")
    parser.add_argument("--history", type=Path, help="旧版钢网制作稿，与旧设计单独比较")
    parser.add_argument(
        "--same-origin", action="store_true", help="没有共同基准时，声明已核实两版原点、方向相同"
    )
    parser.add_argument("--out", type=Path, default=Path("out"), help="新报告目录，默认 out")
    parser.add_argument("--eda", default=_editor_default(), help="嘉立创 EDA 专业版客户端路径")
    parser.add_argument(
        "--fail-on-change", action="store_true", help="本次设计有差异时返回退出码 1"
    )
    parser.add_argument(
        "--fail-on-production",
        action="store_true",
        help="制作稿与新版有差异时返回 1，需要 --history",
    )
    args = parser.parse_args(argv)
    if args.fail_on_production and not args.history:
        print("--fail-on-production 需要 --history 指定旧版制作稿", file=sys.stderr)
        return 2
    eda = Editor(args.eda)
    try:
        old = load(args.old, eda)

        new = load(args.new, eda)
        artwork = load(args.history, eda) if args.history else None
        design, history, production = evaluate(old, new, artwork, args.same_origin)
        write_report(args.out, design, history, production)
    except (
        OSError,
        ValueError,
        OverflowError,
        BadZipFile,
        TimeoutExpired,
        GEOSException,
        NotImplementedError,
    ) as exc:
        print(f"复核已停止，请人工核对。{exc}", file=sys.stderr)
        return 2

    for label, data in [("本次设计", design), ("历史制作", history)]:
        if not data:
            continue
        print(
            f"{label} · {len(data['changes'])} 项差异，{data['unchanged']} 个开口不变 · {data['basis']}"
        )
        for change in data["changes"][:20]:
            note = change["manual"] or ""
            delta = change["delta"]
            shift = f"  ΔX {delta[0]:+g}  ΔY {delta[1]:+g} mm" if delta and any(delta) else ""
            print(f"  {change['label']}  {change['title']}{shift}  {note}".rstrip())
        if len(data["changes"]) > 20:
            print("  其余差异请查看完整报告")
    if history and (related := links(design, history)):
        labels = [design["changes"][i]["label"] for i in sorted({x["design"] for x in related})]
        print(
            f"其中 {len(labels)} 项涉及历史调整过的旧版开口，请交叉核对。", "、".join(labels[:20])
        )
    if production:
        print(
            f"制作稿 → 新版 · {len(production['changes'])} 项差异，"
            f"仅制作稿 {production['before_only_area']:.4f} mm²，仅新版 {production['after_only_area']:.4f} mm²"
        )
    if not history:
        print("未提供旧版钢网制作稿，仅比较设计。")
    print("请由工艺人员判断钢网能否复用。")
    print((args.out / "review.html").resolve())
    return int(
        (args.fail_on_change and bool(design["changes"]))
        or (args.fail_on_production and bool(production["changes"]))
    )


if __name__ == "__main__":
    raise SystemExit(main())
