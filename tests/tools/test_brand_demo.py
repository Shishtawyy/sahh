import re
from pathlib import Path

import pytest

from tools.brand.demo import (
    DEFAULT_TEMPLATE,
    FIXTURE,
    SHOWN_LINES,
    PageAssets,
    build_page,
    repair_with_cli,
    select,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tests" / "fixtures" / "baked" / "source.txt"
# Font directories are absolute in use; the repository root is absolute on every platform.
FONTS = ROOT / "fonts"
MARK = '<svg viewBox="0 0 1 1"></svg>'
SOURCE_NAME = "tests/fixtures/example.txt"


def _page(broken: list[str], repaired: list[str]) -> str:
    template = DEFAULT_TEMPLATE.read_text(encoding="utf-8")
    return build_page(template, broken, repaired, PageAssets(FONTS, MARK, SOURCE_NAME))


def test_select_picks_one_based_lines() -> None:
    assert select(["a", "b", "c", "d"], (1, 3)) == ["a", "c"]


def test_repair_with_cli_returns_the_repaired_fixture() -> None:
    repaired = repair_with_cli(FIXTURE)

    assert repaired == SOURCE.read_text(encoding="utf-8").splitlines()


def test_build_page_escapes_every_line() -> None:
    page = _page(["<b>&"], ["ok"])

    assert "&lt;b&gt;&amp;" in page
    assert "<b>&" not in page


def test_build_page_keeps_the_line_order_of_both_panels() -> None:
    page = _page(["first", "second"], ["one", "two"])
    lines = re.findall(r'<p class="line" dir="auto">([^<]*)</p>', page)

    assert lines == ["first", "second", "one", "two"]


def test_build_page_rejects_panels_of_different_lengths() -> None:
    with pytest.raises(ValueError, match="same number"):
        _page(["one"], ["one", "two"])


def test_build_page_fills_fonts_mark_and_source() -> None:
    page = _page(["a"], ["b"])

    assert FONTS.as_uri() in page
    assert MARK in page
    assert SOURCE_NAME in page
    assert "$" not in page


def test_template_requests_nothing_from_the_network() -> None:
    template = DEFAULT_TEMPLATE.read_text(encoding="utf-8")

    assert not re.search(r"https?://", template.replace("http://www.w3.org/2000/svg", ""))


def test_shown_lines_exist_in_the_fixture() -> None:
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()

    assert all(1 <= number <= len(lines) for number in SHOWN_LINES)
