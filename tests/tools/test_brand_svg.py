from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.brand.svg import ViewBox, fit, format_number, read_viewbox, with_viewbox

BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"

coordinates = st.floats(min_value=-5000, max_value=5000, allow_nan=False)
extents = st.floats(min_value=1, max_value=5000, allow_nan=False)
aspects = st.floats(min_value=0.25, max_value=4, allow_nan=False)


def test_read_viewbox_parses_the_root_attribute() -> None:
    svg = (BRAND_DIR / "tray-compact-black.svg").read_text(encoding="utf-8")

    assert read_viewbox(svg) == ViewBox(-18.8, -838.8, 1046.5, 1078.8)


def test_read_viewbox_rejects_a_document_without_one() -> None:
    with pytest.raises(ValueError, match="viewBox"):
        read_viewbox('<svg xmlns="http://www.w3.org/2000/svg"/>')


def test_with_viewbox_changes_only_the_viewbox_attribute() -> None:
    svg = (BRAND_DIR / "tray-full-black.svg").read_text(encoding="utf-8")
    original = read_viewbox(svg)
    replaced = with_viewbox(svg, ViewBox(0, -1000, 2033.6, 2033.6))

    assert replaced.replace('viewBox="0 -1000 2033.6 2033.6"', "") == svg.replace(
        f'viewBox="{original}"', ""
    )


@given(coordinates, coordinates, extents, extents, aspects)
def test_fit_keeps_the_centre_and_contains_the_original(
    x: float, y: float, width: float, height: float, aspect: float
) -> None:
    box = ViewBox(x, y, width, height)
    fitted = fit(box, aspect)

    assert fitted.width / fitted.height == pytest.approx(aspect)
    assert fitted.width >= box.width - 1e-9
    assert fitted.height >= box.height - 1e-9
    assert fitted.centre == pytest.approx(box.centre)


@given(coordinates, coordinates, extents, extents)
def test_fit_returns_a_box_that_already_has_the_aspect(
    x: float, y: float, width: float, height: float
) -> None:
    box = ViewBox(x, y, width, height)

    assert fit(box, width / height) == box


@pytest.mark.parametrize(
    ("value", "expected"), [(2.0, "2"), (-0.0001, "0"), (1.23456, "1.235"), (-1152.5, "-1152.5")]
)
def test_format_number_drops_trailing_zeros(value: float, expected: str) -> None:
    assert format_number(value, 3) == expected
