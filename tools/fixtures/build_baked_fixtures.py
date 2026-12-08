"""Regenerate the baked-text fixtures from PDFs produced by real toolchains.

The corpus covers two ways Arabic PDFs are commonly produced and three common extractors:

- reportlab drawing strings pre-shaped with arabic-reshaper and reordered with python-bidi,
  the usual approach for generating Arabic PDFs from Python;
- Chromium printing an HTML page, which shapes with HarfBuzz and records ToUnicode maps;
- extraction with pypdf, pdfminer.six and Poppler's pdftotext.

Usage:
    uv run --group fixtures python tools/fixtures/build_baked_fixtures.py \
        --font /path/to/Amiri-Regular.ttf --chromium /path/to/chrome

Each case stores the extracted lines; ``source.txt`` holds the sentences every case should
repair to. Poppler inserts bidi embedding controls and moves spaces around embedded runs, so
its cases are compared on letters only.
"""

import argparse
import html
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import arabic_reshaper
from bidi import get_display
from pdfminer.high_level import extract_text as pdfminer_extract
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SENTENCES = (
    "مرحبا بالعالم",
    "اللغة العربية من أكثر اللغات انتشارا",
    "تأسست الشركة عام 1998 في القاهرة",
    "يستخدم الفريق لغة Python في المشروع",
    "هل قرأت الكتاب؟ نعم، قرأته أمس.",
    "لا يوجد اتصال بالإنترنت",
    "المؤتمر الدولي للذكاء الاصطناعي (الدورة الثالثة)",
    "رقم الهاتف 0123456789 متاح طوال اليوم",
    "سيبدأ الاجتماع الساعة 10:30 صباحا",
    "ذهب الطلاب إلى المكتبة لاستعارة الكتب",
)

PAGE_RIGHT_EDGE = 550
FIRST_LINE_Y = 780
LINE_HEIGHT = 30
FONT_SIZE = 16

# Lines (1-based) that the repair cannot recover, with the reason recorded in the manifest.
FUSED_RUNS = "the extractor fuses digit and Latin runs to neighbouring words and moves them"
KNOWN_LIMITATIONS: dict[str, tuple[tuple[int, ...], str]] = {
    "reportlab-amiri__pypdf": ((3, 4, 8, 9), FUSED_RUNS),
    "chromium-dejavu__pypdf": ((3, 4, 8, 9), FUSED_RUNS),
    "chromium-dejavu__pdftotext": (
        (6, 7, 9, 10),
        "the extractor transposes lam-alef ligatures into alef-lam",
    ),
}
LETTER_COMPARISON_EXTRACTORS = frozenset({"pdftotext"})


def build_reportlab_pdf(path: Path, font: Path) -> None:
    pdfmetrics.registerFont(TTFont("Amiri", str(font)))
    page = canvas.Canvas(str(path))
    page.setFont("Amiri", FONT_SIZE)
    for index, sentence in enumerate(SENTENCES):
        visual = get_display(arabic_reshaper.reshape(sentence))
        page.drawRightString(PAGE_RIGHT_EDGE, FIRST_LINE_Y - index * LINE_HEIGHT, visual)
    page.save()


def build_chromium_pdf(path: Path, chromium: Path) -> None:
    paragraphs = "".join(f"<p>{html.escape(sentence)}</p>" for sentence in SENTENCES)
    document = (
        "<!doctype html><html dir='rtl' lang='ar'><head><meta charset='utf-8'>"
        "<style>body{font-family:'DejaVu Sans';font-size:18px}</style></head>"
        f"<body>{paragraphs}</body></html>"
    )
    with tempfile.TemporaryDirectory() as workspace:
        page = Path(workspace) / "page.html"
        page.write_text(document, encoding="utf-8")
        subprocess.run(
            [
                str(chromium),
                "--headless",
                "--no-sandbox",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={path}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
        )


def extract_with_pypdf(path: Path) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(path).pages)


def extract_with_pdfminer(path: Path) -> str:
    return pdfminer_extract(path)


def extract_with_pdftotext(path: Path) -> str:
    executable = shutil.which("pdftotext")
    if executable is None:
        message = "pdftotext (Poppler) is required"
        raise SystemExit(message)
    result = subprocess.run(
        [executable, "-enc", "UTF-8", str(path), "-"], check=True, capture_output=True
    )
    return result.stdout.decode("utf-8")


EXTRACTORS: dict[str, Callable[[Path], str]] = {
    "pypdf": extract_with_pypdf,
    "pdfminer": extract_with_pdfminer,
    "pdftotext": extract_with_pdftotext,
}


def non_empty_lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def manifest_entry(case: str, generator: str, extractor: str) -> str:
    lines, reason = KNOWN_LIMITATIONS.get(case, ((), ""))
    comparison = "letters" if extractor in LETTER_COMPARISON_EXTRACTORS else "exact"
    entry = [
        "[[case]]",
        f'name = "{case}"',
        f'generator = "{generator}"',
        f'extractor = "{extractor}"',
        f'comparison = "{comparison}"',
        f"known_limitations = {list(lines)}",
    ]
    if reason:
        entry.append(f'limitation_reason = "{reason}"')
    return "\n".join(entry)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--font", type=Path, required=True, help="Amiri-Regular.ttf")
    parser.add_argument("--chromium", type=Path, required=True, help="Chromium executable")
    parser.add_argument("--output", type=Path, default=Path("tests/fixtures/baked"))
    arguments = parser.parse_args()

    pdf_directory = arguments.output / "pdf"
    pdf_directory.mkdir(parents=True, exist_ok=True)
    generators = {
        "reportlab-amiri": "reportlab with arabic-reshaper and python-bidi, Amiri font",
        "chromium-dejavu": "Chromium print to PDF, DejaVu Sans font",
    }
    build_reportlab_pdf(pdf_directory / "reportlab-amiri.pdf", arguments.font)
    build_chromium_pdf(pdf_directory / "chromium-dejavu.pdf", arguments.chromium)

    entries = []
    for generator, description in generators.items():
        for extractor, extract in EXTRACTORS.items():
            case = f"{generator}__{extractor}"
            extracted = non_empty_lines(extract(pdf_directory / f"{generator}.pdf"))
            if len(extracted) != len(SENTENCES):
                message = f"{case}: extracted {len(extracted)} lines"
                raise SystemExit(message)
            (arguments.output / f"{case}.txt").write_text(
                "\n".join(extracted) + "\n", encoding="utf-8"
            )
            entries.append(manifest_entry(case, description, extractor))
    (arguments.output / "source.txt").write_text("\n".join(SENTENCES) + "\n", encoding="utf-8")
    header = "# Generated by tools/fixtures/build_baked_fixtures.py; do not edit by hand.\n\n"
    (arguments.output / "manifest.toml").write_text(
        header + "\n\n".join(entries) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
