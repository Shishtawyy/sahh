# 0022. Windows release packaging

- **Status:** Accepted; the zip, its checksum and its smoke test are superseded by
  [ADR 0023](0023-installer-startup-and-links-without-network-code.md)
- **Date:** 2026-12-16

## Context

Design section 3 promises a download of under 60 MB that runs without Python, and section 4.5
names PyInstaller. Until now Sahh could only be installed from source. Release 0.1 is the first
public one and needs a build that a user can unpack and run, a way to verify the download and a
repeatable procedure for the owner.

Two properties of the package shape the build. Fixers and language packs are found at run time
through `importlib.metadata` entry points (ADR 0004), so a frozen application without the `sahh`
distribution metadata finds none of them and starts with nothing to repair with. The tray loads
its icons from files beside `sahh.ui` (ADR 0016).

## Decision

### 1. One folder, two executables

- The build is a PyInstaller one-folder application. A one-file build unpacks itself into a
  temporary folder on every start, which is slower and is the layout antivirus engines flag most
  often. UPX is off for the same reason.
- `sahh-tray.exe` is windowed. A windowed executable has no standard output, so a script cannot
  ask it for its version or its packs. The folder therefore also holds a console `sahh.exe`,
  the command line over the same `_internal` folder. The two builds share one
  analysis (`MERGE`), so the second executable adds no second copy of the libraries.
- **Alternatives rejected.** One executable with a `--version` flag in the tray works only if
  the tray attaches a console, which flashes a window. A one-file build was rejected above.

### 2. What the build carries

- `copy_metadata("sahh")` carries the distribution metadata, and with it the entry points.
- `collect_submodules("sahh")` lists the plugin modules explicitly, since nothing imports them
  statically; `collect_data_files("sahh")` carries the language packs and shaping data.
- The icons in `assets/brand/ico` are copied to `sahh/ui/_ico`, where `sahh.ui.icons` looks
  first, and `sahh.ico` is the executable icon. The file version resource is built from the
  project version.
- Qt modules the application never imports are excluded, and the Qt plugins that load the Qt
  network library (the TUIO touch plugin and the VNC platform plugin) are filtered out of the
  analysis, so `Qt6Network` is not bundled (ADR 0007). On Linux the symlinks of those libraries
  sit among the data files, so both lists are filtered.
- The spec and its entry scripts are in `release/windows/`. The directory is named `release`
  rather than `packaging`, which would shadow the PyPI library of that name.
- PyInstaller is a dependency group, `release`, outside the default groups, so the development
  environment and the gate do not install it.

### 3. Frozen-build tests

`tests/release/test_frozen_build.py` runs against a built folder named by `SAHH_FROZEN_DIST` and
is skipped otherwise. It asserts that the frozen `sahh` reports the project version, lists the
same packs as the source tree and the same fixers as the entry points declared in
`pyproject.toml`, repairs a baked sample, carries the icons byte for byte, bundles no Qt network
library and, on Windows, that the tray stays running for ten seconds. To make the fixers
observable without importing Python, the command line gained `sahh fixers list`.

### 4. Version, tag and archive

- `pyproject.toml` is the only source of the version. The runtime reads the installed metadata
  (`sahh.version`); the build, the archive name and the checks read `pyproject.toml`.
- A release is a tag `vX.Y.Z`. The workflow fails when the tag differs from the version.
- The archive is `Sahh-<version>-windows-x64.zip` with one root folder, `Sahh/`, so extracting it
  with Explorer does not nest a folder of the same name. The zip is deterministic: sorted
  entries and a fixed timestamp, so two builds of the same tree produce the same bytes up to the
  compiled output.
- `SHA256SUMS.txt` is in the `sha256sum` format, one line per file.

### 5. Release workflow

- `release.yml` runs on a pushed tag `v*` and on manual dispatch. A manual run does everything
  except the final step, so the owner can try the pipeline before tagging.
- Job `gate` repeats the full gate on Windows. Job `release` needs it, builds, packages, writes
  the checksums, unpacks the zip into a clean folder and runs the frozen-build tests against that
  copy, then creates the release.
- The release is a draft, created with the `gh` command of the runner and `--verify-tag`, with
  the zip and the checksums attached. The owner reads it and publishes it by hand. A release
  action from a third party would add a dependency that holds a write token for no gain.
- Only the `release` job has `contents: write`; every checkout sets `persist-credentials: false`
  and every action is pinned by commit SHA, as in `ci.yml`. A test checks each of these.

### 6. Not code-signed

The build is unsigned. Windows SmartScreen shows "Windows protected your PC" until the file has a
reputation, and the user chooses *More info* and then *Run anyway*. The README and the release
notes say so and give the checksum command. Signing through SignPath, an installer, and
winget and Scoop manifests remain planned (design sections 3 and 4.5) and need their own
decisions.

## Consequences

- A release is a tag away from a draft: the owner pushes `v0.1.0`, checks the draft and
  publishes.
- A user can verify a download against the published checksum, but not against a signature.
- The build adds `sahh.exe` beside the tray, which makes the download slightly larger and gives
  support a way to ask for `sahh --version` and `sahh packs list`.
- Not verified on Windows: the build itself, the embedded icon and version resource, the
  tray-stays-running test on a runner that may have no notification area, and the size of the zip
  against the 60 MB target. The Linux build of the same spec was run, and the frozen-build tests
  passed against it.
