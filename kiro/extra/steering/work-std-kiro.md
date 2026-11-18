---
inclusion: always
---

# work-std in Kiro

The work standards were written for Claude Code. In Kiro, read them with these names:

- Agent tool (spawn an agent) → the subagent tool; the agents are `work-std-developer`
  and `work-std-devops`.
- Bash → shell; Read, Grep, Glob → read; Edit, Write → write.
- Cloud commands that would ask for the user's OK in Claude Code (read-only `aws` calls,
  `terraform`/`tofu plan -lock=false`, live `kubectl`/`helm` reads) are blocked in Kiro:
  give the user the command with a one-line explanation, and the user runs it.
- Claude Code-only items don't exist here: Artifacts, worktrees, `/add-dir`.
