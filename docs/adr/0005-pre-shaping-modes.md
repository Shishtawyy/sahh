# 0005. Pre-shaping through paste and an input box; no live keystroke interception

Status: Accepted

## Context

Applications without Arabic shaping need text that is already shaped and visually ordered.
Rewriting keystrokes as they are typed would be the most seamless approach, but contextual
shaping changes the form of a letter when the next letter arrives, so already-sent characters
would have to be retracted. Low-level keyboard hooks in game processes also risk anti-cheat
detection.

## Decision

v1 offers two modes:

1. **Paste shaped:** shape the selection or clipboard and paste the result in place.
2. **Input box:** a hotkey opens a small window; text typed there is shaped and pasted into
   the previously focused application on *Enter*.

Multi-line text is shaped line by line. Live keystroke interception and rewriting is excluded.

## Consequences

- Behaviour is predictable and does not touch other processes beyond synthesized paste.
- Exclusive full-screen games may hide or minimise on focus change; borderless windowed mode
  is documented as the supported configuration.
- Games that ignore synthesized input fall back to manual pasting from the clipboard.
