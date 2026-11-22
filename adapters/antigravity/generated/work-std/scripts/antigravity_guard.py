#!/usr/bin/env python3
"""PreToolUse guard for work-std (Antigravity entry).

Reads the hook event (toolCall{name,args}, workspacePaths) and prints Antigravity's decision JSON on stdout:
{"decision": "deny"|"ask"|"allow", "reason": ...}. Shell commands (run_command) go through
guard_rules.check_shell(). AWS MCP tools and subagents started in a separate branch workspace are denied.
Antigravity does not document what a crashing hook does, so every error (bad stdin, unexpected shape, crash)
prints a deny. Always exits 0.
"""

import json
import os
import re
import sys

PREFIX = "work-std:"
COMMAND_KEYS = ("CommandLine", "command", "commandLine")
AWS_TOOL = re.compile(r"^mcp_.*aws", re.I)


def respond(decision: str, reason: str = "") -> None:
    out = {"decision": decision}
    if reason:
        out["reason"] = f"{PREFIX} {reason}"
    print(json.dumps(out))
    sys.exit(0)


def branch_workspace(value: object) -> bool:
    """True when any Workspace key anywhere in the specs is "branch" (any case)."""
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and key.lower() == "workspace" and str(item).strip().lower() == "branch":
                return True
            if branch_workspace(item):
                return True
    elif isinstance(value, list):
        return any(branch_workspace(item) for item in value)
    return False


def mentions_aws(args: dict) -> bool:
    return any(
        "aws" in str(args.get(key) or "").lower() for key in ("ServerName", "ToolName", "serverName", "toolName")
    )


def main() -> None:
    import cloud
    import guard_rules  # imported here so a broken rules file fails closed through the handler below

    event = json.load(sys.stdin)
    if not isinstance(event, dict):
        respond("deny", "hook event is not an object, blocked to be safe.")
    tool_call = event.get("toolCall")
    if not isinstance(tool_call, dict):
        respond("deny", "toolCall is missing or not an object, blocked to be safe.")
    name = tool_call.get("name")
    args = tool_call.get("args", {})
    if args is None:
        args = {}
    if not isinstance(name, str) or not isinstance(args, dict):
        respond("deny", "toolCall has no name or its args are not an object, blocked to be safe.")
    if AWS_TOOL.match(name) or (name == "call_mcp_tool" and mentions_aws(args)):
        respond("deny", "AWS tools are not run by agents. Give the user the command to run.")
    if name == "invoke_subagent" and branch_workspace(args):
        respond("deny", "no subagents in a separate branch workspace. Work in the user's repo folder.")
    if name != "run_command":
        respond("allow")
    command = next((args[key] for key in COMMAND_KEYS if isinstance(args.get(key), str)), None)
    if not command:
        respond("deny", "run_command without a command, blocked to be safe.")
    workspaces = event.get("workspacePaths")
    cwd = workspaces[0] if isinstance(workspaces, list) and workspaces and isinstance(workspaces[0], str) else ""
    decision, reason = guard_rules.check_shell(command, cwd or os.getcwd())
    if decision == "deny":
        respond("deny", reason)
    if decision == "ask":
        # Antigravity shows its own review prompt: the user's approval there is the OK, so the shared
        # "give the user the command; they run it" hand-off does not apply.
        reason = reason.removesuffix(" " + cloud.USER_RUNS).rstrip(".")
        respond("ask", f"{reason}; the review prompt is the OK.")
    respond("allow")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as exc:  # fail closed: an error must not let a call through
        respond("deny", f"guard error, blocked to be safe: {exc}")
