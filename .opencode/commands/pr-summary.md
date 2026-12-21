---
description: Summarize the current branch against origin/main
agent: general
subagent: true
---

Summarize this branch for a pull request against `origin/main`.

Commits:
!`git log --oneline origin/main..HEAD`

Diff stat:
!`git diff --stat origin/main...HEAD`

Produce:

- A concise PR title.
- 3-6 bullets covering user-visible changes.
- A test plan listing commands that were actually run (do not invent results).
- Risks, behavior changes, or follow-ups.

Do not modify files, commit, or push.
