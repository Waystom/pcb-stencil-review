import pytest
from shapely import box

from stencil_review.gerber import ReviewError, parse


def layer(commands):
    return ("%FSLAX45Y45*%%MOMM*%" + commands + "M02*").encode()


def test_renumbered_apertures_and_modal_coordinates():
    a = parse(layer("%ADD10R,1X2*%D10*X100000Y0D03*X300000D03*"))
    b = parse(layer("%ADD18C,1*%%ADD19R,1.00X2*%G54D19*G01X300000Y0D03*X100000D03*"))
    assert len(a) == len(b) == 2
    assert all(x.equals(y) for x, y in zip(a, b))
    assert a[0].equals(box(0.5, -1, 1.5, 1))


def test_closed_region_matches_flash_even_with_overdraw():
    region = "G36*X0Y0D02*X100000D01*Y100000D01*X0D01*Y0D01*G37*"
    result = parse(layer(region + "%ADD11R,1X1*%D11*X50000Y50000D03*"))
    assert len(result) == 1 and result[0].equals(box(0, 0, 1, 1))


def test_capsule_and_circle():
    shapes = parse(layer("%ADD11O,2X1*%%ADD10C,1*%D10*X-200000Y0D03*D11*X0D03*"))
    assert shapes[0].area == pytest.approx(0.7854, abs=0.0001)
    assert shapes[1].bounds == (-1, -0.5, 1, 0.5)


@pytest.mark.parametrize(
    "command",
    [
        "G02*",
        "%LPC*%",
        "D10*",
        "%MOIn*%",
        "G36*X0Y0D02*X1Y2D01*G37*",
        "%ADD10C,1X2*%",
        "X0Y0D03*",
        "X0Y0D01*",
        "%AMTEST*4,1*%",
        "M02*",
    ],
)
def test_unsupported_or_broken_commands_stop_review(command):
    with pytest.raises(ReviewError):
        parse(layer(command))


def test_truncation():
    with pytest.raises(ReviewError):
        parse(layer("")[:-4])


def test_mislabeled_bottom_layer_is_rejected():
    with pytest.raises(ReviewError, match="层名"):
        parse(layer("G04 Layer: BottomPasteMaskLayer*%ADD10C,0.5*%D10*X1Y1D03*"))
