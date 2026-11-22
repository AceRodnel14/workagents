---
inclusion: manual
---

# AWS standards (read-only)

- Agents don't run `aws` unless the user explicitly asked. By default, give the command and
  a one-line explanation (what it reads, which account/region/profile); the user runs it.
- When asked to run it: only read-only operations (`describe-`, `list-`, `get-`, `batch-get-`,
  `lookup-`, `head-`, `filter-`, `search-`, `s3 ls`, `sts get-caller-identity`,
  `configure list|get`), with the profile the user names. The guard prompts for each one.
- Never (the guard denies): writes (`create-`, `put-`, `update-`, `delete-`, `run-`, ...),
  secret or credential reads (`get-secret-value`, `--with-decryption`, `kms decrypt`,
  `ecr get-login-password`, `sts assume-role`), data moves (`s3 cp|sync|mv|rm|presign`,
  `s3api get-object`), `lambda invoke`, `logs tail`, `--endpoint-url`, `aws configure set|import|sso`.
- Treat all output as possibly sensitive (Lambda/ECS environment, EC2 user data): summarise,
  use `<account-id>` / `<arn>` placeholders, never paste secrets.
- Credentials: the SSO profile named by the user (`--profile` / `AWS_PROFILE`); never keys in
  files or env vars written by agents.
- IAM is the real control: the profile agents use should be `ViewOnlyAccess` (metadata only),
  or `ReadOnlyAccess` only when data reads are needed, with no `secretsmanager:GetSecretValue`
  or `kms:Decrypt`. The guard is a safety net.
- Code (boto3, Terraform): no hard-coded account IDs, regions or ARNs; use the default
  credential chain and data sources.
