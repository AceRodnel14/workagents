#!/usr/bin/env bash
# Install or update work-std for Claude Code, Kiro CLI v3 or Antigravity. Rerunning it is the update.
# Usage: ./install.sh claude|kiro|antigravity
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  echo "usage: $0 claude|kiro|antigravity" >&2
  exit 2
}

install_claude() {
  command -v claude >/dev/null || { echo "claude not found on PATH" >&2; exit 1; }
  local list
  list="$(claude plugin marketplace list 2>/dev/null || true)"
  if grep -qw workagents <<<"$list"; then
    claude plugin marketplace update workagents
    claude plugin update work-std@workagents
  else
    claude plugin marketplace add "$REPO"
    claude plugin install work-std@workagents
  fi
  echo "Done. Start a new Claude Code session to load work-std."
}

install_kiro() {
  command -v python3 >/dev/null || {
    echo "python3 not found on PATH: the work-std guard hook needs it" >&2
    exit 1
  }
  local src="$REPO/adapters/kiro/generated"
  local home="${KIRO_HOME:-$HOME/.kiro}"
  local dir f name

  for dir in agents steering hooks; do
    mkdir -p "$home/$dir"
    # Prune work-std files that are no longer generated; touch nothing else.
    for f in "$home/$dir"/work-std-*; do
      [ -e "$f" ] || continue
      name="$(basename "$f")"
      if [ ! -e "$src/$dir/$name" ]; then
        rm -f "$f"
        echo "removed stale $f"
      fi
    done
  done

  # Scripts first, so a running session's hook never points at missing files.
  rm -rf "$home/work-std.new"
  mkdir -p "$home/work-std.new/scripts"
  cp "$src"/work-std/scripts/*.py "$home/work-std.new/scripts/"
  rm -rf "$home/work-std"
  mv "$home/work-std.new" "$home/work-std"

  cp "$src"/agents/work-std-* "$home/agents/"
  cp "$src"/steering/work-std-* "$home/steering/"

  # Hook command gets the absolute install path (kept out of the repo), JSON-escaped.
  for f in "$src"/hooks/work-std-*; do
    name="$(basename "$f")"
    python3 -c 'import json, sys; p, h, o = sys.argv[1:]; open(o, "w").write(open(p).read().replace("{{KIRO_HOME}}", json.dumps(h)[1:-1]))' \
      "$f" "$home" "$home/hooks/$name.tmp"
    mv "$home/hooks/$name.tmp" "$home/hooks/$name"
  done

  cat <<EOF
Installed work-std into $home.
Next steps:
  kiro-cli settings --global chat.defaultAgent work-std-lead   # make the lead the default agent
  kiro-cli chat --list-models   # check claude-opus-5.5 / claude-sonnet-5.5 exist; else fix adapters/kiro/mapping.json, rebuild, reinstall
First-install check: in kiro-cli with work-std-lead, 'git commit' must be blocked with a
'work-std:' message and 'ls' must run.
EOF
}

# Refuse paths that could break JSON, shell or token filling.
check_path() {
  case $2 in
    *'"'* | *\\* | *'$'* | *'`'* | *$'\n'*)
      echo "install.sh: refusing $1: path contains a quote, backslash, dollar, backtick or newline" >&2
      exit 1 ;;
  esac
}

# Python does the copy/fill/prune: install_tree SRC DST AGY_HOME
install_tree() {
  python3 -I - "$@" <<'PY'
import fnmatch
import json
import os
import shutil
import sys

src, dst, agy_home = sys.argv[1:4]
BAD = ('"', "\\", "$", "`", "\n")
TOKENS = {"{{AGY_HOME}}": agy_home}
ORDER = ["work-std", "rules", "agents", "hooks.json"]
PRUNE = [("rules", "work-std-*"), ("agents", "work-std-*")]
KEEP_IN_SCRIPTS = {"hooks.installed.json"}


def fill(name, data):
    if b"{{" not in data:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    for tok, val in TOKENS.items():
        if tok not in text:
            continue
        if any(c in val for c in BAD):
            sys.exit("install.sh: refusing %s: path contains a forbidden character" % tok)
        text = text.replace(tok, json.dumps(val)[1:-1] if name.endswith(".json") else val)
    return text.encode("utf-8")


def write(path, data, srcmode):
    """Write only when content or mode differ. Returns True if changed."""
    if os.path.islink(path):
        os.unlink(path)
    perm = 0o755 if srcmode & 0o111 else 0o644
    changed = False
    try:
        with open(path, "rb") as f:
            same = f.read() == data
    except FileNotFoundError:
        same = False
    if not same:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp-install"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, perm)
        os.replace(tmp, path)
        changed = True
    elif (os.stat(path).st_mode & 0o777) != perm:
        os.chmod(path, perm)
        changed = True
    return changed


unknown = set(os.listdir(src)) - set(ORDER)
if unknown:
    sys.exit("install.sh: unexpected entries in %s: %s" % (src, ", ".join(sorted(unknown))))

expected = {}  # relative path -> (filled bytes, source mode)
for entry in ORDER:
    base = os.path.join(src, entry)
    if os.path.isfile(base):
        files = [entry]
    elif os.path.isdir(base):
        files = []
        for root, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for n in names:
                if n.endswith(".pyc"):
                    continue
                files.append(os.path.relpath(os.path.join(root, n), src))
    else:
        continue
    for rel in sorted(files):
        full = os.path.join(src, rel)
        with open(full, "rb") as f:
            expected[rel] = (fill(rel, f.read()), os.stat(full).st_mode)

wrote = same = pruned = 0
blocked = None
for entry in ORDER:
    for rel in sorted(r for r in expected if r == entry or r.startswith(entry + "/")):
        data, smode = expected[rel]
        path = os.path.join(dst, rel)
        if rel == "hooks.json":
            inst = os.path.join(dst, "work-std", "hooks.installed.json")
            cur = last = None
            if os.path.exists(path):
                with open(path, "rb") as f:
                    cur = f.read()
            if os.path.exists(inst):
                with open(inst, "rb") as f:
                    last = f.read()
            if cur is not None and cur != data and cur != last:
                blocked = data
                continue
            changed = write(path, data, smode)
            changed = write(inst, data, 0o644) or changed
        else:
            changed = write(path, data, smode)
        wrote += changed
        same += not changed


def expected_or_parent(rel):
    return rel in expected or any(k.startswith(rel + "/") for k in expected)


for sub, pat in PRUNE:
    d = os.path.join(dst, sub)
    if not os.path.isdir(d):
        continue
    for name in sorted(os.listdir(d)):
        if fnmatch.fnmatch(name, pat) and not expected_or_parent(sub + "/" + name):
            p = os.path.join(d, name)
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            else:
                os.unlink(p)
            pruned += 1

scripts = os.path.join(dst, "work-std")
if os.path.isdir(scripts):
    for root, dirs, names in os.walk(scripts, topdown=False):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), dst)
            if rel not in expected and n not in KEEP_IN_SCRIPTS:
                os.unlink(os.path.join(root, n))
                pruned += 1
        for dn in dirs:
            p = os.path.join(root, dn)
            if os.path.isdir(p) and not os.path.islink(p) and not os.listdir(p):
                os.rmdir(p)

print("antigravity: %d written, %d unchanged, %d pruned (%s)" % (wrote, same, pruned, dst))
if blocked is not None:
    sys.stderr.write(
        "install.sh: %s/hooks.json exists and was not written by this installer;\n"
        "left untouched. Merge these entries into it by hand:\n" % dst
    )
    sys.stderr.write(blocked.decode("utf-8", "replace") + "\n")
    sys.exit(1)
PY
}

install_antigravity() {
  local src="$REPO/adapters/antigravity/generated"
  local home="${AGY_HOME:-$HOME/.gemini/config}"
  check_path "antigravity target" "$home"
  [ -d "$src" ] || { echo "install.sh: $src not found" >&2; exit 1; }
  install_tree "$src" "$home" "$home"
  echo "next: select work-std-lead in /agents"
}

[ $# -eq 1 ] || usage
case "$1" in
  claude | kiro | antigravity) ;;
  *) usage ;;
esac

command -v python3 >/dev/null || { echo "install.sh: python3 is required" >&2; exit 1; }
check_path "repo path" "$REPO"
(cd "$REPO" && python3 build.py --check) || {
  echo "install.sh: python3 build.py --check failed: generated trees are stale, run python3 build.py" >&2
  exit 1
}

case "$1" in
  claude) install_claude ;;
  kiro) install_kiro ;;
  antigravity) install_antigravity ;;
esac
