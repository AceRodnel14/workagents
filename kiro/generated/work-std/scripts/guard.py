#!/usr/bin/env python3
"""PreToolUse guard for work-std: agents only edit the working tree.

Denies git commands that write history or refs or can lose uncommitted work, PR creation
through a CLI or API, git worktrees, worktree/remote agents, and publishing or sending
anything through Artifacts. The user commits and opens the PR. Cloud rules (cloud.py):
read-only aws, terraform/tofu plan and live kubectl/helm reads ask; their writes are denied.

Commands are split into shell tokens, so quoted text (grep 'git push', echo "...") is data,
while `bash -c`, `eval`, `ssh`, `$( )`, backticks and heredocs fed to a shell are checked
as commands. A guardrail, not a sandbox: git run through a variable ($g push), a script
file or another language isn't seen. Fails closed: any error blocks the tool call.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

try:
    import cloud
except Exception as exc:  # fail closed here too: a broken cloud.py must not switch the guard off
    print(f"work-std: guard error, blocked to be safe: {exc}", file=sys.stderr)
    sys.exit(2)

# Commands that run the next word as a command; `--` (aws-vault exec p -- aws ...) does too.
WRAPPERS = {"sudo", "doas", "env", "command", "exec", "time", "nohup", "timeout", "nice", "ionice", "xargs", "watch"}
FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
DASHDASH_RUNNERS = WRAPPERS | {"aws-vault", "granted", "assume"}
WRAPPER_OPTS_WITH_VALUE = {"-u", "-g", "--user", "--group", "-n", "-I", "-L", "-P", "-s", "-k", "-c", "-p"}
CWD = os.getcwd()  # the tool call's cwd, set in check()
ASKS: list[str] = []  # reasons for "ask" decisions; any deny in the same command wins

DENY = "work-std:"
COMMIT_HINT = "The user commits and opens the PR: leave the changes in the working tree and summarise them in chat."
# Always denied (unless only asking for --help).
GIT_HISTORY = set(
    "commit commit-tree push pull merge rebase cherry-pick revert am send-email request-pull update-ref "
    "send-pack fast-import reset notes replace filter-branch filter-repo restore symbolic-ref".split()
)
HELP = (["--help"], ["-h"])
# Built-in subcommands checked here or harmless; any other word may be a user alias (git ci = commit).
GIT_KNOWN = GIT_HISTORY | set(
    "config worktree stash tag branch clean checkout switch fetch reflog status diff log show blame grep "
    "ls-files ls-tree ls-remote rev-parse rev-list describe shortlog cat-file help version remote init "
    "clone add rm mv apply gc submodule bisect for-each-ref name-rev merge-base range-diff format-patch "
    "show-ref whatchanged count-objects fsck var lfs".split()
)
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}
TAG_LIST = {"-l", "--list", "--contains", "--no-contains", "--points-at", "--merged", "--no-merged"}
TAG_READ_PREFIX = ("-n", "--sort", "--format", "--column", "--no-column", "-i", "--ignore-case", "--color")
BRANCH_LIST = TAG_LIST | {"-r", "--remotes", "-a", "--all", "--show-current"}
BRANCH_WRITE_LONG = ("--delete", "--move", "--copy", "--force", "--set-upstream-to", "--unset-upstream", "--edit-desc")
BRANCH_WRITE_SHORT = set("dDmMcCfu")
CONFIG_READ = {"--get", "--get-all", "--get-regexp", "--list", "-l", "--show-origin"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "su"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2(?=\n|$)", re.S)
# Heredoc bodies are data only when they're written to a file; fed to a shell they're commands.
HEREDOC_DATA = {"cat", "tee"}
SEPARATOR = re.compile(r"[;&|()]+")
PR_API = re.compile(r"pull-?requests?|/pulls(?:/|\?|$)", re.I)
GH_PR_READ = {"view", "list", "diff", "status", "checks"}
GLAB_MR_READ = {"view", "list", "diff"}
# Prefixes, so attached values (-XPOST, -d@body.json, --data=x) count too.
HTTP_WRITE = (
    "-X",
    "--request",
    "-d",
    "--data",
    "--json",
    "-F",
    "--form",
    "-T",
    "--upload",
    "--post",
    "--method",
    "--body",
)
GH_API_WRITE = ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")
HTTP_CLIENTS = {"curl", "wget"}
HTTPIE = {"http", "https", "xh", "httpie"}
ARTIFACT_WRITE = {"publish", "delete"}
ARTIFACT_READ = {"get", "list", "query", "read", "view", "search"}


def decide(reason: str, decision: str = "deny") -> None:
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": f"{DENY} {reason}",
        }
    }
    print(json.dumps(out))
    sys.exit(0)


def strip_data_heredocs(command: str) -> str:
    def keep_or_strip(match: re.Match) -> str:
        line = command[command.rfind("\n", 0, match.start()) + 1 : match.start()]
        words = re.split(r"&&|\|\||;|\|", line)[-1].split()
        to_file = words and Path(words[0]).name in HEREDOC_DATA and "|" not in match.group(3)
        return match.group(3) if to_file else match.group(0)

    return HEREDOC.sub(keep_or_strip, command)


def tokenize(text: str) -> list[str]:
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:  # unbalanced quotes: split roughly, still check every word
        return [t.strip("'\"") for t in re.findall(r"[^\s;&|()]+|[;&|()]+", text)]


def simple_commands(command: str) -> list[list[str]]:
    text = strip_data_heredocs(command.replace("\\\n", ""))
    text = text.replace("`", " $( ").replace("\n", " ; ")
    commands, current = [], []
    for tok in tokenize(text):
        if SEPARATOR.fullmatch(tok):
            commands.append(current)
            current = []
        else:
            current.append(tok)
    commands.append(current)
    return [c for c in commands if c]


def git_violation(args: list[str]) -> str:
    """Deny reason for `git <args>` (args after the git word), else ""."""
    rest = iter(args)
    sub = ""
    for arg in rest:
        if arg in GIT_OPTS_WITH_VALUE:
            value = next(rest, "")
            if arg == "-c" and value.lower().startswith("alias."):
                return "no git aliases: they can hide a commit or push. Run the plain git command."
        elif arg.startswith("-c") and arg[2:].lower().startswith("alias."):
            return "no git aliases: they can hide a commit or push. Run the plain git command."
        elif not arg.startswith("-"):
            sub = arg
            break
    args = list(rest)
    if not sub or args in HELP:
        return ""
    if sub not in GIT_KNOWN and user_alias(sub):
        return f"`git {sub}` is a git alias, which can hide a commit or push. Run the plain git command."
    short = "".join(a[1:] for a in args if re.fullmatch(r"-[a-zA-Z]+", a))
    positional = [a for a in args if not a.startswith("-")]
    deny = f"no `git {sub}`: it changes history or refs, or can lose uncommitted work. {COMMIT_HINT}"
    if sub in GIT_HISTORY:
        return deny
    if sub == "config":
        if any(a.lower().startswith("alias.") for a in args) and not set(args) & CONFIG_READ:
            return "no git aliases: they can hide a commit or push. Run the plain git command."
        return ""
    if sub == "worktree":
        return "" if args[:1] == ["list"] else deny
    if sub == "stash":
        return "" if args[:1] in (["list"], ["show"]) else deny
    if sub == "tag":
        listing = any(a.split("=")[0] in TAG_LIST for a in args)
        if listing or all(a.startswith(TAG_READ_PREFIX) for a in args):
            return ""
        return deny
    if sub == "branch":
        if set(short) & BRANCH_WRITE_SHORT or any(a.startswith(BRANCH_WRITE_LONG) for a in args):
            return deny
        if positional and not any(a.split("=")[0] in BRANCH_LIST for a in args):
            return f"no `git branch <name>`: agents don't create branches. {COMMIT_HINT}"
        return ""
    if sub == "clean":
        return "" if "n" in short or "--dry-run" in args else deny
    if sub == "checkout":
        if "--" in args or any(a == "." or a.startswith("./") for a in positional) or set(short) & set("fbBp"):
            return deny
        # git checkout <file> discards that file's changes.
        if any(os.path.exists(os.path.join(CWD, a)) for a in positional):
            return deny
        if any(a.startswith(("--force", "--patch", "--orphan")) for a in args):
            return deny
        return ""
    if sub == "switch":
        if set(short) & set("cCf") or any(a.startswith(("--create", "--force-create", "--orphan")) for a in args):
            return f"no new branches: agents don't create refs. {COMMIT_HINT}"
        if any(a.startswith("--discard-changes") for a in args):
            return deny
        return ""
    if sub == "reflog":
        return "" if args[:1] in ([], ["show"]) or args[0].startswith("-") else deny
    if sub == "fetch" and any(":" in a and "://" not in a and "@" not in a for a in positional):
        return f"no `git fetch <src>:<dst>`: it writes a local ref. {COMMIT_HINT}"
    return ""


def pr_violation(tokens: list[str]) -> str:
    names = [Path(t).name for t in tokens]
    for cli, group, read_only in (("gh", "pr", GH_PR_READ), ("glab", "mr", GLAB_MR_READ)):
        if cli in names:
            after = tokens[names.index(cli) + 1 :]  # also gh -R owner/repo pr create
            action = after[after.index(group) + 1 : after.index(group) + 2] if group in after else []
            if action and action[0] not in read_only and after[after.index(group) + 2 :] not in HELP:
                return "no PRs or MRs; the user opens them."
    if names[0] in ("bb", "bitbucket"):
        return "no Bitbucket CLI; the user opens PRs."
    if not any(PR_API.search(t) for t in tokens):
        return ""
    if "api" in names and "gh" in names and any(t.startswith(GH_API_WRITE) for t in tokens):
        return "no PRs through an API; the user opens them."
    if set(names) & HTTP_CLIENTS and any(t.startswith(HTTP_WRITE) for t in tokens):
        return "no PRs through an API; the user opens them."
    if set(names) & HTTPIE and {"POST", "PUT", "PATCH", "DELETE"} & {t.upper() for t in tokens}:
        return "no PRs through an API; the user opens them."
    return ""


def command_positions(tokens: list[str]) -> list[int]:
    """Indexes of tokens that run as commands: the first word (after VAR=value), the word a
    wrapper runs (sudo -u x aws, timeout 5 aws, xargs -n1 aws), the word after find -exec,
    and the word after `--` for runners like aws-vault. A folder, path or search term named
    like a tool (ls aws/, rg terraform ., git diff -- terraform) is not a command."""
    positions, expect, skip = [], True, False
    first = Path(tokens[0]).name if tokens else ""
    for i, tok in enumerate(tokens):
        if skip:
            skip = False
        elif tok in FIND_EXEC or (tok == "--" and first in DASHDASH_RUNNERS):
            expect = True
        elif expect:
            if tok in WRAPPER_OPTS_WITH_VALUE:
                skip = True
            elif not (tok.startswith("-") or re.match(r"\w+=", tok) or re.fullmatch(r"[\d.]+[smhd]?", tok)):
                positions.append(i)
                expect = Path(tok).name in WRAPPERS
    return positions


def cloud_violation(tokens: list[str], names: list[str]) -> str:
    """Deny reason for aws, terraform/tofu, kubectl/helm; asks are collected in ASKS."""
    for i in command_positions(tokens):
        name = names[i]
        if name == "aws":
            decision, reason = cloud.aws(tokens[i + 1 :])
        elif name in ("terraform", "tofu"):
            decision, reason = cloud.terraform(name, tokens[i + 1 :])
        elif name in ("kubectl", "helm"):
            decision, reason = cloud.cluster(name, tokens[i + 1 :])
        else:
            continue
        if decision == cloud.DENY:
            return reason
        if decision == cloud.ASK:
            ASKS.append(reason)
    return ""


def command_violation(command: str, depth: int = 0) -> str:
    if depth > 5:
        return "command nesting too deep to check."
    commands = simple_commands(command)
    every = [t for tokens in commands for t in tokens]
    tools = {Path(tokens[i]).name for tokens in commands for i in command_positions(tokens)}
    found = cloud.env_override(every, tools)
    if found:
        return found
    for tokens in commands:
        names = [Path(t).name for t in tokens]
        # Text that runs as a command: bash -c '...', eval ..., ssh host '...', "$(...)".
        inner = []
        if set(names) & SHELLS:
            inner += [t for i, t in enumerate(tokens) if i and re.fullmatch(r"-[a-z]*c", tokens[i - 1])]
        if "eval" in names:
            inner.append(" ".join(tokens[names.index("eval") + 1 :]))
        if "ssh" in names:
            inner += [t for t in tokens[names.index("ssh") + 1 :] if " " in t]
        inner += [t.split("$(", 1)[1] for t in tokens if "$(" in t]
        for text in inner:
            found = command_violation(text, depth + 1)
            if found:
                return found
        for i, name in enumerate(names):
            if name == "git":
                found = git_violation(tokens[i + 1 :])
                if found:
                    return found
        found = pr_violation(tokens) or cloud_violation(tokens, names)
        if found:
            return found
    return ""


def violation(tool: str, data: dict) -> str:
    isolation = str(data.get("isolation") or "").lower()
    if tool == "EnterWorktree" or (tool == "Agent" and isolation in ("worktree", "remote")):
        return "no git worktrees or remote agents. Work in the user's repo folder."
    action = str(data.get("action") or "").strip().lower()
    if tool == "Artifact" and (action or "publish") in ARTIFACT_WRITE:
        return "nothing is published from work sessions. Give the result in chat or as a local file."
    if tool in ("ArtifactData", "ArtifactComments") and action not in ARTIFACT_READ:
        return "nothing is sent from work sessions. Give the result in chat or as a local file."
    command = data.get("command", "") if tool == "Bash" else ""
    if not command:
        return ""
    if not isinstance(command, str):
        raise TypeError("command is not a string")
    return command_violation(command)


def user_alias(sub: str) -> bool:
    """True when `sub` is a git alias in the user's or repo's config."""
    try:
        found = subprocess.run(
            ["git", "config", "--get", f"alias.{sub}"], cwd=CWD, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return found.returncode == 0


def check(event: dict) -> tuple[str, str]:
    """("deny"|"ask"|"", reason) for a hook event; raises on malformed input."""
    global CWD
    ASKS.clear()
    if os.path.isdir(event.get("cwd") or ""):
        CWD = event["cwd"]
    reason = violation(event.get("tool_name", ""), event.get("tool_input") or {})
    if reason:
        return "deny", reason
    if ASKS:
        return "ask", ASKS[0]
    return "", ""


def main() -> None:
    decision, reason = check(json.load(sys.stdin))
    if decision:
        decide(reason, decision)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # fail closed: exit 2 blocks the tool call
        print(f"{DENY} guard error, blocked to be safe: {exc}", file=sys.stderr)
        sys.exit(2)
