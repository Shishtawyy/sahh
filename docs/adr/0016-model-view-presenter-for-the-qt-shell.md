# 0016. Structure the Qt desktop shell with Model-View-Presenter

Status: Accepted

## Context

ADR 0002 chose Qt 6 (PySide6) for the system tray, prompt, history menu, settings dialog and
pre-shaping input box. Placing presentation logic directly inside Qt widgets couples state
transitions—such as picking the tray icon for the active taskbar theme, formatting menu items,
gating actions and handling quit—to a running `QApplication` and windowing plugins. Widget tests
are slower than plain Python tests, harder to keep deterministic across Windows and headless
Linux runners, and tempting places for direct imports of fixers or platform adapters.

The desktop shell also needs a single-instance guard so launching `sahh-tray` a second time
exits quietly instead of placing a duplicate icon in the tray. Qt offers two cross-platform
mechanisms: `QLocalServer`/`QLocalSocket` in `PySide6.QtNetwork`, and `QLockFile` in
`PySide6.QtCore`. Importing `PySide6.QtNetwork` loads Qt's networking library into the process
and packaged binary, which conflicts with the no-network guarantee in ADR 0007 and the bundle
scope in ADR 0002.

## Decision

Build the desktop interface in `sahh.ui` using Model-View-Presenter (MVP):

- **Presenters and view models (`sahh.ui.presenters`).** Presenters and immutable view models
  are plain Python with no Qt imports. Presenters receive views and environment queries (such
  as a `ThemeSource` protocol for the desktop colour scheme) as `typing.Protocol` abstractions,
  compute view models and react to user actions.
- **Thin Qt views (`sahh.ui.qt`) and entry point (`sahh.ui.app`).** Qt widgets render the view
  models handed to them and forward user signals back to presenter methods. Platform queries
  that come from Qt, such as `QStyleHints.colorScheme` and `colorSchemeChanged`, sit behind
  small adapters in `sahh.ui.qt`. When the platform reports `Qt.ColorScheme.Unknown`, the
  adapter falls back to the light theme (`tray-black.ico`).
- **Layering contracts.** Like `sahh.cli`, `sahh.ui` reaches language packs, fixers and
  operating-system adapters only through `sahh.bootstrap`. Two import-linter contracts enforce
  the boundary: one forbids `sahh.fixers`, `sahh.packs`, `sahh.adapters` and `sahh.cli` inside
  `sahh.ui`, and another forbids `PySide6` (and view modules) inside `sahh.ui.presenters`.
  `PySide6.QtNetwork` is rejected by the architecture guard tests alongside standard-library
  network modules.
- **Dependencies.** `PySide6-Essentials` is added as a runtime dependency: it supplies the
  `PySide6` package (`QtCore`, `QtGui`, `QtWidgets`, LGPL-3.0, ADR 0002) without the
  `PySide6-Addons` modules (`QtWebEngine`, `QtMultimedia`, `Qt3D`), keeping the footprint aligned
  with the 60 MB distribution target. `pytest-qt` is added to the `dev` dependency group, and Qt
  smoke tests run under `QT_QPA_PLATFORM=offscreen` on Ubuntu and Windows CI.
- **Single-instance guard.** `sahh-tray` uses `QLockFile` from `PySide6.QtCore` with
  `staleLockTime` set to `0` (so a lock held by a long-running tray session never expires by age
  alone, while stale locks left by crashed PIDs are reclaimed) on a per-user lock file
  (`RuntimeLocation` on POSIX, `TempLocation` on Windows). A second launch that cannot acquire
  the lock exits quietly with status 0 before creating tray widgets.

## Consequences

- Presenter behaviour, menu state and theme-to-icon selection are tested in fast plain-Python
  unit tests with fakes; only widget rendering, signal wiring and lock acquisition need
  `pytest-qt` offscreen tests.
- `PySide6.QtNetwork` remains completely unused and forbidden by the architecture guard tests,
  preserving the verifiable offline guarantee of ADR 0007.
- Because `QLockFile` carries no inter-process message channel, a second launch exits quietly
  rather than signalling the running instance to open a window; that matches the tray-only UX.
