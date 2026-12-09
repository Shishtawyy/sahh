"""Render the README before-and-after image from real ``sahh repair`` output.

Usage:
    uv run python -m tools.brand.demo --fonts /path/to/ibm-plex-sans-arabic \
        [--chromium /path/to/chrome]

The broken lines are a document fixture exactly as stored, and the repaired lines are what the
installed ``sahh repair`` command prints for that file, so the image cannot show output the
tool does not produce. The caption describes the situation; the PDF generator, font and
extractor of the fixture are recorded in its manifest and in docs/brand.md. The fonts
directory must hold IBM Plex Sans Arabic (``IBMPlexSansArabic-Regular.ttf`` and
``IBMPlexSansArabic-SemiBold.ttf``), which covers the Arabic presentation forms in the
fixture. The page is opened from a local file and every request that is not for a local file
is aborted.
"""

import argparse
import html
import logging
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from string import Template

from playwright.sync_api import Route, ViewportSize, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "tests" / "fixtures" / "documents"
FIXTURE = CORPUS / "reportlab-amiri__pdfminer.txt"
MANIFEST = CORPUS / "manifest.toml"
# The official notice, the contract clause and the invoice line, numbered as in the manifest;
# the lecture notes line is left out because the PDF lacks its damma.
SHOWN_LINES = (2, 3, 4)
DEFAULT_TEMPLATE = Path(__file__).with_name("demo.html")
DEFAULT_OUTPUT = ROOT / "assets" / "demo-repair.png"
MARK = ROOT / "assets" / "brand" / "sahh-mark-dark.svg"
# demo.html loads these two weights; without them Chromium falls back to another font.
FONT_FILES = ("IBMPlexSansArabic-Regular.ttf", "IBMPlexSansArabic-SemiBold.ttf")
VIEWPORT = ViewportSize(width=960, height=900)
_CLI = "from sahh.cli.main import main; main()"
# Twice the CSS size keeps the image sharp on high-density displays.
DEVICE_SCALE_FACTOR = 2

_LOGGER = logging.getLogger(__name__)


def select(lines: Sequence[str], numbers: Sequence[int]) -> list[str]:
    """Return the lines at the given 1-based ``numbers``."""
    return [lines[number - 1] for number in numbers]


def sentence_lines(text: str) -> list[str]:
    """Return the non-blank lines of ``text`` without trailing spaces.

    Extractors separate paragraphs with blank lines, so the manifest numbers only these.
    """
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def repair_with_cli(path: Path) -> list[str]:
    """Return the lines ``sahh repair`` prints for the file at ``path``.

    The command runs with the current interpreter, so the output comes from the code in this
    environment rather than from another ``sahh`` that may come first on the ``PATH``.
    """
    result = subprocess.run(
        [sys.executable, "-c", _CLI, "repair", str(path)],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return result.stdout.splitlines()


def require_fonts(fonts: Path) -> None:
    """Check that ``fonts`` holds every font file the page loads.

    Raises:
        FileNotFoundError: A font file is missing; the message names each one.
    """
    missing = [name for name in FONT_FILES if not (fonts / name).is_file()]
    if missing:
        message = f"{fonts} lacks {', '.join(missing)}"
        raise FileNotFoundError(message)


def _paragraphs(lines: Sequence[str]) -> str:
    return "\n".join(f'<p class="line" dir="auto">{html.escape(line)}</p>' for line in lines)


@dataclass(frozen=True)
class PageAssets:
    """What the demo page shows besides the text.

    Attributes:
        fonts: Directory holding the IBM Plex Sans Arabic files.
        mark: Markup of the mark drawn between the panels.
    """

    fonts: Path
    mark: str


def build_page(
    template: str, broken: Sequence[str], repaired: Sequence[str], assets: PageAssets
) -> str:
    """Return the demo page with both panels and the assets filled in.

    Raises:
        ValueError: The panels hold different numbers of lines.
    """
    if len(broken) != len(repaired):
        message = "both panels must hold the same number of lines"
        raise ValueError(message)
    return Template(template).substitute(
        broken=_paragraphs(broken),
        repaired=_paragraphs(repaired),
        fonts=assets.fonts.resolve().as_uri(),
        mark=assets.mark,
    )


def _abort_remote(route: Route) -> None:
    if route.request.url.startswith("file:"):
        route.continue_()
    else:
        route.abort()


def capture(page_html: str, output: Path, chromium: Path | None) -> None:
    """Screenshot the ``#demo`` element of ``page_html`` to ``output`` as PNG."""
    with tempfile.TemporaryDirectory() as workspace, sync_playwright() as playwright:
        page_file = Path(workspace) / "demo.html"
        page_file.write_text(page_html, encoding="utf-8")
        browser = playwright.chromium.launch(executable_path=chromium)
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=DEVICE_SCALE_FACTOR)
        page.route("**/*", _abort_remote)
        page.goto(page_file.as_uri())
        page.evaluate("document.fonts.ready")
        page.locator("#demo").screenshot(path=output, omit_background=True)
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fonts", type=Path, required=True, help="IBM Plex Sans Arabic folder")
    parser.add_argument("--chromium", type=Path, help="Chromium executable to use")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    require_fonts(arguments.fonts)
    broken = select(sentence_lines(FIXTURE.read_text(encoding="utf-8")), SHOWN_LINES)
    repaired = select(sentence_lines("\n".join(repair_with_cli(FIXTURE))), SHOWN_LINES)
    page_html = build_page(
        DEFAULT_TEMPLATE.read_text(encoding="utf-8"),
        broken,
        repaired,
        PageAssets(fonts=arguments.fonts, mark=MARK.read_text(encoding="utf-8")),
    )
    capture(page_html, arguments.output, arguments.chromium)
    _LOGGER.info("wrote %s", arguments.output)


if __name__ == "__main__":
    main()
