"""guard_rules.check_shell(): table cases per rule family, independent of any tool's hook format."""

import os
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core/scripts"))

import guard_rules  # noqa: E402
from guard_rules import check_shell  # noqa: E402

COMMIT = "git " + "commit -m x"
MERGE = "git " + "merge main"


@pytest.mark.parametrize(
    ("command", "needle"),
    [
        (COMMIT, "no `git commit`"),
        ("git push", "no `git push`"),
        (MERGE, "no `git merge`"),
        ("git reset --hard", "no `git reset`"),
        ("git stash", "no `git stash`"),
        ("git tag v1.0.0", "no `git tag`"),
        ("git branch topic", "agents don't create branches"),
        ("git -c alias.ci=commit status", "no git aliases"),
        ("git worktree add ../x", "no `git worktree`"),
        ("gh pr create", "no PRs or MRs"),
        ("glab mr create", "no PRs or MRs"),
        ("bash -c 'git push'", "no `git push`"),
        ("eval git push", "no `git push`"),
        ("ssh host 'git push'", "no `git push`"),
        ("echo $(git push)", "no `git push`"),
        ("terraform apply", ""),
        ("aws s3 cp x s3://b/x", ""),
        ("kubectl delete pod x", ""),
    ],
)
def test_deny(command: str, needle: str) -> None:
    decision, reason = check_shell(command, "/")
    assert decision == "deny", (command, reason)
    assert needle in reason


@pytest.mark.parametrize(
    "command",
    [
        "aws s3 ls",
        "AWS_PROFILE=x aws sts get-caller-identity",
        "terraform plan -lock=false",
        "kubectl get pods",
        "helm list",
    ],
)
def test_ask(command: str) -> None:
    decision, reason = check_shell(command, "/")
    assert decision == "ask", (command, reason)
    assert reason


@pytest.mark.parametrize(
    "command",
    [
        "ls",
        "git status",
        "git diff --stat",
        "git log --oneline -5",
        "git branch --show-current",
        "git stash list",
        "git tag -l",
        "git push --help",
        "grep 'git push' README.md",
        "echo 'git commit'",
        "terraform fmt -check",
        "terraform validate",
        "gh pr view 3",
        "",
    ],
)
def test_allow(command: str) -> None:
    assert check_shell(command, "/") == ("allow", "")


def test_deny_wins_over_ask_in_one_command() -> None:
    assert check_shell("aws s3 ls && git push", "/")[0] == "deny"


def test_asks_do_not_leak_between_calls() -> None:
    assert check_shell("aws s3 ls", "/")[0] == "ask"
    assert check_shell("ls", "/") == ("allow", "")


def test_cwd_is_set_and_falls_back(tmp_path: Path) -> None:
    check_shell("ls", str(tmp_path))
    assert guard_rules.CWD == str(tmp_path)
    check_shell("ls", "/nonexistent-dir")
    assert guard_rules.CWD == os.getcwd()
    check_shell("ls")
    assert guard_rules.CWD == os.getcwd()


def test_checkout_of_an_existing_file_is_denied(tmp_path: Path) -> None:
    (tmp_path / "main.go").write_text("package main\n", encoding="utf-8")
    assert check_shell("git checkout main.go", str(tmp_path))[0] == "deny"
    assert check_shell("git checkout other-branch", str(tmp_path)) == ("allow", "")


@pytest.mark.parametrize("command", [None, 5, ["git", "push"], b"ls"])
def test_never_raises_and_denies_on_bad_input(command: object) -> None:
    decision, reason = check_shell(command, "/")  # type: ignore[arg-type]
    assert decision == "deny"
    assert "blocked to be safe" in reason


def test_unbalanced_quotes_are_still_checked() -> None:
    assert check_shell("echo 'oops; git push", "/")[0] == "deny"
