"""build.py: committed generated trees match a fresh build, and bad core/mapping input fails loudly."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build.py"
TOOLS = ["claude", "kiro", "antigravity"]
KIRO = ROOT / "adapters/kiro/generated"


def build(*args: str, root: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BUILD), "--root", str(root), *args], capture_output=True, text=True, check=False
    )


def files(base: Path) -> dict[str, bytes]:
    return {
        p.relative_to(base).as_posix(): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


@pytest.fixture
def work(tmp_path: Path) -> Path:
    """A scratch repo root holding core/ and the adapters' hand-written inputs (not generated trees)."""
    root = tmp_path / "repo"
    shutil.copytree(ROOT / "core", root / "core", ignore=shutil.ignore_patterns("__pycache__"))
    for mapping in (ROOT / "adapters").glob("*/mapping.json"):
        target = root / "adapters" / mapping.parent.name
        target.mkdir(parents=True)
        shutil.copy(mapping, target / "mapping.json")
        for extra in ("source", "extra", "scripts"):
            if (mapping.parent / extra).is_dir():
                shutil.copytree(mapping.parent / extra, target / extra, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def edit_mapping(root: Path, tool: str, change) -> None:
    path = root / "adapters" / tool / "mapping.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize("tool", TOOLS)
def test_committed_tree_matches_fresh_build(tool: str, tmp_path: Path) -> None:
    mapping = json.loads((ROOT / "adapters" / tool / "mapping.json").read_text(encoding="utf-8"))
    result = build("--tool", tool, "--out", str(tmp_path / "out"))
    assert result.returncode == 0, result.stderr
    committed = files(ROOT / mapping["out"])
    fresh = files(tmp_path / "out")
    assert sorted(fresh) == sorted(committed)  # both directions: nothing missing, nothing extra
    assert [name for name in fresh if fresh[name] != committed[name]] == []


@pytest.mark.parametrize("tool", TOOLS)
def test_output_is_clean_text(tool: str, tmp_path: Path) -> None:
    build("--tool", tool, "--out", str(tmp_path / "out"))
    for name, data in files(tmp_path / "out").items():
        assert not data.startswith(b"\xef\xbb\xbf"), name
        assert b"\r" not in data, name
        assert data.endswith(b"\n"), name
        data.decode("utf-8")


def test_check_passes_on_committed_trees() -> None:
    result = build("--check")
    assert result.returncode == 0, result.stderr


def test_check_fails_when_stale(work: Path) -> None:
    assert build("--tool", "claude", root=work).returncode == 0
    assert build("--check", "--tool", "claude", root=work).returncode == 0
    (work / "adapters/claude/work-std/standards/go.md").write_text("stale\n", encoding="utf-8")
    result = build("--check", "--tool", "claude", root=work)
    assert result.returncode == 1
    assert "standards/go.md" in result.stderr


def test_check_fails_on_extra_and_missing_files(work: Path) -> None:
    build("--tool", "claude", root=work)
    out = work / "adapters/claude/work-std"
    (out / "agents/devops.md").unlink()
    (out / "stray.txt").write_text("x\n", encoding="utf-8")
    result = build("--check", "--tool", "claude", root=work)
    assert result.returncode == 1
    assert "missing: agents/devops.md" in result.stderr
    assert "extra: stray.txt" in result.stderr


def test_build_prunes_unwritten_files(work: Path) -> None:
    build("--tool", "kiro", root=work)
    out = work / "adapters/kiro/generated"
    (out / "old").mkdir()
    (out / "old/file.md").write_text("x\n", encoding="utf-8")
    assert build("--tool", "kiro", root=work).returncode == 0
    assert not (out / "old").exists()


def test_failed_build_keeps_existing_output(work: Path) -> None:
    assert build("--tool", "kiro", root=work).returncode == 0
    out = work / "adapters/kiro/generated"
    before = files(out)
    with (work / "core/standards/go.md").open("a", encoding="utf-8") as handle:
        handle.write("\nSee {{MYSTERY}} here.\n")
    assert build("--tool", "kiro", root=work).returncode == 1
    assert files(out) == before


def test_out_refuses_non_empty_directory(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("mine\n", encoding="utf-8")
    result = build("--tool", "claude", "--out", str(out))
    assert result.returncode == 1
    assert "not empty" in result.stderr
    assert (out / "keep.txt").read_text(encoding="utf-8") == "mine\n"


def test_out_needs_tool() -> None:
    assert build("--out", "/tmp/x").returncode == 2


def test_mapping_out_must_stay_inside_adapter_dir(work: Path) -> None:
    edit_mapping(work, "claude", lambda m: m.update(out="elsewhere"))
    result = build("--tool", "claude", root=work)
    assert result.returncode == 1
    assert "inside adapters/claude" in result.stderr
    assert not (work / "elsewhere").exists()


def test_uncovered_core_file_fails_naming_it(work: Path) -> None:
    (work / "core/extra.md").write_text("x\n", encoding="utf-8")
    result = build("--tool", "claude", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "core/extra.md" in result.stderr


@pytest.mark.parametrize("tool", TOOLS)
def test_core_script_missing_from_mapping_fails_naming_it(work: Path, tool: str) -> None:
    def drop(mapping: dict) -> None:
        mapping["copy"] = [e for e in mapping["copy"] if not e[0].startswith("core/scripts")]

    edit_mapping(work, tool, drop)
    result = build("--tool", tool, "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "core/scripts/" in result.stderr


def test_unknown_model_fails_naming_role(work: Path) -> None:
    role = work / "core/roles/developer.md"
    role.write_text(role.read_text(encoding="utf-8").replace("model: sonnet", "model: haiku"), encoding="utf-8")
    result = build("--tool", "kiro", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "developer.md" in result.stderr and "haiku" in result.stderr


@pytest.mark.parametrize(("section", "key"), [("", "bogus"), ("standards", "bogus"), ("roles", "bogus")])
def test_unknown_mapping_key_fails(work: Path, section: str, key: str) -> None:
    edit_mapping(work, "claude", lambda m: (m[section] if section else m).update({key: 1}))
    result = build("--tool", "claude", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "bogus" in result.stderr


def test_mapping_naming_missing_role_fails(work: Path) -> None:
    edit_mapping(work, "claude", lambda m: m["roles"]["front_matter"].update({"ghost": {"color": "red"}}))
    result = build("--tool", "claude", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "ghost" in result.stderr


def test_unknown_placeholder_fails(work: Path) -> None:
    with (work / "core/standards/go.md").open("a", encoding="utf-8") as handle:
        handle.write("\nSee {{MYSTERY}} here.\n")
    result = build("--tool", "claude", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "{{MYSTERY}}" in result.stderr


def test_leftover_standards_placeholder_fails(work: Path) -> None:
    with (work / "core/standards/go.md").open("a", encoding="utf-8") as handle:
        handle.write("\nSee {{STANDARDS}}/Bad Name.md here.\n")
    result = build("--tool", "claude", "--out", str(work / "o"), root=work)
    assert result.returncode == 1
    assert "{{STANDARDS}}" in result.stderr


def test_new_standard_defaults_to_manual_steering(work: Path) -> None:
    (work / "core/standards/newlang.md").write_text("# New\n", encoding="utf-8")
    assert build("--tool", "kiro", "--out", str(work / "o"), root=work).returncode == 0
    assert (work / "o/steering/work-std-newlang.md").read_text(encoding="utf-8").startswith("---\ninclusion: manual\n")


def test_placeholder_forms_resolve_per_target(tmp_path: Path) -> None:
    build("--tool", "claude", "--out", str(tmp_path / "c"))
    assert "{{PLUGIN_ROOT}}/standards/go.md" in (tmp_path / "c/standards/core.md").read_text(encoding="utf-8")
    devops = (tmp_path / "c/agents/devops.md").read_text(encoding="utf-8")
    assert "${CLAUDE_PLUGIN_ROOT}/standards/core.md" in devops
    assert "all in ${CLAUDE_PLUGIN_ROOT}/standards/." in devops
    kiro = (KIRO / "agents/work-std-devops.md").read_text(encoding="utf-8")
    assert "~/.kiro/steering/work-std-core.md" in kiro
    assert "all in ~/.kiro/steering/." in kiro
    assert "work-std-aws.md (AWS)" in kiro  # bare names point at the steering files


def test_kiro_layout_and_scripts() -> None:
    names = set(files(KIRO))
    assert {f"agents/work-std-{a}.md" for a in ("lead", "developer", "devops")} <= names
    assert {f"steering/work-std-{s}.md" for s in "core go python frontend terraform aws devops kiro".split()} <= names
    scripts = {f"work-std/scripts/{s}" for s in ("kiro_guard.py", "guard_rules.py", "cloud.py")}
    assert {"hooks/work-std-guard.json", *scripts} <= names
    for name in ("guard_rules.py", "cloud.py"):
        assert (KIRO / "work-std/scripts" / name).read_bytes() == (ROOT / "core/scripts" / name).read_bytes()
        assert (ROOT / "adapters/claude/work-std/scripts" / name).read_bytes() == (
            ROOT / "core/scripts" / name
        ).read_bytes()
    assert (KIRO / "work-std/scripts/kiro_guard.py").read_bytes() == (
        ROOT / "adapters/kiro/scripts/kiro_guard.py"
    ).read_bytes()


def test_kiro_lead_is_restricted() -> None:
    head = (KIRO / "agents/work-std-lead.md").read_text(encoding="utf-8").split("---")[1]
    tools = json.loads(re.search(r"^tools: (.*)$", head, re.M).group(1))
    assert not any(t.startswith("@") or t == "*" for t in tools)
    assert [t for t in tools if t.startswith("subagent/")] == [
        "subagent/work-std-developer",
        "subagent/work-std-devops",
    ]
    permissions = json.loads(re.search(r"^permissions: (.*)$", head, re.M).group(1))
    rule = {"capability": "subagent", "match": ["work-std-developer", "work-std-devops"], "effect": "allow"}
    assert permissions == {"rules": [rule]}


def test_kiro_steering_front_matter() -> None:
    assert (KIRO / "steering/work-std-core.md").read_text(encoding="utf-8").startswith("---\ninclusion: always\n---\n")
    assert 'fileMatchPattern: ["**/*.go", "**/go.mod"]' in (KIRO / "steering/work-std-go.md").read_text(
        encoding="utf-8"
    )
    assert "inclusion: manual" in (KIRO / "steering/work-std-aws.md").read_text(encoding="utf-8")


def test_kiro_has_no_claude_leftovers_or_home_paths() -> None:
    for rel, data in files(KIRO).items():
        text = data.decode("utf-8")
        assert "/home/" not in text and "/Users/" not in text, rel
        if rel.endswith(".md"):
            for token in ("${CLAUDE_PLUGIN_ROOT}", "{{PLUGIN_ROOT}}", "{{STANDARDS}}", "work-std:", "{{KIRO_HOME}}"):
                assert token not in text, (rel, token)
    assert "{{KIRO_HOME}}" in (KIRO / "hooks/work-std-guard.json").read_text(encoding="utf-8")


def test_claude_has_no_standards_placeholder() -> None:
    for rel, data in files(ROOT / "adapters/claude/work-std").items():
        assert b"{{STANDARDS}}" not in data, rel
