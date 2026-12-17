#!/usr/bin/env python3
"""Slate SessionStart hook: print the one-line board status.

Run through hooks/run.sh (which picks python3, python or py -3). Finds the project folder
(CLAUDE_PROJECT_DIR, else the current directory), and when it has kanban/board.py runs
`board.py next --brief --against <plugin root>` with this same interpreter, passing its output
through. The line includes doctor's findings and the board page URL when a server is running.
Claude Code adds plain stdout to the session; GitHub Copilot CLI (COPILOT_CLI set) ignores it, so
there the line goes out as {"additionalContext": "..."}. Never fails the session: any problem means no output and exit 0. Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


# Windows: run board.py without a console window of its own (no flash). 0 on macOS and Linux.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0


def main() -> int:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    board = project / "kanban" / "board.py"
    if not board.is_file():
        return 0
    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(Path(__file__).resolve().parent.parent)
    try:
        r = subprocess.run([sys.executable, str(board), "next", "--brief", "--against", plugin_root],
                           cwd=str(project), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=9, stdin=subprocess.DEVNULL,
                           creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return 0
    out = r.stdout.strip()
    if out:
        print(json.dumps({"additionalContext": out}) if os.environ.get("COPILOT_CLI") else out)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows consoles/pipes default to cp1252; hooks speak UTF-8
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    try:
        sys.exit(main())
    except Exception:  # a status line must never break the session
        sys.exit(0)
