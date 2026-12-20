# Sahh Design

Status: accepted for v1. Decisions with lasting impact are recorded in [`adr/`](adr/).

## 1. Purpose

Sahh is an offline system-tray application for Windows and Linux that fixes three recurring
problems with Arabic-script text on the desktop:

1. **Wrong keyboard layout.** Text typed with the wrong layout active (`hgsghl ugd;l` instead
   of `السلام عليكم`) is converted between two installed layouts with a global hotkey.
2. **Baked text.** Text copied from PDFs, design tools and legacy software often arrives as
   Unicode presentation forms in visual (reversed) order. Sahh detects such text and restores
   logical Unicode.
3. **Missing shaping.** Games and legacy applications that cannot shape Arabic display
   disconnected, reversed letters. Sahh produces pre-shaped, visually ordered text for them.

The name Sahh (صح, "correct") states the product's job in one word for its primary audience,
Arabic-script users ([ADR 0011](adr/0011-rename-to-sahh.md)). v1 ships Arabic; further
Arabic-script languages follow as language packs.

## 2. Scope

### 2.1 Roadmap

| Release | Content |
|---|---|
| **v1** | Clipboard repair · wrong-layout fix for any layout pair (Arabic pack only) · pre-shaping in two modes · undo and fix history · tray icon · minimal settings |
| **v2 candidates** | Command palette (one hotkey opening a menu of all fixers) · Arabic-Indic and Western digit conversion · removal of diacritics and tatweel · per-app rules · Persian, then Urdu language packs |
| **Deferred** | Franco/Arabizi to Arabic conversion, as a separate optional plugin |
| **Excluded** | Live keystroke interception · any network feature |

### 2.2 Clipboard repair

| Mode | Behaviour | Default |
|---|---|---|
| Off | The clipboard is never inspected automatically. The manual "fix clipboard" action remains available. | |
| Ask first | When copied text reaches the threshold, a non-intrusive prompt offers *Fix* and *Ignore*. The clipboard is unchanged until the user accepts. The prompt does not take focus and expires without side effects. | yes |
| Auto-fix | Text that reaches the auto-fix threshold is repaired immediately, followed by a notification with *Undo*. | |

- Every detector returns a confidence in `[0, 1]` with a reason. Below the threshold nothing
  happens. Defaults: 0.60 for Ask first, 0.85 for Auto-fix; both configurable.
- Every change is reversible in all modes: *Undo* in the notification, the same hotkey pressed
  again on the selected output, and a history of the last 20 fixes (*Restore original*,
  *Copy original*, *Copy fixed*). *Restore original* is offered for fixes applied to the
  clipboard; a fix pasted in place is undone in the application (ADR 0021). A fix pasted in place, such as the wrong-layout fix, leaves
  the caret after the output with nothing selected, so typing continues normally; *Ctrl+Z* in
  the application undoes the paste (ADR 0018).
- History is held in memory only and cleared on exit. Excluded applications, such as password
  managers, are never inspected.
- Clipboard writes made by Sahh are tagged so they never trigger detection again, and are
  kept out of the operating system's clipboard history and cloud clipboard.
- The wrong-layout fix puts the clipboard back as it found it, in every format it can copy
  (images, files, rich text, tables) up to a size bound, so converting a word never discards
  what the user copied earlier (ADR 0020).

### 2.3 Wrong-layout fix

Text is converted through physical key positions: character to `(key, level)` in layout A,
then `(key, level)` to character in layout B. Multi-code-point keys (the Arabic lam-alef key)
are matched longest first. Unmapped characters pass through unchanged. The layout pair is
detected from the layouts installed in the operating system.

After pasting a conversion or a revert, the caret stays after the pasted text with nothing
selected, as a paste leaves it, so typing continues normally. *Ctrl+Z* in the application undoes
the paste, and the hotkey pressed on output the user selects again reverts a recorded fix.
Unless the user turns it off, Sahh also switches the window's keyboard layout to the layout the
text is now in (ADR 0018).

### 2.4 Pre-shaping

- **Paste shaped:** the hotkey copies the selection (or uses the clipboard when nothing is
  selected), shapes it, pastes the result in place and restores the previous clipboard.
- **Input box:** the hotkey opens a small always-on-top box. The user types normally; *Enter*
  restores focus to the previous window and pastes the shaped text, *Shift+Enter* inserts a
  line break, *Esc* cancels.
- Multi-line text is shaped line by line. An optional wrap width wraps in logical order before
  shaping. Modes: `shape_and_reverse` (default) and `shape_only` for engines that implement
  bidi but not shaping.
- Live keystroke rewriting is excluded: contextual shaping changes a letter when the next one
  arrives, and keyboard hooks inside games carry anti-cheat risk.
- Exclusive full-screen games may minimise or hide the input box; borderless windowed mode is
  the supported configuration. Where synthesized paste is ignored, the shaped text is left on
  the clipboard for manual pasting.

### 2.5 Baked-text repair

Each line is examined independently:

1. **Presentation-form evidence:** the share of the script's letters that lie in its
   presentation-form ranges. Lines without this evidence are reordered only when the
   language's letter-order model finds them in visual order with high confidence (ADR 0015).
2. **Order evidence:** Unicode joining forms encode position within a word. In logical order a
   letter that joins the next one is followed by a letter that joins the previous one; in
   visual order the relation is reversed. Adjacent forms vote for the order they fit. When no
   pair votes, the line keeps its order (ADR 0013).
3. **Repair:** lines in visual order are reordered with the Unicode Bidirectional Algorithm
   (UAX #9), presentation forms are folded to their compatibility decompositions (UAX #15) one
   code point at a time, and bracket pairs that close before they open are swapped back.

Text that is shaped but already in logical order is folded without reordering. The detection
confidence for a text is the average of each line's strongest evidence, weighted by the line's
script letters. Details and known limitations are recorded in ADR 0008.

## 3. Product principles

| Principle | Consequence |
|---|---|
| Zero-config first run | Installed layouts are detected and paired automatically; default hotkeys work immediately; a one-time tooltip lists them. |
| Never corrupt text | Fixers are pure functions that return their input when unsure; every change is a reversible record; detection is confidence-gated. |
| Fully offline | The code base contains no network code, enforced by import contracts and tests. Updates arrive through package managers. |
| Lightweight | Event-driven, no polling. Targets: idle CPU near zero, under 80 MB RAM, under 60 MB download, start-up under 1.5 s. |
| Bilingual UI | The interface follows the OS language: Arabic with right-to-left layout on Arabic systems, English otherwise. |
| Accessible | Every action is reachable by keyboard; every control carries an accessible name in both languages; verified with NVDA and Orca. |
| Distribution | Portable executable, installer, Microsoft Store (MSIX, ADR 0025), winget and Scoop on Windows; AppImage, pipx and Flathub on Linux. |
| Signed binaries | The Microsoft Store build is signed by Microsoft. Signing the GitHub installer, for example through the SignPath Foundation programme for open-source projects, is optional and may come later. |

## 4. Architecture

### 4.1 Layers

```
sahh.cli / sahh.ui            entry points and presentation
sahh.bootstrap                composition root: discovers plugins, selects adapters
sahh.fixers.*                 fixer plugins (code)
sahh.packs                    built-in language packs (data only)
sahh.adapters.*               platform adapters (Windows, X11, Wayland, test doubles)
sahh.core                     models, protocols, registries, services; no OS, UI or language data
```

Dependencies point inwards. `sahh.core` imports nothing from the outer layers; fixers import
only the core. The rules are enforced by import-linter contracts.

### 4.2 Extension points

1. **Fixer plugins** (entry point group `sahh.fixers`): a factory that declares the pack
   capabilities it requires and creates a fixer for a given language pack.
2. **Language packs** (entry point group `sahh.language_packs`, plus a user folder): TOML data
   describing scripts, languages, layouts and detection hints. Adding a language requires data
   files and tests only.

The fixer registry combines every factory with every pack whose capabilities satisfy it.

### 4.3 Core contracts

- `Fixer`: `fixer_id`, `detect(text) -> Detection`, `fix(text) -> str`. Fixers are pure, total
  and deterministic.
- `FixerFactory`: `fixer_id`, `required_capabilities`, `create(pack) -> Fixer`.
- `Detection`: confidence in `[0, 1]` and a human-readable reason.
- `Script`, `LanguagePack`: immutable models populated from pack data.
- Ports for the desktop layers: `ClipboardBackend`, `ClipboardWatcher`, `HotkeyBackend`,
  `InputInjector`, `FocusTracker`, `Notifier`, `RepairPrompt`, `LayoutProvider`.

### 4.4 Platform notes

- **Windows:** all features available. Paste into elevated windows is blocked by UIPI.
- **X11:** all features available.
- **Wayland:** applications cannot grab global hotkeys or watch the clipboard in the
  background on every compositor. v1 exposes CLI commands for desktop shortcuts and uses
  `wl-paste --watch` where the data-control protocol exists. The GlobalShortcuts portal is a
  v2 target.

### 4.5 Technology

Python 3.11+, managed with uv. Qt 6 through PySide6 for the user interface. Reused library:
python-bidi (UAX #9). Shaping data is generated from the Unicode Character Database
(ADR 0014). Packaging: PyInstaller with Inno Setup on Windows, AppImage and pipx on Linux.

## 5. Testing strategy

1. **Unit tests** for every algorithm, using synthetic packs so core tests contain no language
   data.
2. **Contract tests** run every fixer factory against every compatible pack: totality,
   determinism, confidence range, no false positives on clean samples.
3. **Property tests** (Hypothesis): `repair(bake(s)) == s` with the shaping pipeline as the
   oracle; layout swaps invert each other; undo restores the original.
4. **Fixture tests** on real PDF extraction output with expected results. Known limitations
   are recorded as strict expected failures.
5. **Architecture tests:** import contracts, no network modules, no language literals or
   non-ASCII text in the core and fixers.
6. **Integration smoke tests** under Xvfb and on a Windows runner, kept few.
7. **Manual release checklist:** common applications, GNOME and KDE on Wayland, X11, NVDA and
   Orca, Arabic UI.

Coverage of `sahh.core` must stay at or above 90 percent.

## 6. Delivery plan

Four weeks, about fourteen hours per week.

| Week | Goal | Exit criteria |
|---|---|---|
| 1 | Pure core and first fixer | Architecture guard tests; fixer protocol, registry and language-pack loader; Arabic pack as data; baked-text repair with property and fixture tests; `sahh repair` CLI; architecture documentation |
| 2 | Remaining fixers and core services | Layout data and `layout_swap`; `preshape` with both output modes; history and undo services; confidence policy service; Windows clipboard, hotkey and input adapters |
| 3 | Desktop shell | Tray, Ask-first prompt, history menu, settings, input box, Arabic and English UI on Windows |
| 4 | Linux and release | X11 adapters, Wayland CLI flow, PyInstaller and AppImage builds, signing pipeline, package manifests, accessibility pass, release candidate |

Cut order when behind schedule: wrap width, excluded-apps UI, Wayland helper, installer.

## 7. Language packs

Packs live under a root containing `scripts/` and `languages/`:

- `scripts/<iso15924>.toml`: Unicode ranges, direction, presentation-form ranges, mirrored
  pairs. Shared by every language written in the script.
- `languages/<bcp47>/pack.toml`: names, script reference, capabilities.

Packs are validated on load; an invalid pack is skipped with a logged reason. The built-in
packs are published through the same entry point group as third-party packs. Directories
given explicitly, such as the user folder, are read last and override packs with the same
identifier. The procedure
for contributors is described in [`adding-a-language.md`](adding-a-language.md).

Planned order: Persian (`fa`), then Urdu (`ur`), one release at a time.
