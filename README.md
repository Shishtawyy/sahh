<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/sahh-wordmark-dark.svg">
    <img src="assets/brand/sahh-wordmark-light.svg" alt="Sahh (صح)" height="72">
  </picture>
</h1>

<p align="center">Offline repair for broken Arabic-script text: a Windows tray application and a command-line tool for Windows and Linux.</p>

<p align="center">
  <a href="https://github.com/Shishtawyy/sahh/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Shishtawyy/sahh/ci.yml?branch=main&label=CI" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1E2A5A" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-1E2A5A" alt="Python 3.11 or newer">
</p>

<p align="center">
  <img src="assets/demo-repair.png" width="880" alt="Before and after: an official notice, a contract clause and an invoice line copied from a system-generated PDF (fixture tests/fixtures/documents/reportlab-amiri__pdfminer.txt) show their letters in reverse order and in the wrong shapes. After sahh repair they read correctly: يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع. يلتزم الطرف الثاني بتسليم الأعمال كاملة خلال ثلاثين يوما من تاريخ توقيع العقد. إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة.">
</p>

<!-- Tray demo: add an animated GIF of the tray repairing the clipboard here. -->

Sahh (صح, Arabic for "correct") fixes Arabic text that arrives broken from PDFs and design
tools, text typed with the wrong keyboard layout, and Arabic that games and older applications
cannot shape. It runs entirely on the local machine and contains no network code.

Release 0.1 is the first public one. It brings the tray application to Windows, with clipboard
repair and the wrong-layout hotkey, beside the `sahh` command line, which runs on Windows and
Linux. See [Install](#install).

## Why Sahh

| Situation | Broken text | Repaired by Sahh |
|---|---|---|
| An invoice line copied from a PDF generated with reportlab, extracted with pdfminer.six | <span dir="rtl">.ﺔﻓﺎﻀﻤﻟﺍ ﺔﻤﻴﻘﻟﺍ ﺔﺒﻳﺮﺿ ﺔﻠﻣﺎﺷ ﺎﻬﻴﻨﺟ 450 ﺓﺭﻮﺗﺎﻔﻟﺍ ﻲﻟﺎﻤﺟﺇ</span> | <span dir="rtl">إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة.</span> |
| An official notice written in Word, converted to PDF by LibreOffice, extracted with pdfminer.six | <span dir="rtl">.عرفلا ىلإ هجوتلا دنع اهنم ةروصو يموقلا مقرلا ةقاطب لصأ راضحإ ىجري</span> | <span dir="rtl">يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع.</span> |
| A greeting typed with the US layout active instead of Arabic (101) | `hgsghl ugd;l` | السلام عليكم |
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
| Tray application for Windows with clipboard repair: ask first by default, auto-fix on request | Available |
| Undo of every fix, and a history of the last 20 fixes, kept in memory only | Available |
| Wrong-layout fix between the Arabic (101) and US English layouts, by hotkey | Available |
| Settings window for the modes, thresholds and hotkeys | Available |
| Pre-shaping for games and applications without Arabic support | Planned |
| Tray application for Linux (X11 and Wayland) | Planned |
| Code-signed Windows builds | Planned |
| Persian and Urdu language packs | Planned |

## Install

### Windows

The release is a zip of a one-folder application for 64-bit Windows 10 and 11. Nothing is
installed and nothing leaves the machine.

1. Download `Sahh-0.1.0-windows-x64.zip` and `SHA256SUMS.txt` from the
   [latest release](https://github.com/Shishtawyy/sahh/releases/latest).
2. Check the download. `SHA256SUMS.txt` lists the SHA-256 checksum of the zip; the checksum that
   PowerShell prints for the file must be the same:

   ```powershell
   Get-FileHash .\Sahh-0.1.0-windows-x64.zip -Algorithm SHA256
   ```

3. Unzip the file and run `sahh-tray.exe` from the `Sahh` folder. The icon appears in the
   notification area.

The build is not code-signed yet. On the first start Windows SmartScreen shows "Windows
protected your PC". Choose **More info**, then **Run anyway**. The checksum from step 2 is what
shows that the file is the one published on the release page.

Sahh does not start with Windows by itself. To start it at sign-in, put a shortcut to
`sahh-tray.exe` in the folder that `shell:startup` opens (Win+R). To remove it, quit it from the
tray menu and delete the folder; its settings and log stay in the per-user application data
folder, under `Sahh`.

The `Sahh` folder also holds `sahh.exe`, the [command-line tool](#command-line) described below.

### From source

Install from source with Python 3.11 or newer and [uv](https://docs.astral.sh/uv/):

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

On Windows, `uv run sahh-tray` starts the tray application from a source checkout.

## Using the tray application

The tray menu holds the version, the wrong-layout hotkey, **Fix clipboard**, **Recent fixes**,
**Settings** and **Quit**.

### Wrong-layout fix

Text typed with the wrong keyboard layout, such as `hgsghl ugd;l` instead of السلام عليكم, is
converted through the key positions of the two layouts. Select the text and press **Ctrl+ذ**,
which is Ctrl+Backquote on a US keyboard. Sahh pastes the conversion over the selection, puts
the previous clipboard content back in every format it can copy, and switches the window's
layout to the one the text is now in. Pressed again on the converted text, the hotkey reverts
it; Ctrl+Z in the application undoes the paste. The conversion needs the Arabic (101) and US
English layouts to be installed.

### Clipboard repair

Sahh watches the clipboard without polling and checks copied text for the damage a PDF leaves:
reversed letters and presentation forms. What it does about it is the mode, set in Settings:

| Mode | Behaviour |
|---|---|
| Off | Copied text is never inspected. |
| Ask first (default) | A small prompt near the tray offers **Fix** or **Ignore**. It takes no focus, disappears after a few seconds and changes nothing until **Fix**. |
| Auto-fix | Text with enough evidence is repaired at once, and a notification offers **Undo**. |

The confidence needed is 0.60 for Ask first and 0.85 for Auto-fix; both can be changed. Text
that reaches no threshold is left alone. Content that its source marks as private, such as
a password manager's copies, is never inspected.

**Fix clipboard** in the tray menu, or **Ctrl+Alt+ذ**, repairs the clipboard text on demand in
every mode. Pressed again on its own result, it restores the original. Undo puts back everything
that was copied, not only the text.

### Recent fixes

**Recent fixes** in the tray menu lists the last 20 fixes. Each offers **Copy original** and
**Copy fixed**, and **Restore original** for a fix applied to the clipboard. A fix pasted in
place, such as a wrong-layout conversion, is undone in the application instead. The list lives
in memory and is cleared when Sahh quits.

### Settings

**Settings** opens a window with one section per feature: the wrong-layout hotkey and whether
the layout is switched after a conversion, and the clipboard repair mode, both thresholds and
the Fix clipboard hotkey. Changes apply at once.

## Command line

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
network libraries, and CI runs both on every pull request and push to `main`. The command line reads
and writes only the files and streams named on its command line. The tray application reads the
clipboard text and the selected text, and writes only the clipboard and the pasted text. Its
history of fixes stays in memory and is cleared when it quits, and its log records fixers,
confidence and lengths, never text. The application never checks for updates: a new version
is a new release that the user chooses to download.

## Roadmap

Release 0.1 brings the Windows tray application. Next come pre-shaping for games and
applications without Arabic support, the tray application on Linux, code-signed Windows builds
with an installer and package-manager manifests, then Persian and Urdu packs and a command
palette. The full plan, with scope and delivery order, is in
[`docs/design.md`](docs/design.md).

## How Sahh is built

The owner designs the product, writes the design documents, user stories and ADRs, and sets the
architecture. The code is written with AI coding agents, Claude Code and Google Antigravity,
working under the rules in [`AGENTS.md`](AGENTS.md). Every branch is reviewed and tested by hand
before it is merged.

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
| [arafix](https://github.com/bio-colab/arafix) | Python library, tested on Linux, Windows and macOS; browser playground | Recovers Arabic text extracted from PDFs: reversed words, presentation forms, numbers | Language packs as data files; clipboard repair from the tray, with undo |
| [python-arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper) | Python 3 library | Replaces Arabic letters with their contextual forms for software without Arabic support | Repair of text that was already shaped and reordered; pre-shaping from the tray (planned) |
| [Arabic / Persian Text Shaper](https://github.com/KKING-ar/Arabic-Reshaper) | Offline HTML and JavaScript app | Shapes and reverses Arabic and Persian text for game engines, with harakat and line wrapping to a box width | Repair of broken PDF text; system-wide pre-shaping from the clipboard (planned) |
| [Arabic Keyboard Layout Fixer](https://github.com/ramensoftware/windhawk-mods/blob/main/mods/arabic-keyboard-layout-fixer.wh.cpp) | Windows, as a Windhawk mod | Converts text mistyped between Arabic and English layouts with a hotkey, in any application | Repair of broken PDF text; layouts defined as language-pack data |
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

**صح** أداة تعمل دون اتصال بالإنترنت إطلاقًا ولا تحتوي على أي شيفرة شبكية: تطبيق في شريط
المهام لنظام ويندوز، وأداة سطر أوامر لويندوز ولينكس. تصلح النص العربي المنسوخ من ملفات PDF
وبرامج التصميم حين يظهر مقلوبًا ومقطّع الحروف، وتحوّل النص المكتوب بلغة لوحة المفاتيح الخطأ.
تجهيز النص متصل الحروف للألعاب والبرامج التي لا تدعم العربية قيد التخطيط. لا يُطبَّق الإصلاح إلا
عند ثقة كافية.

النسخة 0.1 متاحة لنظام ويندوز: نزّل ملف zip من صفحة الإصدارات في GitHub، وفُكَّ ضغطه، ثم شغّل
`sahh-tray.exe`. النسخة غير موقّعة رقميًا بعد، لذلك قد تعرض ويندوز رسالة «Windows protected your
PC»؛ اختر More info ثم Run anyway، وتحقق من الملف بمجموع SHA-256 المنشور مع الإصدار. للتثبيت من
المصدر اتبع قسم Install أعلاه، والمساهمات مرحّب بها، ولا سيما نماذج النصوص المعطوبة من برامج
حقيقية.

</div>
