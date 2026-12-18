# Architecture

This document describes the code as it stands and how to extend it. The product scope and the
planned layers are in [`design.md`](design.md); decisions are recorded in [`adr/`](adr/).

## Layers

```
sahh.cli / sahh.ui  command-line and system-tray user interfaces
sahh.bootstrap      composition root: discovers language packs and fixer plugins
sahh.version        installed package version lookup shared by the interfaces
sahh.adapters.*     operating-system adapters behind ports defined in sahh.core
sahh.fixers.*       fixer plugins (code, no language data)
sahh.packs          built-in language packs (TOML data only)
sahh.core           models, protocols, registries, policy, history and undo
```

Dependencies point inwards:

- `sahh.core` imports none of the other layers and has no OS, UI or network code.
- `sahh.fixers` imports only `sahh.core` and third-party libraries. Plugins do not import each
  other; shared helpers live in `sahh.fixers.common`.
- `sahh.adapters` imports only `sahh.core`. Only adapters may use `ctypes`.
- `sahh.cli` and `sahh.ui` reach plugins, packs and adapters only through `sahh.bootstrap`, and
  do not import each other.
- `sahh.ui.presenters` holds plain-Python presenters and view models and imports no Qt or view
  modules (ADR 0016).
- No module imports a network library, including `PySide6.QtNetwork`.

import-linter enforces these rules (`uv run lint-imports`, configured in `pyproject.toml`).
The tests in `tests/architecture/` add the rules that import contracts cannot express:
`sahh.core`, `sahh.fixers`, `sahh.adapters` and `sahh.cli` contain only ASCII source and never
name a language pack, so that language data stays in packs.

## Core

| Module | Responsibility |
|---|---|
| `detection` | `Detection`: a confidence in `[0, 1]` and a human-readable reason |
| `script` | `Script`: letter and presentation-form ranges, direction and mirrored pairs |
| `language_pack` | `LanguagePack`: identifier, names, script, capabilities and swap layouts |
| `layout` | `KeyboardLayout` and `KeyStroke`: what each ISO/IEC 9995-1 key types per level |
| `pack_loader` | Strict TOML loading of scripts, layouts and packs; raises `PackValidationError` |
| `pack_registry` | Discovers pack roots from entry points and directories; skips invalid data |
| `fixer` | `Fixer` and `FixerFactory` protocols |
| `fixer_registry` | Discovers fixer factories from entry points and creates fixers for packs |
| `policy` | `apply_if_confident`, the gate in front of every fix, and `ConfidencePolicy`, which maps a clipboard mode and a confidence to ignore, ask or fix |
| `history` | `FixHistory`, `RecordedFix` and `FixTarget`: the last 20 fixes, their timestamps and whether each went to the clipboard or was pasted in place, in memory only (ADR 0006, ADR 0021) |
| `undo` | `UndoService`: restores the original of a clipboard fix still in place, or copies the original or fixed text of any recorded fix |
| `hotkey` | `Hotkey` and `Modifier`: platform-neutral global hotkeys parsed from text such as `Ctrl+Alt+F` or `Ctrl+Backquote`, with layout-aware display formatting |
| `settings` | `AppSettings`: user preferences such as the wrong-layout global hotkey (ADR 0017), the layout switch after conversion (ADR 0018), and the clipboard mode, thresholds and repair hotkey (ADR 0021), and the input box hotkey and mode (ADR 0024) |
| `hotkey_manager` | `LayoutHotkeyController`: loads, registers and live-rebinds the global wrong-layout hotkey without restarting |
| `clipboard_hotkey` | `ClipboardRepairHotkeyController`: the same for the clipboard repair hotkey, on its own setting |
| `input_box_hotkey` | `InputBoxHotkeyController`: the same for the input box hotkey, on its own setting |
| `input_box` | `InputBoxService`: Qt-free input box flow; captures the focused window, shapes the submitted text in the configured mode, pastes it through a clipboard snapshot with clipboard repair suspended, and leaves the text on the clipboard when focus or paste fails (ADR 0024) |
| `clipboard_repair` | `ClipboardRepairService`: Qt-free clipboard repair; ignores Sahh's own writes, offers (Ask first) or applies (Auto-fix) the fix by the settings' policy, offers undo, and runs the manual fix in any mode (ADR 0021) |
| `clipboard_snapshot` | `ClipboardSnapshot` and `ClipboardEntry`: every clipboard format as `(format id, format name, bytes)`, with no platform types (ADR 0020) |
| `layout_fix` | `LayoutFixService`: Qt-free wrong-layout conversion flow (waiting for the hotkey's keys to be released, saving the whole clipboard, copy, undo, source detection with active-layout tie-breaker, target selection, conversion, paste, restoring the clipboard and switching the layout; ADR 0018, ADR 0020) |
| `ports` | `ClipboardBackend`, `ClipboardWatcher`, `RepairPrompt` and its `RepairNotice`, `HotkeyBackend`, `InputInjector`, `KeyStateReader`, `LayoutProvider`, `LayoutSwitcher`, `FocusTracker`, `TargetLayoutPicker`, `InputBox`, `Notifier` and `SettingsStore`, implemented by adapters and UI views |

Registries never fail on a broken plugin or pack. They log a warning and record a `Rejection`,
so one bad installation cannot disable the others.

## Adding a fixer

A fixer repairs one kind of defect. It is pure, total and deterministic: `fix` never raises
and returns its input unchanged when there is no evidence of the defect.

1. Create a package under `src/sahh/fixers/<fixer_id>/`, or in a separate distribution.
2. Implement the `Fixer` protocol: `fixer_id`, `detect(text) -> Detection` and
   `fix(text) -> str`. Read every script- or language-specific value from the `LanguagePack`
   passed to the factory, never from constants in the code.
3. Implement the `FixerFactory` protocol: `fixer_id`, `required_capabilities` and
   `create(pack) -> Fixer`. A factory is offered only packs that declare all of its required
   capabilities.
4. Register the factory class in `pyproject.toml`:

   ```toml
   [project.entry-points."sahh.fixers"]
   my_fixer = "sahh.fixers.my_fixer:MyFixerFactory"
   ```

5. Write tests first, under `tests/fixers/`: unit tests for each step, Hypothesis properties
   where an inverse exists (for example `fix(break(text)) == text`), totality on arbitrary
   strings, and fixtures of real inputs with expected outputs.
6. Add the capability to the packs that supply the data the fixer needs.

`sahh.fixers.baked_repair` is the reference implementation. ADR 0008 explains its pipeline. It
reads the order of a line through the `OrderDetector` protocol, with two strategies: joining forms
(`JoiningFormOrder`) for lines with presentation forms, and a character n-gram model
(`NgramOrder`, ADR 0015) for lines of base letters when the pack has the `letter_order`
capability. The second acts only at a calibrated probability of 0.999, when the positional cues
agree and the repair lays out as the line again, as measured on clean text in
[`benchmarks/plain-order-repair.md`](benchmarks/plain-order-repair.md).

| Fixer | Purpose | Runs on |
|---|---|---|
| `baked_repair` | Converts presentation forms back to logical letters and restores logical order | Clipboard detection and its hotkey |
| `layout_swap` | Converts text typed on the wrong one of a pack's two keyboard layouts | Its hotkey only |
| `preshape` | Produces presentation forms for applications without shaping, in either output mode | Its hotkey only |

`layout_swap` and `preshape` report high confidence on any clean Arabic text, because their
detection measures what they would change rather than whether a change is wanted. The
clipboard watcher therefore offers only `baked_repair`; the other two run when the user presses
their hotkey, as `design.md` describes.

## Adapters

Each adapter implements a port from `sahh.core.ports` against an operating-system API. The
adapter takes that API as an injected protocol, so its logic runs on any platform in tests with
a fake. The ctypes bindings that implement the protocols are the only platform-specific code and
are imported only on that platform (ADR 0010).

| Module | Responsibility |
|---|---|
| `settings` | `TomlSettingsStore`: atomic TOML persistence of `AppSettings` with default fallback on missing or invalid files |
| `windows.clipboard` | `WindowsClipboard`: Unicode text and full-clipboard `snapshot` / `restore` of every HGLOBAL-backed format (registered formats by name, bounded to 64 MiB, ADR 0020) with retries while another process holds the clipboard, `GetClipboardSequenceNumber` change tracking, held-clipboard owner PID reporting (`GetOpenClipboardWindow` / `GetWindowThreadProcessId`), a private format that marks Sahh's own writes, and the registered formats that keep those writes out of clipboard history and the cloud clipboard |
| `windows.clipboard_watcher` | `WindowsClipboardWatcher`: `AddClipboardFormatListener` on a message-only window; `WM_CLIPBOARDUPDATE` arrives through the native event filter; content marked `Clipboard Viewer Ignore` or `ExcludeClipboardContentFromMonitorProcessing` is not reported (ADR 0021) |
| `windows.clipboard_formats` | Which Windows clipboard formats a snapshot can carry (GDI handles, synthesized, private and OLE bookkeeping formats are skipped) and how to name them in logs |
| `windows.hotkey` | `WindowsHotkeyBackend`: registers global hotkeys (including `Backquote` as `VK_OEM_3`) and dispatches their messages |
| `windows.input` | `WindowsInputInjector`: sends Ctrl+C and Ctrl+V after releasing held modifiers; `WindowsKeyStateReader`: reports which keys of a hotkey are still held (`GetAsyncKeyState`) |
| `windows.layout` | `WindowsLayoutProvider`: resolves installed and foreground `HKL` handles from `GetKeyboardLayoutList` and `GetKeyboardLayout` to 8-hex-digit KLIDs; `WindowsLayoutSwitcher`: posts `WM_INPUTLANGCHANGEREQUEST` with an installed `HKL` to the foreground window |
| `windows.focus` | `WindowsFocusTracker`: captures and restores the foreground window handle around transient popups |
| `windows.waiting` | `SentMessagePumpingSleeper`: waits on the Qt thread while still answering messages sent by other threads, such as `WM_DESTROYCLIPBOARD` to Sahh's clipboard window (ADR 0019) |
| `windows.startup` | `WindowsStartupRegistry` over the per-user `Run` value `Sahh`, `PackagedStartupRegistry` over the package's `StartupTask`, and `select_startup`, which picks one by package identity (ADR 0023, ADR 0025) |
| `windows.package` | `has_package_identity`: whether the process was started from the MSIX package |
| `windows.native` | ctypes and `winreg` bindings of user32, kernel32 (including `GetCurrentPackageFullName`), the per-user `Run` key and keyboard-layout registry entries, the PyWinRT `StartupTask` binding, plus `WM_HOTKEY` and `WM_CLIPBOARDUPDATE` `MSG` decoding, imported only on Windows |

`Win32InputApi.send_key_events` compares the event count returned by `SendInput` against the
requested count and raises `InputInjectionError` whenever fewer events are inserted, such as under
UIPI, a secure desktop or a non-interactive session. Because Windows leaves `GetLastError` unset
when UIPI blocks input, failure detection relies on the inserted count rather than the error code,
attaching the Win32 error code only when `GetLastError` is non-zero. `WindowsInputInjector` lets
`InputInjectionError` propagate to callers of `copy` and `paste` so blocked shortcuts never fail
silently.

## Desktop shell

`sahh.ui` implements the `sahh-tray` GUI entry point over Qt 6 (`PySide6-Essentials`) using
Model-View-Presenter (ADR 0002, ADR 0016):

| Module | Responsibility |
|---|---|
| `presenters.tray` | Qt-free `TrayPresenter`, `TrayViewModel` and `ThemeSource` / `TrayView` protocols; maps light and dark themes to black and white tray icons, formats the active hotkey and runs Fix clipboard |
| `presenters.history` | Qt-free `HistoryMenuPresenter` and view models formatting the last 20 fixes and invoking `UndoService` on demand; *Restore original* only for clipboard fixes |
| `presenters.repair_prompt` | Qt-free `RepairPromptPresenter` implementing `RepairPrompt`: Fix and Ignore offers, Undo notices, expiry without side effects |
| `presenters.about` | Qt-free `AboutPresenter` and `BugReportPresenter`: the version, and the releases and bug form addresses handed to a `UrlOpener` |
| `presenters.general_settings` | Qt-free `GeneralSectionPresenter` saving Start with Windows immediately and applying it |
| `presenters.clipboard_settings` | Qt-free `ClipboardRepairSectionPresenter` saving the clipboard mode, thresholds in percent and hotkey immediately |
| `presenters.settings` | Qt-free `SettingsWindowPresenter` and `WrongLayoutSectionPresenter` applying settings immediately through `SettingsStore` |
| `presenters.input_box` | Qt-free `InputBoxPresenter` implementing `InputBox`: open, submit with Enter, cancel with Esc |
| `presenters.input_box_settings` | Qt-free `InputBoxSectionPresenter` saving the input box hotkey and mode immediately |
| `presenters.hotkey_recorder` | Qt-free `HotkeyRecorderPresenter` and view model validating captured key combinations |
| `presenters.target_picker` | Qt-free `TargetPickerPresenter` and view model for multi-layout target selection |
| `qt` | `QtThemeSource` over `QStyleHints.colorScheme`, `QtNativeHotkeyFilter` forwarding native `MSG` addresses to the adapter callback, and `QtTrayView` over `QSystemTrayIcon` and `QMenu` (including the on-demand `Recent fixes` submenu) |
| `hotkey_recorder` | Reusable `QtHotkeyRecorderWidget` reading physical virtual keys across layouts |
| `settings_window` | Single-instance `QtSettingsWindow` and `QtWrongLayoutSection` structured as independent sections |
| `clipboard_settings_section` | `QtClipboardRepairSection`: mode, Ask first and Auto-fix thresholds, and the Fix clipboard hotkey |
| `input_box` | `QtInputBox`: frameless, always-on-top box near the cursor; Shift+Enter adds a line break |
| `input_box_settings_section` | `QtInputBoxSection`: the input box hotkey and mode |
| `general_settings_section` | `QtGeneralSection`: Start Sahh with Windows, applied through `StartupService` |
| `about_window` | `QtAboutWindow`: version, Check for updates and Close |
| `url_opener` | `QtUrlOpener` over `QDesktopServices.openUrl`; the only way Sahh reaches a web address |
| `repair_prompt` | `QtRepairPrompt`: frameless, focus-free prompt beside the tray icon with an expiry timer |
| `target_popup` | `QtTargetPopup` and `QtTargetLayoutPicker` popup list near the cursor for 3+ usable layouts |
| `icons` | Resolves `sahh.ico`, `tray-black.ico` and `tray-white.ico` from wheel assets or the repository checkout |
| `single_instance` | `SingleInstanceGuard` over `QLockFile` (`staleLockTime` 0, per-user path) so duplicate launches exit quietly without network sockets |
| `logging_setup` | Rotating file logger and `sys.excepthook` capture configured by `main()` |
| `app` | `sahh-tray` entry point: configures logging, acquires the instance lock, checks tray availability, wires desktop services through `sahh.bootstrap` and runs the Qt event loop |

`sahh-tray` writes rotating logs and unhandled exceptions to `sahh-tray.log` under the per-user
application data directory (`QStandardPaths.AppLocalDataLocation`, e.g.
`%LOCALAPPDATA%\Sahh\sahh-tray.log` on Windows and `~/.local/share/Sahh/sahh-tray.log` on Linux),
and stores user preferences in `settings.toml` under the per-user configuration directory
(`QStandardPaths.AppConfigLocation`, e.g. `%LOCALAPPDATA%\Sahh\settings.toml` on Windows, where Qt
puts both locations under Local, and `~/.config/Sahh/settings.toml` on Linux, ADR 0017). The
Microsoft Store package sees the same paths, but Windows keeps the files it creates under
`%LOCALAPPDATA%\Packages\Shishtawy.Sahh_he0xfcvnwrxk6\LocalCache\Local\Sahh` (ADR 0025).

## Packaging and release

The Windows build is described in [ADR 0022](adr/0022-windows-release-packaging.md) and its
installer in [ADR 0023](adr/0023-installer-startup-and-links-without-network-code.md), the
Microsoft Store package in [ADR 0025](adr/0025-microsoft-store-msix-package.md), and the files
left out of the build and the update channel of each copy in
[ADR 0026](adr/0026-lighter-build-and-store-update-channel.md).

| Path | Responsibility |
|---|---|
| `release/windows/sahh.spec` | PyInstaller spec: one folder holding the windowed `sahh-tray` and the console `sahh`, with the distribution metadata, the language packs and the icons, and without the Qt files a Widgets application never loads |
| `release/windows/entry_tray.py`, `entry_cli.py` | Entry scripts that call `sahh.ui.app.main` and `sahh.cli.main.main` |
| `release/windows/sahh.iss` | Inno Setup script: per-user installer, Start menu shortcut, Apps entry, stop of a running Sahh, removal of the startup entry |
| `release/windows/smoke-test-installer.ps1` | Silent install and uninstall checks run by the release workflow |
| `release/windows/msix/AppxManifest.xml` | Manifest template of the Store package: reserved identity, full-trust desktop application, startup task |
| `release/windows/msix/Assets` | Package logos in scale and target-size variants, generated by `python -m tools.brand.msix` |
| `release/windows/smoke-test-msix.ps1` | Registers the package layout in developer mode, starts it with identity and removes it |
| `release/windows/release-notes.md` | Notes attached to the draft release: install, SmartScreen and checksum verification |
| `tools/release` | Version single source (`pyproject.toml`), tag check, installer, file and package version names, the Store package layout, the sources of its resource index and its family name, and `SHA256SUMS.txt`, run as `python -m tools.release` |
| `tests/release` | Unit tests for the helpers, the workflow, the installer script and the issue forms, and the frozen-build tests that run when `SAHH_FROZEN_DIST` names a built folder |
| `.github/workflows/release.yml` | Runs on a pushed `v*` tag: the gate, the build, the installer, the silent install and uninstall, a draft release, and the Store MSIX packed, registered, removed and uploaded as a workflow artifact; the run summary reports the sizes |
| `.github/ISSUE_TEMPLATE` | Bug and feature issue forms; blank issues are off |

`sahh fixers list` prints every discovered fixer with its compatible packs, so a frozen build can
be checked against the entry points without importing Python.

## Publishing to the Microsoft Store

The release workflow uploads the unsigned `Sahh-<version>.msix` as a workflow artifact; the owner
submits it in Partner Center, and the Store signs it. The steps, from downloading the artifact to
submitting, are in [`store/publishing.md`](store/publishing.md); the listing text is in
[`store/listing.md`](store/listing.md) and the privacy policy in
[`PRIVACY.md`](../PRIVACY.md).

## Adding a language pack

[`adding-a-language.md`](adding-a-language.md) is the step-by-step guide, including keyboard
layouts. In short, a language pack is data only. A pack root holds scripts, layouts and
languages:

```
my-packs/
  scripts/
    arab.toml
  shaping/
    arab.toml
  layouts/
    fa.toml
  languages/
    fa/
      pack.toml
      letter-order.toml
```

A script file describes a writing system shared by several languages:

```toml
schema_version = 1
id = "Arab"                       # ISO 15924 code
direction = "rtl"                 # "rtl" or "ltr"
letter_ranges = ["0600-06FF"]     # hexadecimal, inclusive
presentation_form_ranges = ["FB50-FDFF", "FE70-FEFF"]
word_ligature_ranges = ["FDF0-FDFB"]  # whole-word forms also typed on purpose; may be empty
mirrored_pairs = [["(", ")"]]
```

A shaping file gives a script's joining data, generated from the Unicode Character Database by
`tools/unicode/build_shaping_data.py` and attached to the script with the same `script` id. It
lists joining types as ranges per type, and the four contextual presentation forms of each
letter and lam-alef ligature:

```toml
schema_version = 1
script = "Arab"
unicode_version = "17.0.0"

[joining_types]
D = ["0628-0628"]                 # R, D, C, T or U; unlisted characters take the UCD default

[forms]
0628 = ["FE8F", "FE90", "FE91", "FE92"]   # isolated, final, initial, medial; "" if none

[ligatures]
"0644 0627" = ["FEFB", "FEFC", "", ""]
```

A language file names its script and the capabilities its data supports:

```toml
schema_version = 1
id = "fa"                         # BCP 47 language tag
script = "Arab"                   # a script id from any pack root
capabilities = ["baked_repair"]

[names]
en = "Persian"
fa = "فارسی"
```

Unknown or missing keys, wrong types and malformed ranges reject the file with a message that
names it. A language may use a script defined in another root, including the built-in one.

To ship a pack:

- **Built in:** add the files under `src/sahh/packs/` and tests under `tests/packs/`.
- **As a distribution:** publish a package containing a `scripts/` or `languages/` directory and
  register it under the `sahh.language_packs` entry point group.
- **Locally:** keep the files in a directory and pass it with `--packs-dir`. Later sources
  override earlier ones, with a warning, when identifiers collide.

Check a pack directory with `sahh packs validate DIR`. It exits with status 1 when DIR is not a
directory, holds no pack data, or contains a file that fails to load, and prints each problem.

Capabilities used by the built-in fixers:

| Capability | Meaning |
|---|---|
| `baked_repair` | The script data supports repair of baked text. |
| `layout_swap` | The pack names two layouts in a `[layout_swap]` table; the two must appear together. |
| `preshape` | The script has shaping data in `shaping/`, generated from the UCD. |
| `letter_order` | The language has a `letter-order.toml` beside its `pack.toml`; the two must appear together. |
