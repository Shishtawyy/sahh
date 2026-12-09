---
name: review
description: Use before handing over a branch: reviews the branch diff against main, the design documents and the ADRs, and fixes reproduced findings test first.
---

1. Run `git diff main...HEAD` and read every changed file in full, not only the diff hunks.
2. Check the change against `AGENTS.md`, `docs/design.md`, `docs/architecture.md` and the ADRs in
   `docs/adr/`: layering, SOLID, typing, error handling, tests written first, comment tone and
   authorship rules.
3. Look for behaviour bugs: edge cases, Unicode handling, Windows and Linux differences, and
   anything that could change clean user text.
4. List each finding with file, line, severity and a failure scenario. Reproduce a finding before
   fixing it; fix valid findings test first, in their own commits.
5. Run the `gate` skill after the fixes.
