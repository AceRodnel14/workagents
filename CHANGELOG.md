# Changelog

## 1.0.0 - 2026-11-23

- Merge requests make code-check reports available to reviewers.
- **Breaking: multi-tool layout**, the same approach as agentic-config 1.0.0. Standards, roles and
  guard rules are written once in tool-agnostic `core/` (`standards/`, `roles/`,
  `scripts/guard_rules.py` with `check_shell()`, `scripts/cloud.py`). A root `build.py` (stdlib;
  `--check`, `--tool`, `--out`) generates each tool's files from `adapters/<tool>/mapping.json`
  into committed trees; `tests/test_build.py` fails when they're stale or anything is unmapped.
  `plugins/work-std/` moved to `adapters/claude/` (`source/work-std/` hand-written, `work-std/`
  generated) and `kiro/` to `adapters/kiro/`; `kiro/build.py` and `tests/test_kiro_build.py` are
  replaced by the root build and its tests. Marketplace, plugin and agent names are unchanged;
  generated Kiro names stay `work-std-*`, so an existing Kiro install updates in place.
- New Google Antigravity adapter, experimental (`adapters/antigravity/`, installed to
  `~/.gemini/config`): always-on `core` rule plus manual domain rules, `work-std-<role>` agents
  (`work-std-lead` is the main agent), and one `hooks.json` `PreToolUse` guard for every tool that
  applies the same shell rules, denies AWS MCP tools (`mcp_*aws*`, `call_mcp_tool` with an AWS
  server) and subagents in a separate worktree (`Workspace: branch`), asks for the cloud reads that
  ask in Claude Code, and fails closed. Never writes `GEMINI.md`, `AGENTS.md` or CLI settings.
- `install.sh antigravity`: copies (never symlinks), fills `{{AGY_HOME}}`, writes only changed
  files, prunes stale `work-std-*` files and leaves other files alone; stops instead of overwriting
  a foreign `hooks.json`. Every mode now refuses to run on a stale build (`python3 build.py
  --check`). A Kiro reinstall drops the old `work-std/scripts/guard.py`, since `install.sh kiro`
  re-creates `~/.kiro/work-std/`.
- Neutral standards text: `core.md` and `lead.md` no longer name Claude-only tools (Agent tool,
  `settings.json`, Artifacts); the Claude specifics are in
  `adapters/claude/source/work-std/notes/core-claude.md`, appended to the plugin's `core.md`.
  The Kiro steering note no longer translates Claude tool names; Antigravity gets its own note.
- Guard: a rule error on a Claude Bash call is now a deny decision instead of exit 2 (both block);
  bad stdin and a failed import still exit 2.
- Kiro and Antigravity agent front matter is JSON-quoted; `tests/test_front_matter.py` checks it.
  `tests/test_install.py` skips when `bash` is missing (CI's alpine image has none).
- README credit line in the new form: `_Developed with assistance from AI (<model> in <tool>)._`.

## 0.1.1 - 2026-11-18

- Frontend: new `standards/frontend.md` (repo stack first; new UIs default to React +
  TypeScript + Vite, typed API client, bundled assets, lint/type-check/test/build before
  reporting); the `developer` agent also owns web UIs.
- Kiro CLI v3 build target: `kiro/build.py` generates `kiro/generated/` (agents
  `work-std-*`, steering from the standards, a `PreToolUse` guard hook) from the Claude
  plugin using `kiro/mapping.json`; `kiro/kiro_guard.py` reuses `guard.py` (new shared
  `check()`) and blocks with exit 2, ask becomes deny. A test fails when the generated
  files are stale.
- `install.sh claude|kiro`: installs or updates work-std for Claude Code, or copies the
  Kiro files into `~/.kiro/` and prunes stale `work-std-*` files.

## 0.1.0 - 2026-11-17

- Marketplace `workagents` with the `work-std` plugin: `lead` main session (Opus),
  `developer` (Go, Python) and `devops` (automation, CI, Terraform on AWS) agents (Sonnet).
- Standards: `core.md` (working tree only, no infra changes, keep it simple, no secrets),
  `go.md`, `python.md` and `terraform.md` (S3 backend with native locking, pinned
  providers, no account IDs), adapted from agentic-config's platform-std.
- `SessionStart` hook loads `core.md`; `PreToolUse` guard (shell-token based) denies git
  history/ref commands and ones that discard work (reset, restore, clean, checkout --,
  stash, tag, branch create/delete/rename, aliases; also via bash -c, eval, ssh, $( ),
  heredocs fed to a shell), PR creation, worktrees, remote agents and Artifact
  publish/delete. Quoted text is data. Fails closed.
- GitLab CI: shared `lint_all` and `sync_to_github` templates.
- Hard rule: only meet the requirements, no big changes unless told; `core.md` also gets
  work versions of "Task scope" and "Keep it simple".
- Cloud rules (`scripts/cloud.py`): read-only `aws` calls, `terraform`/`tofu plan -lock=false`
  and live `kubectl`/`helm` reads ask for the user's OK; writes, secret reads, endpoint
  overrides, `plan -out`, `TF_CLI_ARGS*` and cluster changes are denied. By default agents
  hand these commands to the user with explanations.
- Standards: new `aws.md` (read-only, IAM as the control) and `devops.md` (shell,
  Dockerfile, Bitbucket Pipelines with OIDC, secrets); `terraform.md` covers OpenTofu.
- `templates/user-settings.work.json`: allow rules for read-only commands (fewer prompts in
  VS Code) and `additionalDirectories`.
