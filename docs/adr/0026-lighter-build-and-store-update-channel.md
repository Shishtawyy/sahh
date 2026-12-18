# 0026. Lighter build and the Store update channel

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Sahh runs in the tray all day, so its download, install time, memory and start time matter
more than for an application opened now and then. The one-folder build (ADR 0022) bundled every
file PySide6-Essentials ships, including software OpenGL (`opengl32sw.dll`, about 20 MB) and
Qt's translations, which a Qt Widgets application with an English interface never loads.

The Store copy (ADR 0025) is updated by the Microsoft Store, but About's Check for updates
opened the GitHub releases page in every copy.

## Decision

- The PyInstaller spec leaves out software OpenGL, the Direct3D shader compiler, Qt's
  translations, the SVG icon engine, the TLS and network information plugins, and every image
  format plugin except `qico`, which the tray icons need. The frozen-build tests check that none
  of them is bundled, that `qico` is, and that the installed tray still starts.
- The release workflow reports the sizes of the application folder, the installer and the MSIX
  in the run summary. Sizes are reported, not enforced, so runner noise never fails a build.
- The letter-order model keeps loading at start. It takes about 0.15 s of a start dominated by
  loading Qt, and loading it on first use would move the validation of a broken pack from start,
  where it is rejected and logged (ADR 0004), to the first repair.
- `UpdateChannel` in `sahh.core.links` names where a copy is updated. The composition root picks
  the Store channel for a copy with package identity and the GitHub channel otherwise; About
  shows the channel's note and opens its address. Sahh still makes no network request
  (ADR 0007): the Store app or the browser opens the address.

## Consequences

- Smaller installer and package and fewer files to unpack on install.
- An Arabic interface will need Qt's Arabic translation back for standard dialog texts; the
  folder rule in the spec is the one place to change.
- Store review sees no update path outside the Store.
