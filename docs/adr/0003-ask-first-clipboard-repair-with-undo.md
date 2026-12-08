# 0003. Clipboard repair asks first, and every change is reversible

Status: Accepted

## Context

Automatic clipboard modification is the most intrusive action the application can take. A
false positive silently alters data the user is about to paste elsewhere. Detection of baked
text is probabilistic for short or mixed strings.

## Decision

- Clipboard repair has three modes: Off, Ask first and Auto-fix. **Ask first is the default.**
  The clipboard is untouched until the user accepts the prompt.
- Every detector returns a confidence in `[0, 1]`. Below the threshold no prompt is shown and
  nothing changes. Auto-fix uses a stricter threshold (0.85) than Ask first (0.60).
- Every change is recorded and reversible in all modes: *Undo* in the notification, the same
  hotkey pressed again while the output is still present, and a history of the last 20 fixes.

## Consequences

- First-run behaviour is conservative; users opt in to automation.
- The core requires a reversible-change model, a bounded history and an undo service before
  any desktop integration.
- Thresholds need calibration against the fixture corpus.
