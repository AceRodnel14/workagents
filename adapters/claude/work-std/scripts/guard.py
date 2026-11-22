#!/usr/bin/env python3
"""PreToolUse guard for work-std (Claude Code entry): agents only edit the working tree.

Bash commands go through guard_rules.check_shell(); the rules (git history, PRs, cloud commands) live in
guard_rules.py and cloud.py. Claude-only tools are handled here: git worktrees (EnterWorktree), worktree or
remote agents (Agent with isolation), and publishing or sending anything through Artifacts. The user commits and
opens the PR. Fails closed: any error blocks the tool call.
"""

import json
import os
import sys

DENY = "work-std:"

try:
    import guard_rules
except Exception as exc:  # fail closed here too: a broken rules file must not switch the guard off
    print(f"{DENY} guard error, blocked to be safe: {exc}", file=sys.stderr)
    sys.exit(2)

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


def check(event: dict) -> tuple[str, str]:
    """("deny"|"ask"|"", reason) for a hook event; raises on malformed input."""
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    isolation = str(data.get("isolation") or "").lower()
    if tool == "EnterWorktree" or (tool == "Agent" and isolation in ("worktree", "remote")):
        return "deny", "no git worktrees or remote agents. Work in the user's repo folder."
    action = str(data.get("action") or "").strip().lower()
    if tool == "Artifact" and (action or "publish") in ARTIFACT_WRITE:
        return "deny", "nothing is published from work sessions. Give the result in chat or as a local file."
    if tool in ("ArtifactData", "ArtifactComments") and action not in ARTIFACT_READ:
        return "deny", "nothing is sent from work sessions. Give the result in chat or as a local file."
    command = data.get("command", "") if tool == "Bash" else ""
    if not command:
        return "", ""
    decision, reason = guard_rules.check_shell(command, event.get("cwd") or os.getcwd())
    return ("" if decision == "allow" else decision), reason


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
