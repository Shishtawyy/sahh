# 0024. Pre-shaping input box

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Design section 2.4 plans two pre-shaping tools for programs that cannot shape Arabic: an input
box and paste shaped. ADR 0005 fixed the two output modes and ADR 0014 the in-house shaper. The
input box is the first of the two to reach the tray; it has to type into games and older
programs, return to them and paste, without disturbing clipboard repair (ADR 0021) or the
clipboard the user had (ADR 0020).

## Decision

- `InputBoxService` in `sahh.core` runs the flow against ports only. The hotkey captures the
  foreground window through `FocusTracker` and opens the box through the new `InputBox` port.
  Submitting shapes the text with the `preshape` fixer for the mode in `AppSettings`, then
  snapshots the clipboard, writes the shaped text with Sahh's origin tag, restores focus to the
  captured window, sends Ctrl+V and restores the snapshot.
- The paste runs inside `ClipboardRepairService.suspended()`, as the wrong-layout conversion
  does, so the temporary write is never offered for repair. Monitoring stays on while the user
  types.
- When focus cannot be restored or the paste is blocked, the shaped text stays on the clipboard
  and a notification says so (design section 2.4).
- Each use is recorded in `FixHistory` with `FixTarget.IN_PLACE`, so Recent fixes offers Copy
  original and Copy fixed only (ADR 0021).
- The hotkey is its own setting, `input_box_hotkey`, default Ctrl+Shift+Backquote (Ctrl+Shift+ذ
  on Arabic 101), registered by `InputBoxHotkeyController` on the shared hotkey backend next to
  the existing controllers. The mode is `input_box_mode`, `shape_and_reverse` by default. Both
  are optional keys within settings schema 1 and appear in a new Input box section.
- The Qt view is a frameless, always-on-top tool window near the cursor. It takes focus, since
  the user types into it; Enter submits, Shift+Enter adds a line break, Esc cancels.

## Alternatives considered

- **Typing the shaped text with synthesized key events instead of pasting.** Works where paste is
  blocked, but presentation forms are not on any layout, so it needs Unicode key events, which
  many games ignore, and it is slow for long text.
- **One hotkey controller for all hotkeys.** Removes repetition, but would rewrite the two
  existing controllers; left for a later refactor once paste shaped adds a fourth hotkey.
- **Paste shaped in the same change.** Shares the copy and paste flow of the wrong-layout fix and
  is planned as its own task.

## Consequences

- The default hotkey takes Ctrl+Shift+Backquote from other programs while Sahh runs, for example
  New Terminal in VS Code; it can be changed in Settings.
- Exclusive full-screen games may hide the box; borderless windowed mode is the supported setup.
