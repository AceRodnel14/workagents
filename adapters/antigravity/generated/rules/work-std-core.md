---
trigger: always_on
---

# Work standards (work-std)

These apply in every work session with work-std installed (Claude Code, Kiro or
Antigravity; the tool notes at the end say what differs). A repo's own conventions
(README, CONTRIBUTING, linters, CI) come first where they say more.

## Only meet the requirements (hard rule)
- Unless the user tells you to, never make big changes. ONLY MEET THE REQUIREMENTS: the
  smallest change that does exactly what was asked.
- No refactors, renames, reformatting, cleanup, extra features, files, flags or
  dependencies beyond that. If something more seems useful, propose it in one line and
  wait for a yes.

## Working tree only (hard rule)
- Edit only the working tree of the repo or folder the user names. The user reviews the
  changes, commits and opens the PR (Bitbucket).
- Never commit, push, pull, merge, rebase, reset, stash, tag, create/delete/rename
  branches, discard changes (`checkout -- .`, `restore`, `clean -f`), use worktrees or open
  PRs. A guard hook denies these; it is a safety net, so don't try to work around it
  (scripts, variables, aliases).
- Nothing leaves the machine: no publishing pages or uploads from the tool; results go in
  chat or local files.
- These are not home rules: no `ai/` branches, no `AI-ed: ` prefix, no AI note in READMEs,
  no LICENSE or CI files unless the task asks for them.

## Task scope
- The user's words set the scope (repo, folder, app); only the user widens it. The lead
  puts the scope, plus "everything else is out of scope", in every agent prompt.
- Read and search only inside the scope. Outside it, open only a specific file the task
  depends on (e.g. a shared module or CI file) and say which.
- Anything outside the scope that seems to matter: one line to the lead, which asks the user.

## Keep it simple
- Anything beyond the requirements is optional, and optional means ask first: containers,
  services, endpoints, config knobs, probes, tools, dependencies.
- The question names the addition, why it's wanted and the simpler alternative. Agents
  propose; the lead asks the user. Never drop a required item just to look minimal.
- Ask before installing tools or using sudo.
- Every change ships with tests or lint that pass; say what you ran.

## Cloud and infrastructure (read-only)
- Don't run `aws`, `terraform`/`tofu plan` or live `kubectl`/`helm` reads unless the user
  explicitly asked. By default, give the exact command plus a one-line explanation of what
  it does and what it touches; the user runs it.
- When the user did ask, the guard still shows a permission prompt: their Allow is the OK.
- Never apply, destroy, import, change state, change a cluster or read secrets; the guard
  denies these.
- Offline checks run freely: `fmt`, `validate`, `init -backend=false`, `tflint`, `helm lint`.

## Secrets
- No secrets, tokens, credentials, AWS account IDs, internal hostnames or customer data
  in files or chat. Use placeholders (`<account-id>`, `<bucket>`, `<host>`).
- Credentials come from the environment (AWS profile/SSO), never from code or config files.

## Domain standards
Read the one for the code you touch:
- Go: {{AGY_HOME}}/rules/work-std-go.md
- Python: {{AGY_HOME}}/rules/work-std-python.md
- Frontend (web UIs): {{AGY_HOME}}/rules/work-std-frontend.md
- Terraform / OpenTofu: {{AGY_HOME}}/rules/work-std-terraform.md
- AWS: {{AGY_HOME}}/rules/work-std-aws.md
- DevOps (shell, Dockerfiles, CI, secrets): {{AGY_HOME}}/rules/work-std-devops.md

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
