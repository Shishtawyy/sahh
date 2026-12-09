import re
import tomllib
from pathlib import Path

import pytest

from tools.brand.demo import (
    DEFAULT_TEMPLATE,
    FIXTURE,
    FONT_FILES,
    SHOWN_LINES,
    PageAssets,
    build_page,
    repair_with_cli,
    require_fonts,
    select,
    sentence_lines,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = FIXTURE.parent / "source.txt"
MANIFEST = FIXTURE.parent / "manifest.toml"
# Font directories are absolute in use; the repository root is absolute on every platform.
FONTS = ROOT / "fonts"
MARK = '<svg viewBox="0 0 1 1"></svg>'
CAPTION = "Text copied from a system-generated PDF invoice and report. Unedited sahh repair output."
# The image describes the situation; the toolchain is recorded in the fixture manifest and
# docs/brand.md.
TOOLCHAIN_DETAILS = (
    "reportlab",
    "pdfminer",
    "pdftotext",
    "arabic-reshaper",
    "arafix",
    "python-bidi",
    "Amiri",
    "tests/fixtures",
)


def _page(broken: list[str], repaired: list[str]) -> str:
    template = DEFAULT_TEMPLATE.read_text(encoding="utf-8")
    assets = PageAssets(FONTS, MARK)
    return build_page(template, broken, repaired, assets)


def _fixture_case() -> dict[str, object]:
    cases = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))["case"]
    return next(case for case in cases if case["name"] == FIXTURE.stem)


def test_select_picks_one_based_lines() -> None:
    assert select(["a", "b", "c", "d"], (1, 3)) == ["a", "c"]


def test_sentence_lines_drop_blank_lines_and_trailing_spaces() -> None:
    assert sentence_lines("one \n\n  two\n\n") == ["one", "  two"]


def test_shown_lines_repair_to_their_source_sentences() -> None:
    repaired = sentence_lines("\n".join(repair_with_cli(FIXTURE)))
    sources = SOURCE.read_text(encoding="utf-8").splitlines()

    assert select(repaired, SHOWN_LINES) == select(sources, SHOWN_LINES)


def test_shown_lines_have_no_known_limitation() -> None:
    limitations = _fixture_case()["limitations"]

    assert isinstance(limitations, dict)
    assert not {str(number) for number in SHOWN_LINES} & limitations.keys()


def test_page_caption_describes_the_situation() -> None:
    assert CAPTION in _page(["a"], ["b"])


@pytest.mark.parametrize("detail", TOOLCHAIN_DETAILS)
def test_page_names_no_toolchain_detail(detail: str) -> None:
    assert detail.casefold() not in _page(["a"], ["b"]).casefold()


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


def test_build_page_fills_fonts_and_mark() -> None:
    page = _page(["a"], ["b"])

    assert FONTS.as_uri() in page
    assert MARK in page
    assert "$" not in page


def test_template_requests_nothing_from_the_network() -> None:
    template = DEFAULT_TEMPLATE.read_text(encoding="utf-8")

    assert not re.search(r"https?://", template.replace("http://www.w3.org/2000/svg", ""))


def test_shown_lines_exist_in_the_fixture() -> None:
    lines = sentence_lines(FIXTURE.read_text(encoding="utf-8"))

    assert all(1 <= number <= len(lines) for number in SHOWN_LINES)


def test_require_fonts_names_the_missing_files(tmp_path: Path) -> None:
    (tmp_path / FONT_FILES[0]).write_bytes(b"")

    with pytest.raises(FileNotFoundError, match=FONT_FILES[1]):
        require_fonts(tmp_path)


def test_require_fonts_accepts_a_complete_folder(tmp_path: Path) -> None:
    for name in FONT_FILES:
        (tmp_path / name).write_bytes(b"")

    require_fonts(tmp_path)


def test_template_loads_exactly_the_required_fonts() -> None:
    template = DEFAULT_TEMPLATE.read_text(encoding="utf-8")

    assert sorted(re.findall(r"\$fonts/([^\"]+)", template)) == sorted(FONT_FILES)
