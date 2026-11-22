"""Antigravity guard entry: pipe hook JSON in, check the decision JSON on stdout, the exit code and hooks.json."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

GENERATED = Path(__file__).resolve().parents[1] / "adapters/antigravity/generated"
GUARD = GENERATED / "work-std/scripts/antigravity_guard.py"
COMMIT = "git " + "commit -m x"


def run(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(GUARD)], input=stdin, capture_output=True, text=True, check=False)


def guard(name: str, args: object, workspace: str = "/tmp") -> dict:
    event = {
        "toolCall": {"name": name, "args": args},
        "stepIdx": 1,
        "conversationId": "c",
        "workspacePaths": [workspace],
    }
    result = run(json.dumps(event))
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("command", [COMMIT, "git push", "gh pr create", "terraform apply", "bash -c 'git push'"])
def test_run_command_denies(command: str) -> None:
    out = guard("run_command", {"CommandLine": command, "Cwd": "/tmp"})
    assert out["decision"] == "deny"
    assert out["reason"].startswith("work-std: ")


@pytest.mark.parametrize("key", ["CommandLine", "command", "commandLine"])
def test_command_key_variants(key: str) -> None:
    assert guard("run_command", {key: "git push"})["decision"] == "deny"
    assert guard("run_command", {key: "ls"}) == {"decision": "allow"}


@pytest.mark.parametrize(
    "command",
    [
        "aws s3 ls",
        "aws sts get-caller-identity",
        "terraform plan -lock=false",
        "kubectl get pods",
        "helm template x y --validate",
    ],
)
def test_cloud_reads_ask_without_the_kiro_note(command: str) -> None:
    out = guard("run_command", {"CommandLine": command})
    assert out["decision"] == "ask"
    assert out["reason"].startswith("work-std: ")
    assert "Agents don't run this" not in out["reason"]  # the approval prompt is the user's OK here
    assert "Give the user the command" not in out["reason"]
    assert "they run it" not in out["reason"]
    assert out["reason"].endswith("; the review prompt is the OK.")
    assert "only if the user explicitly asked" in out["reason"]


def test_allows() -> None:
    assert guard("run_command", {"CommandLine": "ls", "Cwd": "/tmp"}) == {"decision": "allow"}
    assert guard("run_command", {"CommandLine": "git status"}) == {"decision": "allow"}
    assert guard("view_file", {"AbsolutePath": "/home/u/repo/main.go"}) == {"decision": "allow"}
    assert guard("write_to_file", {"TargetFile": "/home/u/repo/x.go"}) == {"decision": "allow"}
    assert guard("invoke_subagent", {"role": "developer", "prompt": "x"}) == {"decision": "allow"}
    assert guard("run_command", {"CommandLine": "ls"}, workspace="/nonexistent") == {"decision": "allow"}


@pytest.mark.parametrize(
    "args", [{}, {"CommandLine": 5}, {"CommandLine": ""}, {"Cwd": "/tmp"}, {"CommandLine": ["ls"]}]
)
def test_run_command_without_command_string_denies(args: dict) -> None:
    out = guard("run_command", args)
    assert out["decision"] == "deny"
    assert "without a command" in out["reason"]


@pytest.mark.parametrize("name", ["mcp_aws_api_call", "mcp_AWS-docs_search", "MCP_my_AWS_tool"])
def test_aws_mcp_tool_names_denied(name: str) -> None:
    out = guard(name, {"service": "s3"})
    assert out["decision"] == "deny"
    assert "AWS tools" in out["reason"]


@pytest.mark.parametrize(
    "args",
    [{"ServerName": "aws-docs", "ToolName": "search"}, {"ServerName": "x", "ToolName": "AWS_call"}],
)
def test_call_mcp_tool_for_aws_denied(args: dict) -> None:
    assert guard("call_mcp_tool", args)["decision"] == "deny"


def test_other_mcp_tools_pass() -> None:
    assert guard("call_mcp_tool", {"ServerName": "postgres", "ToolName": "query"}) == {"decision": "allow"}
    assert guard("mcp_postgres_query", {"sql": "select 1"}) == {"decision": "allow"}


@pytest.mark.parametrize(
    "args",
    [
        {"Workspace": "branch"},
        {"workspace": "BRANCH"},
        {"Subagents": [{"Role": "developer", "Workspace": "inherit"}, {"Role": "devops", "Workspace": "branch"}]},
        {"specs": {"nested": {"WORKSPACE": " Branch "}}},
    ],
)
def test_invoke_subagent_branch_workspace_denied(args: dict) -> None:
    out = guard("invoke_subagent", args)
    assert out["decision"] == "deny"
    assert "branch workspace" in out["reason"]


@pytest.mark.parametrize("workspace", ["inherit", "share"])
def test_invoke_subagent_other_workspaces_pass(workspace: str) -> None:
    assert guard("invoke_subagent", {"Workspace": workspace}) == {"decision": "allow"}


@pytest.mark.parametrize(
    "stdin",
    [
        "",
        "not json",
        "[]",
        "null",
        "{}",
        '{"toolCall": []}',
        '{"toolCall": {"args": {}}}',
        '{"toolCall": {"name": 5, "args": {}}}',
        '{"toolCall": {"name": "run_command", "args": "ls"}}',
        '{"toolCall": {"name": "run_command", "args": ["ls"]}}',
    ],
)
def test_malformed_input_denies_and_exits_zero(stdin: str) -> None:
    result = run(stdin)
    assert result.returncode == 0
    assert json.loads(result.stdout)["decision"] == "deny"


def test_broken_rules_file_denies(tmp_path: Path) -> None:
    (tmp_path / "antigravity_guard.py").write_text(GUARD.read_text(encoding="utf-8"), encoding="utf-8")  # no rules
    event = {"toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}}
    result = subprocess.run(
        [sys.executable, "-I", str(tmp_path / "antigravity_guard.py")],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["decision"] == "deny"


def test_hooks_json_shape() -> None:
    hooks = json.loads((GENERATED / "hooks.json").read_text(encoding="utf-8"))
    assert hooks == {
        "work-std-guard": {
            "PreToolUse": [
                {
                    "matcher": "*",
                    "hooks": [
                        {
                            "type": "command",
                            "command": 'python3 -B "{{AGY_HOME}}/work-std/scripts/antigravity_guard.py"',
                            "timeout": 10,
                        }
                    ],
                }
            ]
        }
    }
