# Brand

## Mark

The mark is the word صح written so that its letters form a check mark. The diagonal stroke of
the ح is the short arm of the check and a stroke rising from its foot is the long arm. The
diagonal fades from the letter colour into the accent colour, so the check reads as part of the
word rather than a separate symbol. A kashida lengthens the joint between ح and ص to leave room
for the long arm, which keeps the ص complete and avoids a reading as طح.

The letterforms are the outlines of Reem Kufi (SIL Open Font License 1.1, weight 700), shaped
with HarfBuzz so that the joined forms match the typeface. The added stroke and the kashida
share the stroke widths of the original glyphs: the long arm matches the ح diagonal and the
kashida matches the 140-unit joining stroke.

## Wordmark

The wordmark sets the Latin name Sahh to the right of the mark, on the mark's baseline. The
typeface is Outfit (version 1.100, by the Outfit Project Authors, SIL Open Font License 1.1),
a geometric sans whose flat terminals and round bowls follow the construction of the Kufi
letters. The word is set in the Black weight (900) at the scale where its x-height equals the
340-unit bowl of the ص; at that scale its stems measure 140 units, the stroke width of the
mark. Kerning comes from shaping with HarfBuzz. The letters are converted to outlines, so the
wordmark displays without the font, and the mark inside it is the unchanged mark source. Two
stroke widths separate the mark from the word, and the right margin repeats the mark's left
margin.

Regenerate the wordmark from the variable font
([Outfit-Fonts](https://github.com/Outfitio/Outfit-Fonts), `Outfit[wght].ttf`):

```bash
uv run python -m tools.brand.wordmark --font path/to/Outfit[wght].ttf
```

## Palette

| Role | Hex | Use |
|---|---|---|
| Navy | `#1E2A5A` | App icon background, letters on light backgrounds |
| Mint | `#5EE6B5` | Accent on dark backgrounds and on the app icon |
| Green | `#16A37A` | Accent on light backgrounds, where mint lacks contrast |
| White | `#FFFFFF` | Letters on dark backgrounds and on the app icon |

## Files

| File | Use |
|---|---|
| `assets/brand/sahh-icon.svg` | Application icon, installers, stores |
| `assets/brand/sahh-mark-light.svg` | Mark on light backgrounds |
| `assets/brand/sahh-mark-dark.svg` | Mark on dark backgrounds |
| `assets/brand/sahh-wordmark-light.svg` | Wordmark on light backgrounds, README header |
| `assets/brand/sahh-wordmark-dark.svg` | Wordmark on dark backgrounds, README header |
| `assets/brand/tray-full-black.svg`, `tray-full-white.svg` | Tray icon at 24 px and above |
| `assets/brand/tray-compact-black.svg`, `tray-compact-white.svg` | Tray icon at 16 and 20 px |

## Tray icon sizes

Windows picks the tray icon size from the display scaling: 16 px at 100 percent, 20 px at
125 percent, 24 px at 150 percent and 32 px at 200 percent. The full mark is too wide to stay
legible below 24 px, so the 16 and 20 px images use the compact form, which keeps the ح and the
check and drops the ص. The icon file carries every size, and the tray follows the system theme:
black on a light taskbar, white on a dark one.

## Exports

The PNG and ICO files are generated from the SVG sources and committed, so the application
and packaging need no SVG renderer. Regenerate them after any change to a source:

```bash
uv run python -m tools.brand.export
```

| File | Content |
|---|---|
| `assets/brand/png/sahh-icon-<size>.png` | Application icon at 16, 24, 32, 48, 64, 128, 256, 512 and 1024 px |
| `assets/brand/png/sahh-mark-light@2x.png`, `sahh-mark-dark@2x.png` | Mark at twice the README height of 72 px |
| `assets/brand/ico/sahh.ico` | Application icon at 16, 20, 24, 32, 48 and 256 px |
| `assets/brand/ico/tray-black.ico`, `tray-white.ico` | Tray icon: compact mark at 16 and 20 px, full mark at 24, 32 and 48 px |

Sources that are not square are centred in a square canvas by widening the viewBox; the
drawing is never edited. Frames below 256 px are stored as 32-bit bitmaps and the 256 px frame
as PNG. At 16 px the counter of the ح closes up, but the check and the letter stay distinct;
placing the mark on the pixel grid by sub-pixel offsets was measured and gained too little to
justify moving it off centre.

## README demo image

`assets/demo-repair.png` shows an official notice, a contract clause and an invoice line before
and after `sahh repair`. Its caption describes the situation only: "Text copied from a
system-generated PDF invoice and report. Unedited sahh repair output."

Provenance of the broken lines:

- Fixture: `tests/fixtures/documents/reportlab-amiri__pdfminer.txt`, lines 2 to 4.
- PDF generator: reportlab, drawing strings pre-shaped with arabic-reshaper and reordered with
  python-bidi.
- Font in the PDF: Amiri.
- Extractor: pdfminer.six.
- Source sentences: `tests/fixtures/documents/source.txt`.

The fixture manifest, `tests/fixtures/documents/manifest.toml`, records the same generator and
extractor, and `tools/fixtures/build_document_fixtures.py` rebuilds the PDF and the extraction.
The repaired lines are the command's real output, captured when the image is rendered, and only
lines the corpus tests record as restored are shown. The page uses the palette above with IBM
Plex Sans Arabic (SIL Open Font License 1.1), which covers the Arabic presentation forms in the
fixture. Regenerate it after a change to the repair, with the IBM Plex Sans Arabic Regular and
SemiBold files in one folder.
Playwright needs a browser, which it installs once:

```bash
uv run playwright install chromium
```

```bash
uv run python -m tools.brand.demo --fonts path/to/ibm-plex-sans-arabic
```

Pass `--chromium` to use another Chromium executable instead.
