# 0010. Implement Windows adapters against injected API protocols

Status: Accepted

## Context

The clipboard, global hotkeys and keystroke injection are Win32 APIs. Their behaviour around the
calls is where the defects are: retrying while another process holds the clipboard, freeing
memory when a call fails, marking Lafz's own writes so they are not repaired again, and
releasing held modifiers before a synthetic Ctrl+C. Development and most CI run on Linux, where
the APIs do not exist.

## Decision

Each adapter in `lafz.adapters.windows` implements a port from `lafz.core.ports` and receives
the operating-system API as a `typing.Protocol` with one method per Win32 call it needs. All
behaviour lives in the adapter and is tested on every platform with fakes that record calls and
simulate failures. The ctypes implementations of the protocols live in
`lafz.adapters.windows.native`, are defined only when `sys.platform` is `win32`, and contain no
logic beyond argument conversion and error checking. Their tests run in the Windows CI job.

import-linter forbids `ctypes` and `lafz.adapters` in the core and fixers, keeps adapters
independent of fixers, packs and interfaces, and lets the command-line interface reach adapters
only through the composition root.

## Consequences

- Adapter logic has full coverage on Linux; only the thin bindings are Windows-only.
- A macOS or Linux adapter implements the same ports with its own API protocol.
- The protocols mirror Win32 closely, so a binding mistake, such as a wrong argument type, is
  caught only by the Windows job.
