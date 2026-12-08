import re
from pathlib import Path

import pytest

from tools.brand.svg import ViewBox, read_viewbox
from tools.brand.wordmark import (
    BOWL_HEIGHT,
    PathPen,
    RecordingPen,
    ShapedWord,
    compose,
    mark_body,
)

BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
MARK_INK = ViewBox(20, -800, 1883, 1001)
WORD = ShapedWord(
    segments=(
        ("moveTo", ((0, 0),)),
        ("lineTo", ((100, 0),)),
        ("lineTo", ((100, 500),)),
        ("closePath", ()),
    ),
    x_height=500,
    ink=(10, 900),
)


def _mark(variant: str) -> str:
    return (BRAND_DIR / f"sahh-mark-{variant}.svg").read_text(encoding="utf-8")


def test_pen_flips_y_and_applies_scale_and_offset() -> None:
    pen = PathPen(scale=2, offset=(10, 0))
    pen.moveTo((0, 0))
    pen.lineTo((5, 10))
    pen.closePath()

    assert pen.path == "M10,0L20,-20Z"


def test_pen_writes_quadratic_and_cubic_segments() -> None:
    pen = PathPen()
    pen.moveTo((0, 0))
    pen.qCurveTo((1, 2), (3, 4))
    pen.curveTo((1, 1), (2, 2), (3.25, 3))
    pen.closePath()

    assert pen.path == "M0,0Q1,-2 3,-4C1,-1 2,-2 3.25,-3Z"


def test_pen_rejects_a_quadratic_run_with_implied_points() -> None:
    pen = PathPen()
    pen.moveTo((0, 0))

    with pytest.raises(ValueError, match="quadratic"):
        pen.qCurveTo((1, 1), (2, 2), (3, 3))


def test_recording_pen_shifts_points_by_the_origin() -> None:
    pen = RecordingPen()
    pen.origin = 50
    pen.moveTo((0, 0))
    pen.qCurveTo((1, 2), (3, 4))
    pen.closePath()

    assert pen.segments == [
        ("moveTo", ((50, 0),)),
        ("qCurveTo", ((51, 2), (53, 4))),
        ("closePath", ()),
    ]


def test_mark_body_is_the_drawing_without_the_root_and_title() -> None:
    body = mark_body(_mark("light"))

    assert body.startswith("<defs>")
    assert body.endswith('Z"/>')
    assert "<title>" not in body


def test_compose_embeds_the_mark_verbatim() -> None:
    wordmark = compose(_mark("dark"), MARK_INK, WORD, fill="#FFFFFF", gap=200)

    assert mark_body(_mark("dark")) in wordmark
    assert "<text" not in wordmark


def test_compose_scales_the_word_to_the_bowl_height() -> None:
    wordmark = compose(_mark("light"), MARK_INK, WORD, fill="#1E2A5A", gap=200)
    word_path = re.search(r'<path fill="#1E2A5A" d="([^"]*)"/></svg>', wordmark)

    assert word_path is not None
    scale = BOWL_HEIGHT / WORD.x_height
    left = MARK_INK.x + MARK_INK.width + 200 - WORD.ink[0] * scale
    assert word_path.group(1) == (
        f"M{left:g},0L{left + 100 * scale:g},0L{left + 100 * scale:g},{-500 * scale:g}Z"
    )


def test_compose_widens_the_view_box_by_the_word_and_the_same_margin() -> None:
    mark_box = read_viewbox(_mark("light"))
    wordmark = compose(_mark("light"), MARK_INK, WORD, fill="#1E2A5A", gap=200)
    box = read_viewbox(wordmark)
    margin = MARK_INK.x - mark_box.x
    word_right = (
        MARK_INK.x
        + MARK_INK.width
        + 200
        + (WORD.ink[1] - WORD.ink[0]) * (BOWL_HEIGHT / WORD.x_height)
    )

    assert (box.x, box.y, box.height) == (mark_box.x, mark_box.y, mark_box.height)
    assert box.x + box.width == pytest.approx(word_right + margin, abs=1e-3)


def test_compose_names_the_image_for_assistive_technology() -> None:
    wordmark = compose(_mark("light"), MARK_INK, WORD, fill="#1E2A5A", gap=200)

    assert 'role="img"' in wordmark
    assert 'aria-label="Sahh"' in wordmark
    assert "<title>Sahh</title>" in wordmark


@pytest.mark.parametrize(("variant", "fill"), [("light", "#1E2A5A"), ("dark", "#FFFFFF")])
def test_committed_wordmarks_embed_the_unchanged_mark(variant: str, fill: str) -> None:
    wordmark = (BRAND_DIR / f"sahh-wordmark-{variant}.svg").read_text(encoding="utf-8")

    assert mark_body(_mark(variant)) in wordmark
    assert f'<path fill="{fill}" d="' in wordmark
    assert "<text" not in wordmark


def test_compose_grows_the_view_box_to_fit_a_tall_word() -> None:
    tall = ShapedWord(
        segments=(("moveTo", ((0, 0),)), ("lineTo", ((0, 2000),)), ("closePath", ())),
        x_height=500,
        ink=(0, 100),
    )
    mark_box = read_viewbox(_mark("light"))
    box = read_viewbox(compose(_mark("light"), MARK_INK, tall, fill="#1E2A5A", gap=200))
    margin = MARK_INK.x - mark_box.x

    assert box.y == pytest.approx(-2000 * BOWL_HEIGHT / 500 - margin)
    assert box.y + box.height == pytest.approx(mark_box.y + mark_box.height)
