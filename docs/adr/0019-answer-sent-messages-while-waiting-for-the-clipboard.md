# 0019. Answer sent messages while waiting for the clipboard

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

After a conversion, the next press of the wrong-layout hotkey failed with "no text selected" in
every application tried (Notepad, Chrome, desktop apps), and the press after it worked. The first
press after startup always worked.

A conversion ends by restoring the previous clipboard content, so Sahh's hidden clipboard window
becomes the clipboard owner. On the next press Sahh sends Ctrl+C and polls
`GetClipboardSequenceNumber` with `time.sleep` on the Qt thread. The target's copy calls
`EmptyClipboard`, which sends `WM_DESTROYCLIPBOARD` to the owner and waits for the reply. The
owner's thread is asleep and does not answer, so the copy stalls until the one-second poll gives
up; the copy then completes late and makes the target the owner, so the following press works.

Manual confirmation: copying any text by hand after a conversion, which makes another
application the owner, made the next hotkey press work on the first try.

## Decision

- `LayoutFixService` keeps its injected `sleep`. On Windows the composition root injects
  `SentMessagePumpingSleeper`, which waits with `MsgWaitForMultipleObjectsEx` on
  `QS_SENDMESSAGE` and delivers pending sent messages with `PeekMessageW` and
  `PM_QS_SENDMESSAGE | PM_NOREMOVE`.
- Only sent messages are delivered. Posted messages, `WM_HOTKEY` among them, stay queued for the
  Qt event loop, so a second press during a conversion runs after it instead of re-entering it.
- A missing settings file is the normal state until the user first changes a setting, so it is
  logged at debug level; invalid files still log a warning (ADR 0017).

## Alternatives considered

- **Pumping all messages, or `QCoreApplication.processEvents`.** Delivers posted messages too, so
  the hotkey and Qt timers would run re-entrantly in the middle of a conversion.
- **Owning the clipboard from a window on a separate thread with its own message loop.** Also
  answers `WM_DESTROYCLIPBOARD`, but adds a thread and cross-thread lifetime handling for the
  same effect.
- **Resending Ctrl+C when the sequence number does not change.** Treats the symptom: each copy
  still stalls behind the unanswered owner.

## Consequences

- The first press after a conversion copies as fast as any other press, and the wait after
  Ctrl+C ends as soon as the target's copy lands.
- A press made during a conversion is handled after it finishes.
