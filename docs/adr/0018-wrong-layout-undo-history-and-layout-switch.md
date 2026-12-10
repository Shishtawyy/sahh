# 0018. Wrong-layout fix: reselection, clipboard history, layout switch and key release

Status: Accepted

## Context

Manual testing of the wrong-layout hotkey (ADR 0017) on Windows 11 showed four problems.

1. **Undo by a second press failed.** Notepad, like most editors, collapses the selection to a
   caret after a paste. The second press therefore copied nothing, waited out the copy timeout
   and logged "no text selected"; the revert worked only after the user selected the text again.
   Design section 2.2 makes every change reversible by pressing the same hotkey again while the
   output is still present.
2. **Clipboard history collected every intermediate value.** Win+V history held the mistyped
   selection, the converted text and the restored previous content.
3. **The keyboard layout stayed wrong.** After a conversion the user kept typing in the layout
   that produced the mistake.
4. **The first press was sometimes lost.** The hotkey fires on key-down. The synthetic Ctrl+C was
   sent while the user still held Ctrl and the Backquote key, and the target window sometimes
   never copied, so the first press did nothing and the second converted.

## Decision

### 1. Select the pasted text again with Shift and arrow keys, checked by a copy

- **Approach.** After pasting a conversion or a revert, `LayoutFixService` presses Shift with an
  arrow key once per caret stop of the pasted text, then copies to check that exactly the pasted
  text is selected. Line breaks are compared without regard to CRLF, CR or LF, since editors copy
  them in their own convention.
- **Caret stops.** `sahh.core.caret.caret_steps` approximates extended grapheme clusters
  (UAX #29): CRLF is one stop (rule GB3), a surrogate pair is one code point and so one stop,
  combining and spacing marks, variation selectors and emoji modifiers add none (GB9, GB9a), ZWJ
  adds none and joins a following pictographic character (GB9, and GB11 simplified: the
  character before the ZWJ is not checked, and every symbol of category So or at U+1F000 and
  above counts as pictographic), regional indicators pair
  into one flag (GB12, GB13), and conjoining Hangul jamo join into syllables (GB6 to GB8). A ZWJ
  between letters, as in Persian, does not join them. Testing on Windows 11 shows that Chromium,
  Win32 `EDIT` and Qt move across Arabic harakat by extended grapheme cluster, whereas
  `RICHEDIT50W` (Windows 11 Notepad and WordPad) and Microsoft Word stop at each combining mark
  code point while still crossing CRLF and surrogate pairs in one press; `code_point_caret_steps`
  counts those code-point stops.
- **Direction research.** Arrow keys do not move in one fixed logical direction:
  - Chromium's `SelectionModifier` extends a selection logically, but relative to the direction
    of the enclosing block: in a right-to-left block Shift+Left moves forward (Chromium change
    "[Editing] Change left/right caret movement from visual to logical", bug 958831, and
    `SelectionEditor.cpp`, which notes that the selection "extends backward logically" in
    right-to-left blocks).
  - Word's default *logical* cursor movement and Win32 edit controls in right-to-left reading
    order swap the arrow keys in the same way; native Windows controls are reported to select
    logically (Mozilla bug 330175).
  - Firefox moves the caret visually but selects logically (`bidi.edit.caret_movement_style`
    2, "use visual selection except if we are selecting").

  The direction of the paragraph around the caret cannot be read from outside the control. The
  same Shift+Left therefore selects the pasted text in a left-to-right paragraph and the text
  after the caret in a right-to-left one, whatever the direction of the pasted text itself.
- **Choice.** Shift+Left is tried first, because a left-to-right paragraph is the default in
  Notepad, Word and most fields. When `code_point_caret_steps` exceeds `caret_steps` and the first
  copy matches the `caret_steps`-code-point tail of the pasted text, the selection is extended in
  the same direction by the remaining code-point difference and checked again, so marked Arabic
  is selected in both grapheme-stepping and code-point-stepping editors. When the check copies
  anything else, the extension is undone
  with the opposite arrow, pressed as many times as the copied text moved (accounting for
  code-point stepping when the copied slice carries marks) but never
  more than were pressed, and Shift+Right is tried. The bound matters in editors such as VS Code
  that copy more than the selection, for example the whole line. When the check copies nothing,
  nothing is undone: an empty copy most often means the keys did not select, but it can also
  mean the application did not answer the copy in time, and then the extension stays in place
  and Shift+Right extends from it. When neither direction selects the pasted text, Sahh logs it
  and design section 2.2 behaviour applies: the user selects the text to revert it. A failure
  to send the keys or to read the clipboard while selecting is logged as a warning; the
  conversion stands and the clipboard is still restored. When the failure comes from the check
  copy, the extension is not undone, since how far it reached is unknown, so text next to the
  pasted text can stay selected. If restoring the clipboard then fails as well, the press
  reports the error and the layout is not switched.
- **Alternatives rejected.** `EM_SETSEL` reaches only Win32 edit and RichEdit controls, not Word
  or browsers. UI Automation text ranges select in logical units in most applications, but need a
  COM binding and per-application character units, a larger dependency than the problem.
  Deleting with Backspace and retyping is direction-independent but cannot select.
- **Limits.** The check waits at most `DEFAULT_RESELECT_COPY_TIMEOUT_SECONDS` (0.5 s) per
  direction; an empty selection costs that wait. Text of more than `MAX_RESELECT_STEPS` (1000)
  caret stops is not selected again. Arrow keys are sent with `KEYEVENTF_EXTENDEDKEY`; without it
  Windows reads them as numeric-keypad keys, and with Num Lock on Shift with a keypad arrow moves
  without selecting. If the text after the caret happens to equal the pasted text in a
  right-to-left paragraph, the check cannot tell the two apart. An editor that copies more than
  the selection never matches, so the text is not selected again there.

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
  the mistyped selection, and the copy that checks the reselection, which holds the converted
  text. With clipboard history turned on, each conversion leaves those entries in Win+V history.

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

- The hotkey reverts its own output on the next press in left-to-right and right-to-left
  paragraphs, at the cost of one extra copy per conversion and up to two arrow-key passes.
- The converted text stays selected, as in most applications after a programmatic replace, so
  the next character typed replaces it. This was accepted because the task is to revert with
  the same hotkey; pressing an arrow key or clicking first keeps the text. Manual testing decides
  whether this cost is acceptable in practice.
- Win+V history no longer shows the converted text pasted by Sahh or the restored clipboard; the
  target application's copies remain (section 2).
- The keyboard layout follows the text, so typing continues in the intended layout unless the
  user turns the setting off.
- A press made while the keys are held waits up to half a second longer before copying.
- All new behaviour lives in the Qt-free `LayoutFixService` behind ports tested with doubles;
  `ctypes` stays in `sahh.adapters.windows.native`.
