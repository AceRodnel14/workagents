"""Kiro build: golden tree (drift check), failure cases, lead tool restrictions."""

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kiro"))
import build  # noqa: E402

GENERATED = ROOT / "kiro/generated"


def tree(base: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(base)): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


@pytest.fixture
def sandbox(tmp_path):
    """Copy of the plugin, mapping and kiro sources to break on purpose."""
    shutil.copytree(ROOT / "plugins/work-std", tmp_path / "plugin", ignore=shutil.ignore_patterns("__pycache__"))
    kiro = tmp_path / "kiro"
    kiro.mkdir()
    shutil.copytree(ROOT / "kiro/extra", kiro / "extra")
    shutil.copy(ROOT / "kiro/kiro_guard.py", kiro / "kiro_guard.py")
    shutil.copy(ROOT / "kiro/mapping.json", kiro / "mapping.json")
    return tmp_path


def run(sandbox: Path):
    build.build(sandbox / "out", sandbox / "plugin", sandbox / "kiro/mapping.json", sandbox / "kiro")


def edit_mapping(sandbox: Path, fn) -> None:
    path = sandbox / "kiro/mapping.json"
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data))


def test_generated_matches_committed(tmp_path):
    """Drift check: run `python3 kiro/build.py` and commit when this fails."""
    build.build(tmp_path / "out")
    assert tree(tmp_path / "out") == tree(GENERATED)


def test_layout():
    names = set(tree(GENERATED))
    assert {f"agents/work-std-{a}.md" for a in ("lead", "developer", "devops")} <= names
    assert {f"steering/work-std-{s}.md" for s in "core go python frontend terraform aws devops kiro".split()} <= names
    scripts = {f"work-std/scripts/{s}" for s in ("kiro_guard.py", "guard.py", "cloud.py")}
    assert {"hooks/work-std-guard.json", *scripts} <= names


def test_scripts_are_copies():
    for name in ("guard.py", "cloud.py"):
        assert (GENERATED / "work-std/scripts" / name).read_bytes() == (
            ROOT / "plugins/work-std/scripts" / name
        ).read_bytes()
    assert (GENERATED / "work-std/scripts/kiro_guard.py").read_bytes() == (ROOT / "kiro/kiro_guard.py").read_bytes()


def test_lead_is_restricted():
    head = (GENERATED / "agents/work-std-lead.md").read_text().split("---")[1]
    tools = json.loads(re.search(r"^tools: (.*)$", head, re.M).group(1))
    assert not any(t.startswith("@") or t == "*" for t in tools)
    assert [t for t in tools if t.startswith("subagent/")] == [
        "subagent/work-std-developer",
        "subagent/work-std-devops",
    ]
    permissions = json.loads(re.search(r"^permissions: (.*)$", head, re.M).group(1))
    rule = {"capability": "subagent", "match": ["work-std-developer", "work-std-devops"], "effect": "allow"}
    assert permissions == {"rules": [rule]}


def test_no_home_paths_or_leftovers():
    for rel, data in tree(GENERATED).items():
        text = data.decode()
        assert "/home/" not in text and "/Users/" not in text, rel
        if rel.startswith(("agents/", "steering/")):
            for token in ("${CLAUDE_PLUGIN_ROOT}", "{{PLUGIN_ROOT}}", "work-std:", "{{KIRO_HOME}}"):
                assert token not in text, (rel, token)
    assert "{{KIRO_HOME}}" in (GENERATED / "hooks/work-std-guard.json").read_text()


def test_steering_front_matter():
    assert (GENERATED / "steering/work-std-core.md").read_text().startswith("---\ninclusion: always\n---\n")
    assert 'fileMatchPattern: ["**/*.go", "**/go.mod"]' in (GENERATED / "steering/work-std-go.md").read_text()
    assert "inclusion: manual" in (GENERATED / "steering/work-std-aws.md").read_text()


def test_unmapped_standard(sandbox):
    (sandbox / "plugin/standards/newlang.md").write_text("# New\n")
    with pytest.raises(build.BuildError, match="newlang"):
        run(sandbox)


def test_unknown_tool(sandbox):
    path = sandbox / "plugin/agents/developer.md"
    path.write_text(path.read_text().replace("tools: Read,", "tools: WebFetch, Read,"))
    with pytest.raises(build.BuildError, match="WebFetch"):
        run(sandbox)


def test_unknown_model(sandbox):
    path = sandbox / "plugin/agents/developer.md"
    path.write_text(path.read_text().replace("model: sonnet", "model: haiku"))
    with pytest.raises(build.BuildError, match="haiku"):
        run(sandbox)


def test_unknown_front_matter_key(sandbox):
    path = sandbox / "plugin/agents/developer.md"
    path.write_text(path.read_text().replace("color: blue", "color: blue\nmaxTurns: 3"))
    with pytest.raises(build.BuildError, match="maxTurns"):
        run(sandbox)


def test_no_tools_and_no_override(sandbox):
    edit_mapping(sandbox, lambda m: m["agents"]["lead"].pop("tools"))
    with pytest.raises(build.BuildError, match="lead.md"):
        run(sandbox)


def test_leftover_placeholder(sandbox):
    path = sandbox / "plugin/agents/developer.md"
    path.write_text(path.read_text() + "\nSee ${CLAUDE_PLUGIN_ROOT}/scripts/x.py\n")
    with pytest.raises(build.BuildError, match="CLAUDE_PLUGIN_ROOT"):
        run(sandbox)


def test_leftover_in_steering(sandbox):
    path = sandbox / "plugin/standards/go.md"
    path.write_text(path.read_text() + "\nAsk work-std:developer\n")
    with pytest.raises(build.BuildError, match="work-std:"):
        run(sandbox)


def test_kiro_home_outside_hook_file(sandbox):
    path = sandbox / "plugin/standards/go.md"
    path.write_text(path.read_text() + "\n{{KIRO_HOME}}\n")
    with pytest.raises(build.BuildError, match="KIRO_HOME"):
        run(sandbox)


def test_unmapped_hook_event(sandbox):
    path = sandbox / "plugin/hooks/hooks.json"
    data = json.loads(path.read_text())
    data["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": "x"}]}]
    path.write_text(json.dumps(data))
    with pytest.raises(build.BuildError, match="Stop"):
        run(sandbox)


def test_unmapped_hook_matcher(sandbox):
    path = sandbox / "plugin/hooks/hooks.json"
    path.write_text(path.read_text().replace("Bash|Agent", "Bash|WebFetch|Agent"))
    with pytest.raises(build.BuildError, match="WebFetch"):
        run(sandbox)


def test_unmapped_hook_command(sandbox):
    path = sandbox / "plugin/hooks/hooks.json"
    path.write_text(path.read_text().replace("scripts/guard.py", "scripts/other.py"))
    with pytest.raises(build.BuildError, match="other.py"):
        run(sandbox)


def test_failure_keeps_existing_output(sandbox):
    run(sandbox)
    before = tree(sandbox / "out")
    (sandbox / "plugin/standards/newlang.md").write_text("# New\n")
    with pytest.raises(build.BuildError):
        run(sandbox)
    assert tree(sandbox / "out") == before


def test_body_rewrite_source_must_exist(sandbox):
    edit_mapping(sandbox, lambda m: m["agents"]["lead"]["body_rewrites"].append({"from": "no such text", "to": "x"}))
    with pytest.raises(build.BuildError, match="no such text"):
        run(sandbox)
