---
description: Hand over a finished branch without opening a pull request
---

1. Confirm the gate passed after the last change (`/gate`).
2. Verify authorship: `git log --format='%an <%ae> | %cn <%ce>' main..HEAD` must show only
   `Shishtawyy <shishtawylearning@gmail.com>`, and no commit message may contain attribution
   lines.
3. Push the branch. Do not open a pull request and do not post anything on GitHub.
4. Output the PR title and the full PR description in fenced blocks, with the sections Summary,
   Changes, Testing and Notes, ready to paste into the GitHub web UI.
