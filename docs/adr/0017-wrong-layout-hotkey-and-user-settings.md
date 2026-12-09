# 0017. Wrong-layout global hotkey, target selection and TOML user settings

Status: Accepted

## Context

Section 2.3 of `docs/design.md` specifies converting selected text typed with the wrong keyboard
layout active via a global hotkey, reversible by pressing the same hotkey again while the output
remains selected (section 2.2). Implementing the desktop flow requires three lasting decisions not
yet fixed by earlier ADRs:

1. Which physical key combination is bound by default, how it is named across layouts and what
   application shortcuts it collides with.
2. How the source and target layouts are chosen when two or more pack-backed layouts are installed
   in the operating system.
3. Where and in what format user configuration—starting with the customisable hotkey—is persisted.

## Decision

### 1. Default hotkey and VS Code clash

- **Default binding.** The default wrong-layout shortcut is `Ctrl+Backquote`: `Ctrl` together with
  physical key `E00` (left of `1`, above `Tab`; `VK_OEM_3` / `0xC0` on Windows). That key produces
  `` ` `` on the US English layout and `ذ` on Arabic (101).
- **Representation and display.** `sahh.core.hotkey.Hotkey` accepts `Backquote` (named after the
  W3C UI Events `KeyboardEvent.code` identifier) alongside `A`–`Z`, `0`–`9` and `F1`–`F24`. Because
  Win32 `RegisterHotKey` binds physical virtual-key codes, `Ctrl+Backquote` fires regardless of
  which keyboard layout is active. In the tray menu, `E00` is formatted with the base-level
  character from the user's Arabic layout pack so the default reads `Ctrl+ذ`.
- **Known clash with VS Code.** VS Code binds `Ctrl+\`` to *View: Toggle Terminal*. A registered
  Win32 global hotkey intercepts `Ctrl+\`` system-wide while `sahh-tray` is running, so VS Code
  does not receive it; conversely, if another process already holds `Ctrl+Backquote` globally,
  Windows rejects `RegisterHotKey`. Users who use `Ctrl+\`` in VS Code or hit a conflict can
  rebind the shortcut from *Change hotkey…* in the tray menu. When registration fails, Sahh logs
  the error, keeps the previous working hotkey if one is active, and shows a tray message asking
  the user to choose another combination.

### 2. Installed layouts, source detection and target selection

- **Pack-driven layout matching.** Layout TOML files may declare an optional 8-hex-digit
  `windows_klid` (`"00000401"` for `ar-101`, `"00000409"` for `us`). A `LayoutProvider` port reads
  installed layouts (`GetKeyboardLayoutList`) and the foreground window's active layout. Only
  installed layouts that match a loaded layout pack are usable; installed layouts without a pack
  are logged at `INFO`. When fewer than two usable layouts are installed, pressing the hotkey logs
  the condition and shows a tray notification instead of failing.
- **Undo and source detection.** Pressing the hotkey snapshots the previous clipboard text and
  reads `GetClipboardSequenceNumber` without opening the clipboard, sends `Ctrl+C`, waits up to one
  second for the sequence number to advance before reading the copied text (retrying transient held
  clipboards during copy and restore, and logging the owning PID and window handle via
  `GetOpenClipboardWindow` and `GetWindowThreadProcessId` at `WARNING` if the lock persists past the
  timeout), and restores the previous clipboard (tagged as Sahh's own write) at the end of the
  operation. If the copied selection matches a recorded `layout_swap` output in `FixHistory`,
  `UndoService.revert` restores the exact original text immediately. Otherwise, the source layout
  is the usable layout whose key outputs cover the most non-whitespace characters of the selection,
  using the foreground window's active layout to break ties. Selections that are empty, ambiguous
  without an active-layout tie-breaker, or unchanged after conversion leave the text untouched and
  log at `INFO`.
- **Target selection.** With two usable layouts, Sahh converts directly to the other layout. With
  three or more usable layouts, Sahh captures the foreground window handle via `FocusTracker`
  after copying the selection and opens a small keyboard- and mouse-accessible popup list near the
  cursor (`TargetLayoutPicker`) showing the other usable layouts with the most recently chosen
  target first. Choosing an entry restores focus to the remembered foreground window, pastes the
  converted text and records the fix in `FixHistory`; `Esc` or clicking outside cancels without
  pasting.

### 3. Settings format and location

- **TOML in `AppConfigLocation`.** User settings live behind a `SettingsStore` port in `sahh.core`
  with a `TomlSettingsStore` file adapter in `sahh.adapters.settings` writing `settings.toml`
  (`schema_version = 1`, `layout_swap_hotkey = "Ctrl+Backquote"`) inside the per-user configuration
  directory (`QStandardPaths.AppConfigLocation`, e.g. `%APPDATA%\Sahh\settings.toml` on Windows
  and `~/.config/Sahh/settings.toml` on Linux).
- **Resilience and live reload.** TOML matches the pack schema convention and parses with Python's
  standard-library `tomllib`; updates write to a sibling temporary file and atomically replace the
  target. Missing or invalid settings files log a warning and fall back to defaults. Saving a new
  hotkey registers the new binding before releasing the old one so changes take effect without
  restarting and failed registrations never drop an already-working hotkey.

## Consequences

- `Ctrl+\`` in VS Code is intercepted until the user rebinds either Sahh's hotkey or VS Code's
  terminal shortcut; the in-app recorder makes rebinding immediate.
- Adding a third layout pack (such as Persian, Urdu or Arabic 102) with its `windows_klid` enables
  three-way switching automatically with no changes to adapter or core logic.
- All orchestration lives in Qt-free `sahh.core` services tested with doubles; `ctypes` remains
  confined to `sahh.adapters.windows`.
