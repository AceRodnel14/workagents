#!/usr/bin/env python3
"""Kiro PreToolUse adapter for the work-std guard.

Kiro sends {hook_event_name, cwd, session_id, tool_name, tool_input} on stdin and blocks the
tool call on exit 2 (reason on stderr). Shell commands go through guard.check(); "ask" is a
block here because Kiro hooks can't ask. AWS MCP tools are blocked, and a shell tool call
without a readable command is blocked (fail closed). Anything else passes with no output.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PREFIX = "work-std:"
SHELL_TOOLS = {"execute_bash", "execute_pwsh", "shell"}
ASK_NOTE = "Agents don't run this in Kiro; give the user the command."


def block(message: str) -> None:
    print(f"{PREFIX} {message}", file=sys.stderr)
    sys.exit(2)


def run() -> None:
    import guard  # imported here so a broken guard fails closed through main()

    event = json.load(sys.stdin)
    if not isinstance(event, dict):
        block("hook input is not an object, blocked to be safe.")
    tool = str(event.get("tool_name") or "")
    tool_input = event.get("tool_input")
    if tool_input is None:
        tool_input = {}
    if not isinstance(tool_input, dict):
        block("tool_input is not an object, blocked to be safe.")
    lowered = tool.lower()
    if lowered.startswith("mcp_") and "aws" in lowered:
        block("AWS tools are not run by agents. Give the user the command to run.")
    command = tool_input.get("command")
    if "command" in tool_input:
        if not isinstance(command, str):
            block("command is not a string, blocked to be safe.")
        if command or lowered in SHELL_TOOLS:
            if not command:
                block("shell call without a command, blocked to be safe.")
            decision, reason = guard.check(
                {"cwd": event.get("cwd"), "tool_name": "Bash", "tool_input": {"command": command}}
            )
            if decision == "deny":
                block(reason)
            if decision == "ask":
                block(f"{reason} {ASK_NOTE}")
        return
    if lowered in SHELL_TOOLS:
        block("shell call without a command, blocked to be safe.")


def main() -> None:
    try:
        run()
    except SystemExit:
        raise
    except Exception as exc:  # fail closed: exit 2 blocks the tool call
        block(f"guard error, blocked to be safe: {exc}")


if __name__ == "__main__":
    main()
