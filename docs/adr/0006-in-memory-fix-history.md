# 0006. Keep fix history in memory only

Status: Accepted

## Context

The fix history stores the original and repaired text of each change so it can be restored.
Clipboard contents can include passwords, personal messages and confidential documents.
Persisting them would create a sensitive file on disk that outlives the session.

## Decision

The history holds the last 20 fixes in memory and is cleared on exit. It is never written to
disk, logged, or included in diagnostics.

## Consequences

- No sensitive clipboard data is persisted.
- Undo is unavailable for changes made before the last restart.
- Log messages describe fixes by fixer, confidence and length, never by content.
