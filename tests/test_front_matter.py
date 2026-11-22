"""Front matter of every generated agent, steering and rule file must be valid YAML.

No YAML parser is added (stdlib only), so this is a strict subset check: each line is `key: value` where the
value is either a plain word (letters, digits, `_ . / -`) or valid JSON (a double-quoted string, flow list/object,
bool or number), which YAML accepts as is. Claude's output keeps the verbatim description line, which Claude Code
accepts; for it only the keys are checked (the golden test covers byte-for-byte stability).
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLAIN = re.compile(r"[A-Za-z0-9_./-]+")
KEY = re.compile(r"([A-Za-z_][\w-]*):(?: (.*))?")
OUT = {
    "claude": "adapters/claude/work-std",
    "kiro": "adapters/kiro/generated",
    "antigravity": "adapters/antigravity/generated",
}
FILES = {
    "claude": ["agents/*.md"],
    "kiro": ["agents/*.md", "steering/*.md"],
    "antigravity": ["agents/*.md", "rules/*.md"],
}
EXPECTED_KEYS = {
    "claude": {"agents": {"name", "description", "model", "color"}},
    "kiro": {
        "agents": {"name", "description", "model", "tools", "resources"},
        "steering": {"inclusion"},
    },
    "antigravity": {
        "agents": {"name", "description", "model", "mainAgent", "subagent"},
        "rules": {"trigger"},
    },
}


def front_matter(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    end = text.find("\n---\n", 3)
    assert end > 0, f"{path}: front matter is not closed"
    return text[4:end].split("\n")


def parse(path: Path, strict: bool) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in front_matter(path):
        match = KEY.fullmatch(line)
        assert match, f"{path}: not a key: value line: {line!r}"
        key, value = match.group(1), match.group(2) or ""
        assert key not in result, f"{path}: duplicate key {key}"
        if strict and not PLAIN.fullmatch(value):
            try:
                json.loads(value)
            except ValueError:
                pytest.fail(f"{path}: {key} is neither a plain word nor JSON: {value[:80]!r}")
        result[key] = value
    return result


@pytest.mark.parametrize("tool", sorted(OUT))
def test_front_matter_is_valid_with_expected_keys(tool: str) -> None:
    base = ROOT / OUT[tool]
    seen = 0
    for pattern in FILES[tool]:
        for path in sorted(base.glob(pattern)):
            data = parse(path, strict=tool != "claude")
            expected = EXPECTED_KEYS[tool][path.parent.name]
            assert expected <= set(data), f"{path}: missing {sorted(expected - set(data))}"
            seen += 1
    assert seen >= 3


def test_every_description_with_a_colon_is_quoted() -> None:
    for tool in ("kiro", "antigravity"):
        for path in sorted((ROOT / OUT[tool]).glob("agents/*.md")):
            description = parse(path, strict=True)["description"]
            assert json.loads(description)  # a JSON string, even when it holds ": "
