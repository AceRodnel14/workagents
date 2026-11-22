"""work-std PreToolUse guard: pipe hook JSON in, check the decision."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "adapters/claude/work-std/scripts"


def guard(tool: str = "Bash", cwd: str = "/", **tool_input) -> str:
    event = {"tool_name": tool, "tool_input": tool_input, "cwd": cwd, "session_id": "t"}
    out = subprocess.run(
        [sys.executable, str(SCRIPTS / "guard.py")],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin"},
        check=True,
    ).stdout
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"


DENIED = [
    *(
        f"git {verb}"
        for verb in (
            "commit -m x",
            "commit-tree HEAD^{tree}",
            "push",
            "pull",
            "merge main",
            "rebase main",
            "cherry-pick abc",
            "revert abc",
            "am x.patch",
            "send-email HEAD~1",
            "request-pull v1 origin",
            "update-ref refs/heads/x HEAD",
            "send-pack origin",
            "fast-import",
            "reset --hard",
            "reset HEAD~1",
            "notes add -m x",
            "replace a b",
            "filter-branch --all",
            "filter-repo --path x",
            "worktree add ../x",
            "stash",
            "stash pop",
            "stash drop",
            "tag v1.0.0",
            "tag -d v1.0.0",
            "branch -d topic",
            "branch -D topic",
            "branch -m new",
            "branch --delete topic",
        )
    ),
    "git -C dir commit -m x",
    "git -c user.name=x push",
    "git --no-pager commit -m x",
    "cd repo && git push origin topic",
    "bash -c 'git push'",
    'sh -c "git commit -m x"',
    "env bash -c 'git commit -m x'",
    "(git push)",
    "eval 'git push'",
    "find . -exec git commit -m x \\;",
    "echo origin | xargs git push",
    "bash <<'EOF'\ngit commit -m x\nEOF",
    "cat <<'EOF' | bash\ngit push\nEOF",
    "git -c alias.x=commit x -m y",
    "git config alias.ci commit",
    "gh pr create --fill",
    "gh -R o/r pr merge 1",
    "bash -c 'gh pr create'",
    "glab mr create --title x",
    "bb pr create",
    "curl -X POST https://api.bitbucket.org/2.0/repositories/w/r/pullrequests -d @pr.json",
    "curl -X POST https://bitbucket.example.invalid/rest/api/1.0/projects/P/repos/r/pull-requests",
    "gh api -X POST repos/o/r/pulls -f title=x",
    # quoting, attached options, line continuations, wrappers
    '"git" push',
    "git 'commit' -m x",
    'git comm"it" -m x',
    "git \\\ncommit -m x",
    "git -C. commit -m x",
    "git -ccore.x=y commit -m x",
    "git --git-dir /r/.git commit -m x",
    'git -C "a b" push',
    "GIT_DIR=x git commit -m x",
    "sudo git push",
    "/usr/bin/git push",
    "bash -lc 'git push'",
    "echo $(git push)",
    'echo "$(git push)"',
    "echo `git push`",
    "ssh host 'git push'",
    "git -calias.x=commit x",
    # refs and lost work
    'git tag "v1"',
    "git tag -a v1 -m x",
    'git branch "-D" x',
    "git branch -vD x",
    "git branch --delete=x",
    "git branch newbranch",
    "git branch -u origin/x",
    "git checkout -b x",
    "git checkout -- .",
    "git checkout .",
    "git checkout -f main",
    "git switch -c x",
    "git restore .",
    "git restore --staged a.go",
    "git clean -fdx",
    "git clean -f",
    "git fetch origin main:main",
    # help flags as option values, API write variants, more ref writes
    "git commit -m -h",
    "git commit -am --help",
    "git push origin HEAD -o -h",
    "gh pr create --title --help",
    "curl -d@body.json https://api.bitbucket.org/2.0/repositories/w/r/pullrequests",
    "gh api -XPOST repos/o/r/pulls",
    "sudo curl -X POST https://api.bitbucket.org/2.0/repositories/w/r/pullrequests",
    "wget --method=POST https://api.bitbucket.org/2.0/repositories/w/r/pullrequests",
    "gh api graphql -f query='mutation{createPullRequest(input:{}){clientMutationId}}'",
    "git switch --discard-changes x",
    "git symbolic-ref HEAD refs/heads/x",
    "git reflog expire --all",
    "git reflog delete HEAD@{1}",
]

ALLOWED = [
    "git status",
    "git diff",
    "git diff --stat HEAD",
    "git log --oneline -5",
    "git fetch",
    "git show HEAD",
    "git blame main.go",
    "git worktree list",
    "git stash list",
    "git stash show",
    "git tag",
    "git tag -l 'v*'",
    "git tag --list",
    "git branch",
    "git branch -a",
    "git branch --show-current",
    "git config --get user.name",
    "gh pr view 1",
    "gh pr list",
    "glab mr view 1",
    "cat > notes.md <<'EOF'\nRun git commit -m x afterwards\nEOF",
    "tee notes.md <<'EOF'\ngit push\nEOF",
    "go test ./...",
    "terraform validate",
    "ls -la",
    # git and PR text as data
    "grep -r 'git commit' .",
    "rg 'git reset' .",
    'echo "run git push yourself"',
    "git log -S'git push'",
    "git log --oneline --grep 'git pull'",
    "git log --oneline | grep 'git reset'",
    "git grep -n 'git commit'",
    "git status # git commit later",
    "python3 - <<'EOF'\nprint('git commit')\nEOF",
    # reads and help
    "git push --help",
    "git pull -h",
    "git tag -l v1.*",
    "git tag --contains HEAD",
    "git tag --points-at HEAD",
    "git tag -n",
    "git branch -vv",
    "git branch --contains HEAD",
    "git branch -r",
    "git checkout main",
    "git switch main",
    "git clean -n",
    "git clean --dry-run -d",
    "git fetch origin",
    "git fetch git@host:o/r.git",
    "git config --get alias.co",
    "git -c core.pager=cat log",
    "gh pr checks 1",
    "gh pr create --help",
    "gh api repos/o/r/pulls",
    "curl https://api.github.com/repos/o/r/pulls/1",
    "curl https://example.com/pulls-docs -X POST",
]


@pytest.mark.parametrize("command", DENIED)
def test_denies_git_history_and_prs(command):
    assert guard(command=command) == "deny"


@pytest.mark.parametrize("command", ALLOWED)
def test_allows_reading_and_editing(command):
    assert guard(command=command) == "allow"


def test_checkout_of_an_existing_file_and_user_aliases(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "alias.ci", "commit"], check=True)
    (tmp_path / "main.go").write_text("package main\n")
    cwd = str(tmp_path)
    assert guard(cwd=cwd, command="git checkout main.go") == "deny"
    assert guard(cwd=cwd, command="git checkout main") == "allow"
    assert guard(cwd=cwd, command="git ci -m x") == "deny"
    assert guard(cwd=cwd, command="git status") == "allow"
    assert guard(cwd=cwd, command="git reflog") == "allow"


def test_worktrees_agents_and_artifacts():
    assert guard("EnterWorktree") == "deny"
    assert guard("Agent", prompt="x", isolation="worktree") == "deny"
    assert guard("Agent", prompt="x", isolation="remote") == "deny"
    assert guard("Agent", prompt="x") == "allow"
    assert guard("Artifact", file_path="/tmp/x.html") == "deny"
    assert guard("Artifact", action="publish", file_path="/tmp/x.html") == "deny"
    assert guard("Artifact", action="list") == "allow"
    assert guard("Artifact", action="delete", url="u") == "deny"
    assert guard("Artifact", action="PUBLISH", file_path="/tmp/x.html") == "deny"
    assert guard("ArtifactData", action="read_and_delete", url="u") == "deny"
    assert guard("ArtifactData", action="batch", url="u") == "deny"
    assert guard("ArtifactData", action="query", url="u") == "allow"
    assert guard("ArtifactComments", action="reply", url="u") == "deny"
    assert guard("ArtifactComments", action="list", url="u") == "allow"
    assert guard("Edit", file_path="/tmp/x.go", old_string="a", new_string="b") == "allow"


def test_fails_closed_on_bad_input():
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "guard.py")], input="not json", capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "work-std:" in result.stderr


def test_session_start_injects_core_standards():
    root = SCRIPTS.parent
    out = subprocess.run(
        [sys.executable, str(SCRIPTS / "session_start.py")],
        input="{}",
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "CLAUDE_PLUGIN_ROOT": str(root)},
        check=True,
    ).stdout
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "Working tree only" in context
    assert f"{root}/standards/go.md" in context
    assert f"{root}/standards/frontend.md" in context
    assert "{{PLUGIN_ROOT}}" not in context


def test_check_decisions(tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    import guard as g

    def check(command: str) -> tuple[str, str]:
        return g.check({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)})

    assert check("git push")[0] == "deny"
    assert check("git push")[1]
    assert check("aws s3 ls")[0] == "ask"
    assert check("ls") == ("", "")
    assert g.check({"tool_name": "Read", "tool_input": {}}) == ("", "")


def test_check_clears_asks_and_sets_cwd(tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    import guard as g
    import guard_rules as rules

    assert g.check({"tool_name": "Bash", "tool_input": {"command": "aws s3 ls"}})[0] == "ask"
    assert g.check({"tool_name": "Bash", "tool_input": {"command": "ls"}}) == ("", "")
    g.check({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp_path)})
    assert rules.CWD == str(tmp_path)
    g.check({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/nonexistent-dir"})
    assert rules.CWD == os.getcwd()  # an unusable cwd falls back to the process's own
