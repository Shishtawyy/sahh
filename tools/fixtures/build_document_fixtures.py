"""Regenerate the document fixtures: real Arabic sentences through common PDF toolchains.

The sentences come from everyday documents (lecture notes, an official notice, a contract
clause and an invoice line), written by a native speaker. Each is set in a widely used Arabic
font and turned into PDF the way such documents usually are:

- a Word document converted by LibreOffice headless, the common Word-to-PDF path, in Amiri;
- an HTML page printed by Chromium, in Noto Naskh Arabic;
- a report drawn with reportlab from strings pre-shaped with arabic-reshaper and reordered with
  python-bidi, the usual way Python applications generate Arabic invoices and reports, in Amiri.

Each PDF is extracted with pypdf, pdfminer.six and Poppler's pdftotext, and the raw output is
stored unedited, byte for byte. ``source.txt`` holds the sentences every case should repair
to and ``situations.txt`` names the document each sentence comes from.

Usage:
    uv run --group fixtures python -m tools.fixtures.build_document_fixtures \
        --amiri /path/to/Amiri-Regular.ttf \
        --noto-naskh /path/to/NotoNaskhArabic.ttf \
        --chromium /path/to/chrome

The fonts are made visible to LibreOffice and Chromium through a private fontconfig file, so
nothing is installed on the machine.
"""

import argparse
import html
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi import get_display
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from tools.fixtures.build_baked_fixtures import EXTRACTORS, non_empty_lines

SENTENCES = (
    ("lecture notes", "تُعد قواعد البيانات العلائقية الأساس الذي تقوم عليه معظم الأنظمة الحديثة."),
    ("official notice", "يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع."),
    (
        "contract clause",
        "يلتزم الطرف الثاني بتسليم الأعمال كاملة خلال ثلاثين يوما من تاريخ توقيع العقد.",
    ),
    ("invoice line", "إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة."),
)

GENERATORS = {
    "libreoffice-amiri": "Word document converted to PDF by LibreOffice headless, Amiri font",
    "chromium-noto-naskh": "Chromium print to PDF, Noto Naskh Arabic font",
    "reportlab-amiri": "reportlab with arabic-reshaper and python-bidi, Amiri font",
}

COMBINING_MARK = "Combining mark separated from its letter"
MOVED_PUNCTUATION = "Punctuation or number moved in logical text"
MOVED_NUMBER_SPACES = "Spaces moved around a number"
INSERTED_SPACES = "Spaces inserted inside words"
UNMAPPED_GLYPHS = "Glyphs without a Unicode mapping"
DIACRITICS_REMOVED = "Diacritics removed before drawing"
VISUAL_BASE_LETTERS = "Base letters in visual order"
SPLIT_SENTENCES = "Sentences split across lines"
REASON_SEPARATOR = "; "


def _reason(*limitations: str) -> str:
    return REASON_SEPARATOR.join(limitations)


# Lines (1-based, as extracted) that the repair does not restore, keyed by case. Each reason is
# one or more headings of the known limitations section in ADR 0008, which the corpus tests
# check.
KNOWN_LIMITATIONS: dict[str, dict[int, str]] = {
    "libreoffice-amiri__pypdf": {
        1: _reason(COMBINING_MARK, MOVED_PUNCTUATION),
        4: _reason(MOVED_PUNCTUATION),
    },
    "libreoffice-amiri__pdftotext": {
        1: _reason(COMBINING_MARK),
        4: _reason(MOVED_NUMBER_SPACES),
    },
    "chromium-noto-naskh__pypdf": dict.fromkeys(range(1, 5), _reason(UNMAPPED_GLYPHS)),
    "chromium-noto-naskh__pdftotext": {
        1: _reason(INSERTED_SPACES, COMBINING_MARK),
        2: _reason(INSERTED_SPACES),
        3: _reason(INSERTED_SPACES),
        4: _reason(INSERTED_SPACES, MOVED_NUMBER_SPACES),
    },
    "reportlab-amiri__pypdf": {
        1: _reason(DIACRITICS_REMOVED, MOVED_PUNCTUATION),
        4: _reason(MOVED_PUNCTUATION),
    },
    "reportlab-amiri__pdfminer": {1: _reason(DIACRITICS_REMOVED)},
    "libreoffice-amiri__pdfminer": {1: _reason(COMBINING_MARK)},
    "reportlab-amiri__pdftotext": {
        1: _reason(DIACRITICS_REMOVED),
        4: _reason(MOVED_NUMBER_SPACES),
    },
}
# Cases whose extractor splits sentences across lines, so no line maps to one sentence.
SPLIT_CASES: dict[str, str] = {
    "libreoffice-amiri__pdfminer": _reason(SPLIT_SENTENCES, VISUAL_BASE_LETTERS),
    "chromium-noto-naskh__pdfminer": _reason(SPLIT_SENTENCES, UNMAPPED_GLYPHS),
}
# Lines (1-based, as extracted) of split cases that hold one whole sentence, mapped to the
# sentence (1-based); they are tested on their own.
WHOLE_LINES: dict[str, dict[int, int]] = {
    "libreoffice-amiri__pdfminer": {1: 1, 2: 2, 3: 3},
    "chromium-noto-naskh__pdfminer": {},
}
# Poppler wraps right-to-left runs in bidi embedding controls; they are compared away, while
# spaces still count.
CONTROL_COMPARISON_EXTRACTORS = frozenset({"pdftotext"})
PAGE_RIGHT_EDGE = 550
FIRST_LINE_Y = 780
LINE_HEIGHT = 30
REPORT_FONT_SIZE = 16

FONT_SIZE_HALF_POINTS = 28
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/'
    'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
RELATIONSHIPS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)


def _docx_paragraph(sentence: str, font: str) -> str:
    # Word marks a right-to-left paragraph with bidi and its runs with rtl; Arabic text takes
    # the complex-script font and size.
    return (
        "<w:p><w:pPr><w:bidi/></w:pPr><w:r><w:rPr>"
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/><w:rtl/>'
        f'<w:sz w:val="{FONT_SIZE_HALF_POINTS}"/><w:szCs w:val="{FONT_SIZE_HALF_POINTS}"/>'
        '<w:lang w:bidi="ar-EG"/>'
        f"</w:rPr><w:t>{escape(sentence)}</w:t></w:r></w:p>"
    )


def build_docx(path: Path, font: str) -> None:
    paragraphs = "".join(_docx_paragraph(sentence, font) for _, sentence in SENTENCES)
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", RELATIONSHIPS)
        archive.writestr("word/document.xml", document)


def font_environment(fonts: list[Path], workspace: Path) -> dict[str, str]:
    font_directory = workspace / "fonts"
    font_directory.mkdir()
    for font in fonts:
        shutil.copy(font, font_directory / font.name)
    config = workspace / "fonts.conf"
    config.write_text(
        '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
        f"<dir>{escape(str(font_directory))}</dir>"
        f"<cachedir>{escape(str(workspace / 'font-cache'))}</cachedir>"
        '<include ignore_missing="yes">/etc/fonts/fonts.conf</include></fontconfig>',
        encoding="utf-8",
    )
    return {**os.environ, "FONTCONFIG_FILE": str(config)}


def build_libreoffice_pdf(path: Path, environment: dict[str, str], workspace: Path) -> None:
    document = workspace / f"{path.stem}.docx"
    build_docx(document, "Amiri")
    profile = (workspace / "libreoffice-profile").as_uri()
    subprocess.run(
        [
            "soffice",
            f"-env:UserInstallation={profile}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(workspace),
            str(document),
        ],
        check=True,
        capture_output=True,
        env=environment,
    )
    shutil.move(workspace / f"{path.stem}.pdf", path)


def build_chromium_pdf(
    path: Path, chromium: Path, environment: dict[str, str], workspace: Path
) -> None:
    paragraphs = "".join(f"<p>{html.escape(sentence)}</p>" for _, sentence in SENTENCES)
    page = workspace / "page.html"
    page.write_text(
        "<!doctype html><html dir='rtl' lang='ar'><head><meta charset='utf-8'>"
        "<style>body{font-family:'Noto Naskh Arabic';font-size:18px}</style></head>"
        f"<body>{paragraphs}</body></html>",
        encoding="utf-8",
    )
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
        env=environment,
    )


def build_reportlab_pdf(path: Path, font: Path) -> None:
    pdfmetrics.registerFont(TTFont("Amiri", str(font)))
    page = canvas.Canvas(str(path))
    page.setFont("Amiri", REPORT_FONT_SIZE)
    for index, (_, sentence) in enumerate(SENTENCES):
        visual = get_display(arabic_reshaper.reshape(sentence))
        page.drawRightString(PAGE_RIGHT_EDGE, FIRST_LINE_Y - index * LINE_HEIGHT, visual)
    page.save()


def manifest_entry(case: str, generator: str, extractor: str) -> str:
    comparison = "controls" if extractor in CONTROL_COMPARISON_EXTRACTORS else "exact"
    entry = [
        "[[case]]",
        f'name = "{case}"',
        f'generator = "{generator}"',
        f'extractor = "{extractor}"',
        f'comparison = "{comparison}"',
    ]
    if case in SPLIT_CASES:
        entry.append(f'split_reason = "{SPLIT_CASES[case]}"')
        whole = ", ".join(f'"{line}" = {sentence}' for line, sentence in WHOLE_LINES[case].items())
        entry.append(f"whole_lines = {{ {whole} }}" if whole else "whole_lines = {}")
    limitations = KNOWN_LIMITATIONS.get(case, {})
    pairs = ", ".join(f'"{line}" = "{reason}"' for line, reason in sorted(limitations.items()))
    entry.append(f"limitations = {{ {pairs} }}" if pairs else "limitations = {}")
    return "\n".join(entry)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--amiri", type=Path, required=True, help="Amiri-Regular.ttf")
    parser.add_argument("--noto-naskh", type=Path, required=True, help="Noto Naskh Arabic font")
    parser.add_argument("--chromium", type=Path, required=True, help="Chromium executable")
    parser.add_argument("--output", type=Path, default=Path("tests/fixtures/documents"))
    arguments = parser.parse_args()

    pdf_directory = arguments.output / "pdf"
    pdf_directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as workspace_name:
        workspace = Path(workspace_name)
        environment = font_environment([arguments.amiri, arguments.noto_naskh], workspace)
        build_libreoffice_pdf(pdf_directory / "libreoffice-amiri.pdf", environment, workspace)
        build_chromium_pdf(
            pdf_directory / "chromium-noto-naskh.pdf", arguments.chromium, environment, workspace
        )
    build_reportlab_pdf(pdf_directory / "reportlab-amiri.pdf", arguments.amiri)

    entries = []
    for generator, description in GENERATORS.items():
        for extractor, extract in EXTRACTORS.items():
            case = f"{generator}__{extractor}"
            extracted = extract(pdf_directory / f"{generator}.pdf")
            split = len(non_empty_lines(extracted)) != len(SENTENCES)
            if split != (case in SPLIT_CASES):
                message = f"{case}: update SPLIT_CASES, the line count changed"
                raise SystemExit(message)
            # newline="" keeps every byte the extractor returned, carriage returns included.
            (arguments.output / f"{case}.txt").write_text(extracted, encoding="utf-8", newline="")
            entries.append(manifest_entry(case, description, extractor))
    (arguments.output / "source.txt").write_text(
        "\n".join(sentence for _, sentence in SENTENCES) + "\n", encoding="utf-8", newline="\n"
    )
    (arguments.output / "situations.txt").write_text(
        "\n".join(situation for situation, _ in SENTENCES) + "\n", encoding="utf-8", newline="\n"
    )
    header = "# Generated by tools/fixtures/build_document_fixtures.py; do not edit by hand.\n\n"
    (arguments.output / "manifest.toml").write_text(
        header + "\n\n".join(entries) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
