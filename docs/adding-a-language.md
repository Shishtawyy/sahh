# Adding a language

A language is added with data files and tests only. No code changes are needed unless a new
fixer is required, which [`architecture.md`](architecture.md) describes.

## Pack root

A pack root is a directory with up to four kinds of data:

```
my-packs/
  scripts/
    arab.toml           # one file per writing system
  shaping/
    arab.toml           # joining data of a script, generated from the UCD
  layouts/
    fa.toml             # one file per keyboard layout
  languages/
    fa/
      pack.toml         # one directory per language
      letter-order.toml # optional letter-order model of the language
```

The built-in root is `src/sahh/packs/`. Other roots come from installed distributions that
register under the `sahh.language_packs` entry point group, or from a directory passed with
`--packs-dir`. Scripts and layouts load first, then shaping data, then languages, from every
root, so each may reference data defined in any root. When two roots define the same identifier,
the later one wins and a warning is logged.

## 1. Script

Skip this step if the language uses a script that already exists, such as `Arab`.

```toml
schema_version = 1
id = "Arab"                           # ISO 15924 code
direction = "rtl"                     # "rtl" or "ltr"
letter_ranges = ["0600-06FF"]         # hexadecimal, inclusive
presentation_form_ranges = ["FB50-FDFF", "FE70-FEFF"]
word_ligature_ranges = ["FDF0-FDFB"]  # whole-word forms also typed on purpose; may be empty
mirrored_pairs = [["(", ")"]]
```

A script that is shaped also needs shaping data: the joining type of each character and the
presentation forms of each letter and lam-alef ligature. Do not write it by hand; generate it
from the Unicode Character Database with `tools/unicode/build_shaping_data.py`, which reads the
script file and writes `shaping/<script>.toml`. The built-in Arabic script has it already.

## 2. Keyboard layouts

Skip this step if the language does not need wrong-layout conversion or its layouts exist.

A layout lists what each physical key types. Keys are named by their ISO/IEC 9995-1 position:
a row letter from `E` (number row) to `B` (bottom letter row) and a two-digit column counted
from the left, so `E01` is the `1` key, `D01` the key right of Tab, `C01` the key right of Caps
Lock and `B01` the key right of the left Shift. `E00` is the key left of `1`, and `D13` the
backslash key of ANSI keyboards.

An excerpt of the built-in Arabic (101) layout:

```toml
schema_version = 1
id = "ar-101"

[names]
en = "Arabic (101)"
ar = "العربية (101)"

[keys]
E00 = ["ذ", "ّ"]    # level 1 (no modifier), then level 2 (Shift)
D01 = ["ض", "َ"]
B05 = ["لا", "لآ"]  # one key typing two code points on each level
```

Rules:

- Each key lists one or two outputs: the unshifted character, then the Shift character. A key
  with no Shift character lists one.
- An output may hold several code points, such as the lam-alef keys of Arabic layouts. Text is
  matched longest output first, so the ligature key is never read as two keys.
- Copy the outputs from the operating system's layout definition, not from a printed chart.
  On Windows the authoritative source is the layout's KLC file, which Microsoft Keyboard Layout
  Creator exports; on Linux it is the XKB symbols file.
- Write outputs in NFC and give every output once. Keys missing from the layout simply type
  nothing; characters that no key types pass through conversion unchanged.

## 3. Language

```toml
schema_version = 1
id = "fa"                         # BCP 47 language tag
script = "Arab"                   # a script id from any pack root
capabilities = ["baked_repair", "layout_swap", "preshape"]

[names]
en = "Persian"
fa = "فارسی"

[layout_swap]
layouts = ["fa", "us"]            # the pair wrong-layout conversion swaps between
```

Capabilities declare which fixers the data supports. Declare only those whose conditions hold:

| Capability | Fixer | Declare when |
|---|---|---|
| `baked_repair` | Baked-text repair | The script's presentation-form ranges cover the language's letters. |
| `layout_swap` | Wrong-layout conversion | The pack has a `[layout_swap]` table; the two must appear together. |
| `preshape` | Pre-shaping | The script has shaping data; the pack is rejected otherwise. |
| `letter_order` | Baked-text repair of lines of base letters in visual order | The pack has a `letter-order.toml`; the two must appear together. |

A letter-order model is a character n-gram table of the language's words with its calibration,
built offline from openly licensed text whose licence permits redistributing derived statistics.
`tools/letter_order/build_letter_order.py` builds the Arabic one (ADR 0015). A new language
needs its own sources, and its false-positive rate measured on clean text from other sources, as
`tests/benchmarks/` does for Arabic, before it declares the capability.

## 4. Tests

Write the tests before the data, under `tests/packs/` for a built-in pack:

- The pack loads, its names and script are right, and it declares the expected capabilities.
- For each layout: a known word typed key by key gives the expected text on both layouts of
  the pair, as `tests/packs/test_builtin_layouts.py` does with `hgsghl` and `ugd;l` for
  `السلام عليكم`.
- Every letter of the alphabet is reachable on the layout; no output repeats; outputs are NFC;
  both layouts of the pair map the same keys.
- Wrong-layout conversion of a few real phrases, including any multi-code-point keys.

The fixer property tests under `tests/fixers/` run against the Arabic pack. When a new pack
introduces letters those tests do not cover, add sentences in the new language to their
strategies.

## 5. Validate

```bash
uv run sahh packs validate path/to/my-packs
```

The command reports every file that fails to load and exits with status 1. Then run the full
check suite: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`,
`uv run lint-imports`, `uv run codespell` and `uv run pytest`.
