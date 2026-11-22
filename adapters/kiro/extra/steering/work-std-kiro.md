---
inclusion: always
---

# work-std in Kiro

- The main agent is `work-std-lead`. Its agents are `work-std-developer` and `work-std-devops`,
  started with the subagent tool; they report back to the lead only.
- Tool names in the standards: shell commands run with the shell tool; reading files and
  searching with the read tools; editing files with the write tools.
- Cloud commands that would ask for the user's OK in the standards (read-only `aws` calls,
  `terraform`/`tofu plan -lock=false`, live `kubectl`/`helm` reads) are blocked in Kiro:
  give the user the command with a one-line explanation, and the user runs it.
- Kiro has no page publishing or worktrees to avoid; the guard also blocks any AWS MCP tool.
