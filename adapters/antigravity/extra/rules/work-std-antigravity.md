
## Antigravity specifics (experimental)
- The main agent is `work-std-lead` (select it in `/agents`). Its agents are the custom subagents
  `work-std-developer` and `work-std-devops`. Start them in the same workspace (`Workspace: inherit` or
  `share`); `branch` creates a git worktree and the guard denies it. Don't use the built-in research or
  browser subagents for repo work.
- Each subagent starts from its own agent file, so every prompt carries the repo path, the scope, the
  files, the standards file to read and the constraints.
- The domain standards are manual rules: read the matching rule file by path before working in that area.
- The work-std guard hook denies the rule breaks above, any AWS MCP tool, and subagents in a separate
  worktree. Cloud commands the user asked for show a review prompt; the user's approval is the OK.
  Hook failures are not documented, so the hook blocks on its own errors. Never work around a deny.
