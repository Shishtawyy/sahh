# Security policy

## Supported versions

Sahh has no release yet. Security fixes are made on the `main` branch.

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
- clipboard contents exposed beyond the in-memory history, once the tray application exists;
- vulnerabilities in dependencies, which CI audits with pip-audit on every pull request and
  push to `main`.
