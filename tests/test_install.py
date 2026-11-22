"""install.sh: copies the generated trees into a temp HOME, fills tokens, prunes, never touches unrelated files."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.sh"
TOKEN = re.compile(r"\{\{(KIRO_HOME|AGY_HOME)\}\}")

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not installed")


def install(home: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    full_env = {**os.environ, "HOME": str(home), **env}
    for name in ("KIRO_HOME", "AGY_HOME"):
        if name not in env:
            full_env.pop(name, None)
    return subprocess.run(["bash", str(INSTALL), *args], capture_output=True, text=True, env=full_env, check=False)


def digest(base: Path) -> dict[str, str]:
    return {
        p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }


def generated(tool: str) -> set[str]:
    base = ROOT / f"adapters/{tool}/generated"
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def test_usage_errors_exit_2(home: Path) -> None:
    assert install(home).returncode == 2
    assert install(home, "bogus").returncode == 2
    result = install(home, "kiro", "extra")
    assert result.returncode == 2
    assert "usage: ./install.sh claude|kiro|antigravity" in result.stderr or "usage:" in result.stderr
    assert not (home / ".kiro").exists()


def test_kiro_installs_filled_tree(home: Path) -> None:
    result = install(home, "kiro")
    assert result.returncode == 0, result.stderr
    assert f"Installed work-std into {home / '.kiro'}." in result.stdout
    assert "chat.defaultAgent work-std-lead" in result.stdout
    target = home / ".kiro"
    assert set(digest(target)) == generated("kiro")
    for path in target.rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            assert not TOKEN.search(path.read_text(encoding="utf-8")), path
    hooks = json.loads((target / "hooks/work-std-guard.json").read_text(encoding="utf-8"))
    commands = {h["action"]["command"] for h in hooks["hooks"]}
    assert commands == {f'python3 -B "{target}/work-std/scripts/kiro_guard.py"'}


def test_kiro_rerun_is_idempotent(home: Path) -> None:
    assert install(home, "kiro").returncode == 0
    first = digest(home / ".kiro")
    assert install(home, "kiro").returncode == 0
    assert digest(home / ".kiro") == first


def test_kiro_prunes_stale_files_and_keeps_unrelated(home: Path) -> None:
    assert install(home, "kiro").returncode == 0
    target = home / ".kiro"
    stale = [
        "steering/work-std-old.md",
        "agents/work-std-old.md",
        "hooks/work-std-old.json",
        "work-std/scripts/guard.py",  # the pre-1.0 Claude-entry copy
        "work-std/scripts/old.py",
    ]
    unrelated = {
        "steering/mine.md": b"my steering\n",
        "agents/mine.md": b"my agent\n",
        "hooks/other.json": b'{"version": "v1", "hooks": []}\n',
        "settings/mcp.json": b'{"mcpServers": {}}\n',
        "settings/permissions.yaml": b"rules: []\n",
    }
    for rel in stale:
        (target / rel).write_text("old\n", encoding="utf-8")
    for rel, data in unrelated.items():
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        (target / rel).write_bytes(data)
    result = install(home, "kiro")
    assert result.returncode == 0, result.stderr
    for rel in stale:
        assert not (target / rel).exists(), rel
    for rel, data in unrelated.items():
        assert (target / rel).read_bytes() == data, rel
    assert set(digest(target)) == generated("kiro") | set(unrelated)


def test_kiro_honours_kiro_home(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "custom"
    result = install(home, "kiro", KIRO_HOME=str(target))
    assert result.returncode == 0, result.stderr
    assert (target / "agents/work-std-lead.md").is_file()
    assert not (home / ".kiro").exists()
    assert str(target) in (target / "hooks/work-std-guard.json").read_text(encoding="utf-8")


def test_antigravity_installs_filled_tree(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "agy"
    result = install(home, "antigravity", AGY_HOME=str(target))
    assert result.returncode == 0, result.stderr
    assert re.search(r"antigravity: \d+ written, \d+ unchanged, \d+ pruned", result.stdout)
    assert "next: select work-std-lead in /agents" in result.stdout
    installed = set(digest(target))
    assert generated("antigravity") <= installed
    assert installed - generated("antigravity") <= {"work-std/hooks.installed.json"}
    for path in target.rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            assert not TOKEN.search(path.read_text(encoding="utf-8")), path
    hooks = json.loads((target / "hooks.json").read_text(encoding="utf-8"))
    handler = hooks["work-std-guard"]["PreToolUse"][0]["hooks"][0]
    assert handler["command"] == f'python3 -B "{target}/work-std/scripts/antigravity_guard.py"'
    for name in ("GEMINI.md", "AGENTS.md", "antigravity-cli/settings.json"):
        assert not (target / name).exists()


def test_antigravity_rerun_is_idempotent(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "agy"
    assert install(home, "antigravity", AGY_HOME=str(target)).returncode == 0
    first = digest(target)
    assert install(home, "antigravity", AGY_HOME=str(target)).returncode == 0
    assert digest(target) == first


def test_antigravity_prunes_stale_files_and_keeps_unrelated(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "agy"
    assert install(home, "antigravity", AGY_HOME=str(target)).returncode == 0
    stale = ["rules/work-std-old.md", "agents/work-std-old.md", "work-std/scripts/old.py"]
    unrelated = {
        "rules/mine.md": b"my rule\n",
        "agents/mine.md": b"my agent\n",
        "GEMINI.md": b"mine\n",
        "mcp_config.json": b'{"mcpServers": {}}\n',
    }
    for rel in stale:
        (target / rel).write_text("old\n", encoding="utf-8")
    for rel, data in unrelated.items():
        (target / rel).write_bytes(data)
    result = install(home, "antigravity", AGY_HOME=str(target))
    assert result.returncode == 0, result.stderr
    for rel in stale:
        assert not (target / rel).exists(), rel
    for rel, data in unrelated.items():
        assert (target / rel).read_bytes() == data, rel


def test_antigravity_foreign_hooks_json_is_left_untouched(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "agy"
    target.mkdir()
    foreign = b'{"my-hook": {"PreToolUse": []}}\n'
    (target / "hooks.json").write_bytes(foreign)
    result = install(home, "antigravity", AGY_HOME=str(target))
    assert result.returncode == 1
    assert (target / "hooks.json").read_bytes() == foreign
    assert "exists and was not written by this installer" in result.stderr
    assert "Merge these entries into it by hand" in result.stderr
    assert "antigravity:" in result.stdout and "next:" not in result.stdout
    assert generated("antigravity") - {"hooks.json"} <= set(digest(target))  # the rest is still installed


@pytest.mark.parametrize("bad", ["$x", "a`b", 'a"b', "a\\b", "a\nb"])
def test_antigravity_refuses_unsafe_target(tmp_path: Path, home: Path, bad: str) -> None:
    result = install(home, "antigravity", AGY_HOME=str(tmp_path / bad))
    assert result.returncode == 1
    assert not (tmp_path / bad).exists()


def test_stale_generated_tree_refuses_to_install(tmp_path: Path, home: Path) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".ruff_cache"))
    (repo / "adapters/kiro/generated/steering/work-std-go.md").write_text("stale\n", encoding="utf-8")
    result = subprocess.run(
        ["bash", str(repo / "install.sh"), "kiro"],
        capture_output=True,
        text=True,
        env={**os.environ, "HOME": str(home), "KIRO_HOME": str(tmp_path / "k")},
        check=False,
    )
    assert result.returncode == 1
    assert "python3 build.py --check failed" in result.stderr
    assert not (tmp_path / "k").exists()


FAKE_CLAUDE = """#!/bin/sh
echo "$@" >> "$FAKE_CLAUDE_LOG"
case "$*" in
  "plugin marketplace list") printf '%s\\n' "$FAKE_MARKETPLACES" ;;
esac
exit 0
"""


def run_claude(tmp_path: Path, home: Path, marketplaces: str) -> tuple[subprocess.CompletedProcess, list[str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "claude"
    fake.write_text(FAKE_CLAUDE, encoding="utf-8")
    fake.chmod(0o755)
    log = tmp_path / "claude.log"
    result = install(
        home,
        "claude",
        PATH=f"{bin_dir}:{os.environ['PATH']}",
        FAKE_CLAUDE_LOG=str(log),
        FAKE_MARKETPLACES=marketplaces,
    )
    return result, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_claude_first_install_adds_marketplace_and_plugin(tmp_path: Path, home: Path) -> None:
    result, calls = run_claude(tmp_path, home, "other-market")
    assert result.returncode == 0, result.stderr
    assert "Done. Start a new Claude Code session to load work-std." in result.stdout
    assert calls == [
        "plugin marketplace list",
        f"plugin marketplace add {ROOT}",
        "plugin install work-std@workagents",
    ]


def test_claude_rerun_updates_marketplace_and_plugin(tmp_path: Path, home: Path) -> None:
    result, calls = run_claude(tmp_path, home, "workagents")
    assert result.returncode == 0, result.stderr
    assert calls == [
        "plugin marketplace list",
        "plugin marketplace update workagents",
        "plugin update work-std@workagents",
    ]


def test_claude_missing_cli_fails(home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "python3", "dirname"):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    result = install(home, "claude", PATH=str(bin_dir))
    assert result.returncode == 1
    assert "claude not found" in result.stderr
