"""SLATE-001: a board that lives in Jira (SLATE.md `Board source: jira`), against a fake Jira.

Every board.py command keeps its rules and messages; only where the board is stored changes.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from conftest import USER_TEST, Board, base_doc, full_ticket
from fake_jira import FakeJira

LOCKNAME = ".slate-" + "write.lock"

PRIYA = ("Priya Shah", "priya@example.com", "tok-priya")
SAM = ("Sam Lee", "sam@example.com", "tok-sam")


@pytest.fixture
def jira() -> Any:
    fake = FakeJira().start()
    fake.priya = fake.add_user(*PRIYA, admin=True)
    fake.sam = fake.add_user(*SAM)
    yield fake
    fake.stop()


class Clone:
    """One person's clone of the project: a Board plus SLATE.md, signed in as that person."""

    def __init__(self, root: Path, jira: FakeJira, who: tuple, source: str = "local") -> None:
        self.board = Board(root)
        self.root = root
        self.jira = jira
        self.who = who
        self.home = root.parent / (root.name + "-slate-home")
        self.slate_md(source)

    def slate_md(self, source: str, site: Optional[str] = None) -> None:
        lines = ["# Slate", "", "Python: `python3`", "Board server: auto", "Board port: 8088"]
        if source != "none":
            lines.append(f"Board source: {source}")
        if source in ("jira", "both") or site:
            lines += [f"Jira site: {site or self.jira.url}", f"Jira project: {self.jira.project}"]
        (self.root / "SLATE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def env(self, signed_in: bool = True) -> Dict[str, str]:
        env = dict(os.environ)
        env["SLATE_HOME"] = str(self.home)
        env.pop("SLATE_JIRA_EMAIL", None)
        env.pop("SLATE_JIRA_TOKEN", None)
        if signed_in:
            env["SLATE_JIRA_EMAIL"], env["SLATE_JIRA_TOKEN"] = self.who[1], self.who[2]
        return env

    def run(self, *args: str, signed_in: bool = True, stdin: Optional[str] = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(self.board.script), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=str(self.root), timeout=60,
                              env=self.env(signed_in), input=stdin)

    def ok(self, *args: str, **kw: Any) -> subprocess.CompletedProcess:
        r = self.run(*args, **kw)
        assert r.returncode == 0, f"{args} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}"
        return r

    def fail(self, *args: str, code: int = 1, **kw: Any) -> subprocess.CompletedProcess:
        r = self.run(*args, **kw)
        assert r.returncode == code, f"{args} expected {code}, got {r.returncode}:\n{r.stdout}\n{r.stderr}"
        return r

    def settings(self) -> str:
        return (self.root / "SLATE.md").read_text(encoding="utf-8")


def seeded_doc() -> Dict[str, Any]:
    d = base_doc([full_ticket(1, unlocks=["ACME-002"]), full_ticket(2, depends_on=["ACME-001"]), full_ticket(3)])
    d["meta"]["schema_version"] = 3
    d["meta"]["statuses"] = ["draft", "backlog", "ready", "in_progress", "review", "user_testing", "merge_ready",
                             "done", "cancelled"]
    d["meta"]["status_labels"] = {"cancelled": "Cancelled"}
    return d


@pytest.fixture
def priya(tmp_path: Path, jira: FakeJira) -> Clone:
    c = Clone(tmp_path / "priya", jira, PRIYA)
    c.board.write(seeded_doc())
    c.ok("migrate")
    return c


def connect(c: Clone, migrate: str = "yes") -> subprocess.CompletedProcess:
    return c.ok("jira", "connect", "--site", c.jira.url, "--project", c.jira.project, "--migrate", migrate)


@pytest.fixture
def connected(priya: Clone) -> Clone:
    connect(priya)
    return priya


@pytest.fixture
def sam(tmp_path: Path, jira: FakeJira, connected: Clone) -> Clone:
    c = Clone(tmp_path / "sam", jira, SAM, source="jira")
    return c


def errors_ok(r: subprocess.CompletedProcess) -> None:
    """Every refusal: an error line, then fix lines or ask-the-user lines."""
    err = r.stderr
    assert re.search(r"^(usage )?error: ", err, re.M), err
    assert re.search(r"^\s+(fix: |ask the user: )", err, re.M), err


# ---------------------------------------------------------------- choosing where the board lives


def test_no_board_source_line_means_local_and_no_jira_calls(priya: Clone, jira: FakeJira) -> None:
    priya.slate_md("none")
    for args in (("status",), ("next",), ("check",), ("show", "ACME-001")):
        priya.ok(*args)
    priya.ok("set", "ACME-001", "in_progress", "--handoff", "start")
    assert jira.log == []


def test_board_source_local_with_jira_lines_makes_no_jira_calls(priya: Clone, jira: FakeJira) -> None:
    priya.slate_md("local", site=jira.url)
    priya.ok("status")
    priya.ok("edit", "ACME-003", "title=Renamed here")
    assert jira.log == []
    assert priya.board.ticket("ACME-003")["title"] == "Renamed here"


def test_bad_board_source_is_refused_with_a_question(priya: Clone) -> None:
    (priya.root / "SLATE.md").write_text("Board source: jria\n", encoding="utf-8")
    r = priya.fail("status")
    errors_ok(r)
    assert "local, jira, plane, both" in r.stderr


def test_both_records_which_board_is_the_main_one(priya: Clone, jira: FakeJira) -> None:
    for primary in ("jira", "local", None):
        lines = ["Board source: both", f"Jira site: {jira.url}", "Jira project: ACME"]
        if primary:
            lines.append(f"Board primary: {primary}")
        (priya.root / "SLATE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        priya.ok("status")  # until the two-way sync exists, both works from kanban/tickets.json
    assert jira.log == []


def test_jira_check_on_a_both_board_never_suggests_connect(priya: Clone, jira: FakeJira) -> None:
    lines = ["Board source: both", "Board primary: jira", f"Jira site: {jira.url}", "Jira project: ACME"]
    (priya.root / "SLATE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = priya.ok("jira", "check")
    assert "main board: jira" in r.stdout and "Ready" in r.stdout
    assert "jira connect --site" not in r.stdout and "don't run jira connect" in r.stdout
    assert jira.writes() == []


def test_a_bad_board_primary_is_refused_with_a_question(priya: Clone, jira: FakeJira) -> None:
    (priya.root / "SLATE.md").write_text("Board source: both\nBoard primary: jria\n", encoding="utf-8")
    r = priya.fail("status")
    errors_ok(r)
    assert "jira, local" in r.stderr and "Board primary:" in r.stderr
    assert jira.log == []


# ---------------------------------------------------------------- signing in


def test_login_with_a_wrong_token_saves_nothing(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail("jira", "login", "--site", jira.url, "--email", PRIYA[1], "--token-stdin", signed_in=False,
                   stdin="wrong\n")
    errors_ok(r)
    assert "jira login" in r.stderr
    assert not (priya.home / "credentials.json").exists()


def test_login_saves_privately_and_never_prints_the_token(priya: Clone, jira: FakeJira) -> None:
    r = priya.ok("jira", "login", "--site", jira.url, "--email", PRIYA[1], "--token-stdin", signed_in=False,
                 stdin=PRIYA[2] + "\n")
    assert "Priya Shah" in r.stdout
    assert PRIYA[2] not in r.stdout + r.stderr
    path = priya.home / "credentials.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["sites"][jira.url] == {"email": PRIYA[1], "token": PRIYA[2]}
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(priya.root.glob("**/credentials.json"))  # never in the repo
    r = priya.ok("jira", "whoami", "--site", jira.url, signed_in=False)
    assert "Priya Shah" in r.stdout
    priya.ok("jira", "logout", "--site", jira.url, signed_in=False)
    assert jira.url not in json.loads(path.read_text(encoding="utf-8"))["sites"]


def test_login_without_a_terminal_asks_the_person_to_run_it(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail("jira", "login", "--site", jira.url, signed_in=False, stdin="")
    errors_ok(r)
    assert "own terminal" in r.stderr


def test_login_points_to_a_separate_terminal_window_not_the_agents_prompt(priya: Clone, jira: FakeJira) -> None:
    # Claude Code's `!` prompt (and Copilot's, OpenCode's) can't type answers, so the login can't run there.
    r = priya.fail("jira", "login", "--site", jira.url, signed_in=False, stdin="")
    out = " ".join(r.stderr.split())
    assert "separate terminal window" in out
    assert f'cd "{priya.root}"' in out or f'cd "{priya.root.resolve()}"' in out
    assert "! python" not in out and "type: !" not in out


def test_jira_check_sign_in_line_points_to_a_separate_terminal(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail(*check_args(priya), signed_in=False)
    out = " ".join(r.stdout.split())
    assert "separate terminal window" in out and "! python" not in out


def test_no_doc_tells_people_to_sign_in_with_the_agents_bang_prompt() -> None:
    repo = Path(__file__).resolve().parents[1]
    files = [repo / "README.md", repo / "TEST.md", *sorted((repo / "plugins" / "slate").rglob("*.md")),
             repo / "plugins" / "slate" / "assets" / "board" / "board.py"]
    for f in files:
        text = f.read_text(encoding="utf-8")
        for bad in ("! python3 kanban/board.py jira login", "! {CMD} jira login", "in Claude Code: !"):
            assert bad not in text, (f, bad)


def test_not_signed_in_gives_the_login_fix(connected: Clone) -> None:
    r = connected.fail("status", signed_in=False)
    errors_ok(r)
    assert "jira login" in r.stderr


def test_an_insecure_site_is_refused(priya: Clone) -> None:
    r = priya.fail("jira", "login", "--site", "http://jira.example.com", "--email", "x@y.z", "--token-stdin",
                   code=2, signed_in=False, stdin="t\n")
    assert "https://" in r.stderr


# ---------------------------------------------------------------- connecting


def test_connect_dry_run_previews_and_sends_no_writes(priya: Clone, jira: FakeJira) -> None:
    r = priya.ok("jira", "connect", "--site", jira.url, "--project", "ACME", "--migrate", "yes", "--dry-run")
    assert "create 7" in r.stdout and "Tickets: 3" in r.stdout and "Dependencies: 1" in r.stdout
    assert "Preview only" in r.stdout
    assert jira.writes() == []
    assert priya.board.tickets.exists()
    assert "Board source: local" in priya.settings()


def test_connect_asks_whether_to_move_existing_tickets(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail("jira", "connect", "--site", jira.url, "--project", "ACME")
    errors_ok(r)
    assert "--migrate yes" in r.stderr and "--migrate no" in r.stderr
    assert jira.writes() == []


def test_connect_moves_every_ticket_and_sets_up_columns(connected: Clone, jira: FakeJira) -> None:
    for tid in ("ACME-001", "ACME-002", "ACME-003"):
        iss = jira.ticket_issue(tid)
        assert iss["fields"]["summary"].startswith(f"[{tid}] ")
        assert {"slate", f"slate-{tid}", "area-backend"} <= set(iss["fields"]["labels"])
        assert iss["fields"]["status"]["name"] == "Backlog"
        assert iss["fields"]["parent"]["key"]  # phase P1 -> epic
    names = {s["name"] for s in jira.statuses.values()}
    assert {"Draft", "Backlog", "Ready", "Review", "User testing", "Waiting for merge", "Cancelled"} <= names
    assert len([i for i in jira.issues.values() if i["fields"]["issuetype"]["name"] == "Epic"]) == 2
    assert jira.links and list(jira.links.values())[0]["inward"] == jira.ticket_issue("ACME-002")["key"]
    s = connected.settings()
    assert "Board source: jira" in s and f"Jira site: {jira.url}" in s and "Jira project: ACME" in s
    assert not connected.board.tickets.exists()
    connected.ok("check")


def test_connect_then_disconnect_gives_back_the_same_board(priya: Clone, jira: FakeJira) -> None:
    before = priya.board.load()
    connect(priya)
    priya.ok("jira", "disconnect", "--dry-run")
    assert not priya.board.tickets.exists()
    priya.ok("jira", "disconnect")
    after = priya.board.load()
    assert after == before
    assert "Board source: local" in priya.settings()


def test_connect_without_moving_tickets_starts_empty(priya: Clone, jira: FakeJira) -> None:
    connect(priya, migrate="no")
    assert jira.by_label("slate-ACME-001") == []
    r = priya.ok("status")
    assert "0 tickets" in r.stdout or "Acme · 0" in r.stdout


def test_existing_jira_issues_come_in_as_drafts(priya: Clone, jira: FakeJira) -> None:
    jira.make_issue("Customer wants dark mode")
    connect(priya)
    r = priya.ok("show", "ACME-004")
    assert "Customer wants dark mode" in r.stdout and "DRAFT" in r.stdout
    iss = jira.by_label("slate-ACME-004")[0]
    assert iss["fields"]["summary"] == "[ACME-004] Customer wants dark mode"


def test_connect_without_admin_rights_asks_for_an_admin(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "sam", jira, SAM)
    c.board.write(seeded_doc())
    r = c.fail("jira", "connect", "--site", jira.url, "--project", "ACME", "--migrate", "yes")
    errors_ok(r)
    assert "Jira admin" in r.stderr and "'Waiting for merge' (In Progress)" in r.stderr
    assert jira.writes() == []


def test_mapped_statuses_need_no_admin(tmp_path: Path, jira: FakeJira) -> None:
    for name in ("Draft", "Backlog", "Ready", "Review", "User testing", "Waiting for merge", "Cancelled"):
        jira.add_status(name)
    jira.project_admins.add(jira.sam["accountId"])  # a project admin, not a Jira admin
    c = Clone(tmp_path / "sam", jira, SAM)
    c.board.write(seeded_doc())
    connect(c)
    assert len(jira.by_label("slate")) >= 3


def test_status_map_in_slate_md_is_used(tmp_path: Path, jira: FakeJira) -> None:
    jira.add_status("Code Review")
    for name in ("Draft", "Backlog", "Ready", "User testing", "Waiting for merge", "Cancelled"):
        jira.add_status(name)
    jira.project_admins.add(jira.sam["accountId"])
    c = Clone(tmp_path / "sam", jira, SAM)
    c.board.write(seeded_doc())
    with open(c.root / "SLATE.md", "a", encoding="utf-8") as f:
        f.write("Jira statuses: review=Code Review\n")
    connect(c)
    c.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    c.ok("set", "ACME-001", "review", "--handoff", "built")
    assert jira.ticket_issue("ACME-001")["fields"]["status"]["name"] == "Code Review"


# ---------------------------------------------------------------- working together


def test_old_ids_and_jira_keys_both_find_a_ticket(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-002")["key"]
    a = connected.ok("show", "ACME-002").stdout
    b = connected.ok("show", key).stdout
    assert a == b and f"Jira: {key}" in a


def test_a_claim_is_seen_by_everyone_at_once(connected: Clone, sam: Clone, jira: FakeJira) -> None:
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "Priya starts")
    iss = jira.ticket_issue("ACME-001")
    assert iss["fields"]["assignee"]["displayName"] == "Priya Shah"
    assert iss["fields"]["status"]["name"] == "In Progress"
    r = sam.ok("next")
    assert "Being worked on elsewhere" in r.stdout and "ACME-001" in r.stdout
    assert "Next ticket:\n  #" in r.stdout and "ACME-003" in r.stdout.split("Next ticket:")[1]
    r = sam.fail("set", "ACME-001", "review", "--handoff", "mine now")
    errors_ok(r)
    assert "Priya Shah" in r.stderr and "--take-over" in r.stderr


def test_a_claim_on_a_backlog_ticket_is_the_jira_assignee(connected: Clone, sam: Clone, jira: FakeJira) -> None:
    assert "status backlog" in connected.ok("show", "ACME-003").stdout
    sam.ok("claim", "ACME-003")
    assert (jira.ticket_issue("ACME-003")["fields"]["assignee"] or {}).get("displayName") == "Sam Lee"
    assert "ACME-003  on: Sam Lee" in connected.ok("status").stdout
    sam.ok("release", "ACME-003")
    assert not jira.ticket_issue("ACME-003")["fields"].get("assignee")
    assert "on: Sam Lee" not in connected.ok("status").stdout


def test_releasing_a_claim_puts_the_owner_back_in_jira(connected: Clone, sam: Clone, jira: FakeJira) -> None:
    connected.ok("assign", "ACME-003", "--to", "Priya Shah")
    sam.ok("claim", "ACME-003")
    assert jira.ticket_issue("ACME-003")["fields"]["assignee"]["displayName"] == "Sam Lee"
    sam.ok("release", "ACME-003")
    assert jira.ticket_issue("ACME-003")["fields"]["assignee"]["displayName"] == "Priya Shah"


def test_a_claim_race_has_one_winner(connected: Clone, sam: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    orig = jira.route

    def route(method: str, path: str, query: Any, body: Any, u: Any) -> Any:
        # Sam's claim lands in Jira right after Priya's command read the board
        if path == "/rest/api/3/search/jql" and body["jql"].startswith("key in") and not getattr(jira, "raced", False):
            jira.raced = True
            iss = jira.issues[key]
            iss["fields"]["assignee"] = dict(jira.sam)
            iss["fields"]["status"] = jira.status_view(jira.status_named("In Progress"))
            iss["fields"]["updated"] = jira.tick()
        return orig(method, path, query, body, u)

    jira.route = route  # type: ignore[assignment]
    r = connected.fail("set", "ACME-003", "in_progress", "--handoff", "Priya too")
    errors_ok(r)
    assert "running it once more" in r.stderr
    assert "Sam Lee" in r.stderr
    assert jira.issues[key]["fields"]["assignee"]["displayName"] == "Sam Lee"


def test_status_handoffs_become_jira_comments(connected: Clone, jira: FakeJira) -> None:
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "starting")
    connected.ok("set", "ACME-001", "review", "--handoff", "built X, tests pass")
    texts = [json.dumps(c["body"]) for c in jira.ticket_issue("ACME-001")["fields"]["comment"]["comments"]]
    assert any("Slate handoff" in t and "built X, tests pass" in t for t in texts)


def test_the_description_is_readable_in_jira(connected: Clone, jira: FakeJira) -> None:
    connected.ok("edit", "ACME-003", "user_tests:=" + json.dumps([USER_TEST]), "story=Priya resets it")
    connected.ok("check-item", "ACME-003", "acceptance", "0", "--evidence", "seen")
    desc = json.dumps(jira.ticket_issue("ACME-003")["fields"]["description"])
    for text in ("Story", "Priya resets it", "Done when", "\\u2611 It works", "Try it yourself",
                 "Reset with a known email", "You should see", "Technical notes", "Kept by Slate (ACME-003)"):
        assert text in desc, text


def test_commits_and_pull_requests_become_issue_links(connected: Clone, jira: FakeJira) -> None:
    connected.ok("set-meta", "repo_url=https://github.com/acme/app")
    connected.ok("link", "ACME-003", "--commit", "0123456789abcdef0123456789abcdef01234567")
    connected.ok("link", "ACME-003", "--pr", "https://github.com/acme/app/pull/7", "--pr-state", "draft")
    links = jira.remote_links[jira.ticket_issue("ACME-003")["key"]]
    urls = [x["object"]["url"] for x in links]
    assert "https://github.com/acme/app/commit/0123456789abcdef0123456789abcdef01234567" in urls
    assert "https://github.com/acme/app/pull/7" in urls


def test_remove_never_deletes_and_restore_brings_back(connected: Clone, jira: FakeJira) -> None:
    connected.ok("remove", "ACME-003", "--reason", "duplicate")
    assert not any(m == "DELETE" and "/issue/" in p and "Link" not in p for m, p, _ in jira.log)
    assert "slate-removed" in jira.ticket_issue("ACME-003")["fields"]["labels"]
    assert "ACME-003" not in connected.ok("list", "10").stdout
    connected.ok("restore", "ACME-003")
    assert "slate-removed" not in jira.ticket_issue("ACME-003")["fields"]["labels"]
    connected.ok("show", "ACME-003")


def test_add_status_creates_it_in_jira(connected: Clone, jira: FakeJira) -> None:
    connected.ok("add-status", "qa", "--after", "review", "--like", "review", "--label", "QA")
    assert jira.status_named("QA") is not None
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    connected.ok("set", "ACME-001", "qa", "--handoff", "to QA")
    assert jira.ticket_issue("ACME-001")["fields"]["status"]["name"] == "QA"


def test_phases_become_epics(connected: Clone, jira: FakeJira) -> None:
    connected.ok("add-phase", "--id", "P3", "--name", "Safe", "--goal", "g", "--demo", "d")
    epics = [i for i in jira.issues.values() if "slate-phase-P3" in i["fields"]["labels"]]
    assert len(epics) == 1 and epics[0]["fields"]["summary"] == "[P3] Safe"
    connected.ok("edit", "ACME-003", "phase=P3")
    assert jira.ticket_issue("ACME-003")["fields"]["parent"]["key"] == epics[0]["key"]


def test_commands_a_jira_board_does_not_need_explain_why(connected: Clone) -> None:
    for args in (("diff", "main"), ("merge-driver", "a", "b", "c"), ("install-merge-driver",), ("lock",)):
        r = connected.fail(*args)
        errors_ok(r)
        assert "lives in Jira" in r.stderr


def test_unreachable_jira_gives_a_fix_and_writes_nothing(connected: Clone, jira: FakeJira) -> None:
    jira.down = True
    r = connected.fail("set", "ACME-001", "in_progress", "--handoff", "x")
    errors_ok(r)
    assert "can't reach" in r.stderr
    jira.down = False
    assert jira.ticket_issue("ACME-001")["fields"]["status"]["name"] == "Backlog"


def test_rate_limits_are_waited_out(connected: Clone, jira: FakeJira) -> None:
    jira.fail_next.append(("POST /rest/api/3/search/jql", 429))
    connected.ok("status")


# ---------------------------------------------------------------- changes made in Jira


def test_a_jira_move_without_a_merged_pr_is_reported_not_undone(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    jira.move_in_jira(key, "Done", jira.sam)
    r = connected.ok("status")
    assert "From Jira" in r.stdout and "Sam Lee moved" in r.stdout and "without a merged pull request" in r.stdout
    assert re.search(r"^\s+ask the user: ", r.stdout, re.M)
    assert "(done)" in connected.ok("show", "ACME-003").stdout.split("\n")[1] or \
        "status done" in connected.ok("show", "ACME-003").stdout
    d = connected.run("doctor", "--json")
    assert d.returncode == 1 and "jira-changed" in d.stdout
    connected.ok("note", "ACME-001", "unrelated change")
    assert jira.issues[key]["fields"]["status"]["name"] == "Done"


def test_a_jira_move_slate_cannot_accept_keeps_the_board_valid(connected: Clone, jira: FakeJira) -> None:
    connected.ok("edit", "ACME-003", "user_tests:=" + json.dumps([USER_TEST]))
    key = jira.ticket_issue("ACME-003")["key"]
    jira.move_in_jira(key, "Done", jira.sam)
    r = connected.ok("status")
    assert "can't accept it" in r.stdout and "required user test" in r.stdout
    connected.ok("check")
    assert "status backlog" in connected.ok("show", "ACME-003").stdout


def test_title_priority_and_comments_changed_in_jira_show_up(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    jira.edit_in_jira(key, summary="[ACME-003] Better title", priority={"name": "Highest"})
    jira.comment_in_jira(key, "Customer says it is urgent", jira.sam)
    out = connected.ok("show", "ACME-003").stdout
    assert "Better title" in out and "priority P0" in out and "Sam Lee wrote in Jira: Customer says it is urgent" in out


def test_a_wrong_tag_is_reported_not_guessed(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    jira.edit_in_jira(key, summary="[ACME-001] Wrong tag")
    r = connected.ok("status")
    assert "names ACME-001" in r.stdout


def test_adopt_uses_the_match_order_and_refuses_to_guess(connected: Clone, jira: FakeJira) -> None:
    k1 = jira.make_issue("[ACME-020] Tagged by hand")
    k2 = jira.make_issue("[ACME-021] Two tags", labels=["slate-ACME-022"])
    k3 = jira.make_issue("No tag at all")
    r = connected.fail("jira", "adopt", k2)
    errors_ok(r)
    assert "more than one Slate id" in r.stderr
    connected.ok("jira", "adopt", k1, k3)
    assert "Tagged by hand" in connected.ok("show", "ACME-020").stdout
    assert jira.issues[k3]["fields"]["summary"] == "[ACME-021] No tag at all"
    connected.ok("jira", "adopt", k2, "--as", "ACME-030")
    assert "Two tags" in connected.ok("show", "ACME-030").stdout


def test_doctor_lists_issues_not_on_the_board(connected: Clone, jira: FakeJira) -> None:
    jira.make_issue("Made in Jira later")
    out = connected.run("doctor", "--json").stdout
    assert "jira-not-on-board" in out


# ---------------------------------------------------------------- owners and the team


def test_a_new_jira_ticket_is_owned_by_its_creator(connected: Clone, jira: FakeJira) -> None:
    connected.ok("new", "--title", "Dark mode", "--summary", "s", "--phase", "P1", "--draft")
    iss = jira.by_label("slate-ACME-004")[0]
    assert iss["fields"]["assignee"]["displayName"] == "Priya Shah"
    assert "Owner: Priya Shah" in connected.ok("show", "ACME-004").stdout


def test_new_owner_and_assign_use_jira_users(connected: Clone, jira: FakeJira) -> None:
    connected.ok("add-member", "Sam Lee", "--role", "game developer", "--email", SAM[1])
    connected.ok("new", "--title", "Boss fight", "--summary", "s", "--phase", "P1", "--draft", "--owner", "Sam Lee")
    assert jira.by_label("slate-ACME-004")[0]["fields"]["assignee"]["displayName"] == "Sam Lee"
    connected.ok("assign", "ACME-003", "--to", "Sam Lee")
    assert jira.ticket_issue("ACME-003")["fields"]["assignee"]["displayName"] == "Sam Lee"
    r = connected.fail("assign", "ACME-003", "--to", "Nobody Here", "--not-member")
    errors_ok(r)
    assert "no single Jira user" in r.stderr


def test_next_mine_skips_tickets_owned_by_others(connected: Clone, sam: Clone) -> None:
    connected.ok("assign", "ACME-001", "--to", "Sam Lee", "--not-member")
    assert "ACME-001" in sam.ok("next", "--mine").stdout.split("Next ticket:")[1]
    assert "ACME-001" not in connected.ok("next", "--mine").stdout.split("Next ticket:")[1]


def test_members_work_on_a_local_board_too(priya: Clone, jira: FakeJira) -> None:
    priya.ok("add-member", "Priya Shah", "--role", "game developer")
    priya.ok("add-member", "Sam Lee", "--role", "designer", "--email", SAM[1])
    r = priya.fail("add-member", "sam lee")
    errors_ok(r)
    assert "Sam Lee" in priya.ok("members", "--role", "designer").stdout
    assert "Priya" not in priya.ok("members", "--role", "designer").stdout
    priya.ok("assign", "ACME-001", "--to", "Sam Lee")
    assert priya.board.ticket("ACME-001")["owner"] == "Sam Lee"
    r = priya.fail("assign", "ACME-001", "--to", "Stranger")
    errors_ok(r)
    assert "not on the team" in r.stderr and "add-member" in r.stderr
    r = priya.fail("edit", "ACME-001", "owner=Sam Lee")
    assert "assign" in r.stderr
    r = priya.fail("remove-member", "Sam Lee")
    errors_ok(r)
    assert "still owns ACME-001" in r.stderr
    priya.ok("assign", "ACME-001", "--nobody")
    priya.ok("remove-member", "Sam Lee")
    priya.ok("edit-member", "Priya Shah", "--add-role", "lead", "--rename", "Priya S")
    assert json.loads(priya.ok("members", "--json").stdout) == [
        {"name": "Priya S", "roles": ["game developer", "lead"]}]
    assert jira.log == []


def test_members_reach_jira_with_the_board(connected: Clone, sam: Clone) -> None:
    connected.ok("add-member", "Priya Shah", "--role", "game developer")
    assert "Priya Shah" in sam.ok("members", "--role", "game developer").stdout


# ---------------------------------------------------------------- parity: same commands, same output


PARITY = [
    ("next", "--as", "me"),
    ("set", "ACME-001", "in_progress", "--handoff", "start", "--as", "me"),
    ("check-item", "ACME-001", "test", "0", "--evidence", "t1"),
    ("set", "ACME-001", "review", "--handoff", "built", "--as", "me"),
    ("set", "ACME-002", "in_progress", "--handoff", "x", "--as", "me"),
    ("edit", "ACME-003", "title=Changed title"),
    ("note", "ACME-003", "waiting on legal"),
    ("rerank", "ACME-003", "--first"),
    ("cancel", "ACME-003", "--reason", "not needed"),
    ("uncancel", "ACME-003", "--handoff", "back"),
    ("list", "5"),
    ("check",),
    ("status",),
]


def test_commands_behave_the_same_in_both_modes(tmp_path: Path, jira: FakeJira) -> None:
    local = Clone(tmp_path / "local", jira, PRIYA)
    local.board.write(seeded_doc())
    local.ok("migrate")
    remote = Clone(tmp_path / "remote", jira, PRIYA)
    remote.board.write(seeded_doc())
    remote.ok("migrate")
    connect(remote)
    for args in PARITY:
        a, b = local.run(*args), remote.run(*args)
        # the two boards' claims can land either side of a minute boundary
        norm = lambda s: re.sub(r"since \d{4}-\d\d-\d\d \d\d:\d\d", "since <time>",  # noqa: E731
                                re.sub(r" · Jira: [A-Z]+-\d+", "", s))
        assert (a.returncode, norm(a.stdout), a.stderr) == (b.returncode, norm(b.stdout), b.stderr), args


# ---------------------------------------------------------------- the board page on a Jira board


def test_the_board_page_reads_and_writes_jira(connected: Clone, jira: FakeJira) -> None:
    from test_serve import free_port, request, wait_for

    (connected.board.dir / "index.html").write_text("<!doctype html><html><head></head><body>Slate</body></html>\n",
                                                    encoding="utf-8")
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(connected.board.script), "serve", "--port", str(port),
                             "--strict-port", "--idle-exit", "0"], cwd=str(connected.root), env=connected.env(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    try:
        def up() -> bool:
            try:
                return request(port, "GET", "/api/info")[0] == 200
            except OSError:
                return False
        assert wait_for(up), proc.stdout.read() if proc.stdout else ""
        token = request(port, "GET", "/api/info")[1]["token"]
        assert not (connected.board.dir / "tickets.json").exists()
        code, doc, _ = request(port, "GET", "/tickets.json")
        assert code == 200 and {t["id"] for t in doc["tickets"]} >= {"ACME-001", "ACME-002", "ACME-003"}
        key = jira.ticket_issue("ACME-001")["key"]
        code, out, _ = request(port, "POST", "/api/set", {"id": "ACME-001", "status": "in_progress"}, token=token)
        assert code == 200 and out["ok"] is True, out
        assert jira.issues[key]["fields"]["status"]["name"] == jira.status_view(
            jira.status_named("In Progress") or jira.status_named("In progress"))["name"]
        # A move made in Jira shows on the page without restarting the server.
        jira.edit_in_jira(key, summary="[ACME-001] Renamed in Jira")
        def renamed() -> bool:
            d = request(port, "GET", "/tickets.json")[1]
            return any(t["id"] == "ACME-001" and t["title"] == "Renamed in Jira" for t in d["tickets"])
        assert wait_for(renamed, timeout=15)
        assert not (connected.board.dir / "tickets.json").exists()
    finally:
        proc.terminate()
        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_the_board_page_explains_when_jira_is_down(connected: Clone, jira: FakeJira) -> None:
    from test_serve import free_port, request, wait_for

    (connected.board.dir / "index.html").write_text("<!doctype html><html><body>Slate</body></html>\n",
                                                    encoding="utf-8")
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(connected.board.script), "serve", "--port", str(port),
                             "--strict-port", "--idle-exit", "0"], cwd=str(connected.root), env=connected.env(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    try:
        def up() -> bool:
            try:
                return request(port, "GET", "/api/info")[0] == 200
            except OSError:
                return False
        assert wait_for(up)
        jira.down = True
        token = request(port, "GET", "/api/info")[1]["token"]
        code, out, _ = request(port, "POST", "/api/set", {"id": "ACME-001", "status": "in_progress"}, token=token)
        assert code >= 400 and "reach" in json.dumps(out), (code, out)
        code, out, _ = request(port, "GET", "/tickets.json")
        assert code == 503 and "reach" in json.dumps(out), (code, out)
    finally:
        proc.terminate()
        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------------------------------------------------------------- SLATE-008: the board page follows the board


@pytest.fixture
def page_servers() -> Any:
    """Clones whose background board server (serve --ensure) is stopped after the test."""
    clones: List[Clone] = []
    yield clones
    from test_serve import kill
    for c in clones:
        try:
            rec = json.loads((c.board.dir / ".slate-serve.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec.get("pid"), int):
            kill(rec["pid"])


def page_server(c: Clone) -> Dict[str, Any]:
    return json.loads((c.board.dir / ".slate-serve.json").read_text(encoding="utf-8"))


def start_page(c: Clone, clones: List[Clone]) -> Dict[str, Any]:
    from test_serve import free_port
    clones.append(c)
    c.ok("serve", "--ensure", "--port", str(free_port()))
    return page_server(c)


def page_ids(port: int) -> set:
    from test_serve import request
    code, doc, _ = request(port, "GET", "/tickets.json")
    assert code == 200, doc
    return {t["id"] for t in doc["tickets"]}


def test_when_a_server_started_on_a_local_board_is_running_and_the_board_is_connected_to_jira_then_the_page_serves_the_jira_board(
        priya: Clone, jira: FakeJira, page_servers: List[Clone]) -> None:
    from test_serve import request
    before = start_page(priya, page_servers)
    assert before["storage"] == "local"
    r = connect(priya)
    assert "Restarted the board page" in r.stdout and before["url"] in r.stdout, r.stdout
    after = page_server(priya)
    assert after["port"] == before["port"] and after["pid"] != before["pid"]
    assert after["storage"].startswith("jira")
    info = request(after["port"], "GET", "/api/info")[1]
    assert info["storage"] == after["storage"] and info["pid"] == after["pid"]
    assert not priya.board.tickets.exists()
    assert page_ids(after["port"]) >= {"ACME-001", "ACME-002", "ACME-003"}  # read from Jira


def test_when_the_board_is_disconnected_from_jira_then_the_running_page_serves_the_local_board(
        connected: Clone, jira: FakeJira, page_servers: List[Clone]) -> None:
    from test_serve import request
    before = start_page(connected, page_servers)
    assert before["storage"].startswith("jira")
    r = connected.ok("jira", "disconnect")
    assert "Restarted the board page" in r.stdout, r.stdout
    after = page_server(connected)
    assert after["port"] == before["port"] and after["pid"] != before["pid"] and after["storage"] == "local"
    assert request(after["port"], "GET", "/api/info")[1]["storage"] == "local"
    assert page_ids(after["port"]) >= {"ACME-001", "ACME-002", "ACME-003"}  # kanban/tickets.json again


def test_a_dry_run_connect_or_disconnect_leaves_the_running_page_alone(priya: Clone, jira: FakeJira,
                                                                        page_servers: List[Clone]) -> None:
    before = start_page(priya, page_servers)
    r = priya.ok("jira", "connect", "--site", jira.url, "--project", jira.project, "--migrate", "yes", "--dry-run")
    assert "Restarted" not in r.stdout and page_server(priya)["pid"] == before["pid"]


def test_a_teammate_joining_the_jira_board_gets_the_page_restarted_too(connected: Clone, tmp_path: Path,
                                                                        jira: FakeJira,
                                                                        page_servers: List[Clone]) -> None:
    s = Clone(tmp_path / "sam-local", jira, SAM)
    s.board.write(seeded_doc())
    s.ok("migrate")
    before = start_page(s, page_servers)
    r = s.ok("jira", "connect", "--site", jira.url, "--project", jira.project, "--join")
    assert "Restarted the board page" in r.stdout, r.stdout
    after = page_server(s)
    assert after["port"] == before["port"] and after["storage"].startswith("jira")


def test_when_serve_ensure_finds_a_server_for_the_other_storage_then_it_restarts_it_on_the_same_port(
        connected: Clone, jira: FakeJira, page_servers: List[Clone]) -> None:
    from test_serve import pid_alive, request, wait_for
    before = start_page(connected, page_servers)
    assert before["storage"].startswith("jira")
    # another branch checked out by hand: the board is kanban/tickets.json there
    connected.board.write(seeded_doc())
    connected.slate_md("local")
    r = connected.ok("serve", "--ensure", "--port", str(before["port"]))
    assert "restart" in r.stdout.lower() and "already running" not in r.stdout, r.stdout
    after = page_server(connected)
    assert after["port"] == before["port"] and after["pid"] != before["pid"] and after["storage"] == "local"
    assert wait_for(lambda: not pid_alive(before["pid"]), timeout=10)
    assert request(after["port"], "GET", "/api/info")[1]["storage"] == "local"
    # and back: the same check the other way round
    connected.slate_md("jira")
    r = connected.ok("serve", "--ensure", "--port", str(before["port"]))
    back = page_server(connected)
    assert back["port"] == before["port"] and back["storage"].startswith("jira") and back["pid"] != after["pid"]
    # nothing changed since: reused, not restarted
    r = connected.ok("serve", "--ensure", "--port", str(before["port"]))
    assert "already running" in r.stdout and page_server(connected)["pid"] == back["pid"]


# ---------------------------------------------------------------- more commands, every refusal


def test_statuses_create_needs_an_admin_and_then_fixes_the_column(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    jira.workflow = [s for s in jira.workflow if jira.statuses[s]["name"] != "Review"]
    before = len(jira.writes())
    r = c.fail("jira", "statuses", "--create", "--dry-run")
    assert "MISSING in Jira" in r.stdout and "jira statuses --create" in r.stdout
    assert len(jira.writes()) == before
    s = Clone(tmp_path / "s", jira, SAM, source="jira")
    r = s.fail("jira", "statuses", "--create")
    errors_ok(r)
    assert "admin" in r.stderr.lower()
    r = c.ok("jira", "statuses", "--create")
    assert "Created 1 status" in r.stdout and "Review" in r.stdout
    assert "every Slate column has a Jira status" in c.ok("jira", "statuses").stdout
    c.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    c.ok("set", "ACME-001", "review", "--handoff", "built")


def test_adopt_all_previews_then_brings_untagged_issues_in_as_drafts(connected: Clone, jira: FakeJira) -> None:
    k1 = jira.make_issue("Login page is slow")
    k2 = jira.make_issue("Export to CSV")
    before = len(jira.writes())
    r = connected.ok("jira", "adopt", "--all", "--dry-run")
    assert k1 in r.stdout and k2 in r.stdout and "Preview only" in r.stdout
    assert len(jira.writes()) == before
    r = connected.ok("jira", "adopt", "--all")
    assert "Brought 2 issue(s)" in r.stdout
    drafts = [t for t in json.loads(connected.ok("export", "--json", "--drafts").stdout) if t["status"] == "draft"]
    assert {t["title"] for t in drafts} >= {"Login page is slow", "Export to CSV"}
    assert jira.issues[k1]["fields"]["summary"].startswith("[ACME-")
    assert "slate" in jira.issues[k1]["fields"]["labels"]
    assert "Brought 0 issue(s)" in connected.ok("jira", "adopt", "--all").stdout


def test_adopt_refusals_say_what_to_do(connected: Clone, priya: Clone, jira: FakeJira) -> None:
    errors_ok(connected.fail("jira", "adopt", code=2))
    k1, k2 = jira.make_issue("One"), jira.make_issue("Two")
    errors_ok(connected.fail("jira", "adopt", k1, k2, "--as", "ACME-040", code=2))


def test_adopt_and_disconnect_on_a_local_board_point_at_connect(priya: Clone) -> None:
    for args in (("jira", "adopt", "--all"), ("jira", "disconnect")):
        r = priya.fail(*args)
        errors_ok(r)
        assert "doesn't live in Jira" in r.stderr


def test_a_second_clone_joins_the_board_already_in_jira(connected: Clone, tmp_path: Path, jira: FakeJira) -> None:
    s = Clone(tmp_path / "sam-local", jira, SAM)
    s.board.write(seeded_doc())
    s.ok("migrate")
    before = len(jira.writes())
    r = s.fail("jira", "connect", "--site", jira.url, "--project", jira.project, "--migrate", "yes")
    errors_ok(r)
    assert "already has a Slate board" in r.stderr and "--join" in r.stderr
    s.ok("jira", "connect", "--site", jira.url, "--project", jira.project, "--join")
    assert len(jira.writes()) == before
    assert "Board source: jira" in s.settings()
    assert "ACME-001" in s.ok("show", "ACME-001").stdout
    r = s.fail("jira", "connect", "--site", jira.url, "--project", jira.project, "--join")
    errors_ok(r)
    assert "already lives in Jira" in r.stderr


def test_member_edits_and_their_refusals(priya: Clone) -> None:
    priya.ok("add-member", "Sam Lee", "--role", "designer", "--role", "tester")
    priya.ok("edit-member", "sam lee", "--email", SAM[1])
    priya.ok("edit-member", "Sam Lee", "--role", "game developer")
    assert json.loads(priya.ok("members", "--json").stdout) == [
        {"name": "Sam Lee", "roles": ["game developer"], "email": SAM[1]}]
    priya.ok("edit-member", "Sam Lee", "--email", "")
    assert "email" not in json.loads(priya.ok("members", "--json").stdout)[0]
    assert "No team members with the role 'designer'" in priya.ok("members", "--role", "designer").stdout
    priya.ok("add-member", "Ana Ruiz")
    for args in (("edit-member", "Nobody", "--role", "x"), ("remove-member", "Nobody"),
                 ("edit-member", "Sam Lee", "--rename", "ana ruiz")):
        errors_ok(priya.fail(*args))
    errors_ok(priya.fail("add-member", " ", code=2))
    priya.ok("assign", "ACME-002", "--to", "Sam Lee")
    priya.ok("edit-member", "Sam Lee", "--rename", "Samuel Lee")
    assert priya.board.ticket("ACME-002")["owner"] == "Samuel Lee"
    priya.ok("remove-member", "Samuel Lee", "--keep-owners")
    assert priya.board.ticket("ACME-002")["owner"] == "Samuel Lee"


def test_assign_me_and_its_refusals_on_a_local_board(priya: Clone) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(priya.root), check=True)
    subprocess.run(["git", "config", "user.name", "Priya Shah"], cwd=str(priya.root), check=True)
    priya.ok("assign", "ACME-001,ACME-003", "--to", "me")
    assert priya.board.ticket("ACME-003")["owner"] == "Priya Shah"
    assert "Owner: Priya Shah" in priya.ok("show", "ACME-001").stdout
    errors_ok(priya.fail("assign", "ACME-001", code=2))
    errors_ok(priya.fail("assign", "ACME-001", "--to", "me", "--nobody", code=2))
    priya.ok("add-member", "Sam Lee")
    r = priya.fail("new", "--title", "X", "--summary", "y", "--phase", "P1", "--owner", "Stranger", "--draft")
    errors_ok(r)
    assert "--not-member" in r.stderr
    priya.ok("new", "--title", "X", "--summary", "y", "--phase", "P1", "--owner", "Stranger", "--not-member", "--draft")


def test_a_broken_member_list_is_reported_with_a_fix(priya: Clone) -> None:
    doc = priya.board.load()
    doc["meta"]["members"] = [{"name": "Sam"}, {"name": "sam"}, {"name": "Ana", "roles": "dev", "email": "nope"},
                              {"roles": ["x"]}]
    doc["tickets"][0]["owner"] = ""
    priya.board.write(doc)
    r = priya.fail("check")
    out = r.stdout + r.stderr
    for bit in ("listed twice", "members[2].roles", "members[2].email", "members[3]", "owner"):
        assert bit in out, bit
    assert "fix: " in out


def test_connecting_a_board_without_phases_puts_existing_issues_in_a_from_jira_phase(tmp_path: Path,
                                                                                    jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.ok("init", "--project", "Acme", "--prefix", "ACME")
    key = jira.make_issue("Fix the login page")
    connect(c)
    assert "Board source: jira" in c.settings() and not (c.board.dir / "tickets.json").exists()
    out = c.ok("show", "ACME-001").stdout
    assert "Fix the login page" in out and "From Jira" in out
    assert jira.issues[key]["fields"]["summary"] == "[ACME-001] Fix the login page"


def test_a_failed_adoption_still_finishes_the_connect_and_says_how_to_retry(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    c.ok("migrate")
    jira.make_issue("[ACME-002] Clashes with a ticket that is moving")
    r = connect(c)
    assert "Board source: jira" in c.settings() and not (c.board.dir / "tickets.json").exists()
    assert "not brought onto the board" in r.stdout and "jira adopt" in r.stdout
    c.ok("status")


def test_a_draft_moved_to_done_in_jira_says_what_is_missing(connected: Clone, jira: FakeJira) -> None:
    connected.ok("new", "--title", "Half an idea", "--summary", "Not planned yet", "--phase", "P1", "--draft")
    tid = [t["id"] for t in json.loads(connected.ok("export", "--json", "--drafts").stdout)
           if t["title"] == "Half an idea"][0]
    key = jira.ticket_issue(tid)["key"]
    jira.move_in_jira(key, "Done", jira.sam)
    out = connected.ok("status").stdout
    line = next(ln for ln in out.splitlines() if "can't accept it" in ln)
    assert "acceptance" in line or "story" in line or "description" in line, line
    assert "(missing (required))" not in line


def test_a_jira_key_that_is_already_a_slate_id_pairs_by_key(connected: Clone, jira: FakeJira) -> None:
    import itertools
    jira.counter = itertools.count(140)
    key = jira.make_issue("Made in Jira with a Slate-shaped key")
    assert key == "ACME-140"
    connected.ok("jira", "adopt", key)
    out = connected.ok("show", "ACME-140").stdout
    assert "Made in Jira with a Slate-shaped key" in out and "Jira: ACME-140" in out
    assert jira.issues[key]["fields"]["summary"] == "[ACME-140] Made in Jira with a Slate-shaped key"



# ---------------------------------------------------------------- review fixes


def test_a_wrong_tag_is_put_right_by_the_next_change(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    jira.edit_in_jira(key, summary="[ACME-099] Renamed by hand", labels=["slate", "slate-ACME-099"])
    assert "names ACME-099" in connected.ok("status").stdout
    connected.ok("note", "ACME-003", "retagged")
    f = jira.issues[key]["fields"]
    assert f["summary"] == "[ACME-003] Renamed by hand"
    assert "slate-ACME-003" in f["labels"] and "slate-ACME-099" not in f["labels"]
    assert "names ACME-099" not in connected.ok("status").stdout


def test_labels_and_descriptions_people_wrote_in_jira_are_kept(connected: Clone, jira: FakeJira) -> None:
    key = jira.make_issue("Login is slow", labels=["customer-x"])
    jira.issues[key]["fields"]["description"] = {"type": "doc", "version": 1, "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "Seen by three customers on Mondays."}]}]}
    connected.ok("jira", "adopt", key)
    f = jira.issues[key]["fields"]
    assert "customer-x" in f["labels"] and "slate" in f["labels"]
    assert "Seen by three customers on Mondays." in json.dumps(f["description"])
    k3 = jira.ticket_issue("ACME-003")["key"]
    jira.edit_in_jira(k3, labels=jira.issues[k3]["fields"]["labels"] + ["customer-y"])
    connected.ok("edit", "ACME-003", 'labels:=["ui"]')
    labels = jira.issues[k3]["fields"]["labels"]
    assert "customer-y" in labels and "ui" in labels


def test_join_dry_run_changes_nothing(connected: Clone, tmp_path: Path, jira: FakeJira) -> None:
    s = Clone(tmp_path / "sam-local", jira, SAM)
    s.board.write(seeded_doc())
    before = s.settings()
    r = s.ok("jira", "connect", "--site", jira.url, "--project", jira.project, "--join", "--dry-run")
    assert "Preview only" in r.stdout and s.settings() == before


def seeded_after_migrate(tmp_path: Path, jira: FakeJira) -> Dict[str, Any]:
    c = Clone(tmp_path / "reference", jira, PRIYA)
    c.board.write(seeded_doc())
    c.ok("migrate")
    return c.board.load()


def test_a_connect_that_stopped_half_way_carries_on_when_run_again(priya: Clone, tmp_path: Path,
                                                                   jira: FakeJira) -> None:
    jira.fail_next.append((r"POST /rest/api/3/issue/[A-Z]+-\d+/transitions", 403))
    r = priya.fail("jira", "connect", "--site", jira.url, "--project", jira.project, "--migrate", "yes")
    errors_ok(r)
    assert "jira connect" in r.stderr and "carries on" in r.stderr
    assert (priya.board.dir / "tickets.json").exists() and "Board source: jira" not in priya.settings()
    s = Clone(tmp_path / "sam-local", jira, SAM)
    s.board.write(seeded_doc())
    r = s.fail("jira", "connect", "--site", jira.url, "--project", jira.project, "--join")
    errors_ok(r)
    assert "stopped half-way" in r.stderr
    epics = len(jira.by_label("slate-phase"))
    connect(priya)
    assert len(jira.by_label("slate-phase")) == epics
    for tid in ("ACME-001", "ACME-002", "ACME-003"):
        assert len(jira.by_label(f"slate-{tid}")) == 1, tid
    priya.ok("jira", "disconnect")
    assert priya.board.load()["tickets"] == seeded_after_migrate(tmp_path, jira)["tickets"]


def test_a_half_written_ticket_is_finished_by_the_next_change(connected: Clone, jira: FakeJira) -> None:
    jira.fail_next.append((r"POST /rest/api/3/issue/[A-Z]+-\d+/transitions", 403))
    r = connected.fail("new", "--title", "Half sent", "--summary", "s", "--phase", "P1", "--draft")
    assert "redo only what's missing" in r.stderr and "status" in r.stderr
    tid = [t["id"] for t in json.loads(connected.ok("export", "--json", "--drafts").stdout)
           if t["title"] == "Half sent"]
    assert len(tid) == 1
    connected.ok("note", tid[0], "finish it")
    iss = jira.ticket_issue(tid[0])
    assert iss["fields"]["status"]["name"] == "Draft"
    assert "pending" not in json.dumps(iss["properties"].get("slate"))


def test_two_claims_landing_at_the_same_moment_have_one_winner(connected: Clone, jira: FakeJira) -> None:
    key = jira.ticket_issue("ACME-003")["key"]
    orig = jira.route

    def route(method: str, path: str, query: Any, body: Any, u: Any) -> Any:
        out = orig(method, path, query, body, u)
        # Sam's claim reaches Jira just after Priya's, before her command has finished
        if method == "PUT" and path == f"/rest/api/3/issue/{key}/assignee" and not getattr(jira, "raced", False):
            jira.raced = True
            jira.issues[key]["fields"]["assignee"] = dict(jira.sam)
        return out

    jira.route = route  # type: ignore[assignment]
    r = connected.fail("set", "ACME-003", "in_progress", "--handoff", "Priya starts")
    errors_ok(r)
    assert "Sam Lee" in r.stderr and "same moment" in r.stderr
    assert "Sam Lee" in connected.ok("show", "ACME-003").stdout


def test_signing_in_does_not_hold_the_board_lock(connected: Clone) -> None:
    import socket
    lock = connected.board.dir / LOCKNAME
    lock.write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "time": "2099-01-01T00:00:00Z"}),
                    encoding="utf-8")
    try:
        r = connected.ok("jira", "whoami")
        assert "Priya Shah" in r.stdout
    finally:
        lock.unlink()


def test_a_project_key_with_odd_characters_is_refused(priya: Clone, jira: FakeJira) -> None:
    (priya.root / "SLATE.md").write_text(f"Board source: jira\nJira site: {jira.url}\nJira project: AC\"ME\n",
                                         encoding="utf-8")
    r = priya.fail("status")
    errors_ok(r)
    assert "project key" in r.stderr
    assert jira.log == []


# ---------------------------------------------------------------- jira check: is everything ready?


def check_args(c: Clone) -> List[str]:
    return ["jira", "check", "--site", c.jira.url, "--project", c.jira.project]


def test_jira_check_before_connecting_says_everything_is_ready(priya: Clone, jira: FakeJira) -> None:
    r = priya.ok(*check_args(priya))
    out = r.stdout
    assert "Signed in to" in out and "Priya Shah" in out
    assert "team-managed" in out and "Story, Bug, Epic" in out
    assert "connect adds" in out and "Review" in out           # missing columns, and this person can add them
    assert "no Slate board in ACME yet" in out and "jira connect" in out
    assert "Ready" in out
    assert jira.writes() == []


def test_jira_check_when_not_signed_in_says_how_to_sign_in(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail(*check_args(priya), signed_in=False)
    assert "jira login" in r.stdout and "without scopes" in r.stdout
    assert "separate terminal window" in " ".join(r.stdout.split())
    assert jira.log == []


def test_jira_check_without_admin_rights_names_who_adds_the_columns(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "sam", jira, SAM)
    c.board.write(seeded_doc())
    r = c.fail(*check_args(c))
    assert "Jira admin" in r.stdout and "Jira statuses:" in r.stdout
    assert "thing(s) to sort out" in r.stdout
    assert jira.writes() == []


def test_jira_check_names_a_missing_permission_and_an_unassignable_user(priya: Clone, jira: FakeJira) -> None:
    jira.denied.add("TRANSITION_ISSUES")
    jira.unassignable.add(jira.priya["accountId"])
    r = priya.fail(*check_args(priya))
    assert "Transition issues" in r.stdout
    assert "assignable" in r.stdout.lower()
    assert "ask the user:" in r.stdout


def test_jira_check_on_a_company_managed_project_without_epics(tmp_path: Path) -> None:
    fake = FakeJira(style="classic", epics=False).start()
    try:
        fake.add_user(*PRIYA, admin=True)
        c = Clone(tmp_path / "p", fake, PRIYA)
        c.board.write(seeded_doc())
        r = c.ok(*check_args(c))
        assert "company-managed" in r.stdout
        assert "no Epic" in r.stdout and "Unmapped statuses" in r.stdout
    finally:
        fake.stop()


def test_jira_check_for_a_new_teammate_on_a_connected_board(connected: Clone, sam: Clone, jira: FakeJira) -> None:
    before = len(jira.writes())
    r = sam.ok("jira", "check")  # the team list is optional: a note, not a problem
    assert "Slate board is in ACME" in r.stdout and "Ready" in r.stdout
    assert "not on the team list (optional" in r.stdout
    assert "add-member" in r.stdout and SAM[1] in r.stdout
    assert len(jira.writes()) == before
    r = sam.fail("add-member", "Sam Lee", "--role", "designer", "--email", SAM[1])
    errors_ok(r)
    assert "Administer projects" in r.stderr                       # board settings need a project admin
    connected.ok("add-member", "Sam Lee", "--role", "designer", "--email", SAM[1])
    after_member = len(jira.writes())
    r = sam.ok("jira", "check")
    assert "Ready" in r.stdout and "team list" in r.stdout
    assert len(jira.writes()) == after_member


def test_jira_check_does_not_wait_for_the_board_lock(connected: Clone) -> None:
    import socket
    lock = connected.board.dir / LOCKNAME
    lock.write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "time": "2099-01-01T00:00:00Z"}),
                    encoding="utf-8")
    try:
        r = connected.run("jira", "check")  # its exit code depends on the team list; it must never wait for the lock
        assert "busy" not in r.stderr.lower() and "Signed in to" in r.stdout
    finally:
        lock.unlink()


def test_jira_check_with_an_unknown_project_says_what_to_check(priya: Clone, jira: FakeJira) -> None:
    r = priya.fail("jira", "check", "--site", jira.url, "--project", "NOPE")
    assert "NOPE" in r.stdout and "ask the user:" in r.stdout


def test_jira_check_needs_a_site_and_project(priya: Clone) -> None:
    r = priya.fail("jira", "check", code=2)
    errors_ok(r)
    assert "--project" in r.stderr


# ---------------------------------------------------------------- a teammate who hasn't joined yet


def test_the_session_line_tells_a_teammate_who_is_not_signed_in_what_to_do(sam: Clone) -> None:
    r = sam.ok("next", "--brief", signed_in=False)
    assert "lives in Jira (ACME)" in r.stdout and "not signed in" in r.stdout and "/slate:init" in r.stdout
    assert "tickets.json" not in r.stdout


def test_the_session_line_says_when_jira_cannot_be_reached(connected: Clone, jira: FakeJira) -> None:
    jira.down = True
    r = connected.ok("next", "--brief")
    assert "Jira" in r.stdout and "jira check" in r.stdout


def test_a_rejected_token_says_how_to_make_one_that_works(connected: Clone, jira: FakeJira) -> None:
    jira.fail_next.append((r"GET /rest/api/3/myself", 401))
    r = connected.fail("jira", "whoami")
    errors_ok(r)
    assert "without scopes" in r.stderr and "id.atlassian.com" in r.stderr


# ---------------------------------------------------------------- the workflow update Jira expects


def test_adding_columns_sends_the_workflow_update_jira_expects(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)  # the fake refuses (400) any workflow update that doesn't match Jira's spec
    body = [b for m, p, b in jira.log if p == "/rest/api/3/workflows/update"][-1]
    names = {s["name"] for s in body["statuses"]}
    assert {"To Do", "In Progress", "Done", "Review", "Waiting for merge"} <= names  # existing ones are sent too
    for s in body["statuses"]:
        assert s["id"] and s["statusReference"] and s["statusCategory"] in ("TODO", "IN_PROGRESS", "DONE")
    for w in body["workflows"]:
        assert {"id", "version", "statuses", "transitions"} <= set(w)
        assert "deprecated" not in json.dumps(w["statuses"])
        tids = [t["id"] for t in w["transitions"]]
        assert len(tids) == len(set(tids))
    assert jira.workflow_update_problems(body) == []


def test_a_workflow_update_jira_rejects_asks_for_an_admin(tmp_path: Path, jira: FakeJira) -> None:
    jira.fail_next.append((r"POST /rest/api/3/workflows/update", 400))
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    r = c.fail("jira", "connect", "--site", jira.url, "--project", "ACME", "--migrate", "yes")
    errors_ok(r)
    assert "couldn't add Slate's columns" in r.stderr and "Jira statuses:" in r.stderr


def test_connect_needs_a_project_admin_even_when_every_column_is_mapped(tmp_path: Path, jira: FakeJira) -> None:
    for name in ("Draft", "Backlog", "Ready", "Review", "User testing", "Waiting for merge", "Cancelled"):
        jira.add_status(name)
    c = Clone(tmp_path / "sam", jira, SAM)
    c.board.write(seeded_doc())
    for extra in (["--dry-run"], []):
        r = c.fail("jira", "connect", "--site", jira.url, "--project", "ACME", "--migrate", "yes", *extra)
        errors_ok(r)
        assert "Administer projects" in r.stderr and "jira check" in r.stderr
    assert jira.writes() == []
    assert "Board source: local" in c.settings()


# ---------------------------------------------------------------- SLATE-004: Jira's search lags behind writes


def lagging(c: Clone, jira: FakeJira) -> None:
    jira.index()
    jira.lag = True


def new_ticket(c: Clone, title: str) -> str:
    r = c.ok("new", "--draft", "--title", title, "--summary", "s", "--phase", "P1")
    m = re.search(r"\b(ACME-\d+)\b", r.stdout)
    assert m, r.stdout
    return m.group(1)


def test_a_ticket_created_a_moment_ago_shows_in_the_next_command(connected: Clone, jira: FakeJira) -> None:
    lagging(connected, jira)
    tid = new_ticket(connected, "Made just now")
    assert tid in connected.ok("status").stdout
    assert "Made just now" in connected.ok("show", tid).stdout


def test_two_tickets_created_back_to_back_get_different_ids(connected: Clone, jira: FakeJira) -> None:
    lagging(connected, jira)
    a = new_ticket(connected, "First of two")
    b = new_ticket(connected, "Second of two")
    assert a != b
    assert len(jira.by_label(f"slate-{a}")) == 1 and len(jira.by_label(f"slate-{b}")) == 1


def test_a_move_made_a_moment_ago_shows_in_the_next_command(connected: Clone, jira: FakeJira) -> None:
    lagging(connected, jira)
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "start")
    assert "status in_progress" in connected.ok("show", "ACME-001").stdout
    connected.ok("edit", "ACME-003", "title=Renamed a moment ago")
    assert "Renamed a moment ago" in connected.ok("show", "ACME-003").stdout


def test_without_the_remembered_issues_search_would_be_stale(connected: Clone, jira: FakeJira) -> None:
    lagging(connected, jira)
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "start")
    (connected.home / "recent.json").unlink()  # as if another machine had made the change
    assert "status in_progress" not in connected.ok("show", "ACME-001").stdout
    jira.index()  # Jira catches up
    assert "status in_progress" in connected.ok("show", "ACME-001").stdout


def test_remembered_changes_older_than_ten_minutes_are_not_sent(connected: Clone, jira: FakeJira) -> None:
    import time
    key = f"{jira.url} {jira.project}"
    (connected.home / "recent.json").write_text(
        json.dumps({key: [[90001, time.time() - 700], [90002, time.time() - 60]]}), encoding="utf-8")
    jira.reconciled.clear()
    connected.ok("status")
    sent = {i for r in jira.reconciled for i in r}
    assert 90002 in sent and 90001 not in sent


def test_the_remembered_list_keeps_only_issue_ids_outside_the_repo(connected: Clone, jira: FakeJira) -> None:
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "start")
    data = json.loads((connected.home / "recent.json").read_text(encoding="utf-8"))
    rows = data[f"{jira.url} {jira.project}"]
    assert rows and all(isinstance(i, int) and isinstance(t, float) for i, t in rows)
    assert not list(connected.root.rglob("recent.json"))
    assert len(rows) <= 50
    assert all(len(r) <= 50 for r in jira.reconciled)


def test_the_board_page_server_saves_what_it_changed_at_once(connected: Clone, jira: FakeJira) -> None:
    """The live page's server runs for hours: each write saves the list, not only when it stops."""
    sys.path.insert(0, str(connected.board.script.parent))
    lagging(connected, jira)
    (connected.home / "recent.json").unlink()
    env = connected.env()
    old = {k: os.environ.get(k) for k in ("SLATE_HOME", "SLATE_JIRA_EMAIL", "SLATE_JIRA_TOKEN")}
    cwd = os.getcwd()
    try:
        os.environ.update({k: env[k] for k in old})
        os.chdir(connected.root)
        import importlib.util
        spec = importlib.util.spec_from_file_location("board_live", str(connected.board.script))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        store = mod.JiraStore(dict(mod.board_settings()))
        doc = store.read()
        next(t for t in doc["tickets"] if t["id"] == "ACME-003")["title"] = "Saved by the page"
        store.write(doc)  # the process keeps running, as serve does
        assert (connected.home / "recent.json").exists()
    finally:
        os.chdir(cwd)
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        sys.path.remove(str(connected.board.script.parent))
    assert "Saved by the page" in connected.ok("show", "ACME-003").stdout


def test_a_search_that_repeats_its_page_token_is_refused(connected: Clone, jira: FakeJira) -> None:
    page = json.dumps({"issues": [{"id": "1", "key": "ACME-1", "fields": {}}], "nextPageToken": "same"}).encode()
    jira.raw_next += [(r"POST /rest/api/3/search/jql", 200, page)] * 2
    r = connected.fail("status")
    errors_ok(r)
    assert "same page" in r.stderr


# ---- HTTPS certificates (a Mac's python.org Python trusts no certificate until it is told to) -------------

def _board_module() -> Any:
    import importlib.util
    path = Path(__file__).resolve().parents[1] / "plugins" / "slate" / "assets" / "board" / "board.py"
    spec = importlib.util.spec_from_file_location("board_tls", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Answer:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> "_Answer":
        return self

    def __exit__(self, *a: Any) -> None:
        return None


class _Opener:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.opened = 0

    def open(self, req: Any, timeout: float = 0) -> Any:
        self.opened += 1
        if isinstance(self.result, BaseException):
            raise self.result
        return _Answer(self.result)


def _cert_error() -> Any:
    import ssl
    import urllib.error
    return urllib.error.URLError(ssl.SSLCertVerificationError(
        1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"))


def test_a_certificate_problem_says_how_to_fix_it(monkeypatch: Any) -> None:
    mod = _board_module()
    monkeypatch.setattr(mod.sys, "platform", "linux")
    c = mod.JiraClient("https://acme.atlassian.net", "priya@example.com", "t0ken")
    c.opener = _Opener(_cert_error())
    with pytest.raises(mod.Refused) as e:
        c.call("GET", "/rest/api/3/myself")
    assert "certificate" in e.value.message and "can't reach" not in e.value.message
    fixes = " ".join(e.value.fix)
    assert "Install Certificates.command" in fixes and "/usr/bin/python3" in fixes
    assert "SSL_CERT_FILE" in fixes and "never switches certificate checks off" in fixes
    assert any(f.startswith("ask the user:") for f in e.value.fix)
    assert "t0ken" not in e.value.message + fixes


def test_on_a_mac_a_certificate_problem_is_retried_with_the_macs_own_certificates(monkeypatch: Any) -> None:
    mod = _board_module()
    monkeypatch.setattr(mod.sys, "platform", "darwin")
    c = mod.JiraClient("https://acme.atlassian.net", "priya@example.com", "t0ken")
    first, second = _Opener(_cert_error()), _Opener(b'{"displayName": "Priya Shah"}')
    c.opener = first
    built = []
    monkeypatch.setattr(c, "build_opener", lambda: built.append(c.mac_certs) or second)
    assert c.call("GET", "/rest/api/3/myself") == {"displayName": "Priya Shah"}
    assert built == [True] and first.opened == 1 and second.opened == 1


def test_certificate_checks_stay_on_when_the_macs_certificates_are_added(monkeypatch: Any) -> None:
    import ssl
    mod = _board_module()
    monkeypatch.setattr(mod.sys, "platform", "darwin")
    asked = []
    monkeypatch.setattr(mod, "mac_trusted_certs", lambda: asked.append(1) or "")
    ctx = mod.tls_context(use_mac_certs=True)
    assert asked == [1]
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    monkeypatch.setattr(mod.sys, "platform", "linux")
    asked.clear()
    mod.tls_context(use_mac_certs=True)
    assert asked == []  # only a Mac has a keychain to ask


def test_jira_calls_use_the_certificate_context(monkeypatch: Any) -> None:
    mod = _board_module()
    seen = []
    monkeypatch.setattr(mod, "tls_context", lambda use_mac_certs=False: seen.append(use_mac_certs) or
                        __import__("ssl").create_default_context())
    mod.JiraClient("https://acme.atlassian.net", "priya@example.com", "t0ken")
    assert seen == [False]
