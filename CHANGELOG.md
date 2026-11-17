# Changelog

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
