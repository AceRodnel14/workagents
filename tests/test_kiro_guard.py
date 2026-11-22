"""Generated Kiro adapter: Kiro-shaped stdin in, exit code and streams out."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ADAPTER = Path(__file__).resolve().parents[1] / "adapters/kiro/generated/work-std/scripts/kiro_guard.py"


def run(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(ADAPTER)], input=stdin, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"}
    )


def event(tool: str, tool_input) -> str:
    payload = {
        "hook_event_name": "PreToolUse",
        "cwd": "/",
        "session_id": "t",
        "tool_name": tool,
        "tool_input": tool_input,
    }
    return json.dumps(payload)


@pytest.mark.parametrize("tool", ["execute_bash", "shell"])
def test_commit_blocked(tool):
    result = run(event(tool, {"command": "git commit -m x"}))
    assert result.returncode == 2
    assert result.stderr.startswith("work-std:")
    assert result.stdout == ""


def test_push_blocked():
    result = run(event("execute_bash", {"command": "git push"}))
    assert result.returncode == 2
    assert "work-std:" in result.stderr


def test_ask_becomes_block():
    result = run(event("execute_bash", {"command": "aws s3 ls"}))
    assert result.returncode == 2
    assert "work-std:" in result.stderr
    assert "give the user the command" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "stdin",
    [
        event("mcp_aws_api_call", {"service": "s3"}),
        event("mcp_AWS-docs_search", {}),
        event("execute_bash", {}),
        event("execute_pwsh", {"command": ""}),
        event("shell", {"command": 5}),
        event("read_file", {"command": ["git", "status"]}),
        event("execute_bash", "git status"),
        "not json",
        "",
        "[]",
    ],
)
def test_fails_closed(stdin):
    result = run(stdin)
    assert result.returncode == 2
    assert "work-std:" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "stdin",
    [
        event("execute_bash", {"command": "ls"}),
        event("shell", {"command": "git status"}),
        event("read_file", {"path": "README.md"}),
        event("mcp_postgres_query", {"sql": "select 1"}),
    ],
)
def test_allowed(stdin):
    result = run(stdin)
    assert result.returncode == 0
    assert result.stdout == ""
