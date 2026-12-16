# 0021. Clipboard repair from the tray

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Design section 2.2 and ADR 0003 define clipboard repair: Off, Ask first (the default) and
Auto-fix, confidence thresholds of 0.60 and 0.85, a prompt that never takes focus and expires
without side effects, a notification with *Undo* after a fix, and a manual "fix clipboard"
action that works in every mode. The tray showed a disabled placeholder for it.

The history menu had a related defect. *Restore original* compares the clipboard with a fix's
output before writing the original back. A wrong-layout fix is pasted in place and the previous
clipboard content is then put back (ADR 0020), so its output is never on the clipboard and the
action always reported that the clipboard had changed.

## Decision

### 1. Watch the clipboard with a format listener

- A `ClipboardWatcher` port in `sahh.core.ports` reports changes. `WindowsClipboardWatcher`
  creates a message-only window (`STATIC` class, parent `HWND_MESSAGE`) on the user interface
  thread and registers it with `AddClipboardFormatListener`.
- Windows posts `WM_CLIPBOARDUPDATE` to the listener after each change. The *AddClipboardFormatListener*
  documentation says the message is posted, and Wine's `server/clipboard.c` does the same with
  `post_message`. Posted messages pass through Qt's event loop, so the existing native event
  filter hands the message's window to the watcher, as it does for `WM_HOTKEY`. Nothing polls.
- A wrong-layout conversion copies the selection and puts the previous content back. Its waits
  deliver only sent messages (ADR 0019), but the target picker runs a nested Qt event loop, in
  which the queued change notification, the clipboard hotkey or a prompt button would act on the
  copied selection. The conversion therefore runs inside `ClipboardRepairService.suspended()`:
  changes, the manual fix and the prompt's actions are ignored, and the changes the conversion
  made are marked handled when it ends.
- One change can be reported more than once; the service handles a clipboard sequence number once.
- **Alternatives rejected.** Polling `GetClipboardSequenceNumber` breaks the event-driven
  principle of design section 3. The `SetClipboardViewer` chain depends on every viewer passing
  messages on. `QClipboard.dataChanged` would put a second clipboard implementation in `sahh.ui`,
  beside the `ClipboardBackend` adapter that reads and writes.

### 2. What is never inspected

- Sahh's own writes carry the `SahhOrigin` tag (ADR 0017). The service ignores tagged content, so
  a fix, an undo or a history copy cannot start another fix, and the Undo prompt of a fix stays
  on screen when its own write is reported.
- Content its source marks private is not reported by the watcher: the registered formats
  `Clipboard Viewer Ignore`, the convention clipboard managers honour, and
  `ExcludeClipboardContentFromMonitorProcessing`, which Microsoft's *Cloud Clipboard and Clipboard
  History Formats* documentation defines as excluding the content. Password managers set them,
  and design section 2.2 excludes password managers from inspection.
- In Off mode the clipboard is not read at all.
- Only `baked_repair` is offered: `layout_swap` and `preshape` report high confidence on any clean
  text of their script (`docs/architecture.md`).
- Logs carry the fixer, the decision, the confidence and lengths, never content (ADR 0006).

### 3. Modes, prompt and undo

- `ClipboardRepairService` in `sahh.core` reads the mode and thresholds from the settings at each
  change and decides with `ConfidencePolicy`.
- **Ask first** shows the offer through a `RepairPrompt` port with *Fix* and *Ignore*. The
  clipboard is unchanged until *Fix*. *Fix* reads the clipboard again and applies the fix only if
  it still holds the offered text, since a change notification can still be queued. Any newer
  change withdraws the offer. *Ignore* and expiry after eight seconds have no side effects.
- **Auto-fix** writes the fix at once, tagged, and shows *Undo*. An accepted Ask-first fix shows
  *Undo* too, so every fix is reversible from the prompt. *Undo* restores the original only while
  the clipboard still holds the fix's output; otherwise a tray message points to Recent fixes.
- A fix writes text alone, so the rich text, cells or images copied with the text are replaced.
  Before writing, the service takes a `ClipboardSnapshot` (ADR 0020), and *Undo* restores it, so
  the copied content comes back in every format. Only the newest fix keeps its snapshot, which can
  reach the snapshot size limit; *Restore original* in Recent fixes restores the text alone. A
  clipboard that cannot be saved is left unfixed.
- **The prompt** is a frameless tool window with `WindowDoesNotAcceptFocus` and
  `WA_ShowWithoutActivating`; its buttons take no focus. It sits beside the tray icon's geometry,
  opening towards the middle of the screen, or in the bottom-right corner of the available screen
  area when the icon's position is unknown. Keyboard users reach the same repair through the
  tray menu and the hotkey. A tray balloon (`QSystemTrayIcon.showMessage`) was rejected because it
  carries no buttons.

### 4. Manual fix and its hotkey

- *Fix clipboard* in the tray and a global hotkey run the repair in every mode. The fix still
  needs the Ask-first threshold, because a fixer's evidence below it is too weak to change text
  (design section 3, "Never corrupt text"). Pressed again on Sahh's own output of a clipboard fix,
  it restores the original, as design section 2.2 asks of a fixer's hotkey, in every copied format
  for the newest fix.
- The default is `Ctrl+Alt+Backquote` (`Ctrl+Alt+ذ` in the menu): the wrong-layout key with Alt.
  `Ctrl+Shift+Backquote` opens a new terminal in VS Code and `Ctrl+Alt+V` is Paste Special in
  Office. On layouts where AltGr equals Ctrl+Alt and types a character on that key, the hotkey
  takes that character; the user can change it in Settings.
- `ClipboardRepairHotkeyController` follows `LayoutHotkeyController` on its own setting and shares
  the hotkey backend, so one combination cannot be bound to both and each hotkey works when the
  other cannot be registered.

### 5. Settings

`AppSettings` gains `clipboard_mode`, `clipboard_ask_threshold`, `clipboard_auto_fix_threshold`
and `clipboard_repair_hotkey`. The keys are optional within `schema_version = 1`, and an invalid
value falls back to its own default alone, as `switch_layout_after_conversion` does (ADR 0018).
The settings window has a new Clipboard repair section; thresholds are edited in whole percent
from 1 to 100, since a threshold of zero would offer a fix for every copy.

### 6. Where a fix went

- `FixRecord` gains a required `target: FixTarget`: `CLIPBOARD` when the output replaced the
  clipboard content, `IN_PLACE` when it was pasted into the focused window and the previous
  content put back. The producer of a record is the only code that knows where the output went.
- *Restore original* is shown only for clipboard fixes, and `UndoService.restore_original`
  refuses the others. *Copy original* and *Copy fixed* stay available for every fix.
- **Alternatives rejected.** Deriving the target from the fixer id breaks as soon as one fixer is
  used both ways, as pre-shaping will be (design section 2.4 pastes in place). A default value
  would let a new producer record the wrong target without notice.

## Consequences

- Copying text with baked Arabic offers a fix within one event-loop turn, and the clipboard stays
  untouched unless the user accepts or chose Auto-fix.
- The prompt cannot be operated from the keyboard; the tray menu and the hotkey are the keyboard
  path.
- Clipboard repair is wired on Windows only; Linux uses the same core service once an X11 watcher
  exists.
- Not verified on Windows: the listener message through Qt's native event filter in the running
  tray, and the prompt's focus behaviour on Windows 11.
