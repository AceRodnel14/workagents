---
inclusion: fileMatch
fileMatchPattern: ["**/*.tf", "**/*.tofu"]
---

# Terraform / OpenTofu standards (AWS)

Defaults until the repo or team sets its own. Mostly `terraform`; `tofu` follows the same
rules (use whichever the repo uses).

## State
- Remote state in S3 with native S3 locking (`use_lockfile = true`, Terraform 1.10+);
  DynamoDB locking is deprecated. One state per environment and stack.
- Backend values come from a partial config (`-backend-config=<env>.s3.tfbackend`);
  no bucket names or account-specific values committed unless the repo already does.

```hcl
terraform {
  backend "s3" {
    use_lockfile = true # bucket, key, region from -backend-config
  }
}
```

## Versions
- Pin `required_version` and providers in `versions.tf` (e.g. `hashicorp/aws ~> 6.0`).
- Commit `.terraform.lock.hcl`, locked for the team's platforms:
  `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64`.

## Layout
- `modules/<name>/` for reusable modules (`main.tf`, `variables.tf`, `outputs.tf`, `versions.tf`, `README.md`).
- `envs/<env>/` (or `stacks/<stack>/<env>/`) for root modules that call them.

## Conventions
- Credentials from `AWS_PROFILE`/SSO or CI, never in provider blocks or `.tf` files.
- No hard-coded account IDs, regions or ARNs: use variables and the `aws_caller_identity`,
  `aws_region` and `aws_partition` data sources.
- Names: lowercase `snake_case` for resources and variables; AWS resource names
  `<project>-<env>-<component>`.
- Tags via provider `default_tags`: `project`, `environment`, `owner`, `managed_by = "terraform"`.
- Least-privilege IAM: specific actions and resources, no `*` unless justified in a comment.

## Workflow
- Offline checks, run freely: `terraform fmt -check -recursive`,
  `terraform init -backend=false && terraform validate`, `tflint` and `trivy config` if the repo uses them.
- `plan` reads live state and the account: by default give the user the command with a
  one-line explanation. Run it only when the user explicitly asked, as
  `terraform plan -lock=false -input=false` (a lock writes to the state bucket); the guard
  prompts. Report resource counts and blast radius, not sensitive values.
- Never run by agents (the guard denies): `apply`, `destroy`, `import`, `refresh`,
  `taint`/`untaint`, `state mv|rm|push|pull`, `force-unlock`, `workspace new|select|delete`,
  `test`, `console`, `plan -out`, `output`/`show` with `-json`/`-raw`, `TF_CLI_ARGS*`.
