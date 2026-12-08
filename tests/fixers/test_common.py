import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.script import MirroredPair, TextDirection
from sahh.fixers.common.bidi import reorder_and_mirror, reorder_for_display
from sahh.fixers.common.lines import split_line_ending, split_lines


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        ("", []),
        ("one", ["one"]),
        ("one\ntwo", ["one\n", "two"]),
        ("one\r\ntwo\r\n", ["one\r\n", "two\r\n"]),
        ("a\u2029b\x85c", ["a\u2029", "b\x85", "c"]),
        ("form\x0cfeed\u2028kept", ["form\x0cfeed\u2028kept"]),
        ("\n\n", ["\n", "\n"]),
    ],
)
def test_splits_after_each_paragraph_separator(text: str, lines: list[str]) -> None:
    assert list(split_lines(text)) == lines


@pytest.mark.parametrize(
    ("line", "parts"),
    [("text\r\n", ("text", "\r\n")), ("text", ("text", "")), ("\u2029", ("", "\u2029"))],
)
def test_separates_a_line_from_its_ending(line: str, parts: tuple[str, str]) -> None:
    assert split_line_ending(line) == parts


def test_reorders_a_right_to_left_run_for_display() -> None:
    assert reorder_for_display("اب 12") == "12 با"


def test_keeps_a_left_to_right_paragraph_in_order() -> None:
    assert reorder_for_display("ab اب") == "ab با"


def test_honours_an_explicit_base_direction() -> None:
    assert reorder_for_display("ab اب", TextDirection.RTL) == "با ab"


PARENTHESES = (MirroredPair("(", ")"),)


@pytest.mark.parametrize(
    ("line", "visual"),
    [
        ("abc (x) اب (جد)", "abc (x) (دج) با"),
        ("اب (جد) :)", "(: (دج) با"),
        ("1) اب (جد)", "(دج) با (1"),
        ("اب (abc) جد", "دج (abc) با"),
        ("a (b) ج", "a (b) ج"),
        ("abc (اب)  ", "abc (با)  "),
        ("abc (اب)\tx", "abc (با)\tx"),
        ("اب (جد) ", " (دج) با"),
    ],
)
def test_mirrors_only_brackets_in_right_to_left_runs(line: str, visual: str) -> None:
    assert reorder_and_mirror(line, PARENTHESES) == visual


def test_mirrors_only_the_given_pairs() -> None:
    assert reorder_and_mirror("اب [جد]", PARENTHESES) == "]دج[ با"


def test_mirroring_honours_an_explicit_base_direction() -> None:
    assert reorder_and_mirror("ab (اب)", PARENTHESES, TextDirection.RTL) == "(با) ab"


def test_keeps_the_reordering_when_no_probe_characters_are_free() -> None:
    line = "\u2061\u2062\u2063 اب (جد)"
    assert reorder_and_mirror(line, PARENTHESES) == reorder_for_display(line)


ALL_PAIRS = (MirroredPair("(", ")"), MirroredPair("[", "]"))
BIDI_SAMPLE_ALPHABET = "ab1 \t:.-([)]اب٣\u200f\u2067\u2069"


def _without_bracket_identity(text: str) -> str:
    return text.translate(str.maketrans(")]", "(["))


@given(line=st.text(alphabet=BIDI_SAMPLE_ALPHABET, max_size=30))
def test_mirroring_changes_only_the_glyphs_of_brackets(line: str) -> None:
    mirrored = reorder_and_mirror(line, ALL_PAIRS)
    assert _without_bracket_identity(mirrored) == _without_bracket_identity(
        reorder_for_display(line)
    )
