import pytest

from sahh.core.script import Script, TextDirection
from sahh.fixers.baked_repair.reorder import paragraph_direction, reorder_visual_line
from tests.core.fakes import EMPTY_SCRIPT


def test_reverses_right_to_left_runs_and_keeps_embedded_numbers() -> None:
    assert reorder_visual_line("1998 ماع", TextDirection.RTL) == "عام 1998"


def test_restores_brackets_reordered_without_mirroring() -> None:
    assert reorder_visual_line(")لاثم( أ", TextDirection.RTL) == "أ (مثال)"


def test_left_to_right_text_is_unchanged() -> None:
    assert reorder_visual_line("plain text", TextDirection.LTR) == "plain text"


@pytest.mark.parametrize(
    ("line", "direction"),
    [
        ("I love ﺔﻴﺑﺮﻌﻟﺍ very much", TextDirection.LTR),
        ("ﻦﻣ Python ﻲﻓ", TextDirection.RTL),
        ("Python ﺔﻐﻟ", TextDirection.RTL),
        ("ﺔﻐﻟ", TextDirection.RTL),
        ("2024", TextDirection.RTL),
    ],
)
def test_left_to_right_letters_at_both_ends_make_a_left_to_right_paragraph(
    arabic_script: Script, line: str, direction: TextDirection
) -> None:
    assert paragraph_direction(line, arabic_script) is direction


def test_left_to_right_scripts_always_lay_out_left_to_right() -> None:
    assert paragraph_direction("plain text", EMPTY_SCRIPT) is TextDirection.LTR
