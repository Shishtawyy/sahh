# 0025. Microsoft Store MSIX package

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Partner Center reserved Sahh with the identity `Shishtawy.Sahh`, publisher
`CN=9743A341-1F21-4640-B65C-5FCF540AF089`, publisher display name Shishtawy and Store ID
`9NZ1MNM1587S`. A Store listing gives users a package signed by Microsoft, with no SmartScreen
warning, and updates without a download page. The Store takes an MSIX built for that identity.

A packaged desktop application runs with package identity, and Windows treats it differently
from the installed copy of ADR 0023. Its writes to `HKEY_CURRENT_USER` go to a private hive of the
package, so a `Run` value it writes never reaches the sign-in shell. Files it creates under
`AppData` go to the package's own folder and are merged back into its view of `AppData`; on
Windows 10 1903 and later, files that already exist are changed in place.

## Decision

### 1. One unsigned MSIX from the existing build

- The package is the PyInstaller one-folder build of ADR 0022, unchanged, with a manifest and
  logos beside it. `python -m tools.release msix-layout` writes that folder from
  `release/windows/msix/AppxManifest.xml` and `release/windows/msix/Assets`; MakeAppx from the
  Windows SDK packs it to `Sahh-<version>.msix` and validates the manifest against the schema.
- The manifest names each logo without qualifiers, and the files carry scale and target-size
  qualifiers. Windows maps one to the other only through a package resource index, so MakePri
  from the same SDK writes `resources.pri` into the layout before packing. It indexes a copy of
  the manifest and the logos (`msix-resource-sources`) rather than the whole layout, because it
  reads every folder name as a possible qualifier and the PyInstaller build holds folders it was
  never meant to read.
- The manifest declares the reserved identity, display name Sahh, x64, one application
  `Sahh` running `sahh-tray.exe` as `Windows.FullTrustApplication` with `rescap:runFullTrust`,
  and `Windows.Desktop` from 10.0.18362.0 (1903), the first release that merges created `AppData`
  files into the application's view, tested up to 10.0.26100.0.
- The package version has four parts with the fourth 0, which the Store keeps for itself;
  `msix-version` maps 0.1.0 to 0.1.0.0 and refuses a version that sets the fourth part. A
  pre-release suffix is dropped, as in the file version, so only a final version from a tag is
  meant for submission.
- The package is not signed. The Store signs it after certification, and an unsigned MSIX can
  only be registered in developer mode, so it is a workflow artifact and never a GitHub release
  asset.
- The logos are generated from the brand SVGs by `python -m tools.brand.msix` and committed, like
  the other brand exports, with a test that compares them with a fresh render. Every logo comes
  at scales 100, 125, 150, 200 and 400. The app list icon also comes at target sizes 16, 20, 24,
  32, 48 and 256: plated, with the navy plate of the app icon, and unplated, white with the mint
  accent for dark taskbars and navy for light ones, with the compact tray mark at 16 and 20
  pixels (docs/brand.md). Tiles show the mark on the manifest's navy background colour.
- The SDK is pinned in the workflow to 10.0.26100.0, which the `windows-latest` image carries; the
  step fails if that SDK is missing rather than pack with another one.

### 2. Start with Windows through the StartupTask when packaged

- The manifest declares a `desktop:StartupTask` with id `SahhStartup`, disabled. The setting of
  ADR 0023 stays the single source: at every start and on every change Sahh enables or disables
  the task, as it writes or removes the `Run` value of an installed copy.
- `StartupRegistry` stays the port, and `StartupService` stays unchanged. A second adapter,
  `PackagedStartupRegistry`, implements it over a `StartupTaskApi`: its command is the task id,
  which reads back while the task is enabled, since the manifest names the executable.
  `select_startup` picks the adapter by package identity, read with `GetCurrentPackageFullName`
  through ctypes; an installed copy keeps the `Run` key, a run from source registers nothing.
- When the user turns the task off in Task Manager or in Settings, Apps, Startup, Windows reports
  `DisabledByUser` and refuses to enable it again. Sahh respects that: the adapter raises
  `StartupBlockedError`, the start logs it at info, and turning the setting on shows where to
  turn the task back on. A policy that forces the task on or off is reported the same way.
- **Binding.** The StartupTask is a WinRT API. PyWinRT's `winrt-Windows.ApplicationModel`, a pure
  Python projection of about 30 KB, with `winrt-runtime`, the native part of about 250 KB, is the
  smallest maintained binding; it ships typed stubs and a PyInstaller hook that collects its
  projection tables. Both are dependencies on Windows only. A ctypes route would have to declare
  the vtables of `IStartupTaskStatics`, `IStartupTask` and the parameterized `IAsyncOperation`
  interfaces, with interface ids derived from their signatures, and keep them by hand; that is
  not reasonable for three calls. WinRT is loaded only in a packaged run.
- Each WinRT call runs on a short-lived thread in the multithreaded apartment with a timeout of
  ten seconds, because blocking on a WinRT operation from the single-threaded apartment of the Qt
  thread is not supported. Every failure on that thread, including an import error from a
  build without the projection and a state value this version does not know, reaches the caller
  as an `OSError`, which the adapter turns into `StartupRegistrationError`; the tray logs it and
  keeps running. A request to enable the task that leaves it off is a failure too, not a
  success.

### 3. Files under package virtualization

- Qt places both the settings and the log under `%LOCALAPPDATA%\Sahh`. The packaged copy uses the
  same paths and keeps working; Windows stores the files it creates at
  `%LOCALAPPDATA%\Packages\Shishtawy.Sahh_he0xfcvnwrxk6\LocalCache\Local\Sahh`. If the installer
  version created `%LOCALAPPDATA%\Sahh` on the same account before, the packaged copy uses that
  folder instead. The README and the bug form state both paths. The family name suffix is the
  publisher id Windows derives from the publisher, computed in `tools.release.msix` and checked
  against a known value.
- Uninstalling the package removes the files it created, its startup task and its private
  registry hive.

### 4. Workflow

The release job lays out and packs the MSIX after the PyInstaller build. After the installer smoke
test it registers the layout in developer mode with `Add-AppxPackage -Register`, starts Sahh
through its application id so that it runs with package identity, checks that the log appears in
the package's folder and, if the tray stayed up, that the startup task was enabled, runs the
frozen-build tests against the layout, and removes the package. Those steps run under Windows
PowerShell 5.1, where the Appx cmdlets are native. A runner that has no Appx cmdlets or refuses
developer mode gets a warning instead of a failure, so the installer release is not held up;
every other failure fails the job. The MSIX is uploaded with `actions/upload-artifact`, pinned
by commit.

### 5. Privacy policy and listing

`PRIVACY.md` at the repository root is the policy the Store links to. The listing text, in
English and Arabic, and the screenshot plan are in `docs/store/listing.md`; the owner steps for a
submission are in `docs/store/publishing.md`. The package declares English resources only, since
the interface is English; the Arabic listing is added in Partner Center as an additional
language.

## Alternatives considered

- **Signing the MSIX in CI for sideloading.** A self-signed package needs its certificate
  trusted on every machine, which is worse than the installer's SmartScreen prompt; the
  installer remains the download for users outside the Store.
- **An MSIX built by the MSIX Packaging Tool from the installer.** It captures the Inno Setup
  install, Run key included, which a package cannot use, and is not reproducible in CI.
- **Enabling the startup task in the manifest.** A task enabled by the manifest starts Sahh
  whatever the setting says, and the setting and the task would disagree.
- **Moving settings and logs to `ApplicationData.Current` when packaged.** The virtualized paths
  already work; a second set of paths would split the code for no gain.

## Consequences

- One build gives both the installer and the Store package, and the setting means the same in
  both. Users who switch from the installer to the Store version keep their settings folder; the
  `Run` value of the installer stays until the installer is uninstalled.
- The release job is longer and needs the Windows SDK of the runner image.
- About's Check for updates still opens the GitHub releases page in the packaged copy.
- Not verified on Windows: the MakePri and MakeAppx runs, registration in developer mode on the runner, the
  StartupTask calls through PyWinRT in the frozen build, and certification.
