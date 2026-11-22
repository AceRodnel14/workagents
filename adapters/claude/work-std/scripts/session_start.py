#!/usr/bin/env python3
"""SessionStart hook: puts work-std's core standards into Claude's context."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(Path(__file__).resolve().parents[1])
    core = Path(root, "standards", "core.md").read_text(encoding="utf-8")
    out = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": core.replace("{{PLUGIN_ROOT}}", root),
        }
    }
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
