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
| `assets/brand/tray-full-black.svg`, `tray-full-white.svg` | Tray icon at 24 px and above |
| `assets/brand/tray-compact-black.svg`, `tray-compact-white.svg` | Tray icon at 16 and 20 px |

## Tray icon sizes

Windows picks the tray icon size from the display scaling: 16 px at 100 percent, 20 px at
125 percent, 24 px at 150 percent and 32 px at 200 percent. The full mark is too wide to stay
legible below 24 px, so the 16 and 20 px images use the compact form, which keeps the ح and the
check and drops the ص. The icon file carries every size, and the tray follows the system theme:
black on a light taskbar, white on a dark one.
