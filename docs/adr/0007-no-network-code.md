# 0007. No network code

Status: Accepted

## Context

The application observes the clipboard and the focused text field, which can contain
sensitive data. Users and organisations evaluating such a tool need a simple, verifiable
guarantee about data leaving the machine. Update checks, telemetry and crash reporting each
add network code that weakens that guarantee.

## Decision

The code base contains no network code. Import-linter contracts and architecture tests reject
imports of network modules (`socket`, `ssl`, `http`, `urllib` and similar) anywhere in the
package. Updates are delivered through package managers (winget, Scoop, Flathub). Runtime
dependencies are reviewed for network use before adoption.

## Consequences

- The privacy guarantee is stated in the first line of the README and is checkable in CI.
- No built-in update notification or crash reporting; users rely on their package manager.
- Features that require network access are out of scope.
