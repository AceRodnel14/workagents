#!/usr/bin/env python3
"""Generate the Kiro CLI v3 config from the work-std plugin.

Usage: python3 kiro/build.py [--out DIR]   (default kiro/generated; DIR is deleted and rewritten)

Output (install.sh copies it into ~/.kiro):
  agents/work-std-<agent>.md, steering/work-std-<name>.md, hooks/work-std-guard.json,
  work-std/scripts/{kiro_guard.py,guard.py,cloud.py}
Fails with a non-zero exit naming the item when the plugin has something the mapping doesn't cover.
"""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIRO = ROOT / "kiro"
PLUGIN = ROOT / "plugins/work-std"
STEERING_DIR = "~/.kiro/steering"
SCRIPTS = ("guard.py", "cloud.py")
LEFTOVERS = ("${CLAUDE_PLUGIN_ROOT}", "{{PLUGIN_ROOT}}", "work-std:")
STANDARD_REF = re.compile(r"\{\{PLUGIN_ROOT\}\}/standards/([\w-]+)\.md")
AGENT_STANDARD_REF = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/standards/([\w-]+)\.md")
AGENT_DIR_REF = re.compile(r"(all in )\$\{CLAUDE_PLUGIN_ROOT\}/standards/(?=[.\s])")
AGENT_REF = re.compile(r"work-std:([\w-]+)")


class BuildError(Exception):
    pass


def js(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def check_leftovers(item: str, text: str, allow_kiro_home: bool = False) -> None:
    for token in (*LEFTOVERS, *(() if allow_kiro_home else ("{{KIRO_HOME}}",))):
        if token in text:
            raise BuildError(f"{item}: leftover {token}")


def split_front_matter(item: str, text: str) -> tuple[dict[str, str], str]:
    lines = text.split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise BuildError(f"{item}: no front matter")
    end = lines.index("---", 1)
    meta = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise BuildError(f"{item}: bad front matter line {line!r}")
        meta[key.strip()] = value.strip()
    return meta, "\n".join(lines[end + 1 :]).strip("\n")


def steering_files(plugin: Path, mapping: dict, extra: Path) -> dict[str, str]:
    files = {}
    entries = mapping["steering"]
    standards = sorted(p.stem for p in (plugin / "standards").glob("*.md"))
    for name in standards:
        if name not in entries:
            raise BuildError(f"standards/{name}.md: no steering entry in mapping.json")
    for name in sorted(entries):
        if name not in standards:
            raise BuildError(f"steering {name}: no standards/{name}.md")
        entry = entries[name]
        inclusion = entry["inclusion"]
        head = ["---", f"inclusion: {inclusion}"]
        if inclusion == "fileMatch":
            head.append(f"fileMatchPattern: {js(entry['fileMatchPattern'])}")
        elif inclusion not in ("always", "manual"):
            raise BuildError(f"steering {name}: unknown inclusion {inclusion}")
        head.append("---")
        body = (plugin / "standards" / f"{name}.md").read_text(encoding="utf-8")
        item = f"steering/work-std-{name}.md"
        body = STANDARD_REF.sub(lambda m: f"{STEERING_DIR}/work-std-{m.group(1)}.md", body)
        check_leftovers(item, body)
        files[item] = "\n".join(head) + "\n\n" + body.strip("\n") + "\n"
    for path in sorted((extra / "steering").glob("*")):
        text = path.read_text(encoding="utf-8")
        check_leftovers(f"steering/{path.name}", text)
        files[f"steering/{path.name}"] = text
    return files


def agent_files(plugin: Path, mapping: dict, steering: set[str]) -> dict[str, str]:
    files = {}
    standards = {p.stem for p in (plugin / "standards").glob("*.md")}
    bare = re.compile(r"(?<![\w/.-])(" + "|".join(sorted(map(re.escape, standards))) + r")\.md")
    for path in sorted((plugin / "agents").glob("*.md")):
        item = f"agents/{path.name}"
        meta, body = split_front_matter(item, path.read_text(encoding="utf-8"))
        override = mapping["agents"].get(meta.get("name", ""), {})
        for key in meta:
            if key not in ("name", "description", "model", "tools") and key not in mapping["frontmatter_drop"]:
                raise BuildError(f"{item}: unknown front matter key {key}")
        for key in ("name", "description", "model"):
            if key not in meta:
                raise BuildError(f"{item}: missing front matter key {key}")
        if meta["model"] not in mapping["models"]:
            raise BuildError(f"{item}: unknown model {meta['model']}")
        if "tools" in meta:
            tools = []
            for tool in (t.strip() for t in meta["tools"].split(",") if t.strip()):
                if tool not in mapping["tools"]:
                    raise BuildError(f"{item}: unknown tool {tool}")
                if mapping["tools"][tool] not in tools:
                    tools.append(mapping["tools"][tool])
        elif "tools" in override:
            tools = override["tools"]
        else:
            raise BuildError(f"{item}: no tools in the agent file and no override in mapping.json")
        resources = []
        for name in override.get("resources", []):
            if f"steering/work-std-{name}.md" not in steering:
                raise BuildError(f"{item}: resource {name} has no steering file")
            resources.append(f"file://{STEERING_DIR}/work-std-{name}.md")
        head = [
            "---",
            f"name: {js(mapping['agent_name'].format(name=meta['name']))}",
            f"description: {js(override.get('description', meta['description']))}",
            f"model: {js(mapping['models'][meta['model']])}",
            f"tools: {js(tools)}",
        ]
        if resources:
            head.append(f"resources: {js(resources)}")
        if "permissions" in override:
            head.append(f"permissions: {js(override['permissions'])}")
        head.append("---")
        for rewrite in override.get("body_rewrites", []):
            if rewrite["from"] not in body:
                raise BuildError(f"{item}: body rewrite source not found: {rewrite['from']!r}")
            body = body.replace(rewrite["from"], rewrite["to"])
        body = AGENT_DIR_REF.sub(rf"\1{STEERING_DIR}/", body)
        body = AGENT_STANDARD_REF.sub(lambda m: f"{STEERING_DIR}/work-std-{m.group(1)}.md", body)
        body = bare.sub(lambda m: f"work-std-{m.group(1)}.md", body)
        body = AGENT_REF.sub(lambda m: mapping["agent_name"].format(name=m.group(1)), body)
        check_leftovers(item, body)
        files[f"agents/{mapping['agent_name'].format(name=meta['name'])}.md"] = "\n".join(head) + "\n\n" + body + "\n"
    return files


def hook_file(plugin: Path, mapping: dict) -> str:
    cfg = mapping["hooks"]
    source = json.loads((plugin / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
    out = []
    for event in sorted(source):
        target = cfg["events"].get(event)
        if target is None:
            raise BuildError(f"hooks.json: unmapped event {event}")
        if target == "drop":
            continue
        for group in source[event]:
            for name in group.get("matcher", "").split("|"):
                if name not in mapping["tools"] and name not in cfg["claude_only_matchers"]:
                    raise BuildError(f"hooks.json: unmapped matcher tool {name}")
            for hook in group["hooks"]:
                matches = [k for k in cfg["commands"] if k in hook.get("command", "")]
                if len(matches) != 1:
                    raise BuildError(f"hooks.json: unmapped command {hook.get('command')}")
                for entry in cfg["commands"][matches[0]]:
                    out.append(
                        {
                            "name": entry["name"],
                            "trigger": target,
                            "matcher": entry["matcher"],
                            "action": {"type": "command", "command": cfg["command"]},
                            "timeout": cfg["timeout"],
                        }
                    )
    return json.dumps({"version": "v1", "hooks": out}, indent=2, ensure_ascii=False) + "\n"


def generate(plugin: Path = PLUGIN, mapping_path: Path = KIRO / "mapping.json", kiro: Path = KIRO) -> dict[str, bytes]:
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    files = steering_files(plugin, mapping, kiro / "extra")
    files |= agent_files(plugin, mapping, set(files))
    files["hooks/work-std-guard.json"] = hook_file(plugin, mapping)
    out = {path: text.encode() for path, text in files.items()}
    out["work-std/scripts/kiro_guard.py"] = (kiro / "kiro_guard.py").read_bytes()
    for name in SCRIPTS:
        out[f"work-std/scripts/{name}"] = (plugin / "scripts" / name).read_bytes()
    return out


def build(out: Path, plugin: Path = PLUGIN, mapping_path: Path = KIRO / "mapping.json", kiro: Path = KIRO) -> None:
    files = generate(plugin, mapping_path, kiro)  # everything is checked before anything is deleted
    out = out.resolve()
    if out == ROOT or out in ROOT.parents:
        raise BuildError(f"refusing to delete {out}")
    if out.exists():
        shutil.rmtree(out)
    for rel in sorted(files):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[rel])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=KIRO / "generated")
    args = parser.parse_args()
    try:
        build(args.out)
    except BuildError as exc:
        print(f"build error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
