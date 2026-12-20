# Security policy

## Supported versions

Security fixes go into the latest release and into the `main` branch.

| Version | Supported |
| ------- | --------- |
| 0.1.x (latest release) | Yes |
| `main` | Yes |
| Older releases | No |

The installer on the GitHub release page is not code-signed; the Microsoft Store version is
signed by Microsoft. Verify the installer against the SHA-256 checksum on the release page before
running it; the steps are in the [README](README.md#windows-installer).

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's
[private vulnerability reporting](https://github.com/Shishtawyy/sahh/security/advisories/new)
for this repository, not in a public issue. Include the affected version or commit, the steps or
input that reproduce the problem, and its impact.

Sahh is maintained on a best-effort basis and aims to acknowledge reports within seven days.
A fix, or a decision not to fix with the reason, follows once the report is confirmed, and the
reporter is credited in the advisory unless they ask otherwise.

## Scope

Sahh contains no network code, so the relevant risks are local:

- input text or language packs that crash the tool, hang it or exhaust memory;
- a repair that silently changes text it reported as unchanged;
- clipboard or selected text written to a log, a file or any other place than the clipboard,
  the pasted text and the in-memory history of the tray application;
- a restore that leaves the clipboard different from what the user copied;
- an installer that does not match its published checksum, or a build that contains code that is
  not in the tagged source;
- a startup entry or an uninstaller that touches anything but Sahh's own files and its own
  per-user `Run` value;
- a request that Sahh itself makes over the network: the package has none, and the About window
  and Report a bug only hand an address to the default browser;
- vulnerabilities in dependencies, which CI audits with pip-audit on every pull request and
  push to `main`.
