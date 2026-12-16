"""Windows: nothing Slate starts may flash a console window (SLATE-010).

On Windows, a console program (git.exe, python.exe) started by a process that has no console gets a
brand-new console window, which flashes open and shut. The board server runs in the background and runs
git while the board page polls, so it must have a hidden console (CREATE_NO_WINDOW), never none
(DETACHED_PROCESS), and every program Slate starts passes creationflags=NO_WINDOW. The static checks run
on every OS; the real-window proof runs on Windows only.
"""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

REPO = Path(__file__).resolve().parents[1]
BOARD_PY = REPO / "plugins" / "slate" / "assets" / "board" / "board.py"
SHIPPED = sorted([BOARD_PY, *(REPO / "plugins" / "slate" / "hooks").glob("*.py")])

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def board_module() -> Any:
    spec = importlib.util.spec_from_file_location("board_no_window", str(BOARD_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- every program Slate starts

def _subprocess_calls(path: Path) -> List[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"
            and n.func.attr in ("run", "Popen", "call", "check_call", "check_output")]


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: str(p.relative_to(REPO)))
def test_every_program_slate_starts_passes_creationflags(path: Path) -> None:
    bad = [f"line {c.lineno}: subprocess.{c.func.attr}() without creationflags= (use NO_WINDOW on Windows)"
           for c in _subprocess_calls(path) if not any(k.arg == "creationflags" for k in c.keywords)]
    assert not bad, f"{path.name}:\n  " + "\n  ".join(bad)


def test_the_static_check_finds_the_calls_it_guards() -> None:
    assert len(_subprocess_calls(BOARD_PY)) >= 3  # git, migrate, the background server, ...


def test_no_window_is_create_no_window_on_windows_and_nothing_elsewhere() -> None:
    board = board_module()
    assert board.NO_WINDOW == (CREATE_NO_WINDOW if sys.platform == "win32" else 0)


def test_git_is_run_without_a_window(monkeypatch: pytest.MonkeyPatch) -> None:
    board = board_module()
    seen: List[Dict[str, Any]] = []

    def fake_run(args: Any, **kw: Any) -> Any:
        seen.append(kw)
        return subprocess.CompletedProcess(args, 0, "main\n", "")

    monkeypatch.setattr(board.subprocess, "run", fake_run)
    assert board.git(["rev-parse", "--abbrev-ref", "HEAD"], REPO) == "main"
    assert seen and seen[0].get("creationflags") == board.NO_WINDOW


# --------------------------------------------------------------------------- the background board server

def test_on_windows_the_board_server_gets_a_hidden_console_never_none() -> None:
    board = board_module()
    kw = board.background_kwargs(windows=True)
    assert kw["creationflags"] & CREATE_NO_WINDOW
    assert kw["creationflags"] & CREATE_NEW_PROCESS_GROUP  # Ctrl+C in the terminal doesn't stop it
    assert not kw["creationflags"] & DETACHED_PROCESS  # no console: every git it runs would flash a window
    assert "start_new_session" not in kw


def test_on_macos_and_linux_the_board_server_starts_its_own_session() -> None:
    board = board_module()
    kw = board.background_kwargs(windows=False)
    assert kw["start_new_session"] is True
    assert kw["creationflags"] == 0


def test_start_background_uses_those_options(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    board = board_module()
    seen: List[Dict[str, Any]] = []

    class FakePopen:
        def __init__(self, args: Any, **kw: Any) -> None:
            seen.append(kw)

    monkeypatch.setattr(board.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(board, "SERVE_LOG", tmp_path / "serve.log")
    board.start_background("127.0.0.1", 8059, 8.0)
    want = board.background_kwargs(windows=sys.platform == "win32")
    assert {k: seen[0][k] for k in want} == want


# --------------------------------------------------------------------------- fewer git runs per page poll

def test_the_board_page_asks_who_you_are_at_most_once_every_10_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    board = board_module()
    calls: List[Any] = []
    monkeypatch.setattr(board, "whoami", lambda as_: calls.append(as_) or "main")
    monkeypatch.setattr(board, "doctor_problems", lambda *a, **k: [])
    cache: Dict[str, Any] = {}
    first = board.api_info("tok", cache)
    second = board.api_info("tok", cache)
    assert first["me"] == second["me"] == "main"
    assert len(calls) == 1
    cache["me_at"] -= board.ME_CACHE_SECONDS + 1  # 10 s later
    board.api_info("tok", cache)
    assert len(calls) == 2
    assert board.ME_CACHE_SECONDS == 10.0


# --------------------------------------------------------------------------- the real thing, on Windows

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="console windows exist only on Windows")

# A console program started by a process with a console shares that console: no new window. Started by a
# process with NO console, Windows makes it a console (and window) of its own: the flash. So the parent (like
# the board server) prints its own console window handle and the child's (like git): equal = no new window.
CHILD = ("import ctypes; h = ctypes.windll.kernel32.GetConsoleWindow(); "
         "print(h, 1 if h and ctypes.windll.user32.IsWindowVisible(h) else 0)")
PARENT = ("import ctypes, subprocess, sys; mine = ctypes.windll.kernel32.GetConsoleWindow(); "
          "r = subprocess.run([sys.executable, '-c', sys.argv[1]], capture_output=True, text=True, encoding='utf-8', "
          "creationflags=int(sys.argv[2])); print(mine, r.stdout.strip() or r.stderr.strip())")


def _consoles(creationflags: int, child_flags: int) -> List[str]:
    """[parent's console window, child's console window, child's window visible 1/0] for a parent started with
    creationflags."""
    r = subprocess.run([sys.executable, "-c", PARENT, CHILD, str(child_flags)], capture_output=True, text=True,
                       encoding="utf-8", stdin=subprocess.DEVNULL, creationflags=creationflags, timeout=60)
    return r.stdout.split()


@windows_only
def test_on_windows_git_run_by_the_board_server_gets_no_window_of_its_own() -> None:
    board = board_module()
    flags = board.background_kwargs(windows=True)["creationflags"]
    old = _consoles(DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP, 0)  # how 0.6.0 and older started the server
    assert len(old) == 3 and old[0] == "0" and old[1] != "0", old  # no console; git got a new window: the flash
    new = _consoles(flags, 0)
    assert len(new) == 3 and new[1] == new[0] and new[2] == "0", new  # git shares the server's hidden console
    own = _consoles(flags, board.NO_WINDOW)
    assert len(own) == 3 and own[2] == "0", own  # git() passes NO_WINDOW as well: never a visible window


def test_stopping_a_board_server_that_already_stopped_is_not_an_error() -> None:
    """Two Slate commands after an upgrade (the session-start hook and /slate:work) may both replace the old
    server: the second finds it gone, which is what it wanted."""
    board = board_module()
    done = subprocess.run([sys.executable, "-c", "pass"], creationflags=board.NO_WINDOW)
    assert done.returncode == 0
    gone = subprocess.Popen([sys.executable, "-c", "pass"], creationflags=board.NO_WINDOW)
    gone.wait()
    board.stop_server(gone.pid, "http://127.0.0.1:9/")  # no Refused
