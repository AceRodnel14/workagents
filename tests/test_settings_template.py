"""templates/user-settings.work.json: valid JSON, and nothing in it skips the guard's prompts."""

import json
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/user-settings.work.json"
# Whole tools, shells and write-capable commands that must never be pre-approved.
FORBIDDEN = (
    "Bash",
    "Bash(*)",
    "Bash(git *)",
    "Bash(git diff",
    "Bash(git log",
    "Bash(git show",
    "Bash(aws",
    "Bash(terraform *)",
    "Bash(terraform plan",
    "Bash(tofu *)",
    "Bash(tofu plan",
    "Bash(kubectl",
    "Bash(helm",
    "Bash(bash",
    "Bash(sh ",
    "Bash(python",
    "Bash(node",
    "Bash(env",
    "Bash(xargs",
    "Bash(eval",
    "Bash(sed",
    "Bash(sort",
    "Bash(tee",
    "Bash(make",
    "Bash(docker",
    "Bash(npm",
    "Bash(find",  # -delete, -exec
    "Bash(rg",  # --pre runs a command
)


def test_template_is_valid_and_safe():
    permissions = json.loads(TEMPLATE.read_text(encoding="utf-8"))["permissions"]
    assert {"Read(~/.aws/**)", "Read(~/.ssh/**)", "Read(~/.kube/**)"} <= set(permissions["deny"])
    allow = permissions["allow"]
    assert allow
    for rule in allow:
        assert not any(rule.startswith(bad) for bad in FORBIDDEN if bad != "Bash"), rule
        assert rule != "Bash", rule
