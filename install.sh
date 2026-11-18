#!/usr/bin/env bash
# Install or update work-std for Claude Code or Kiro CLI v3. Rerunning it is the update.
# Usage: ./install.sh claude|kiro
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  echo "usage: $0 claude|kiro" >&2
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
  local src="$REPO/kiro/generated"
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
  kiro-cli chat --list-models   # check claude-opus-5.5 / claude-sonnet-5.5 exist; else fix kiro/mapping.json, rebuild, reinstall
First-install check: in kiro-cli with work-std-lead, 'git commit' must be blocked with a
'work-std:' message and 'ls' must run.
EOF
}

[ $# -eq 1 ] || usage
case "$1" in
  claude) install_claude ;;
  kiro) install_kiro ;;
  *) usage ;;
esac
