<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/sahh-wordmark-dark.svg">
    <img src="assets/brand/sahh-wordmark-light.svg" alt="Sahh (صح)" height="72">
  </picture>
</h1>

<p align="center">Offline repair for broken Arabic-script text on Windows and Linux.</p>

<p align="center">
  <a href="https://github.com/Shishtawyy/sahh/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Shishtawyy/sahh/ci.yml?branch=main&label=CI" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1E2A5A" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-1E2A5A" alt="Python 3.11 or newer">
</p>

<p align="center">
  <img src="assets/demo-repair.png" width="880" alt="Before and after: an official notice, a contract clause and an invoice line copied from a system-generated PDF (fixture tests/fixtures/documents/reportlab-amiri__pdfminer.txt) show their letters in reverse order and in the wrong shapes. After sahh repair they read correctly: يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع. يلتزم الطرف الثاني بتسليم الأعمال كاملة خلال ثلاثين يوما من تاريخ توقيع العقد. إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة.">
</p>

<!-- Tray demo: add an animated GIF of the tray repairing the clipboard here once the tray
     application exists. -->

Sahh (صح, Arabic for "correct") fixes Arabic text that arrives broken from PDFs and design
tools, text typed with the wrong keyboard layout, and Arabic that games and older applications
cannot shape. It runs entirely on the local machine and contains no network code.

> **Status:** early development. The `sahh` command repairs text today. The tray application
> follows the plan in [`docs/design.md`](docs/design.md).

## Why Sahh

| Situation | Broken text | Repaired by Sahh |
|---|---|---|
| An invoice line copied from a PDF generated with reportlab, extracted with pdfminer.six | <span dir="rtl">.ﺔﻓﺎﻀﻤﻟﺍ ﺔﻤﻴﻘﻟﺍ ﺔﺒﻳﺮﺿ ﺔﻠﻣﺎﺷ ﺎﻬﻴﻨﺟ 450 ﺓﺭﻮﺗﺎﻔﻟﺍ ﻲﻟﺎﻤﺟﺇ</span> | <span dir="rtl">إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة.</span> |
| An official notice written in Word, converted to PDF by LibreOffice, extracted with pdfminer.six | <span dir="rtl">.عرفلا ىلإ هجوتلا دنع اهنم ةروصو يموقلا مقرلا ةقاطب لصأ راضحإ ىجري</span> | <span dir="rtl">يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع.</span> |
| A greeting typed with the US layout active instead of Arabic (101) | `hgsghl ugd;l` | السلام عليكم (planned) |
| The same greeting in a game that cannot shape Arabic, shown disconnected and left to right | ﻡﻙﻱﻝﻉ ﻡﺍﻝﺱﻝﺍ | `ﻢﻜﻴﻠﻋ ﻡﻼﺴﻟﺍ`: joined forms stored in visual order, which the game shows as السلام عليكم (planned) |

The PDF rows are real extractor output and real `sahh repair` output. In the second, the letters
carry no shaping, so their order is read from Arabic letter statistics; a line is reordered only
when that evidence is strong, as the [benchmark](docs/benchmarks/plain-order-repair.md) on
clean text measures. The corpus behind it, with
the lines that are not restored yet, is in [`tests/fixtures/documents/`](tests/fixtures/documents/)
and the [known limitations](docs/adr/0008-baked-text-repair-pipeline.md#known-limitations).

Every repair is checked before it is applied: detection returns a confidence, and text below
the threshold is left untouched.

## Features

| Feature | Status |
|---|---|
| Repair of baked PDF text, line by line (`sahh repair`) | Available |
| Repair of PDF lines whose unshaped letters arrive in reverse order, when the evidence is strong | Available |
| Detection with a confidence and a reason (`sahh detect`) | Available |
| Language packs as data files, with validation (`sahh packs`) | Available |
| Arabic language pack | Available |
| Tray application with clipboard repair, ask first by default | Planned |
| Wrong-layout fix for any pair of installed layouts, by hotkey | Planned |
| Pre-shaping for games and applications without Arabic support | Planned |
| Undo and a history of recent fixes, kept in memory only | Planned |
| Persian and Urdu language packs | Planned |

## Installation

Sahh has no release yet. Install it from source with Python 3.11 or newer and
[uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/Shishtawyy/sahh.git
cd sahh
uv sync
```

Run commands inside the project with `uv run sahh`, or install the `sahh` command on the
`PATH`:

```bash
uv tool install .
```

## Usage

The examples use `tests/fixtures/documents/reportlab-amiri__pdfminer.txt`: lecture notes, an
official notice, a contract clause and an invoice line, as pdfminer.six extracts them from a PDF
generated with reportlab.

Check how likely the file is to need repair, without changing it:

```bash
uv run sahh detect tests/fixtures/documents/reportlab-amiri__pdfminer.txt
```

```text
confidence: 1.00
reason: 4 of 4 lines with script letters carry presentation forms
```

Repair it and write the result to another file:

```bash
uv run sahh repair tests/fixtures/documents/reportlab-amiri__pdfminer.txt -o repaired.txt
```

`repaired.txt` then holds the notice, the clause and the invoice line exactly as written. The
lecture notes line reads `تعد` instead of `تُعد`, because the PDF generator removed the damma
before drawing the page.

The same commands repair `tests/fixtures/documents/libreoffice-amiri__pdfminer.txt`, where the
letters arrive unshaped and in reverse order. The notice and the clause come out exactly as
written. The lecture notes line is reordered, but its damma, extracted as a separate apostrophe,
stays apart (`ت 'عد`). The invoice line is split across three lines by the extractor, and its
two-word fragment gives too little evidence, so it is left as extracted.

List the loaded language packs, or check a directory of additional packs:

```bash
uv run sahh packs list
uv run sahh packs validate path/to/my-packs
```

Options of `repair` and `detect`:

| Option | Effect |
|---|---|
| `-o FILE` | Write UTF-8 to `FILE` instead of standard output |
| `--pack ID` | Choose the language pack when more than one supports the command |
| `--threshold N` | `repair` only: minimum confidence to change anything (default 0.6) |
| `--force` | `repair` only: repair every line that carries evidence, whatever the overall confidence |

Options for every command, given before the command name:

| Option | Effect |
|---|---|
| `--packs-dir DIR` | Load more language packs from `DIR`; may be repeated |
| `-v` | Log detection details |

```bash
uv run sahh -v --packs-dir path/to/my-packs repair input.txt -o repaired.txt
```

Without a file argument the commands read standard input. On Windows, prefer `-o` to shell
redirection, which can re-encode the output.

Print the installed version:

```bash
uv run sahh --version
```

## Privacy

Sahh works fully offline. The code base contains no network code: an import contract forbids
every standard-library network module in the `sahh` package, an architecture test rejects
network libraries, and CI runs both on every pull request and push to `main`. Text is read from
and written to the files and streams named on the command line, nothing else. Updates will
arrive through package managers, not through the application.

## Roadmap

The first release adds the tray application: clipboard repair that asks first, the
wrong-layout hotkey, pre-shaping, undo and fix history, on Windows and Linux. Later releases
add Persian and Urdu packs and a command palette. The full plan, with scope and delivery
order, is in [`docs/design.md`](docs/design.md).

## Contributing

Bug reports, fixtures of broken text from real applications and new language packs are
welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the development setup and checks,
[`docs/adding-a-language.md`](docs/adding-a-language.md) for language packs, and
[`SECURITY.md`](SECURITY.md) for reporting vulnerabilities.

## Built on

- [python-bidi](https://github.com/MeirKriheli/python-bidi): the Unicode Bidirectional
  Algorithm (UAX #9), used to reorder text between logical and visual order. Sahh calls its
  wrapper of the Rust `unicode-bidi` crate rather than reimplementing an algorithm that is long,
  exactly specified and already maintained there.

It is the only runtime dependency. Joining types and letter forms for shaping are generated
from the Unicode Character Database into the Arabic pack
([ADR 0014](docs/adr/0014-in-house-shaper-from-ucd-data.md)).

## Similar tools

Facts are taken from each project's own repository or page. "Planned" marks a Sahh feature
that does not exist yet.

| Tool | Platforms | What it does | What Sahh adds |
|---|---|---|---|
| [arafix](https://github.com/bio-colab/arafix) | Python library, tested on Linux, Windows and macOS; browser playground | Recovers Arabic text extracted from PDFs: reversed words, presentation forms, numbers | Language packs as data files; clipboard repair from the tray, with undo (planned) |
| [python-arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper) | Python 3 library | Replaces Arabic letters with their contextual forms for software without Arabic support | Repair of text that was already shaped and reordered; pre-shaping from the tray (planned) |
| [Arabic / Persian Text Shaper](https://github.com/KKING-ar/Arabic-Reshaper) | Offline HTML and JavaScript app | Shapes and reverses Arabic and Persian text for game engines, with harakat and line wrapping to a box width | Repair of broken PDF text; system-wide pre-shaping from the clipboard (planned) |
| [Arabic Keyboard Layout Fixer](https://github.com/ramensoftware/windhawk-mods/blob/main/mods/arabic-keyboard-layout-fixer.wh.cpp) | Windows, as a Windhawk mod | Converts text mistyped between Arabic and English layouts with a hotkey, in any application | Repair of broken PDF text; layout fix for any pair of installed layouts (planned) |
| [Hawwel](https://github.com/ashrafabdulmn3m/Hawwel) | macOS, Windows, Linux | Converts selected text typed with the wrong layout between English and Arabic, by shortcut | Repair of broken PDF text; pre-shaping (planned) |
| [Baddel](https://github.com/Mahmood83367/baddel) | macOS 13 or later, Windows 10 and 11, Linux (X11 prototype) | Fixes Arabic and English text typed with the wrong layout, in place, by shortcut, with undo | Repair of broken PDF text; pre-shaping (planned) |
| [arabic-layout-fixer](https://github.com/Aelassal/arabic_english_layout_fixer) | Windows, macOS, Linux | Replaces selected text typed in the wrong Arabic or English layout, by hotkey, with undo | Repair of broken PDF text; pre-shaping (planned) |
| [Kright](https://github.com/walteryaron/Kright) | macOS 13 or later, Windows | Fixes text typed in the wrong layout for installed non-Latin and Latin layout pairs, by global hotkey | Repair of broken PDF text; pre-shaping (planned) |
| [PolterType](https://github.com/Just-Code-NET/PolterType) | Windows, macOS, Linux (Wayland and X11) | Notices typing in the wrong layout, switches the layout and retypes the last word; Arabic is among its languages | Repair of text that is already written, such as copied PDF text |

## License

[MIT](LICENSE). The brand assets and their sources are described in
[`docs/brand.md`](docs/brand.md).

<div dir="rtl" lang="ar">

## العربية

**صح** أداة مكتبية لنظامي ويندوز ولينكس تعمل دون اتصال بالإنترنت إطلاقًا، ولا تحتوي على أي
شيفرة شبكية. تصلح النص العربي المنسوخ من ملفات PDF وبرامج التصميم حين يظهر مقلوبًا ومقطّع
الحروف، وتحوّل النص المكتوب بلغة لوحة المفاتيح الخطأ، وتجهّز النص العربي متصل الحروف للألعاب
والبرامج التي لا تدعم العربية. لا يُطبَّق الإصلاح إلا عند ثقة كافية.

المشروع في مرحلة التطوير الأولى: أمر `sahh repair` يصلح النصوص المستخرجة من ملفات PDF اليوم،
وتطبيق شريط المهام قيد التخطيط. للتثبيت من المصدر اتبع قسم Installation أعلاه، والمساهمات
مرحّب بها، ولا سيما نماذج النصوص المعطوبة من برامج حقيقية.

</div>
