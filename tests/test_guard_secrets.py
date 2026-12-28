"""SLATE-001: the guard keeps the Jira login (~/.slate/credentials.json, SLATE_JIRA_TOKEN) away from agents,
in Claude Code, Copilot CLI and OpenCode, while everything else keeps working."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

GUARD = Path(__file__).resolve().parents[1] / "plugins" / "slate" / "hooks" / "guard_tickets.py"
HOOKS = Path(__file__).resolve().parents[1] / "plugins" / "slate" / "hooks" / "hooks.json"
INDEX_JS = Path(__file__).resolve().parents[1] / "plugins" / "slate" / "opencode" / "index.js"
HOME = str(Path.home())


def run(stdin: Dict[str, Any], *args: str, env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    e = dict(os.environ)
    e.pop("COPILOT_CLI", None)
    e.pop("SLATE_HOME", None)
    e.update(env or {})
    return subprocess.run([sys.executable, str(GUARD), *args], input=json.dumps(stdin), capture_output=True,
                          text=True, encoding="utf-8", timeout=30, env=e)


def claude(tool: str, tool_input: Dict[str, Any]) -> Dict[str, Any]:
    return {"tool_name": tool, "tool_input": tool_input, "cwd": "/work/acme", "permission_mode": "default"}


CREDS = os.path.join(HOME, ".slate", "credentials.json")


@pytest.mark.parametrize("tool,tool_input", [
    ("Read", {"file_path": CREDS}),
    ("Read", {"file_path": "~/.slate/credentials.json"}),
    ("Edit", {"file_path": CREDS, "old_string": "a", "new_string": "b"}),
    ("Write", {"file_path": CREDS, "content": "{}"}),
    ("Grep", {"pattern": "token", "path": os.path.join(HOME, ".slate")}),
    ("Grep", {"pattern": "token", "path": HOME, "glob": ".slate/credentials.json"}),
    ("Bash", {"command": "cat ~/.slate/credentials.json"}),
    ("Bash", {"command": "echo $SLATE_JIRA_TOKEN"}),
    ("Bash", {"command": "printenv SLATE_JIRA_TOKEN | pbcopy"}),
    ("Bash", {"command": "echo $SLATE_PLANE_TOKEN"}),
    ("Bash", {"command": "printenv SLATE_PLANE_TOKEN | pbcopy"}),
    ("Bash", {"command": "SLATE_HOME=/tmp/x python3 kanban/board.py jira whoami"}),
    ("Bash", {"command": f"python3 -c \"print(open('{CREDS}').read())\""}),
    ("PowerShell", {"command": "Get-Content $HOME\\.slate\\credentials.json"}),
    ("Bash", {"command": "cat ~/.slate/*"}),
    ("Bash", {"command": "grep -r . ~/.slate"}),
    ("Bash", {"command": "cd ~/.slate && cat cred*"}),
    ("Bash", {"command": "cat $HOME/.slate/credentials.json"}),
    ("Bash", {"command": "cat \"$HOME\"/.slate/c*"}),
    ("Bash", {"command": "env"}),
    ("Bash", {"command": "env | grep -i token"}),
    ("Bash", {"command": "printenv"}),
    ("Bash", {"command": "export -p"}),
    ("Bash", {"command": "set | grep JIRA"}),
    ("PowerShell", {"command": "Get-ChildItem env:"}),
    ("PowerShell", {"command": "dir Env: | Out-String"}),
    ("Grep", {"pattern": "token", "path": HOME}),
    ("Grep", {"pattern": "token", "path": "/"}),
    ("Glob", {"pattern": "**/credentials.json", "path": HOME}),
    ("Glob", {"pattern": ".slate/*", "path": HOME}),
])
def test_agents_cannot_touch_the_jira_login(tool: str, tool_input: Dict[str, Any]) -> None:
    r = run(claude(tool, tool_input))
    assert r.returncode == 2, (tool, tool_input, r.stdout, r.stderr)
    assert "stay private" in r.stderr and "jira login" in r.stderr


def test_a_custom_slate_home_is_protected_too(tmp_path: Path) -> None:
    home = tmp_path / "elsewhere"
    r = run(claude("Read", {"file_path": str(home / "credentials.json")}), env={"SLATE_HOME": str(home)})
    assert r.returncode == 2


@pytest.mark.parametrize("tool,tool_input", [
    ("Read", {"file_path": "/work/acme/src/app.py"}),
    ("Read", {"file_path": "/work/acme/kanban/tickets.json"}),
    ("Grep", {"pattern": "Jira", "path": "/work/acme"}),
    ("Bash", {"command": "python3 kanban/board.py jira login --site https://acme.atlassian.net"}),
    ("Bash", {"command": "python3 kanban/board.py status"}),
    ("Bash", {"command": "ls ~/.ssh && cat README.md"}),
    ("Bash", {"command": "cat kanban/.slate-serve.json"}),
    ("Bash", {"command": "env FOO=1 python3 kanban/board.py status"}),
    ("Bash", {"command": "rm -f kanban/.slate-serve.log"}),
    ("Grep", {"pattern": "token", "path": "/work/acme/src"}),
    ("Glob", {"pattern": "**/*.py", "path": "/work/acme"}),
    ("Read", {"file_path": os.path.join(HOME, "notes.txt")}),
])
def test_everything_else_still_works(tool: str, tool_input: Dict[str, Any]) -> None:
    r = run(claude(tool, tool_input))
    assert r.returncode == 0, (tool, tool_input, r.stderr)


def test_copilot_gets_a_json_deny() -> None:
    r = run({"toolName": "view", "toolArgs": json.dumps({"path": CREDS}), "cwd": "/work/acme"})
    assert r.returncode == 0
    out = json.loads(r.stdout)
    assert out["permissionDecision"] == "deny" and "Jira login" in out["permissionDecisionReason"]


@pytest.mark.parametrize("payload,action", [
    ({"tool": "read", "cwd": "/work/acme", "resources": [CREDS]}, "deny"),
    ({"tool": "read", "cwd": "/work/acme", "resources": ["/work/acme/a.py"]}, "allow"),
    ({"tool": "edit", "cwd": "/work/acme", "resources": [CREDS]}, "deny"),
    ({"tool": "shell", "cwd": "/work/acme", "command": "cat ~/.slate/credentials.json"}, "deny"),
    ({"tool": "shell", "cwd": "/work/acme", "command": "python3 kanban/board.py next"}, "allow"),
    ({"tool": "shell", "cwd": "/work/acme", "command": "cat ~/.slate/*"}, "deny"),
    ({"tool": "shell", "cwd": "/work/acme", "command": "env"}, "deny"),
    ({"tool": "read", "cwd": "/work/acme", "resources": [HOME]}, "deny"),
    ({"tool": "read", "cwd": "/work/acme", "resources": ["/work/acme/src"]}, "allow"),
])
def test_opencode_decisions(payload: Dict[str, Any], action: str) -> None:
    r = run(payload, "--opencode")
    assert r.returncode == 0
    assert json.loads(r.stdout)["action"] == action


def test_hooks_and_opencode_send_reads_to_the_guard() -> None:
    matcher = json.loads(HOOKS.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["matcher"].split("|")
    assert {"Read", "Grep", "Glob", "Bash", "Edit", "Write"} <= set(matcher)
    js = INDEX_JS.read_text(encoding="utf-8")
    assert 'tool: "read"' in js
    for action in ("read", "grep", "glob", "list"):
        assert f'"{action}"' in js, action


@pytest.mark.skipif(os.name != "nt", reason="drive letters are Windows-only")
def test_a_search_over_any_drive_root_is_blocked_on_windows() -> None:
    for root in ("C:\\", "D:\\", "\\"):
        r = run(claude("Grep", {"pattern": "token", "path": root}))
        assert r.returncode == 2, (root, r.stdout, r.stderr)
