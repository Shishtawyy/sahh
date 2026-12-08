**Sahh works 100% offline: it contains no network code.**

# Sahh (صح)

Sahh, Arabic for "correct", is a desktop toolkit for Arabic-script text on Windows and Linux.
It repairs text that arrives broken from PDFs and design tools, converts text typed with the
wrong keyboard layout, and pre-shapes Arabic for games and applications that cannot render it.

> Status: early development. The command-line repair tool works today; the tray application
> follows the plan in [`docs/design.md`](docs/design.md).

## What it fixes

| Problem | Example | Sahh |
|---|---|---|
| Baked text copied from a PDF | `ﻢﻟﺎﻌﻟﺎﺑ ﺎﺒﺣﺮﻣ` | `مرحبا بالعالم` |
| Wrong keyboard layout | `lvpfh` | `مرحبا` (planned) |
| No shaping in the target application | `م ر ح ب ا` | pre-shaped text (planned) |

Every change is reversible, detection is confidence-gated, and languages are added as data-only
language packs. Arabic ships first.

## Usage

Requires Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run sahh repair extracted.txt -o repaired.txt
uv run sahh detect extracted.txt
uv run sahh packs list
uv run sahh packs validate path/to/my-packs
```

`sahh repair` leaves text unchanged when the detection confidence is below the threshold
(`--threshold`, default 0.6). `--force` repairs every line that carries evidence regardless of
the overall score. `--pack` selects a language pack when more than one supports the repair,
and `--packs-dir` loads additional packs from a directory. Input and output are UTF-8; without
a file argument the commands read stdin and write stdout. On Windows, prefer `-o` to shell
redirection, which can re-encode the output.

## Development

```bash
uv sync
uv run pre-commit install
uv run pytest
```

CI runs ruff, mypy in strict mode, import-linter contracts, codespell and pytest with coverage
on Windows and Ubuntu, and pip-audit over the locked dependencies. See [`docs/architecture.md`](docs/architecture.md)
for the layering rules and for adding fixers and language packs, and [`docs/adr/`](docs/adr/) for
design decisions.

## Related projects

Sahh builds on, or sits alongside, the following projects:

- [python-bidi](https://github.com/MeirKriheli/python-bidi): Unicode Bidirectional Algorithm;
  used for reordering.
- [arafix](https://github.com/bio-colab/arafix): recovery of Arabic text extracted from PDFs;
  used for linguistic order detection.
- [python-arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper): contextual
  shaping of Arabic text.
- [arabic-repair](https://github.com/balswyan/arabic-repair): detection and repair of
  visually baked Arabic.
- Wrong-layout converters for Arabic and English:
  [Arabic Keyboard Layout Fixer](https://windhawk.net/mods/arabic-keyboard-layout-fixer)
  (Windhawk mod), [Hawwel](https://github.com/ashrafabdulmn3m/Hawwel),
  [Baddel](https://github.com/Mahmood83367/baddel),
  [Kright](https://github.com/walteryaron/Kright),
  [arabic-layout-fixer](https://github.com/Aelassal/arabic_english_layout_fixer).
- Automatic layout switchers: [PolterType](https://github.com/Just-Code-NET/PolterType).
- Pre-shaping for game localisation:
  [Arabic-Reshaper](https://github.com/KKING-ar/Arabic-Reshaper).

## العربية

**لفظ** أداة مكتبية لنظامي ويندوز ولينكس تعمل دون اتصال بالإنترنت إطلاقًا، ولا تحتوي على أي
شيفرة شبكية. تصلح النص العربي المنسوخ من ملفات PDF وبرامج التصميم حين يظهر مقلوبًا ومقطّع
الحروف، وتحوّل النص المكتوب بلغة لوحة المفاتيح الخطأ، وتجهّز النص العربي متصل الحروف للألعاب
والبرامج التي لا تدعم العربية. كل تعديل قابل للتراجع، ولا يُطبَّق الإصلاح إلا عند ثقة كافية.

## License

[MIT](LICENSE)
