# workagents

The work agent setup for three tools: **Claude Code** (a plugin marketplace), **Kiro CLI v3**
and **Google Antigravity** (experimental). A lead main session with a **developer** and a
**devops** agent, the work standards they follow, and a guard so agents only ever edit the
working tree. The user reviews, commits and opens the PR. Standards, roles and guard rules
are written once in `core/`; `build.py` generates each tool's files and `install.sh` installs them.

```
core/                             tool-agnostic source of truth
  standards/                      core (always loaded), go, python, frontend, terraform, aws, devops
  roles/                          lead (main session), developer, devops
  scripts/                        guard_rules.py (shell rules: git, PRs, wrappers) + cloud.py (aws, terraform, kubectl)
build.py                          core/ + adapters/<tool>/mapping.json -> generated files (committed)
install.sh                        ./install.sh claude|kiro|antigravity: install or update
.claude-plugin/marketplace.json   marketplace "workagents" (source adapters/claude/work-std)
adapters/claude/
  source/work-std/                hand-written Claude parts: plugin.json, settings.json (lead = main agent),
                                  hooks, scripts (session_start, guard entry), notes/core-claude.md
  work-std/                       GENERATED work plugin (never edit by hand)
adapters/kiro/                    mapping.json, scripts/kiro_guard.py, extra/ steering note, generated/ (mirrors ~/.kiro)
adapters/antigravity/             mapping.json, scripts/antigravity_guard.py, extra/ rule note,
                                  generated/ (mirrors ~/.gemini/config)
templates/user-settings.work.json read-only commands that run without a prompt (merge into ~/.claude/settings.json)
tests/                            guard, cloud, build, per-tool guards, install, settings template
```

Hard rule for every agent: only meet the requirements. No big changes unless the user asks.

## Agents

| Agent | Model | Owns |
| :- | :- | :- |
| lead | Opus | main session: scopes the request, delegates, does small tasks, reviews the uncommitted diff, suggests a commit message and PR text |
| developer | Sonnet | apps and services, mostly Go, also Python, and their web UIs (TypeScript/React), with their tests |
| devops | Sonnet | automation and scripts, CI, Dockerfiles, Terraform/OpenTofu on AWS (validate only, never apply) |

By default, agents don't run `aws`, `terraform`/`tofu plan` or live `kubectl`/`helm` reads:
they give you the command with a one-line explanation, and you run it.

## What the guard denies

A `PreToolUse` hook (shared rules in `core/scripts/guard_rules.py`, one entry per tool) denies:
- git commands that change history or refs, or can lose uncommitted work: `commit`, `push`,
  `pull`, `merge`, `rebase`, `cherry-pick`, `revert`, `am`, `reset`, `restore`, `clean`
  (except dry runs), `checkout` with `--`/`.`/`-f`/`-b`, `switch -c`, `stash` (except
  `list`/`show`), `tag` (except listing), `branch` create/delete/rename/upstream, `fetch a:b`,
  `notes`, `replace`, `filter-branch`, `worktree` (except `list`), `update-ref`,
  `symbolic-ref`, `reflog expire/delete` and similar; creating git aliases, and running
  any alias from the user's or repo's git config;
- PR/MR creation: `gh pr`, `glab mr`, `bb`, or `curl`/`gh api` writes to a pull-requests API (reads are allowed);
- git worktrees, agents with worktree or remote isolation (Antigravity: subagents with
  `Workspace: branch`);
- Claude Code: Artifact publishing and deleting, and Artifact data/comment writes;
- Kiro and Antigravity: MCP tools of an AWS server.

Cloud commands (`core/scripts/cloud.py`):

| Command | Runs | Asks you first | Denied |
| :- | :- | :- | :- |
| `aws` | `help` | read-only operations (`describe-`, `list-`, `get-`, ..., `s3 ls`, `sts get-caller-identity`, `configure list`) | writes, secret/credential reads (`get-secret-value`, `--with-decryption`, `kms decrypt`, `assume-role`), `s3 cp/sync/rm`, `s3api get-object`, `lambda invoke`, `--endpoint-url`/`AWS_ENDPOINT_URL`, `configure set` |
| `terraform` / `tofu` | `fmt`, `validate`, `init` (no state migration), `version`, `providers`, `graph`, `state list/show`, `workspace list/show`, `output`/`show` | `plan -lock=false` | `plan` without `-lock=false`, `plan -out`, `apply`, `destroy`, `import`, `refresh`, `taint`, state changes, `force-unlock`, `test`, `console`, `-json`/`-raw` output, `TF_CLI_ARGS*` |
| `kubectl` / `helm` | `kustomize`, `explain`, `version`, `helm template/lint/show/...` | live reads (`get`, `describe`, `logs`, `helm list/status`) | changes (`apply`, `delete`, `exec`, `port-forward`, `install`, `upgrade`, ...), secret reads (`get secret -o ...`, `config view --raw`, `helm get values/all/manifest`) |

A command that would ask but also contains a denied part is denied. The real control is the
AWS profile's IAM policy (`ViewOnlyAccess`, see `standards/aws.md`) and cluster RBAC.

Commands are split into shell tokens: quoted text is data (`grep 'git push' .` runs), while
`bash -c`, `eval`, `ssh`, `$( )`, backticks and heredocs fed to a shell are checked as
commands. An unquoted mention such as `echo git push` is denied.

It is a guardrail, not a sandbox: git run through a variable (`$g push`), a script file
(`./x.sh`), a pipe into a shell (`printf 'git push' | sh`) or another language
(`python -c "subprocess..."`) isn't seen, nor is aws or terraform run from `make`, boto3,
or an `endpoint_url` set in `~/.aws/config`. Read-only `get-` calls can still return
sensitive config (Lambda or ECS environment variables); IAM is the backstop. If the guard
itself errors, it blocks the call (since 1.0.0 a rule error on a Claude Bash call is a deny
message rather than an exit code; both block). Don't run work-std sessions in bypass-permissions mode:
the "asks you first" prompts aren't guaranteed there.

## Install on the work machine

Work machine only: with work-std enabled, its guard blocks commits, so don't enable it at home.
Kiro and Antigravity are optional (see their sections below).

Needs Claude Code, `git` and `python3` on `PATH` (the hooks run with `python3`; without it
the guard is off). Install from the GitHub mirror:

```bash
git clone https://github.com/<OWNER>/workagents.git ~/workagents
~/workagents/install.sh claude
```

`install.sh claude` adds the marketplace and installs work-std, or updates both when
they're already installed. By hand, it's:

```bash
claude plugin marketplace add ~/workagents
claude plugin install work-std@workagents
```

If agentic-config's `platform-std` is installed on the same machine, disable it: both
plugins set the main-session agent, and which one wins is undefined.

```bash
claude plugin disable platform-std@agentic-config
```

`claude --agent work-std:lead` starts a session with the lead explicitly.

### Fewer prompts (VS Code and terminal)

Claude works in the folder you open (VS Code: File > Open Folder). Its Read/Grep/Glob tools
read inside that folder without asking; a path written in a prompt doesn't grant access to
other folders. Shell commands ask unless an allow rule covers them.

Merge `templates/user-settings.work.json` into `~/.claude/settings.json` on the work machine:
- `permissions.allow`: read-only commands that then run without a prompt (`ls`, `cat`,
  `grep`, `diff`, `git status`, `git blame`, ...), plus `go test`/`go vet`
  (they run the repo's own test code) and `terraform`/`tofu` `fmt` and `validate`
  (`fmt` rewrites files in the working tree). Claude Code already treats most of these as
  read-only; they are listed so the file shows the full picture.
- `permissions.deny`: credential files (`~/.aws`, `~/.ssh`, `~/.kube`, `.env`) are never
  read, also not through `cat`/`head`/`tail` (`grep -r` isn't covered).
- `permissions.additionalDirectories`: other folders Claude may read without asking
  (replace the placeholder, or remove it). In a session, `/add-dir <path>` does the same.

Never add whole tools or write-capable commands: `Bash`, `Bash(*)`, `Bash(git *)` (includes
push), `git diff`/`log`/`show` (`--output=` writes a file; Claude Code already allows their
read-only forms), `find` (`-delete`, `-exec`), `rg` (`--pre` runs a command), `aws`, `terraform *`/`tofu *` (includes apply), `plan`, `kubectl`, `helm`,
shells and interpreters (`bash`, `sh`, `python`, `node`, `env`, `xargs`, `eval`), `sed`,
`sort`, `tee`, `make`, `docker`, `npm`. An allow rule doesn't skip the guard's denies.

### Check it works

```bash
claude plugin list
```

`work-std` shows as enabled. In a new session, the first reply knows the working-tree-only
rule, and `git commit` is denied with a `work-std:` message.

### Updating

```bash
git -C ~/workagents pull
~/workagents/install.sh claude
```

The marketplace is added from the clone (a directory source), so Claude Code reads the
plugin straight from the folder: the pull takes effect at the next session or
`/reload-plugins`. Git-sourced installs update when `version` in
`adapters/claude/source/work-std/.claude-plugin/plugin.json` changes.

## Kiro CLI v3

`adapters/kiro/generated/` is built from `core/` by `build.py`, so the agents,
standards and guard rules stay the same in every tool. `install.sh kiro` copies it into
`~/.kiro/` (global, every workspace); files are copied, not linked, because the Kiro IDE
ignores symlinked steering. Only `work-std-*` files and `~/.kiro/work-std/` are written;
your own Kiro agents, steering, hooks and settings are left alone.

| Claude Code | Kiro (`~/.kiro/`) |
| :- | :- |
| `agents/lead.md`, `developer.md`, `devops.md` | `agents/work-std-lead.md`, `-developer.md`, `-devops.md` |
| `standards/*.md` (core loaded by a hook) | `steering/work-std-*.md`: core always, go/python/frontend/terraform/devops by file type, aws manual |
| `PreToolUse` guard (`guard.py`, `cloud.py`) | `hooks/work-std-guard.json` runs `work-std/scripts/kiro_guard.py`, which calls the same `guard_rules.py` |

Needs Kiro CLI 3.0.0+ and `python3` on `PATH` (without it the guard is off).

```bash
~/workagents/install.sh kiro
kiro-cli settings --global chat.defaultAgent work-std-lead
```

Update:

```bash
git -C ~/workagents pull
~/workagents/install.sh kiro
```

Rerunning `install.sh kiro` also removes `work-std-*` files that are no longer generated.

Limits:
- Kiro hooks can't ask: the cloud commands that ask in Claude Code (read-only `aws`,
  `plan -lock=false`, live `kubectl`/`helm` reads) are blocked, and the agent gives you the
  command to run. MCP tools named `mcp_<server>_<tool>` with `aws` in the name are blocked
  too (the name format Kiro documents; confirm it on the first install); generated agents
  get no MCP tools.
- Model IDs `claude-opus-5.5` (lead) and `claude-sonnet-5.5` (developer, devops) are not
  confirmed in Kiro's docs. Check with `kiro-cli chat --list-models`; if they're missing,
  change `models` in `adapters/kiro/mapping.json`, rebuild and reinstall.
- Built-in tool names in Kiro's hook events are undocumented, so the guard checks any
  tool call that has a `command`, whatever the tool is called.
- Kiro IDE: global steering works; whether it uses `.md` agent profiles and global hooks
  is unconfirmed, so don't count on the guard there.
- Like in Claude Code, the guard is a guardrail, not a sandbox.

First-install check: in `kiro-cli` with `work-std-lead`, a commit attempt is blocked with a
`work-std:` message and `ls` runs.

## Antigravity (experimental)

`install.sh antigravity` copies `adapters/antigravity/generated/` into `~/.gemini/config/`
(`AGY_HOME`), read by the Antigravity App, CLI and IDE: `rules/work-std-*.md` (core always on,
the other standards manual), `agents/work-std-{lead,developer,devops}.md` (lead is the main
agent), `hooks.json` (one `PreToolUse` guard for every tool) and `work-std/scripts/`. It never
writes `~/.gemini/GEMINI.md`, `AGENTS.md` or the CLI settings. If you already have a
`hooks.json`, install stops and prints the entries to merge by hand.

```bash
~/workagents/install.sh antigravity
```

Then select `work-std-lead` in `/agents`. Update: pull, then rerun the same command.

Limits, all unconfirmed on a real install:
- The guard uses the same shell rules; cloud commands that ask in Claude Code ask here too.
  It also denies AWS MCP tools (`mcp_<server>_<tool>` or `call_mcp_tool` with an AWS server)
  and subagents in a separate worktree (`Workspace: branch`).
- What Antigravity does when a hook crashes or times out isn't documented; the guard blocks on
  its own errors. Which tool name a hook sees for lazy MCP calls and the exact argument casing
  are undocumented too.
- The built-in research and browser subagents can't be removed; keeping the lead to its two
  agents is prompt convention only.
- Models: lead `pro`, developer and devops `flash`.
- Optional second layer for the CLI, added by hand to `~/.gemini/antigravity-cli/settings.json`:
  `"permissions": {"deny": ["git push*", "git commit*", "gh pr create*"]}` (check the key
  names against the CLI docs first). IAM stays the real control.

## Develop

Rules are changed from the home WSL, which runs agentic-config's platform-std (not
work-std): its home rules apply to this repo (`ai/` branches, `AI-ed: ` commits and MR
titles, MRs on GitLab that the user merges). The work machine only installs and uses work-std.

```bash
claude plugin validate .
uv run --with pytest pytest tests
uvx ruff check .
uvx ruff format --check .
shellcheck install.sh
```

After changing anything under `core/` or `adapters/` (mappings, source, scripts, notes),
rebuild and include the generated files in the same change:

```bash
python3 build.py
python3 build.py --check
```

`tests/test_build.py` rebuilds every tool into a temp folder and fails when a generated tree
is stale, so CI catches a forgotten rebuild. Never edit `adapters/claude/work-std/` or the
`generated/` folders by hand. The install tests need `bash` and skip without it (CI's image). The build also fails on anything it can't map
(a new standard without a steering rule, an unknown model or tool), naming the item.

GitLab CI includes the shared `gitlab-actions` templates: `lint_all` on merge requests and
`main`, and `sync_to_github` (mirror after merge). The GitHub repo must exist before the
first sync. No secrets, account IDs or internal hostnames anywhere: the repo is mirrored
to GitHub.

---

_Developed with assistance from AI (Claude Opus 5.5 and Claude Sonnet 5.5 in Claude Code)._
