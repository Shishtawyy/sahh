# 0002. Use Qt 6 (PySide6) for the user interface

Status: Accepted

## Context

The application needs a tray icon, clipboard change notifications, a settings dialog, a
non-intrusive prompt and a text input box. The input box must render Arabic with correct
shaping and bidirectional ordering. The interface must be usable with screen readers (NVDA on
Windows, Orca on Linux) and must support a right-to-left layout.

Tk does not shape Arabic on Linux and exposes almost nothing to accessibility APIs. pystray
covers only the tray icon. Qt shapes text through HarfBuzz, implements the bidirectional
algorithm, exposes widgets through UI Automation and AT-SPI, and provides `QSystemTrayIcon`,
`QClipboard.dataChanged` and layout direction switching.

## Decision

Use PySide6 for all user-interface code. Confine Qt imports to `sahh.ui` and the adapters that
need them; the core stays free of Qt.

## Consequences

- Correct Arabic rendering, accessibility and RTL layout come from one dependency.
- Larger distribution size; only QtCore, QtGui and QtWidgets are bundled, and size is measured
  against the 60 MB target.
- PySide6 is LGPL-3.0 and is linked dynamically, which is compatible with the MIT licence.
