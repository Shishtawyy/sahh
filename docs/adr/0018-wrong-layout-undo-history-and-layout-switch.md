# 0018. Wrong-layout fix: undo, clipboard history, layout switch and key release

Status: Accepted

## Context

Manual testing of the wrong-layout hotkey (ADR 0017) on Windows 11 showed four problems.

1. **Undo by a second press failed.** Notepad, like most editors, collapses the selection to a
   caret after a paste. The second press therefore copied nothing, waited out the copy timeout
   and logged "no text selected"; the revert worked only after the user selected the text again.
   Design section 2.2 makes every change reversible.
2. **Clipboard history collected every intermediate value.** Win+V history held the mistyped
   selection, the converted text and the restored previous content.
3. **The keyboard layout stayed wrong.** After a conversion the user kept typing in the layout
   that produced the mistake.
4. **The first press was sometimes lost.** The hotkey fires on key-down. The synthetic Ctrl+C was
   sent while the user still held Ctrl and the Backquote key, and the target window sometimes
   never copied, so the first press did nothing and the second converted.

## Decision

### 1. Leave the caret after the pasted text; undo with Ctrl+Z

- **Decision.** After a conversion or a revert the caret stays after the pasted text with
  nothing selected, as a paste leaves it. To undo, the user presses Ctrl+Z in the application,
  which undoes the paste in Notepad, Word, browsers and most editors. Pressing the hotkey on
  output the user selects again still reverts a recorded fix.
- **Tried first: selecting the pasted text again.** The service pressed Shift with an arrow key
  once per caret stop of the pasted text and checked the result with a copy, so a second press
  of the hotkey found the output selected. It worked, but left the output selected, so the next
  key the user typed replaced the converted text. Type, convert and keep typing is the normal
  flow, so the reselection was removed.
- **Why reselection is also fragile.** Arrow keys do not move in one logical direction. In a
  right-to-left paragraph Chromium, Word and Win32 edit controls swap them, and the direction
  of the paragraph cannot be read from outside the control. Editors also differ in caret stops:
  RichEdit (Windows 11 Notepad) and Word stop at each Arabic haraka, while Chromium and Win32
  `EDIT` step by grapheme cluster. Selecting reliably needed a verification copy per direction
  and per stepping model.
- **Alternatives rejected.** Keeping the selection and deselecting on the next key needs a
  keyboard hook, and the design excludes live keystroke interception. Remembering the last fix and selecting it
  again on the next press, when nothing is selected, keeps every fragility above and still
  guesses where the caret is. `EM_SETSEL` and UI Automation reach only some applications.
- **Limit.** Sahh cannot observe Ctrl+Z, so the keyboard layout is not switched back after it
  (section 3).

### 2. Keep Sahh's own writes out of clipboard history and the cloud clipboard

- **Formats.** Every `WindowsClipboard.write_text` also places the registered formats
  `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory` and
  `CanUploadToCloudClipboard`, each with a serialized DWORD of zero. Microsoft's *Clipboard
  Formats* documentation defines the first as excluding the content whatever its data, and zero
  in the other two as forbidding history and upload. A format that cannot be registered or set
  is logged; the text is still written, since failing the write would misreport what the
  clipboard holds.
- **History API research.** `Windows.ApplicationModel.DataTransfer.Clipboard.GetHistoryItemsAsync`
  and `DeleteItemFromHistory` (Windows 10 1809) were evaluated on Windows 11 through PyWinRT
  (`winrt-Windows.ApplicationModel.DataTransfer`). Calling them from an unpackaged Python process
  needs no package identity when no other application holds foreground focus, but Microsoft's
  clipboard history broker restricts `GetHistoryItemsAsync` to the foreground application and
  returns `AccessDenied` to background processes while another window is focused. Because
  `sahh-tray` runs in the background while the target editor holds focus, and stealing focus to
  prune history would disturb the active window, the PyWinRT binary dependency is not adopted.
- **Known limitation.** Entries written by the target application cannot be tagged: the copy of
  the mistyped selection stays in Win+V history when clipboard history is turned on.

### 3. Switch the layout of the foreground window after a conversion

- After a conversion, `LayoutFixService` asks a `LayoutSwitcher` port to activate the target
  layout and remembers the source layout for that output; after a revert it activates that
  recorded source layout, falling back to source detection when the history entry was not recorded
  by `LayoutFixService`. No switch is requested when no unambiguous layout is known.
- `WindowsLayoutSwitcher` finds the installed `HKL` whose KLID matches and posts
  `WM_INPUTLANGCHANGEREQUEST` with it in `lParam` to the focused control on the foreground
  window's thread (`GetGUIThreadInfo`, falling back to `GetForegroundWindow`), rejecting a null
  window handle (`0`) so `PostMessageW` never posts a thread message to Sahh itself. A layout
  added under several languages has one `HKL` per language; the one whose language word equals the
  KLID's own language is preferred, then the first match. Only layouts in the user's language list
  can be requested.
- `PostMessageW` only reports whether the message was queued. The window's thread may ignore
  the request without any notice, so Sahh cannot confirm the switch. A layout that is not
  installed, a missing foreground window or a failed post is logged at `INFO`, and the
  conversion stands.
- The setting `switch_layout_after_conversion` in `AppSettings`, on by default, is stored in
  `settings.toml`. It is optional within schema version 1, so files written before it load
  with the default; a value that is not a boolean falls back to the default for this key alone
  and keeps the stored hotkey. There is no tray control yet; the file can be edited. Saving a new
  hotkey keeps the other settings.

### 4. Wait for the hotkey's keys to be released before copying

- Before sending Ctrl+C, `LayoutFixService` polls a `KeyStateReader` port until none of the
  hotkey's modifiers or its key is held, for at most `KEY_RELEASE_TIMEOUT_SECONDS` (0.5 s), and
  then copies in any case. It polls every `KEY_RELEASE_POLL_SECONDS` (10 ms). The keys still
  down at that point are logged at `DEBUG`.
- `WindowsKeyStateReader` reads `GetAsyncKeyState` through the existing `InputApi.is_key_down`,
  checking both generic and left/right Ctrl, Alt and Shift codes and both Win keys.
- The injector still releases held modifiers before every shortcut, so a user who keeps holding
  the keys past the timeout still sends Ctrl+C rather than Ctrl+Alt+C.

## Consequences

- Typing continues right after a conversion without losing the converted text. Undo is
  Ctrl+Z in the application, or the hotkey on output the user selects again.
- Win+V history no longer shows the converted text pasted by Sahh or the restored clipboard; the
  target application's copies remain (section 2).
- The keyboard layout follows the text, so typing continues in the intended layout unless the
  user turns the setting off.
- A press made while the keys are held waits up to half a second longer before copying.
- All new behaviour lives in the Qt-free `LayoutFixService` behind ports tested with doubles;
  `ctypes` stays in `sahh.adapters.windows.native`.
