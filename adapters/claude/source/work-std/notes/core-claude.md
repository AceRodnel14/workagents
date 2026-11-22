
## Claude Code specifics
- The main agent is `lead`, set by work-std's `settings.json`. Agents are spawned with the Agent tool as
  plain subagents (`work-std:developer`, `work-std:devops`), never with worktree or remote isolation.
- No Artifact publishing (Artifact, ArtifactData, ArtifactComments) and no `EnterWorktree`: the guard
  denies them.
- Cloud commands the user asked for show Claude Code's permission prompt; the user's Allow is the OK.
