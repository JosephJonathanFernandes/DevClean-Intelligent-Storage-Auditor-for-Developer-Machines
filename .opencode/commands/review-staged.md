---
description: Review the staged diff for bugs, regressions, and missing tests
agent: reviewer
---

Review only the staged changes in this repository.

Staged files:
!`git diff --cached --stat`

Staged diff:
!`git diff --cached`

Report findings in severity order with `file:line` references and a concrete fix for each. Call out missing tests for changed behavior. If the staged diff is empty, say so and stop.
