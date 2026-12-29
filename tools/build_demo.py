"""Rebuild the README illustration and self-contained report from the public coupon."""

from pathlib import Path
from xml.etree.ElementTree import fromstring

from stencil_review.report import render
from stencil_review.ui import sample

DOCS = Path(__file__).resolve().parents[1] / "docs"


def preview(design, history):
    items = {c["label"]: c for c in design["changes"]}
    heat = items["U1.11"]
    scope = design["bounds"]
    scale = 15
    if scope != [0, 0, 38.1, 25.4] or len(items) != 6 or len(history["changes"]) != 2:
        raise ValueError("请按照样板的新布局调整标注")
    page = [
        """<svg viewBox="0 0 1120 534" width="1120" height="534" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="caption">
<title id="caption">自建测试板 A 到 B 的实际开口叠图与分窗面积</title>
<defs>
 <pattern id="dots" width="17" height="17" patternUnits="userSpaceOnUse"><circle cx="8" cy="8" r=".9" fill="#32485b"/></pattern>
 <style>text{font:16px "Noto Sans CJK SC", "Microsoft YaHei",sans-serif;fill:#d9e8ef}.label{font:bold 16px monospace;fill:#adf6df}.head{font-size:22px;font-weight:700;fill:white}.big{font-size:36px;font-weight:700;fill:#78eed1}.muted{font-size:15px;fill:#acc4d1}.value{font:600 17px monospace;fill:white}</style>
</defs>
<rect width="1120" height="534" rx="15" fill="#101f2e"/>
<rect y="67" width="681" height="412" fill="url(#dots)"/>
<text x="42" y="43" class="head">顶层锡膏叠图</text>
<path d="M346 36h28" stroke="#ffb74f" stroke-dasharray="5 3" stroke-width="3"/>
<text x="382" y="42">旧版 A</text>
<path d="M466 36h28" stroke="#50e4c3" stroke-width="3"/>
<text x="502" y="42">新版 B</text>
<rect x="585" y="30" width="12" height="12" fill="#778e9e"/>
<text x="605" y="42">未变</text>
<rect x="683" y="18" width="419" height="498" rx="12" fill="#1b3041"/>
<text class="head" x="713" y="64">U1.11　整窗改四窗</text>
<text class="muted" x="713" y="98">同一块散热焊盘的开口总面积</text>"""
    ]
    old = design["before"][heat["before"]]["area"]
    new = heat["new_group"]["area"]
    page.append(f"""<text x="713" y="153" class="big">{heat["area_percent"]:+.3f}%</text>
<text x="713" y="188" class="value">{old:.4f} → {new:.4f} mm²</text>
<path d="M713 219h350" stroke="#395365"/>
<text x="713" y="260" class="head">其余五项设计变化</text>""")
    move = items["R1.1"]["delta"]
    for i, (label, note) in enumerate(
        [
            ("R1.1 / R1.2", f"移动 ({move[0]:+.3f}, {move[1]:+.3f}) mm"),
            ("C1.1", f"缩小 {abs(items['C1.1']['area_percent']):.3f}%"),
            ("R2.2", "删除开口，保留铜焊盘"),
            ("TP5.1", "新增旋转 30° 的开口"),
        ]
    ):
        y = 303 + i * 33
        page.append(
            f'<text x="713" y="{y}" class="value">{label}</text><text x="838" y="{y}">{note}</text>'
        )
    page.append("""<rect x="707" y="430" width="371" height="64" rx="7" fill="#123d45"/>
<text x="725" y="457" class="label">R1.1 / U1.11</text>
<text x="725" y="480" class="muted">模拟制作稿也调整过这两处，单独核对</text>""")
    page.append(f'<g transform="translate(54 464) scale({scale})" fill-rule="evenodd">')
    page.append(
        f'<path d="{design["outline"]}" fill="#183647" fill-opacity=".45" stroke="#89aabc" stroke-width=".1"/>'
    )
    for key, k in [("before", "before_ids"), ("after", "after_ids")]:
        changed = {j for c in items.values() for j in c[k]}
        for j, o in enumerate(design[key]):
            if j not in changed:
                if key == "after":
                    continue
                color, opacity, style = "#778e9e", 0.94, 'stroke-width=".04"'
            elif key == "before":
                color, opacity, style = (
                    "#ffb74f",
                    0.21,
                    'stroke-width=".13" stroke-dasharray=".3 .19"',
                )
            else:
                color, opacity, style = "#50e4c3", 0.49, 'stroke-width=".12"'
            page.append(
                f'<path d="{o["path"]}" fill="{color}" fill-opacity="{opacity}" stroke="{color}" {style}/>'
            )
    page.append("</g>")
    for label, (cx, y) in {
        "R1.1": (106, 154),
        "R1.2": (200, 154),
        "C1.1": (131, 422),
        "TP5.1": (554, 446),
        "U1.11": (338, 183),
        "R2.2": (215, 280),
    }.items():
        c = items[label]
        o = (
            design["before"][c["before"]]
            if c["before"] is not None
            else design["after"][c["after"]]
        )
        x0 = 54 + scale * o["center"][0]
        y0 = 464 - scale * o["center"][1]
        ratio = min(
            0.51,
            scale
            * max(o["bounds"][2] - o["bounds"][0], o["bounds"][3] - o["bounds"][1])
            / 2
            / max(abs(cx - x0), abs(y - y0)),
        )
        color = "#ffd084" if label == "R2.2" else "#adf6df"
        page.append(f'''<path d="M{x0 + ratio * (cx - x0):.1f} {y0 + ratio * (y - y0):.1f}L{cx} {y}" stroke="{color}" opacity=".7"/>
<rect x="{cx - 32}" y="{y - 13}" width="64" height="26" rx="5" fill="#142d3f" stroke="{color}" stroke-opacity=".42"/>
<text x="{cx}" y="{y + 5}" class="label" text-anchor="middle" style="fill:{color}">{label}</text>''')
    page.append(f"""<text x="54" y="506" class="muted">38.1 × 25.4 mm　 ·　 开口 {len(design["before"])} → {len(design["after"])}　 ·　 {design["unchanged"]} 个未变　 ·　 {len(items)} 项差异</text>
</svg>""")
    source = "\n".join(page) + "\n"
    fromstring(source)
    return source


if __name__ == "__main__":
    for case, filename in [
        ("board", "demo.html"),
        ("history-only", "silk.html"),
        ("geometry", "geometry.html"),
    ]:
        design, history, production = sample(case)
        if case == "board":
            (DOCS / "preview.svg").write_text(preview(design, history), encoding="utf-8")
        (DOCS / filename).write_text(render(design, history, production)[1], encoding="utf-8")
