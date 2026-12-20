<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/sahh-wordmark-dark.svg">
    <img src="assets/brand/sahh-wordmark-light.svg" alt="Sahh (صح)" height="72">
  </picture>
</h1>

<p align="center">Offline repair for broken Arabic-script text: a Windows tray application and a command-line tool for Windows and Linux.</p>

<p align="center">
  <a href="https://apps.microsoft.com/detail/9NZ1MNM1587S?mode=direct"><img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200" alt="Get it from Microsoft"/></a>
</p>

<p align="center">
  <a href="https://github.com/Shishtawyy/sahh/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Shishtawyy/sahh/ci.yml?branch=main&label=CI" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1E2A5A" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-1E2A5A" alt="Python 3.11 or newer">
</p>

<p align="center">
  <img src="assets/demo-repair.png" width="880" alt="Before and after: an official notice, a contract clause and an invoice line copied from a system-generated PDF (fixture tests/fixtures/documents/reportlab-amiri__pdfminer.txt) show their letters in reverse order and in the wrong shapes. After sahh repair they read correctly: يرجى إحضار أصل بطاقة الرقم القومي وصورة منها عند التوجه إلى الفرع. يلتزم الطرف الثاني بتسليم الأعمال كاملة خلال ثلاثين يوما من تاريخ توقيع العقد. إجمالي الفاتورة 450 جنيها شاملة ضريبة القيمة المضافة.">
</p>

<p align="center">
  <img src="assets/demo/sahh-demo.gif" width="880" alt="Animated illustration: text typed on the English layout, hgsghl ugd;l, becomes السلام عليكم after Ctrl+ذ; then Arabic copied from a PDF is offered for repair, Fix is clicked and the sentence pastes correctly.">
</p>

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
| The same greeting in a game that cannot shape Arabic, shown disconnected and left to right | ﻡﻙﻱﻝﻉ ﻡﺍﻝﺱﻝﺍ | `ﻢﻜﻴﻠﻋ ﻡﻼﺴﻟﺍ`: joined forms stored in visual order, which the game shows as السلام عليكم |

The PDF rows are real extractor output and real `sahh repair` output. In the second, the letters
carry no shaping, so their order is read from Arabic letter statistics; a line is reordered only
when that evidence is strong, as the [benchmark](docs/benchmarks/plain-order-repair.md) on
clean text measures. The corpus behind it, with
the lines that are not restored yet, is in [`tests/fixtures/documents/`](tests/fixtures/documents/)
and the [known limitations](docs/adr/0008-baked-text-repair-pipeline.md#known-limitations).

Every repair is checked before it is applied: detection returns a confidence, and text below
the threshold is left untouched.

## What sets Sahh apart

- **It repairs unshaped, reversed lines.** Text from a PDF often arrives with plain letters in
  visual order. The letter-order model reads their order from Arabic letter statistics
  ([ADR 0015](docs/adr/0015-letter-order-model-for-plain-visual-lines.md)) and changes a line
  only when the evidence is strong. On 11,719 held-out lines it changed no clean line, restored
  55.84 percent of the visual ones (91.80 percent of lines of eight words or more) and was right
  on 99.89 percent of the lines it changed; the confirmation set of 6,269 lines gives 55.78
  and 99.86 percent. The method, the data and the lines it gets wrong are in the
  [benchmark](docs/benchmarks/plain-order-repair.md).
- **Ask first, with an Undo that restores everything.** Copied text is never changed until the
  user accepts, or chooses Auto-fix. Undo puts back every format that was on the clipboard, such
  as images, copied files and rich text, and so does a wrong-layout conversion
  ([ADR 0020](docs/adr/0020-preserve-every-clipboard-format-around-a-conversion.md)).
- **Layouts are data.** Keyboard layouts live in language packs, not in code
  ([ADR 0009](docs/adr/0009-keyboard-layouts-as-pack-data.md)), so a pack adds a language without
  a change to Sahh.
- **It finds the layout pair itself.** The pair is detected from the layouts installed in
  Windows, and the window's layout is switched to the one the text is now in.
- **Its own writes stay out of clipboard history.** Sahh marks what it puts on the clipboard so
  that Windows clipboard history and the cloud clipboard skip it, and it ignores its own writes.
- **No network code, and a test says so.** An import contract and an architecture test fail the
  build if the package imports a network module or library
  ([ADR 0007](docs/adr/0007-no-network-code.md)).
- **No clipboard text in logs.** The log records fixers, confidence values and lengths, never
  text ([ADR 0006](docs/adr/0006-in-memory-fix-history.md)).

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
| Settings window for the modes, thresholds and hotkeys, and Start with Windows | Available |
| Per-user Windows installer, with an entry in Settings, Apps and an uninstaller | Available |
| About with a link to the releases page, and Report a bug with the versions filled in | Available |
| Pre-shaping input box for games and applications without Arabic support | Available |
| Paste shaped: pre-shaping the selection in place | Planned |
| Tray application for Linux (X11 and Wayland) | Planned |
| Signed Windows build, through the Microsoft Store | Available |
| Code-signed GitHub installer | Possibly later |
| Persian and Urdu language packs | Planned |

## Install

### Microsoft Store (recommended)

Sahh is published on the Microsoft Store as Store ID `9NZ1MNM1587S`. Install it from its
[Store page](https://apps.microsoft.com/detail/9NZ1MNM1587S?mode=direct). The Store version is
signed by Microsoft, so SmartScreen shows no warning, and the Store installs updates. It is the
same application as the installer below; it differs in where Windows keeps its files and how it
starts with Windows, as described below
([ADR 0025](docs/adr/0025-microsoft-store-msix-package.md)). Use one version or the other, not
both.

<a href="https://apps.microsoft.com/detail/9NZ1MNM1587S?mode=direct"><img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200" alt="Get it from Microsoft"/></a>

### Windows installer

The installer from the GitHub release is the second option, for machines without the Microsoft
Store. It is an installer for 64-bit Windows 10 and 11. It installs for the current user, so it
asks for no administrator rights, and it puts Sahh in `%LOCALAPPDATA%\Programs\Sahh` with a Start
menu shortcut and an entry in Settings, Apps. Nothing leaves the machine.

1. Download `Sahh-0.1.0-setup.exe` and `SHA256SUMS.txt` from the
   [latest release](https://github.com/Shishtawyy/sahh/releases/latest).
2. Check the download. `SHA256SUMS.txt` lists the SHA-256 checksum of the installer; the checksum
   that PowerShell prints for the file must be the same:

   ```powershell
   Get-FileHash .\Sahh-0.1.0-setup.exe -Algorithm SHA256
   ```

3. Run the installer and keep **Start Sahh** ticked on the last page. The icon appears in the
   notification area.

**The GitHub installer is not code-signed.** When it starts, Windows SmartScreen shows "Windows
protected your PC". Choose **More info**, then **Run anyway**. The checksum from step 2 is what
shows that the file is the one published on the release page. The signed option is the
[Microsoft Store](#microsoft-store-recommended) version, which Microsoft signs. Signing the
installer may come later.

Sahh starts with Windows by default, which can be turned off in Settings, General. To remove it,
use Settings, Apps, Sahh in Windows. The uninstaller stops a running Sahh and removes the Start
with Windows entry; the settings and the log stay in the per-user application data folder, under
`Sahh`.

The installation also holds `sahh.exe`, the [command-line tool](#command-line) described below.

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
**Settings**, **About**, **Report a bug** and **Quit**. The input box opens by its hotkey only.

### Wrong-layout fix

Text typed with the wrong keyboard layout, such as `hgsghl ugd;l` instead of السلام عليكم, is
converted through the key positions of the two layouts. Select the text and press **Ctrl+ذ**,
which is Ctrl+Backquote on a US keyboard. Sahh pastes the conversion over the selection, puts
the previous clipboard content back in every format it can copy, and switches the window's
layout to the one the text is now in. Pressed again on the converted text, the hotkey reverts
it; Ctrl+Z in the application undoes the paste. The conversion needs the Arabic (101) and US
English layouts to be installed.

<p align="center">
  <img src="assets/demo/sahh-wrong-layout.gif" width="720" alt="Animated illustration: hgsghl ugd;l is selected, Ctrl+ذ is pressed, and the text becomes السلام عليكم while the keyboard switches to Arabic.">
</p>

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

<p align="center">
  <img src="assets/demo/sahh-clipboard-repair.gif" width="720" alt="Animated illustration: a sentence copied from a PDF reaches the clipboard broken, the Clipboard repair prompt offers Fix, and after Fix the sentence pastes correctly into an editor.">
</p>

### Input box

Games and older applications that cannot shape Arabic show it as separate letters in reverse
order. Press **Ctrl+Shift+ذ** (Ctrl+Shift+Backquote on a US keyboard) to open a small box near
the cursor, type normally, and press **Enter**: Sahh returns to the previous window and pastes
the text as joined letter forms. **Shift+Enter** adds a line break, and each line is shaped on
its own; **Esc** closes the box without pasting. The mode is set in Settings: **shape and
reverse** (the default) stores the text in visual order for programs with no right-to-left
support, and **shape only** keeps the logical order for programs that reorder text but cannot
shape it. The clipboard is restored afterwards. Where a program ignores the paste, the shaped
text stays on the clipboard and a notification says so. Exclusive full-screen games may hide
the box; borderless windowed mode works.

<p align="center">
  <img src="assets/demo/sahh-input-box.gif" width="720" alt="Animated illustration: in a game chat, Arabic shows as separate reversed letters; Ctrl+Shift+ذ opens the Sahh input box, a sentence is typed, and Enter puts it in the chat with joined letters.">
</p>

### Recent fixes

**Recent fixes** in the tray menu lists the last 20 fixes. Each offers **Copy original** and
**Copy fixed**, and **Restore original** for a fix applied to the clipboard. A fix pasted in
place, such as a wrong-layout conversion, is undone in the application instead. The list lives
in memory and is cleared when Sahh quits.

### Settings

**Settings** opens a window with one section per feature: the wrong-layout hotkey and whether
the layout is switched after a conversion, the clipboard repair mode, both thresholds and the
Fix clipboard hotkey, the input box hotkey and mode, and under General whether Sahh starts with Windows. Changes apply at once.

### Start with Windows

Sahh starts when you sign in, unless **Start Sahh with Windows** is cleared in Settings, General.
For the installer version the entry is the per-user `Run` value `Sahh`, and Sahh checks it at
every start, so it points to the copy that is running even if the folder was moved or
reinstalled. A run from a source checkout never writes it. The uninstaller removes it.

The Store version uses the startup task its package declares instead, which Windows lists in Task
Manager, Startup apps, and in Settings, Apps, Startup. Turning it off there is your choice and
Windows keeps it: Sahh does not turn it back on, and turning the setting on in Sahh then shows
where to turn it on again. Uninstalling the Store version removes the startup task.

### About and updates

**About** shows the version. **Check for updates** there opens the
[releases page](https://github.com/Shishtawyy/sahh/releases) in your default browser, where you
compare the version and download a newer installer. Sahh itself makes no network request and
never checks for updates in the background
([ADR 0023](docs/adr/0023-installer-startup-and-links-without-network-code.md)).

### Report a bug

**Report a bug** opens the bug form of the issue tracker in your browser with the Sahh version
and the Windows version already filled in. Nothing is sent until you submit the form on the
site, and the form asks for the installed keyboard layouts, the steps and the expected and actual
results. The log is never attached for you. If it helps, you can attach it yourself; it records
fixers, confidence values and lengths, never the text you copy or select. The installer version
writes it to `%LOCALAPPDATA%\Sahh\sahh-tray.log`. The Store version writes it inside its package
folder, at
`%LOCALAPPDATA%\Packages\Shishtawy.Sahh_he0xfcvnwrxk6\LocalCache\Local\Sahh\sahh-tray.log`,
because Windows keeps the files a Store app creates apart from other programs. If the installer
version ran on the same account before, the Store version keeps using the existing
`%LOCALAPPDATA%\Sahh` folder instead. The settings file, `settings.toml`, sits beside the log in
both cases.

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
confidence and lengths, never text. The application never checks for updates by itself. The
About window and Report a bug only hand an address to your default browser; Sahh opens no
connection of its own, and a new version is a new release that you choose to download. The
privacy policy that the Microsoft Store links to is [`PRIVACY.md`](PRIVACY.md).

## Roadmap

Release 0.1 brings the Windows tray application, its input box and its installer. Next come
paste shaped for the selection in place, the tray application on Linux and package-manager
manifests, then Persian and Urdu packs and a command palette; signing the GitHub installer may
follow. The full plan, with scope and delivery order, is in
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

Facts are taken from each project's own repository or page. "Planned" marks a Sahh feature that
does not exist yet.

| Tool | Platforms | What it does | What Sahh adds |
|---|---|---|---|
| [arafix](https://github.com/bio-colab/arafix) | Python 3.9 or later library and command line; browser demo | Repairs Arabic text extracted from PDFs in visual order, encoded as presentation forms or damaged by encoding errors, and reads native PDFs | Clipboard repair from the tray in any application, with Ask first and Undo |
| [python-arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper) | Python 3 library, pure Python | Replaces Arabic letters with their presentation forms for software that cannot shape Arabic, usually with python-bidi for the order | Shaping and reordering from the input box in any application, and repair of text that was already shaped and reversed |
| [Kright](https://github.com/walteryaron/Kright) | macOS 13 or later and Windows 10 or later, tray application | Fixes text typed in the wrong keyboard layout, in place, by global hotkey, using the installed layouts | Arabic as a first-class pair, and restoring every clipboard format, images and files included |

Several other tools fix wrong-layout typing as well, among them
[Hawwel](https://github.com/ashrafabdulmn3m/Hawwel),
[Baddel](https://github.com/Mahmood83367/baddel),
[arabic-layout-fixer](https://github.com/Aelassal/arabic_english_layout_fixer) and
[PolterType](https://github.com/Just-Code-NET/PolterType).

## License

[MIT](LICENSE). The brand assets and their sources are described in
[`docs/brand.md`](docs/brand.md).

<div dir="rtl" lang="ar">

## العربية

**صح** أداة تعمل دون اتصال بالإنترنت إطلاقًا ولا تحتوي على أي شيفرة شبكية: تطبيق في شريط
المهام لنظام ويندوز، وأداة سطر أوامر لويندوز ولينكس. تصلح النص العربي المنسوخ من ملفات PDF
وبرامج التصميم حين يظهر مقلوبًا ومقطّع الحروف، وتحوّل النص المكتوب بلغة لوحة المفاتيح الخطأ.
وتجهّز النص متصل الحروف للألعاب والبرامج التي لا تدعم العربية من خلال مربع كتابة صغير يُفتح باختصار. لا يُطبَّق الإصلاح إلا
عند ثقة كافية.

النسخة 0.1 متاحة لنظام ويندوز، والطريقة الموصى بها هي تثبيتها من
[Microsoft Store](https://apps.microsoft.com/detail/9NZ1MNM1587S?mode=direct): نسخة المتجر موقّعة
من Microsoft فلا تظهر معها رسالة SmartScreen، والمتجر يتولّى تحديثها. ويمكنك بدلًا من ذلك أن تنزّل
ملف التثبيت `Sahh-0.1.0-setup.exe` من صفحة الإصدارات في GitHub وتشغّله؛ يُثبَّت للمستخدم الحالي دون
صلاحيات المسؤول، ويبدأ مع ويندوز ما لم تُلغِ ذلك من الإعدادات. ملف التثبيت غير موقّع رقميًا بعد،
لذلك قد تعرض ويندوز رسالة «Windows protected your PC»؛ اختر More info ثم Run anyway، وتحقق من الملف
بمجموع SHA-256 المنشور مع الإصدار. النسخة الموقّعة هي نسخة المتجر، وقد يُوقَّع ملف التثبيت لاحقًا.
للتثبيت من المصدر اتبع قسم Install
أعلاه، والمساهمات مرحّب بها، ولا سيما نماذج النصوص المعطوبة من برامج حقيقية.

</div>
