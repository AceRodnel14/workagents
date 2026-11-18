---
inclusion: fileMatch
fileMatchPattern: ["**/Dockerfile*", "**/*.sh", "**/bitbucket-pipelines.yml"]
---

# DevOps standards

- Shell: `#!/usr/bin/env bash`, `set -euo pipefail`, quote variables, safe to re-run,
  non-zero exit on failure; `shellcheck` clean.
- Dockerfile: multi-stage, base image pinned to a minor version incl. OS variant
  (e.g. `golang:1.26-alpine3.24`), non-root user, `.dockerignore`, no secrets in layers or
  build args; `hadolint` clean.
- CI (Bitbucket Pipelines, `bitbucket-pipelines.yml`), only when the task asks for CI files:
  pinned step images; lint and test on pull requests; AWS access through OIDC to an IAM role
  whose trust is restricted to the repo/environment (see Atlassian's "Deploy on AWS using
  Bitbucket Pipelines OpenID Connect"), no stored access keys; deploy steps manual and never
  run by agents.
- Secrets: never in the repo, command arguments, logs or chat; secured repository or
  deployment variables, SSO or a secret manager; `.env.example` with placeholders. A secret
  in a diff is a stop-and-tell.
- Report: files changed, each validation command with its result, blast radius (what would
  change when the user applies it), how to apply and roll back.
