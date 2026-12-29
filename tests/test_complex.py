import math

import pytest
from shapely import box

from stencil_review.gerber import ReviewError, parse


def layer(instructions, outline=False):
    return parse(("%FSLAX45Y45*%%MOMM*%" + instructions + "M02*").encode(), outline=outline)


def test_arc_board_and_full_circle():
    circle = layer("G75*G36*X100000Y0D02*G03X100000Y0I-100000J0D01*G37*")[0]
    assert circle.area == pytest.approx(math.pi, rel=0.00011)
    board = layer(
        "%ADD10C,0.15*%D10*G75*X-100000Y0D02*G02X100000Y0I100000J0D01*G01X-100000Y0D01*", True
    )[0]
    assert board.bounds == (-1, 0, 1, 1)
    assert board.area == pytest.approx(math.pi / 2, rel=0.00011)


def test_clear_then_dark_and_attributes():
    pieces = layer(
        "%TF.FileFunction,Paste,Top*%%ADD10R,4X4*%%ADD11R,2X2*%%ADD12R,1X1*%"
        "D10*X0Y0D03*%LPC*%D11*X0Y0D03*%LPD*%D12*X0Y0D03*"
    )
    assert len(pieces) == 2 and sum(p.area for p in pieces) == 13
    assert len(pieces[0].interiors) == 1


def test_expression_and_rotated_center_line():
    result = layer("%AMWindow*$4=($1+$2)x2/3*21,1,$4,$1,0,0,$3*%%ADD10Window,2X4X90*%D10*X0Y0D03*")
    assert result[0].equals(box(-1, -2, 1, 2))


def test_spoked_thermal_and_polygon():
    windows = layer("%AMHeat*7,0,0,4,2,0.4,45*%%ADD10Heat*%D10*X0Y0D03*")
    assert len(windows) == 4
    assert max(g.area for g in windows) - min(g.area for g in windows) < 1e-6
    assert layer("%ADD10P,2X4X0*%D10*X0Y0D03*")[0].area == pytest.approx(2.0)


def test_clear_macro_inside_positive():
    geometry = layer("%AMAnnulus*1,1,$1,0,0*1,0,$2,0,0*%%ADD10Annulus,4X2*%D10*X0Y0D03*")
    assert geometry[0].area == pytest.approx(3 * math.pi, rel=0.0002)
    assert len(geometry[0].interiors) == 1


@pytest.mark.parametrize(
    "bad",
    [
        "%AMBad*1,1,$1/0,0,0*%%ADD10Bad,2*%",
        "%AMBad*1,1,$8,0,0*%%ADD10Bad,2*%",
        "%AMBad*1,1,unknown(1),0,0*%%ADD10Bad,2*%",
        "%AMBad*99,1,2*%",
        "%TF.FileFunction,Paste,Bot*%",
        "%TF.FilePolarity,Negative*%",
        "%ADD10P,1X1*%",
        "G75*G36*X100000Y0D02*G03X100000Y500000I-100000J0D01*G37*",
        "G75*G36*X100000Y0D02*G03X100000Y500000D01*G37*",
    ],
)
def test_reject_incomplete_or_unsupported_artwork(bad):
    with pytest.raises(ReviewError):
        layer(bad)


def test_curved_outline_and_compound_stress_case():
    from stencil_review.ui import sample

    design, history, production = sample("geometry")
    assert history is None and production is None
    assert design["bounds"] == [0, 0, 30, 18]
    assert len(design["before"]) == 6 and len(design["after"]) == 9
    assert design["unchanged"] == 1
    items = {c["label"]: c for c in design["changes"]}
    assert len(items) == 5 and not any(c["manual"] for c in items.values())
    assert len(items["TP1.1"]["after_ids"]) == 4
    assert items["TP2.1"]["area_percent"] == -25
    assert items["TP3.1"]["area_delta"] == 0 and items["TP3.1"]["kind"] == "reshaped"
    for pin, radius in [(4, 1), (5, 0.2)]:
        assert items[f"TP{pin}.1"]["area_delta"] == pytest.approx(
            -math.pi * radius**2 / 2, rel=0.00012
        )
    assert "TP6.1" not in items
