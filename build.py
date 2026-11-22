#!/usr/bin/env python3
"""Build each tool's generated tree from the tool-agnostic core/ and adapters/<tool>/mapping.json.

    python3 build.py                  build every adapter into its "out" directory
    python3 build.py --tool claude    build one adapter
    python3 build.py --tool claude --out DIR   build into DIR instead
    python3 build.py --check          exit 1 if a committed generated tree is stale

Output is deterministic (sorted, LF, UTF-8 without BOM, trailing newline) and files in the out
directory that the build does not write are removed. See adapters/<tool>/mapping.json for keys.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLACEHOLDER = re.compile(r"\{\{STANDARDS\}\}/([a-z0-9<>-]+)\.md")
BARE_DIR = re.compile(r"\{\{STANDARDS\}\}/(?=[.\s])")  # "all in {{STANDARDS}}/." names the directory
TOKEN = re.compile(r"\{\{[A-Za-z_]+\}\}")
FRONT_KEY = re.compile(r"^([A-Za-z_][\w-]*):")
SIMPLE = re.compile(r"^[A-Za-z][\w./-]*$")
# Install-time tokens each tool's output may keep (install.sh fills them in).
TOOL_TOKENS = {
    "claude": {"{{PLUGIN_ROOT}}"},
    "kiro": {"{{KIRO_HOME}}"},
    "antigravity": {"{{AGY_HOME}}"},
}
TOP_KEYS = {"tool", "out", "standards", "roles", "rewrites", "append", "copy", "files", "token_allow"}
STANDARDS_KEYS = {"dest", "ref", "front_matter"}
ROLES_KEYS = {"dest", "ref", "models", "front_matter", "quote_front_matter", "json_values", "bare_ref"}


class BuildError(Exception):
    pass


def is_cache(path: Path) -> bool:
    return "__pycache__" in path.parts


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        raise BuildError(f"{path}: UTF-8 BOM")
    if b"\r" in data:
        raise BuildError(f"{path}: CR characters (LF line endings only)")
    return data.decode("utf-8")


def check_keys(where: str, got: dict, allowed: set[str]) -> None:
    unknown = sorted(set(got) - allowed)
    if unknown:
        raise BuildError(f"{where}: unknown keys {unknown}")


def emit_value(value: object, always_json: bool = False) -> str:
    # {"raw": "text"} is written as is; plain words stay bare ("color: blue") unless always_json;
    # everything else is a JSON flow value.
    if isinstance(value, dict) and list(value) == ["raw"] and isinstance(value["raw"], str):
        return value["raw"]
    if not always_json and isinstance(value, str) and SIMPLE.match(value) and value not in ("true", "false", "null"):
        return value
    return json.dumps(value, ensure_ascii=False)


def merged_front_matter(table: dict, name: str, default_key: str, where: str) -> dict:
    """Mapping-added keys for one file: "*" defaults, then the file's own entries ("key+" appends)."""
    result: dict = {}
    for key in ("*", default_key, name):
        if not key or key not in table:
            continue
        entry = table[key]
        if not isinstance(entry, dict):
            raise BuildError(f"{where}.front_matter[{key!r}] must be an object")
        for field, value in entry.items():
            if isinstance(value, str):
                value = value.replace("{name}", name)  # e.g. "platform-std-{name}"
            if field.endswith("+"):
                base = field[:-1]
                current = result.get(base, [])
                if not isinstance(current, list) or not isinstance(value, list):
                    raise BuildError(f"{where}: {field!r} needs lists")
                result[base] = current + value
            else:
                result[field] = value
    return result


def split_front_matter(text: str, path: Path) -> tuple[list[str], str]:
    if not text.startswith("---\n"):
        return [], text
    end = text.find("\n---\n", 3)
    if end < 0:
        raise BuildError(f"{path}: unterminated front matter")
    return text[4:end].split("\n"), text[end + 5 :]


def quote_plain(line: str, always_json: bool) -> str:
    """Re-emit a core "key: value" line with a JSON double-quoted value unless the value is a plain word."""
    match = FRONT_KEY.match(line)
    if not match:
        return line
    value = line.split(":", 1)[1].strip()
    return f"{match.group(1)}: {emit_value(value, always_json)}"


def render_front_matter(
    core_lines: list[str],
    extra: dict,
    models: dict | None,
    path: Path,
    quote: bool = False,
    always_json: bool = False,
) -> list[str]:
    """Front matter lines: core lines (optionally re-quoted), the model swapped, mapping keys added or replaced."""
    lines = []
    for line in core_lines:
        match = FRONT_KEY.match(line)
        if match and match.group(1) == "model" and models is not None:
            value = line.split(":", 1)[1].strip()
            if value not in models:
                raise BuildError(f"{path}: model {value!r} is not in the mapping's models")
            lines.append(f"model: {emit_value(models[value], always_json)}")
        else:
            lines.append(quote_plain(line, always_json) if quote else line)
    for key, value in extra.items():
        new = f"{key}: {emit_value(value, always_json)}"
        for i, line in enumerate(lines):
            match = FRONT_KEY.match(line)
            if match and match.group(1) == key:
                lines[i] = new
                break
        else:
            lines.append(new)
    return lines


def apply_refs(text: str, ref: str) -> str:
    text = PLACEHOLDER.sub(lambda m: ref.replace("{name}", m.group(1)), text)
    return BARE_DIR.sub(ref.rsplit("/", 1)[0] + "/", text)


def copy_entries(root: Path, src: str, dest: str) -> list[tuple[str, Path]]:
    """(published path, source file) for one copy entry."""
    source = root / src
    if source.is_dir():
        base = "" if dest in (".", "") else dest.strip("/") + "/"
        return [
            (base + f.relative_to(source).as_posix(), f)
            for f in sorted(source.rglob("*"))
            if f.is_file() and not is_cache(f)
        ]
    if source.is_file():
        target = dest + source.name if dest.endswith("/") else dest
        return [(target, source)]
    raise BuildError(f"copy source not found: {src}")


def build_tool(root: Path, tool: str) -> tuple[Path, dict[str, tuple[bytes, int]]]:
    """(out directory, {published path: (bytes, mode)}) for one adapter."""
    mapping_path = root / "adapters" / tool / "mapping.json"
    try:
        mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BuildError(f"{mapping_path}: {exc}") from exc
    check_keys(str(mapping_path), mapping, TOP_KEYS)
    if mapping.get("tool") != tool:
        raise BuildError(f"{mapping_path}: tool must be {tool!r}")
    standards = mapping.get("standards", {})
    roles = mapping.get("roles", {})
    check_keys("standards", standards, STANDARDS_KEYS)
    check_keys("roles", roles, ROLES_KEYS)
    append = mapping.get("append", {})
    for key in ("dest", "ref"):
        if key not in standards:
            raise BuildError(f"standards.{key} is required")
    for key in ("dest", "models"):
        if key not in roles:
            raise BuildError(f"roles.{key} is required")
    roles_ref = roles.get("ref", standards["ref"])
    models = roles["models"]

    core = root / "core"
    core_standards = {p.stem: p for p in sorted((core / "standards").glob("*.md"))}
    core_roles = {p.stem: p for p in sorted((core / "roles").glob("*.md"))}
    for table, names, label in (
        (standards.get("front_matter", {}), core_standards, "standards"),
        (roles.get("front_matter", {}), core_roles, "roles"),
    ):
        for key in table:
            if key != "*" and key not in names and not (label == "standards" and key == "core"):
                raise BuildError(f"{label}.front_matter names {key!r}, which is not in core/{label}")
    for key in append:
        if key not in core_standards:
            raise BuildError(f"append names {key!r}, which is not in core/standards")

    out: dict[str, tuple[bytes, int]] = {}

    def put(path: str, data: bytes, mode: int = 0o644) -> None:
        if path in out:
            raise BuildError(f"two sources write {path}")
        out[path] = (data, mode)

    bare = None
    if roles.get("bare_ref"):  # role text names standards without a path ("aws.md"): point them at the tool's file
        names = "|".join(sorted(map(re.escape, core_standards)))
        bare = re.compile(r"(?<![\w/.-])(" + names + r")\.md")

    def finish(text: str, where: str, ref: str, bare_ref: str = "") -> bytes:
        text = apply_refs(text, ref)
        if "{{STANDARDS}}" in text:
            raise BuildError(f"{where}: leftover {{{{STANDARDS}}}} placeholder")
        for old, new in mapping.get("rewrites", []):
            text = text.replace(old, new)
        if bare and bare_ref:
            text = bare.sub(lambda m: bare_ref.replace("{name}", m.group(1)), text)
        return (text.rstrip("\n") + "\n").encode("utf-8")

    for name, path in core_standards.items():
        text = read_text(path)
        if text.startswith("---\n"):
            raise BuildError(f"{path}: standards carry no front matter in core")
        extra = merged_front_matter(standards.get("front_matter", {}), name, name, "standards")
        extra_lines = render_front_matter([], extra, None, path)
        if extra_lines:
            text = "---\n" + "\n".join(extra_lines) + "\n---\n\n" + text
        if name in append:
            text = text.rstrip("\n") + "\n\n" + read_text(root / append[name]).lstrip("\n")
        put(standards["dest"].replace("{name}", name), finish(text, str(path), standards["ref"]))

    for name, path in core_roles.items():
        core_lines, body = split_front_matter(read_text(path), path)
        extra = merged_front_matter(roles.get("front_matter", {}), name, "", "roles")
        lines = render_front_matter(
            core_lines,
            extra,
            models,
            path,
            bool(roles.get("quote_front_matter") or roles.get("json_values")),
            bool(roles.get("json_values")),
        )
        text = "---\n" + "\n".join(lines) + "\n---\n" + body
        put(roles["dest"].replace("{name}", name), finish(text, str(path), roles_ref, roles.get("bare_ref", "")))

    copied: set[Path] = set()
    for src, dest in mapping.get("copy", []):
        for published, source in copy_entries(root, src, dest):
            put(published, source.read_bytes(), 0o755 if source.stat().st_mode & 0o100 else 0o644)
            copied.add(source)
    for published, literal in mapping.get("files", {}).items():
        put(published, (json.dumps(literal, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    for path in sorted(core.rglob("*")):
        if not path.is_file() or is_cache(path):
            continue
        rel = path.relative_to(core)
        if rel.parts[0] in ("standards", "roles") and rel.suffix == ".md" and len(rel.parts) == 2:
            continue
        if path not in copied:
            raise BuildError(f"core file not covered by {tool}'s mapping: core/{rel.as_posix()}")

    allowed = TOOL_TOKENS.get(tool, set())
    for published, (data, _) in out.items():
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BuildError(f"{published}: not UTF-8") from exc
        for token in sorted(set(TOKEN.findall(text)) - allowed):
            raise BuildError(f"{published}: unknown placeholder {token}")
    out_dir = (root / mapping["out"]).resolve()
    if not out_dir.is_relative_to((root / "adapters" / tool).resolve()):
        raise BuildError(f"{mapping_path}: out must be inside adapters/{tool}/")
    return out_dir, out


def tree_differences(out_dir: Path, files: dict[str, tuple[bytes, int]]) -> list[str]:
    problems = []
    for rel, (data, mode) in sorted(files.items()):
        target = out_dir / rel
        if not target.is_file():
            problems.append(f"missing: {rel}")
        elif target.read_bytes() != data:
            problems.append(f"differs: {rel}")
        elif (target.stat().st_mode & 0o111 != 0) != (mode & 0o111 != 0):
            problems.append(f"mode differs: {rel}")
    if out_dir.is_dir():
        for path in sorted(out_dir.rglob("*")):
            if path.is_file() and not is_cache(path) and path.relative_to(out_dir).as_posix() not in files:
                problems.append(f"extra: {path.relative_to(out_dir).as_posix()}")
    return problems


def write_tree(out_dir: Path, files: dict[str, tuple[bytes, int]]) -> None:
    for rel, (data, mode) in files.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)
        target.chmod(mode)
    if out_dir.is_dir():
        for path in sorted(out_dir.rglob("*"), reverse=True):
            if path.is_file() and path.relative_to(out_dir).as_posix() not in files:
                path.unlink()
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()


def adapters(root: Path) -> list[str]:
    return sorted(p.parent.name for p in (root / "adapters").glob("*/mapping.json"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="exit 1 if a generated tree is stale")
    parser.add_argument("--tool", help="build only this adapter")
    parser.add_argument("--out", help="output directory (needs --tool)")
    parser.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if args.out and not args.tool:
        parser.error("--out needs --tool")
    tools = [args.tool] if args.tool else adapters(root)
    status = 0
    try:
        for tool in tools:
            out_dir, files = build_tool(root, tool)
            if args.out:
                out_dir = Path(args.out).resolve()
            if args.check:
                problems = tree_differences(out_dir, files)
                for problem in problems:
                    print(f"{tool}: {problem}", file=sys.stderr)
                if problems:
                    status = 1
            else:
                if args.out and out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
                    raise BuildError(f"--out {out_dir} exists and is not empty; refusing to prune it")
                write_tree(out_dir, files)
    except BuildError as exc:
        print(f"build: {exc}", file=sys.stderr)
        return 1
    if args.check and status:
        print("generated trees are stale: run python3 build.py", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
