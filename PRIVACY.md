# Privacy policy

Effective 18 December 2026. This policy covers Sahh (صح), the Windows tray application and the
`sahh` command-line tool, however they are installed: from the Microsoft Store, with the
installer from the GitHub releases page, or from source.

## Summary

Sahh does not collect, send or share any data. It has no account, no telemetry, no analytics, no
advertising and no update check, and it contains no network code.

## No network access

Sahh runs offline. The `sahh` package contains no network code: an import contract forbids every
standard-library network module in it, an architecture test rejects network libraries, and both
run on every change ([docs/adr/0007](docs/adr/0007-no-network-code.md)). Sahh opens no connection
of its own.

## The clipboard and the selected text

Sahh reads the clipboard only to detect and repair Arabic-script text:

- Clipboard repair looks at copied text when the clipboard changes, unless its mode is Off, and
  changes the clipboard only when you choose Fix, when Auto-fix is on, or when you use Fix
  clipboard.
- The wrong-layout fix copies the selected text, converts it and pastes it back. Around that copy
  Sahh saves everything that was on the clipboard, in memory, and puts it back afterwards.
- The input box pastes the text you typed into it.

The text is processed on your device and is never written to disk or sent anywhere.

## What stays on your device

- **Recent fixes.** The last fixes, with their original and fixed text, are kept in memory only
  and are gone when Sahh quits ([docs/adr/0006](docs/adr/0006-in-memory-fix-history.md)).
- **Settings.** Your choices are stored on your device in a `settings.toml` file in your user
  profile.
- **Log.** A log file in your user profile records what Sahh did: which fixer ran, confidence
  values and lengths. It never contains the text you copy, select or type.
- **Start with Windows.** When this setting is on, Windows keeps an entry that starts Sahh when
  you sign in. You can turn it off in Sahh's settings, in Task Manager or in Windows Settings.

Uninstalling the Microsoft Store version removes the settings and the log it created. The
installer version leaves them in place, so that a reinstall finds them.

## Opening the browser

Sahh opens your default browser only when you ask it to:

- **Check for updates** in About opens the releases page on GitHub.
- **Report a bug** opens the bug form on GitHub with the Sahh and Windows versions filled in.

Nothing is sent until you submit the form yourself, and the log is never attached for you. What
happens on GitHub is covered by the
[GitHub Privacy Statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).

## Children

Sahh collects no data from anyone, children included.

## Changes and contact

Changes to this policy are made in this file, and its history is the record of them. Questions
can be asked in the [issue tracker](https://github.com/Shishtawyy/sahh/issues); report security
problems privately as described in [SECURITY.md](SECURITY.md).
