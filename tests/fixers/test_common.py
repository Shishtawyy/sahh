import pytest

from lafz.core.script import TextDirection
from lafz.fixers.common.bidi import reorder_for_display
from lafz.fixers.common.lines import split_line_ending, split_lines


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        ("", []),
        ("one", ["one"]),
        ("one\ntwo", ["one\n", "two"]),
        ("one\r\ntwo\r\n", ["one\r\n", "two\r\n"]),
        ("a b\x85c", ["a ", "b\x85", "c"]),
        ("form\x0cfeed kept", ["form\x0cfeed kept"]),
        ("\n\n", ["\n", "\n"]),
    ],
)
def test_splits_after_each_paragraph_separator(text: str, lines: list[str]) -> None:
    assert list(split_lines(text)) == lines


@pytest.mark.parametrize(
    ("line", "parts"),
    [("text\r\n", ("text", "\r\n")), ("text", ("text", "")), (" ", ("", " "))],
)
def test_separates_a_line_from_its_ending(line: str, parts: tuple[str, str]) -> None:
    assert split_line_ending(line) == parts


def test_reorders_a_right_to_left_run_for_display() -> None:
    assert reorder_for_display("اب 12") == "12 با"


def test_keeps_a_left_to_right_paragraph_in_order() -> None:
    assert reorder_for_display("ab اب") == "ab با"


def test_honours_an_explicit_base_direction() -> None:
    assert reorder_for_display("ab اب", TextDirection.RTL) == "با ab"
