from lafz.core.script import TextDirection
from lafz.fixers.baked_repair.reorder import reorder_visual_line


def test_reverses_right_to_left_runs_and_keeps_embedded_numbers() -> None:
    assert reorder_visual_line("1998 ماع", TextDirection.RTL) == "عام 1998"


def test_restores_brackets_reordered_without_mirroring() -> None:
    assert reorder_visual_line(")لاثم( أ", TextDirection.RTL) == "أ (مثال)"


def test_left_to_right_text_is_unchanged() -> None:
    assert reorder_visual_line("plain text", TextDirection.LTR) == "plain text"
