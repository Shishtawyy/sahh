# 0023. Installer, start with Windows, and update and bug links without network code

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

ADR 0022 shipped release 0.1 as a zip of the PyInstaller folder. A zip does not appear in
Settings, Apps, has no Start menu entry, cannot stop a running tray application before it
replaces files, and leaves a user to arrange for Sahh to start at sign-in. A tray application is
expected to do these things.

Two more needs follow from a tray application that runs all day. A user must be able to learn
that a newer version exists, and a bug report must carry the versions. ADR 0007 forbids network
code in the package and names package managers as the way updates arrive, which is not available
to a user of a downloaded installer until the manifests exist.

## Decision

### 1. A per-user Inno Setup installer replaces the zip

- `release/windows/sahh.iss` builds `Sahh-<version>-setup.exe` from the PyInstaller folder of
  ADR 0022. The installer needs no administrator rights (`PrivilegesRequired=lowest`, with no
  override) and installs to `%LOCALAPPDATA%\Programs\Sahh`. It adds a Start menu shortcut and the
  per-user uninstall entry that Settings, Apps lists, with the application icon, the publisher and
  the version.
- The tray application has no window to close, so the installer and the uninstaller end a running
  `sahh-tray.exe` with `taskkill` before they touch its files. Without administrator rights the
  command reaches only the current user's processes, which is the scope of a per-user
  installation.
- The uninstaller deletes the `Sahh` value of the per-user Run key, which the application, not the
  installer, wrote. Settings and the log under the profile are kept, as other per-user
  applications do, so a reinstall finds them.
- The zip is no longer built or attached. Its helpers (`tools.release.archive` and the `package`
  command) are removed, since nothing would use them. The folder build, the entry scripts, the
  frozen-build tests and the checksum helper of ADR 0022 stay.
- **Inno Setup.** The `windows-latest` image lists Inno Setup 6.7.1 among its installed tools.
  The workflow does not rely on that: it checks the version of `ISCC.exe` against
  `INNO_SETUP_VERSION` and installs exactly that version with Chocolatey otherwise, then checks
  again. The pin moves with a commit that changes one line.
- **Workflow.** After the gate, the release job builds the folder and the installer, writes
  `SHA256SUMS.txt` for the installer, installs it silently with `release/windows/smoke-test-installer.ps1`,
  runs the frozen-build tests against the installed folder, uninstalls it silently and checks that
  the folder, the shortcut, the Apps entry and the Run value are gone and that an unrelated Run
  value is not. The draft release then carries the installer and the checksum file. A manual run
  does all of it except the draft.
- **Alternatives rejected.** MSIX needs a signing certificate to install at all. WiX Toolset
  brings an MSI with machine-wide defaults and a heavier toolchain for the same result.
  NSIS offers no advantage over Inno Setup for a single per-user application. Keeping the zip beside the installer
  doubles what the owner verifies and what a user must choose between.

### 2. Start with Windows is a setting the application applies at every start

- `AppSettings.start_with_windows` is on by default and is saved as `start_with_windows` in
  `settings.toml`; an invalid value falls back to its own default, as the other optional keys do.
- `sahh.core.ports.StartupRegistry` is the port: read, set and remove one command. The Windows
  adapter keeps it in the per-user Run key under the value name `Sahh`; no administrator rights
  are needed, and Windows runs the value when the user signs in. The `winreg` calls sit in
  `sahh.adapters.windows.native` beside the other bindings.
- `StartupService` compares the stored command with the quoted path of the running executable and
  writes only when they differ, so a moved or reinstalled copy repairs its own entry at the next
  start. When the setting is off it deletes the value.
- A run from source has no command of its own: `sys.executable` would be the interpreter, and
  registering it would open an empty Python prompt at sign-in. The service is given no command
  unless PyInstaller's `sys.frozen` is set, and then it only removes entries.
- The setting is applied once at startup and again when the checkbox changes. A failure of the
  registry is logged at startup and shown in the section, never fatal.
- The General section of the settings window is a new `QtGeneralSection` with its own presenter
  and is appended to the window's sections, so the existing section classes did not change.
- **Alternatives rejected.** A shortcut in the Startup folder needs a COM or shell call and
  leaves a file the user can neither see nor toggle in Settings, Apps, Startup. A scheduled task
  needs more rights to inspect. Having the installer write the value would make the setting
  and the entry disagree whenever the setting changes.

### 3. Updates and bug reports open the browser, and Sahh requests nothing

ADR 0007 stays as it is. Sahh adds no network module and no request.

- `sahh.core.ports.UrlOpener` hands an address to the user's default browser; the Qt adapter calls
  `QDesktopServices.openUrl`, which starts the browser through the shell. The package imports no
  module of the network contract, and `urllib` stays forbidden, so the percent-encoding of the bug
  form's address is a short function of its own (`sahh.core.links`), tested against the standard
  library.
- **About** in the tray menu shows the version. **Check for updates** there opens
  `https://github.com/Shishtawyy/sahh/releases`, where the user compares versions. Sahh does not
  know whether a newer one exists, and says so in the window.
- **Report a bug** opens the bug issue form with `version` and `windows` filled in as URL
  parameters. GitHub issue forms accept the `id` of a field as a query parameter. The Windows
  version is `platform.platform()`, which reports the build number. Nothing leaves the machine
  until the user submits the form on the site.
- `.github/ISSUE_TEMPLATE` holds the bug and feature forms and `config.yml`, which disables blank
  issues and points security reports to private reporting. The bug form asks for the Sahh and
  Windows versions, the installed keyboard layouts, the steps, the expected and the actual
  result, and offers an optional log, naming its path. The log is never attached for the user, and
  it holds no clipboard text (ADR 0006); the form says so. A test keeps the form's field ids equal
  to the parameters the tray sends.
- **Alternatives rejected.** An update check against the GitHub API would be the first network
  code in the package and would send the user's address and version to a third party at every
  start. Attaching the log to the report is impossible without the application uploading it, and a
  log the user has not read is not theirs to send.

## Consequences

- A release is a tag away from a draft with one installer and one checksum file. The owner
  verifies two files, not three.
- Users who download the installer get an uninstaller and a startup entry that follow the
  application's own setting. The portable zip is gone; a user who wants the files can run the
  installer to a folder of their choice with `/DIR=`.
- An update means the user opens About, follows the link and runs a new installer over the old
  one, which stops the running copy first. Package-manager manifests stay planned (ADR 0007).
- The installer is unsigned, as in ADR 0022. Signing through the SignPath Foundation program is
  planned once the repository is public.
- Not verified on Windows: the Inno Setup compile, the silent install and uninstall on the
  runner, the stop of a running tray (a runner may have no notification area, and the smoke test then
  warns that it did not exercise the stop), the Run value written by a frozen build, and that GitHub fills the
  form fields from the query parameters.
