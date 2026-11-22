"""Generated trees: no Claude-isms leak into the other tools' output, tokens are resolved, size limits hold."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ["claude", "kiro", "antigravity"]
OTHER_TOOLS = ["kiro", "antigravity"]
LEAKS = re.compile(
    r"CLAUDE_|\$\{CLAUDE|PLUGIN_ROOT|STANDARDS|Agent tool|EnterWorktree|Artifact|SendMessage|AskUserQuestion"
    r"|settings\.json|work-std:"
)
INSTALL_TOKENS = {"kiro": {"{{KIRO_HOME}}"}, "antigravity": {"{{AGY_HOME}}"}}


def mapping(tool: str) -> dict:
    return json.loads((ROOT / "adapters" / tool / "mapping.json").read_text(encoding="utf-8"))


def tree(tool: str) -> dict[str, bytes]:
    out = ROOT / mapping(tool)["out"]
    return {
        p.relative_to(out).as_posix(): p.read_bytes()
        for p in sorted(out.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def prose(tool: str) -> dict[str, str]:
    """Generated text (steering, rules, agents, hooks); the guard scripts name tools of their own."""
    return {name: data.decode("utf-8") for name, data in tree(tool).items() if not name.endswith(".py")}


@pytest.mark.parametrize("tool", OTHER_TOOLS)
def test_no_claude_isms(tool: str) -> None:
    allowed = mapping(tool)["token_allow"]
    for name, text in prose(tool).items():
        for token in allowed:
            text = text.replace(token, "")
        found = LEAKS.search(text)
        assert not found, (
            f"{tool}/{name}: {found.group(0)!r} leaked at: {text[max(0, found.start() - 60) : found.end() + 60]!r}"
        )


@pytest.mark.parametrize("tool", OTHER_TOOLS)
def test_only_install_tokens_remain(tool: str) -> None:
    for name, data in tree(tool).items():
        found = set(re.findall(r"\{\{[A-Za-z_]+\}\}", data.decode("utf-8")))
        assert found <= INSTALL_TOKENS[tool], f"{tool}/{name}: {sorted(found - INSTALL_TOKENS[tool])}"


def test_claude_has_no_standards_placeholder() -> None:
    for name, data in tree("claude").items():
        assert b"{{STANDARDS}}" not in data, name


@pytest.mark.parametrize("tool", TOOLS)
def test_all_files_are_utf8_lf_without_bom(tool: str) -> None:
    for name, data in tree(tool).items():
        assert not data.startswith(b"\xef\xbb\xbf"), name
        assert b"\r" not in data, name
        data.decode("utf-8")


def test_kiro_resources_within_limits() -> None:
    files = prose("kiro")
    checked = 0
    for name, text in files.items():
        if not name.startswith("agents/"):
            continue
        line = next(line for line in text.splitlines() if line.startswith("resources:"))
        urls = json.loads(line.split(":", 1)[1])
        sizes = []
        for url in urls:
            rel = url.removeprefix("file://~/.kiro/")
            assert rel in files, f"{name}: resource {rel} is not generated"
            sizes.append(len(files[rel]))
        assert all(size < 50000 for size in sizes), (name, sizes)
        assert sum(sizes) < 100000, (name, sizes)
        checked += 1
    assert checked == 3


def test_antigravity_rules_within_limits() -> None:
    always = 0
    seen = 0
    for name, data in tree("antigravity").items():
        if not name.startswith("rules/"):
            continue
        assert len(data) < 24000, name
        head = data.decode("utf-8").split("\n---\n")[0]
        trigger = re.search(r"^trigger: (\S+)$", head, re.M)
        assert trigger and trigger.group(1) in {"always_on", "manual", "model_decision", "glob"}, name
        if trigger.group(1) == "always_on":
            always += len(data)
        seen += 1
    assert seen == 7
    assert 0 < always < 60000


def test_antigravity_agent_front_matter() -> None:
    files = prose("antigravity")
    agents = [name for name in files if name.startswith("agents/")]
    assert len(agents) == 3
    for name in agents:
        head = files[name].split("\n---\n")[0].splitlines()
        stem = Path(name).stem
        assert f'name: "{stem}"' in head, name
        assert not any(line.startswith("tools:") for line in head), name
        lead = stem == "work-std-lead"
        assert f'model: "{"pro" if lead else "flash"}"' in head, name
        assert f"mainAgent: {'true' if lead else 'false'}" in head, name
        assert f"subagent: {'false' if lead else 'true'}" in head, name


@pytest.mark.parametrize(
    ("tool", "entries"),
    [
        ("kiro", {"agents", "hooks", "steering", "work-std"}),
        ("antigravity", {"agents", "hooks.json", "rules", "work-std"}),
    ],
)
def test_generated_top_level_layout(tool: str, entries: set[str]) -> None:
    assert {name.split("/")[0] for name in tree(tool)} == entries


def test_antigravity_core_is_the_only_always_on_rule() -> None:
    triggers = {
        name: re.search(r"^trigger: (\S+)$", text, re.M).group(1)
        for name, text in prose("antigravity").items()
        if name.startswith("rules/")
    }
    assert triggers.pop("rules/work-std-core.md") == "always_on"
    assert set(triggers.values()) == {"manual"}
