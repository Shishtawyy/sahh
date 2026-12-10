# 0018. Wrong-layout fix: reselection, clipboard history, layout switch and key release

Status: Accepted

## Context

Manual testing of the wrong-layout hotkey (ADR 0017) on Windows 11 showed four problems.

1. **Undo by a second press failed.** Notepad, like most editors, collapses the selection to a
   caret after a paste. The second press therefore copied nothing, waited out the copy timeout
   and logged "no text selected"; the revert worked only after the user selected the text again.
   Design section 2.2 requires the hotkey to revert while the output is still present.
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
  combining and spacing marks, variation selectors and emoji modifiers add none (GB9, GB9a), a
  character joined by ZWJ adds none (GB11), and regional indicators pair into one flag (GB12,
  GB13). Arrow keys stop the caret at these boundaries in Notepad, Word and browser fields, and
  Arabic harakat never take a caret stop of their own. Conjoining Hangul jamo are counted per
  code point; the check below catches the difference.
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
  Notepad, Word and most fields. When the check copies anything else, the same number of steps
  as the copied text has is pressed with the opposite arrow to undo the extension, and Shift+Right
  is tried. When the check copies nothing, the caret did not move and nothing is undone. When
  neither direction selects the pasted text, the caret stays after it and design section 2.2
  behaviour applies: the user selects the text to revert it. Text the user did not select is
  never left selected for the next press to convert.
- **Alternatives rejected.** `EM_SETSEL` reaches only Win32 edit and RichEdit controls, not Word
  or browsers. UI Automation text ranges select in logical units in most applications, but need a
  COM binding and per-application character units, a larger dependency than the problem.
  Deleting with Backspace and retyping is direction-independent but cannot select.
- **Limits.** The check waits at most `DEFAULT_RESELECT_COPY_TIMEOUT_SECONDS` (0.5 s) per
  direction; an empty selection costs that wait. Text of more than `MAX_RESELECT_STEPS` (1000)
  caret stops is not selected again. Arrow keys are sent with `KEYEVENTF_EXTENDEDKEY`; without it
  Windows reads them as numeric-keypad keys, and with Num Lock on Shift with a keypad arrow moves
  without selecting. If the text after the caret happens to equal the pasted text in a
  right-to-left paragraph, the check cannot tell the two apart.

### 2. Keep Sahh's own writes out of clipboard history and the cloud clipboard

- **Formats.** Every `WindowsClipboard.write_text` also places the registered formats
  `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory` and
  `CanUploadToCloudClipboard`, each with a serialized DWORD of zero. Microsoft's *Clipboard
  Formats* documentation defines the first as excluding the content whatever its data, and zero
  in the other two as forbidding history and upload. A format that cannot be registered or set
  is logged; the text is still written, since failing the write would misreport what the
  clipboard holds.
- **History API research.** `Windows.ApplicationModel.DataTransfer.Clipboard.GetHistoryItemsAsync`
  and `DeleteItemFromHistory` (Windows 10 1809) could delete the entries Sahh cannot tag. The
  Microsoft developer blog *Enumerating Windows clipboard history in C++/WinRT and C#* states
  that `GetHistoryItemsAsync` "can be called only when the application is in the foreground,
  otherwise, it fails with AccessDenied". A community project (ClipPicker) reports that it also
  needs package identity. The reference pages say nothing about unpackaged processes. Sahh runs
  as an unpackaged tray process that is never in the foreground while the hotkey runs, and the
  Python projection (`winrt-Windows.ApplicationModel.DataTransfer` from PyWinRT) would add a
  binary dependency for an API documented not to work in that state. The API is not adopted.
  The reference pages on learn.microsoft.com and devblogs.microsoft.com could not be opened from
  the build environment; the quotations come from search excerpts and need confirming on Windows.
- **Known limitation.** Entries written by the target application cannot be tagged: the copy of
  the mistyped selection, and the copy that checks the reselection, which holds the converted
  text. With clipboard history turned on, each conversion leaves those entries in Win+V history.

### 3. Switch the layout of the foreground window after a conversion

- After a conversion, `LayoutFixService` asks a `LayoutSwitcher` port to activate the target
  layout; after a revert it activates the layout that reads the restored text best, found with
  the same source detection as a conversion. No switch is requested when that text has no
  unambiguous layout.
- `WindowsLayoutSwitcher` finds the installed `HKL` whose KLID matches and posts
  `WM_INPUTLANGCHANGEREQUEST` with it in `lParam` to the foreground window. Only layouts in the
  user's language list can be requested, and the window's thread may refuse; a refused or
  impossible request is logged at `INFO` and the conversion stands.
- The setting `switch_layout_after_conversion` in `AppSettings`, on by default, is stored in
  `settings.toml`. It is optional within schema version 1, so files written before it load
  with the default. There is no tray control yet; the file can be edited. Saving a new hotkey
  keeps the other settings.

### 4. Wait for the hotkey's keys to be released before copying

- Before sending Ctrl+C, `LayoutFixService` polls a `KeyStateReader` port until none of the
  hotkey's modifiers or its key is held, for at most `KEY_RELEASE_TIMEOUT_SECONDS` (0.5 s), and
  then copies in any case. The keys still down at that point are logged at `DEBUG`.
- `WindowsKeyStateReader` reads `GetAsyncKeyState` through the existing `InputApi.is_key_down`,
  using the generic Ctrl, Alt and Shift codes and both Win keys.
- The injector still releases held modifiers before every shortcut, so a user who keeps holding
  the keys past the timeout still sends Ctrl+C rather than Ctrl+Alt+C.

## Consequences

- The hotkey reverts its own output on the next press in left-to-right and right-to-left
  paragraphs, at the cost of one extra copy per conversion and up to two arrow-key passes.
- Win+V history no longer shows the converted text pasted by Sahh or the restored clipboard; the
  target application's copies remain (section 2).
- The keyboard layout follows the text, so typing continues in the intended layout unless the
  user turns the setting off.
- A press made while the keys are held waits up to half a second longer before copying.
- All new behaviour lives in the Qt-free `LayoutFixService` behind ports tested with doubles;
  `ctypes` stays in `sahh.adapters.windows.native`. Every Windows path needs manual confirmation
  in Notepad, Word and a browser field, which this repository's tests cannot exercise.
