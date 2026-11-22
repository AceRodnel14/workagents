"""Cloud rules for the work-std guard: aws, terraform/tofu, kubectl/helm.

Each check takes the tokens after the tool word and returns (decision, reason):
"" (allow), "ask" (only with the user's explicit OK) or "deny". Default-deny: anything not
known to be read-only is denied. IAM and cluster RBAC are the real control.
"""

import re

ASK, DENY = "ask", "deny"
USER_RUNS = "Give the user the command with a one-line explanation of what it does; they run it."

# aws: read-only operations are asked; everything else is denied.
AWS_VALUE_OPTS = {
    "--profile",
    "--region",
    "--output",
    "--query",
    "--ca-bundle",
    "--color",
    "--cli-read-timeout",
    "--cli-connect-timeout",
    "--cli-binary-format",
    "--cli-error-format",
}
AWS_READ_PREFIX = ("describe-", "list-", "get-", "batch-get-", "lookup-", "head-", "filter-", "search-")
AWS_SECRET_OP = re.compile(r"secret-value|password|token|credential|decrypt|private|access-details|signed|presign")
AWS_DENY_OPS = {("s3api", "get-object"), ("s3api", "get-object-torrent"), ("lambda", "get-function")}
AWS_DENY_FLAGS = (
    "--with-decryption",
    "--include-value",
    "--endpoint-url",
    "--no-verify-ssl",
    "--cli-auto-prompt",
    "--cli-input-",
)
AWS_CONFIGURE_READ = {"list", "get", "list-profiles"}
AWS_STS_READ = {"get-caller-identity", "get-access-key-info"}

# terraform / tofu: offline commands run; plan -lock=false is asked; everything else is denied.
TF_OFFLINE = {"fmt", "validate", "version", "providers", "graph", "get", "-version", "-help", "--help", "-v"}
TF_SENSITIVE = {"-json", "-raw", "-show-sensitive"}
TF_HELP = {"-help", "-h", "--help"}

# kubectl / helm: offline commands run; reads against the cluster are asked; the rest is denied.
CLUSTER_OFFLINE = {
    "kubectl": {"kustomize", "completion", "version", "api-versions", "explain"},
    "helm": set(
        "template lint show inspect search repo dependency dep version env package pull verify completion".split()
    ),
}
CLUSTER_READ = {
    "kubectl": set("get describe logs api-resources diff top events auth cluster-info config rollout".split()),
    "helm": set("list ls status get history".split()),
}
CLUSTER_ACTIONS = {
    "kubectl config": ("view", "get-", "current-context"),
    "kubectl auth": ("can-i", "whoami"),
    "kubectl rollout": ("status", "history"),
}
CLUSTER_FLAGS_WITH_VALUE = set(
    "-n --namespace --context --kubeconfig --cluster --user -s --server --token --kube-context "
    "--kube-apiserver --kube-token --registry-config --repository-cache --repository-config -o --output "
    "-l --selector --as --as-group --as-uid -v --v --cache-dir --certificate-authority --client-certificate "
    "--client-key --username --password --tls-server-name --request-timeout --revision".split()
)


def aws(args: list[str]) -> tuple[str, str]:
    if any(a.startswith(AWS_DENY_FLAGS) for a in args):
        return DENY, "this aws flag can return secrets or redirect signed requests."
    words, rest = [], iter(args)
    for a in rest:
        if a in AWS_VALUE_OPTS:
            next(rest, "")
        elif not a.startswith("-"):
            words.append(a)
    if words[-1:] == ["help"] or args == ["--help"] or "--version" in args:
        return "", ""
    svc, op = (words + ["", ""])[:2]
    asked = f"`aws {svc} {op}` reads your AWS account: run it only if the user explicitly asked. {USER_RUNS}"
    if svc == "configure":
        if op == "get" and any(re.search(r"secret|token|credential|access_key", w, re.I) for w in words[2:]):
            return DENY, "aws configure get of a key or token would print a credential."
        return (ASK, asked) if op in AWS_CONFIGURE_READ else (DENY, "aws configure: only list/get/list-profiles.")
    if svc == "sts":
        return (ASK, asked) if op in AWS_STS_READ else (DENY, "aws sts: only get-caller-identity; no credentials.")
    if svc == "s3":
        return (ASK, asked) if op == "ls" else (DENY, f"aws s3 {op}: only `ls`; no data moves. {USER_RUNS}")
    if (svc, op) in AWS_DENY_OPS or AWS_SECRET_OP.search(op):
        return DENY, f"aws {svc} {op}: returns secrets, credentials or object data."
    if op.startswith(AWS_READ_PREFIX):
        return ASK, asked
    return DENY, f"aws {svc} {op}: not a read-only operation. {USER_RUNS}"


def terraform(tool: str, args: list[str]) -> tuple[str, str]:
    rest = [a for a in args if not a.startswith("-chdir")]
    positional = [a for a in rest if not a.startswith("-")]
    sub = positional[0] if positional else (rest[0] if rest else "")
    flags = {a.split("=")[0] for a in rest if a.startswith("-")}
    denied = f"`{tool} {sub}` changes real infrastructure or state, or isn't needed. {USER_RUNS}"
    if not rest or sub in TF_OFFLINE or (flags & TF_HELP and len(positional) <= 1):
        return "", ""
    if sub == "init":
        return (DENY, denied) if flags & {"-migrate-state", "-force-copy"} else ("", "")
    if sub == "plan":
        if "-lock=false" not in rest:
            return DENY, f"{tool} plan needs -lock=false (a lock writes to the state backend)."
        if "-out" in flags:
            return DENY, f"no {tool} plan -out: plan files hold secrets in cleartext. The user runs it if needed."
        return ASK, f"`{tool} plan` reads live state and the account: only if the user explicitly asked. {USER_RUNS}"
    if sub in ("show", "output", "state") and flags & TF_SENSITIVE:
        return DENY, f"no {tool} {sub} -json/-raw/-show-sensitive: prints sensitive values."
    if sub in ("show", "output"):
        return "", ""
    if sub in ("state", "workspace") and positional[1:2] in (["list"], ["show"]):
        return "", ""
    return DENY, denied


def cluster(tool: str, args: list[str]) -> tuple[str, str]:
    rest = iter(args)
    sub = ""
    for a in rest:
        if a in CLUSTER_FLAGS_WITH_VALUE:
            next(rest, None)
        elif not a.startswith("-"):
            sub = a
            break
    after = list(rest)
    words, values = [], iter(after)
    for a in values:  # positional words, skipping flag values (helm get -n x values y)
        if a in CLUSTER_FLAGS_WITH_VALUE:
            next(values, None)
        elif not a.startswith("-"):
            words.append(a)
    if tool == "helm" and sub == "template" and any(a.startswith("--validate") for a in after):
        return (
            ASK,
            f"`helm template --validate` contacts the live cluster: only if the user explicitly asked. {USER_RUNS}",
        )
    if not sub or sub in CLUSTER_OFFLINE[tool] or args in (["--help"], ["-h"]):
        return "", ""
    if sub not in CLUSTER_READ[tool]:
        return DENY, f"`{tool} {sub}` changes a cluster or opens a session into it. {USER_RUNS}"
    allowed = CLUSTER_ACTIONS.get(f"{tool} {sub}")
    if allowed and words and not words[0].startswith(allowed):
        return DENY, f"`{tool} {sub} {words[0]}` changes the cluster config or access. {USER_RUNS}"
    # Reads that print secret material.
    output = any(a in ("-o", "--output") or a.startswith(("-o", "--output=", "--template")) for a in after)
    resources = [r.split("/")[0] for w in words for r in w.split(",")]
    if tool == "kubectl" and sub == "get" and output and any(re.fullmatch(r"secrets?", r, re.I) for r in resources):
        return DENY, "kubectl get secret with -o prints secret values."
    if tool == "kubectl" and sub == "get" and any(a.startswith("--raw") for a in after):
        return DENY, "kubectl get --raw can read any API path, secrets included."
    if tool == "kubectl" and sub == "config" and any(a.startswith(("--raw", "--flatten")) for a in after):
        return DENY, "kubectl config view --raw/--flatten prints credentials."
    if tool == "helm" and sub == "get" and words[:1] in (["values"], ["all"], ["manifest"]):
        return DENY, f"helm get {words[0]} can print secret values."
    return ASK, f"`{tool} {sub}` reads the live cluster: only if the user explicitly asked. {USER_RUNS}"


def env_override(tokens: list[str], names: set[str]) -> str:
    """Deny reason when the command overrides where aws sends requests or what terraform runs."""
    if "aws" in names and any(t.startswith(("AWS_ENDPOINT_URL", "export AWS_ENDPOINT_URL")) for t in tokens):
        return "no AWS_ENDPOINT_URL override: it redirects signed requests."
    if names & {"terraform", "tofu"} and any("TF_CLI_ARGS" in t for t in tokens):
        return "no TF_CLI_ARGS: it injects terraform arguments."
    return ""
