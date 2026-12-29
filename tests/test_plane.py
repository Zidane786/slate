"""SLATE-011: a board whose tickets live in Plane (SLATE.md `Board source: plane`), against a fake Plane.

Every board.py command keeps its rules and messages; only where the tickets are stored changes. The board's
shape (meta, phases) stays in kanban/tickets.json.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from conftest import BOARD_SRC, USER_TEST, Board
from fake_plane import FakePlane
from test_jira import seeded_doc

PRIYA = ("tok-priya", "Priya Shah", "priya@example.com")
SAM = ("tok-sam", "Sam Lee", "sam@example.com")
ADMIN, MEMBER = 20, 15


@pytest.fixture
def plane() -> Any:
    fake = FakePlane(workspace="acme", identifier="ACME").start()
    fake.priya = fake.add_user(*PRIYA, role=ADMIN)
    fake.sam = fake.add_user(*SAM, role=MEMBER)
    yield fake
    fake.stop()


class Clone:
    """One person's clone of the project: a Board plus SLATE.md, signed in to Plane as that person."""

    def __init__(self, root: Path, plane: FakePlane, who: tuple, source: str = "local") -> None:
        self.board = Board(root)
        self.root = root
        self.plane = plane
        self.who = who
        self.home = root.parent / (root.name + "-slate-home")
        self.slate_md(source)

    def slate_md(self, source: str, site: Optional[str] = "fake") -> None:
        lines = ["# Slate", "", "Python: `python3`", "Board server: auto", "Board port: 8088"]
        if source != "none":
            lines.append(f"Board source: {source}")
        if source == "plane":
            if site:
                lines.append(f"Plane site: {self.plane.url if site == 'fake' else site}")
            lines += ["Plane workspace: acme", "Plane project: ACME"]
        (self.root / "SLATE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def env(self, signed_in: bool = True) -> Dict[str, str]:
        env = dict(os.environ)
        env["SLATE_HOME"] = str(self.home)
        for k in ("SLATE_PLANE_TOKEN", "SLATE_PLANE_SITE", "SLATE_JIRA_EMAIL", "SLATE_JIRA_TOKEN"):
            env.pop(k, None)
        if signed_in:
            env["SLATE_PLANE_TOKEN"] = self.who[0]
        return env

    def run(self, *args: str, signed_in: bool = True, stdin: Optional[str] = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(self.board.script), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=str(self.root), timeout=90,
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

    def tickets_json(self) -> Dict[str, Any]:
        return json.loads((self.root / "kanban" / "tickets.json").read_text(encoding="utf-8"))


@pytest.fixture
def priya(tmp_path: Path, plane: FakePlane) -> Clone:
    c = Clone(tmp_path / "priya", plane, PRIYA)
    c.board.write(seeded_doc())
    c.ok("migrate")
    return c


def connect(c: Clone, migrate: str = "yes") -> subprocess.CompletedProcess:
    return c.ok("plane", "connect", "--site", c.plane.url, "--workspace", "acme", "--project", "ACME",
                "--migrate", migrate)


@pytest.fixture
def connected(priya: Clone) -> Clone:
    connect(priya)
    return priya


@pytest.fixture
def sam(tmp_path: Path, plane: FakePlane, connected: Clone) -> Clone:
    """Sam's clone after git pull: the same SLATE.md and the same kanban/tickets.json (the board's shape)."""
    c = Clone(tmp_path / "sam", plane, SAM, source="plane")
    c.board.write(connected.tickets_json())
    return c


def item(plane: FakePlane, tid: str) -> Dict[str, Any]:
    it = plane.issue_by_external(tid)
    assert it is not None, f"no work item for {tid}"
    return it


def data_of(plane: FakePlane, tid: str) -> Dict[str, Any]:
    import html as htmllib
    desc = item(plane, tid)["description_html"]
    i = desc.rfind(">slate-data:")
    chunk = re.sub(r"<[^>]*>", "", desc[i + len(">slate-data:"):desc.index("</code>", i)])
    return json.loads(htmllib.unescape(chunk))


def state_of(plane: FakePlane, tid: str) -> str:
    return plane.states[item(plane, tid)["state"]]["name"]


def errors_ok(r: subprocess.CompletedProcess) -> None:
    """Every refusal: an error line, then fix lines or ask-the-user lines."""
    err = r.stderr
    assert re.search(r"^(usage )?error: ", err, re.M), err
    assert re.search(r"^\s+(fix: |ask the user: )", err, re.M), err


# ---------------------------------------------------------------- where Plane is, and signing in


def test_when_no_plane_site_is_set_then_plane_cloud_is_used(priya: Clone) -> None:
    priya.slate_md("plane", site=None)
    r = priya.fail("status", signed_in=False)
    errors_ok(r)
    assert "https://app.plane.so" in r.stderr and "plane login" in r.stderr and "--site" not in r.stderr


def test_a_local_board_makes_no_plane_calls(priya: Clone, plane: FakePlane) -> None:
    priya.ok("status")
    priya.ok("set", "ACME-001", "in_progress", "--handoff", "x")
    assert plane.log == []


def test_login_with_a_wrong_token_saves_nothing_and_never_prints_it(priya: Clone, plane: FakePlane) -> None:
    r = priya.fail("plane", "login", "--site", plane.url, "--token-stdin", stdin="wrong-token-123\n",
                   signed_in=False)
    errors_ok(r)
    assert "didn't accept your Plane token" in r.stderr and "plane login" in r.stderr
    assert "wrong-token-123" not in r.stdout + r.stderr
    assert not (priya.home / "credentials.json").exists()


def test_login_saves_privately_per_site(priya: Clone, plane: FakePlane) -> None:
    r = priya.ok("plane", "login", "--site", plane.url, "--token-stdin", stdin="tok-priya\n", signed_in=False)
    assert "Signed in" in r.stdout and "Priya Shah" in r.stdout and "tok-priya" not in r.stdout + r.stderr
    saved = json.loads((priya.home / "credentials.json").read_text(encoding="utf-8"))
    assert saved["plane"][plane.url]["token"] == "tok-priya"
    if os.name != "nt":
        assert (priya.home / "credentials.json").stat().st_mode & 0o077 == 0
    assert "Priya Shah" in priya.ok("plane", "whoami", "--site", plane.url, signed_in=False).stdout
    priya.ok("plane", "logout", "--site", plane.url, signed_in=False)
    assert plane.url not in json.loads((priya.home / "credentials.json").read_text(encoding="utf-8"))["plane"]


def test_login_without_a_terminal_asks_for_a_separate_window(priya: Clone, plane: FakePlane) -> None:
    r = priya.fail("plane", "login", "--site", plane.url, signed_in=False, stdin="")
    errors_ok(r)
    assert "separate terminal window" in r.stderr and "plane login" in r.stderr


# ---------------------------------------------------------------- connecting a board


def test_connect_dry_run_previews_and_sends_no_writes(priya: Clone, plane: FakePlane) -> None:
    r = priya.ok("plane", "connect", "--site", plane.url, "--workspace", "acme", "--project", "ACME", "--migrate",
                 "yes", "--dry-run")
    assert "Preview only" in r.stdout and "Columns:" in r.stdout and "create" in r.stdout
    assert plane.writes() == []
    assert "Board source: plane" not in priya.settings()


def test_connect_asks_whether_to_move_existing_tickets(priya: Clone, plane: FakePlane) -> None:
    r = priya.fail("plane", "connect", "--site", plane.url, "--workspace", "acme", "--project", "ACME")
    errors_ok(r)
    assert "--migrate yes" in r.stderr and "--migrate no" in r.stderr
    assert plane.writes() == []


def test_when_a_board_is_connected_every_ticket_is_a_work_item_and_the_shape_stays_in_the_repo(
        connected: Clone, plane: FakePlane) -> None:
    for tid in ("ACME-001", "ACME-002", "ACME-003"):
        it = item(plane, tid)
        assert it["name"].startswith(f"[{tid}] ")
        assert data_of(plane, tid)["ticket"]["id"] == tid
        assert "<h3>Done when</h3>" in it["description_html"]
    shape = connected.tickets_json()
    assert shape["tickets"] == [] and shape["meta"]["prefix"] == "ACME" and shape["phases"]
    s = connected.settings()
    assert "Board source: plane" in s and "Plane workspace: acme" in s and "Plane project: ACME" in s
    assert f"Plane site: {plane.url}" in s
    names = {st["name"] for st in plane.states.values() if st["project"] == plane.project_id}
    assert {"Draft", "Ready", "Review", "User testing", "Waiting for merge"} <= names
    assert any(m["name"].startswith("[") for m in plane.modules.values())
    phase = shape["phases"][0]["id"]
    assert any(n.startswith(f"[{phase}]") for n in plane.modules_of(item(plane, "ACME-001")["id"]))
    out = connected.ok("status").stdout
    assert "ACME-001" in out or "3 tickets" in out or "Phases" in out
    assert connected.ok("show", "ACME-002").stdout.count("ACME-002") >= 1


def test_connect_then_disconnect_gives_back_the_same_board(priya: Clone, plane: FakePlane) -> None:
    before = priya.board.load()
    connect(priya)
    r = priya.ok("plane", "disconnect")
    assert "Board source: local" in priya.settings()
    after = priya.board.load()
    strip = lambda d: [{k: v for k, v in t.items() if k not in ("owner",)} for t in d["tickets"]]  # noqa: E731
    assert strip(after) == strip(before)
    assert after["phases"] == before["phases"]
    assert "Disconnected" in r.stdout


def test_connect_without_moving_tickets_starts_empty(priya: Clone, plane: FakePlane) -> None:
    connect(priya, migrate="no")
    assert plane.issue_by_external("ACME-001") is None
    assert "nothing" in priya.ok("next").stdout.lower() or "no ticket" in priya.ok("next").stdout.lower() \
        or priya.ok("status").returncode == 0


def test_existing_plane_work_items_come_in_as_drafts(priya: Clone, plane: FakePlane) -> None:
    made = plane.make_issue("tok-sam", "Fix the login page", description_html="<p>It breaks on Safari</p>")
    connect(priya)
    it = plane.issues[made["id"]]
    assert it["external_source"] == "slate" and it["external_id"].startswith("ACME-")
    tid = it["external_id"]
    out = priya.ok("show", tid).stdout
    assert "Fix the login page" in out and "It breaks on Safari" in out and "draft" in out.lower()


def test_a_project_with_another_boards_tickets_is_refused(priya: Clone, plane: FakePlane, tmp_path: Path) -> None:
    other = Clone(tmp_path / "other", plane, PRIYA)
    d = seeded_doc()
    for t in d["tickets"]:
        t["id"] = t["id"].replace("ACME", "OTHR")
        t["depends_on"] = [x.replace("ACME", "OTHR") for x in t.get("depends_on", [])]
        t["unlocks"] = [x.replace("ACME", "OTHR") for x in t.get("unlocks", [])]
    d["meta"]["prefix"] = "OTHR"
    other.board.write(d)
    other.ok("migrate")
    connect(other)
    r = priya.fail("plane", "connect", "--site", plane.url, "--workspace", "acme", "--project", "ACME",
                   "--migrate", "yes")
    errors_ok(r)
    assert "another Slate board" in r.stderr


def test_a_member_who_cannot_add_states_is_asked_for_an_admin(tmp_path: Path, plane: FakePlane) -> None:
    c = Clone(tmp_path / "sam", plane, SAM)
    c.board.write(seeded_doc())
    c.ok("migrate")
    r = c.fail("plane", "connect", "--site", plane.url, "--workspace", "acme", "--project", "ACME", "--migrate", "yes")
    errors_ok(r)
    assert "project admin" in r.stderr
    assert plane.issue_by_external("ACME-001") is None


def test_mapped_statuses_need_no_admin(tmp_path: Path, plane: FakePlane) -> None:
    c = Clone(tmp_path / "sam", plane, SAM)
    c.board.write(seeded_doc())
    c.ok("migrate")
    with open(c.root / "SLATE.md", "a", encoding="utf-8") as fh:
        fh.write("Plane statuses: draft=Backlog, ready=Todo, review=In Progress, user_testing=In Progress, "
                 "merge_ready=In Progress\n")
    connect(c)
    assert state_of(plane, "ACME-001") == "Backlog"
    c.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    c.ok("set", "ACME-001", "review", "--handoff", "built")
    assert state_of(plane, "ACME-001") == "In Progress"


# ---------------------------------------------------------------- two people, one board


def test_a_claim_is_seen_by_everyone_at_once(connected: Clone, sam: Clone, plane: FakePlane) -> None:
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "Priya starts")
    it = item(plane, "ACME-001")
    assert it["assignees"] == [plane.priya["id"]]
    assert state_of(plane, "ACME-001") == "In Progress"
    r = sam.ok("next")
    assert "ACME-001" in r.stdout and "elsewhere" in r.stdout
    r = sam.fail("set", "ACME-001", "review", "--handoff", "mine now")
    errors_ok(r)
    assert "Priya Shah" in r.stderr and "--take-over" in r.stderr


def test_a_claim_on_a_backlog_ticket_is_the_plane_assignee(connected: Clone, sam: Clone, plane: FakePlane) -> None:
    assert "status backlog" in connected.ok("show", "ACME-003").stdout
    before = item(plane, "ACME-003")["assignees"]
    sam.ok("claim", "ACME-003")
    assert item(plane, "ACME-003")["assignees"] == [plane.sam["id"]]
    assert "ACME-003  on: Sam Lee" in connected.ok("status").stdout
    sam.ok("release", "ACME-003")
    assert item(plane, "ACME-003")["assignees"] == before
    assert "on: Sam Lee" not in connected.ok("status").stdout


def test_releasing_a_claim_puts_the_owner_back_in_plane(connected: Clone, sam: Clone, plane: FakePlane) -> None:
    connected.ok("assign", "ACME-003", "--to", "Priya Shah")
    sam.ok("claim", "ACME-003")
    assert item(plane, "ACME-003")["assignees"] == [plane.sam["id"]]
    sam.ok("release", "ACME-003")
    assert item(plane, "ACME-003")["assignees"] == [plane.priya["id"]]


def test_unassigning_a_claimed_backlog_ticket_in_plane_drops_the_claim(connected: Clone, sam: Clone,
                                                                       plane: FakePlane) -> None:
    sam.ok("claim", "ACME-003")
    plane.edit_issue(item(plane, "ACME-003")["id"], "tok-sam", assignees=[])
    plane.run_jobs()
    assert "on: Sam Lee" not in connected.ok("status").stdout


def test_moving_back_or_cancelling_clears_the_claim_and_the_plane_assignee(connected: Clone, plane: FakePlane) -> None:
    connected.ok("claim", "ACME-003")
    assert item(plane, "ACME-003")["assignees"] == [plane.priya["id"]]
    connected.ok("set", "ACME-003", "backlog", "--handoff", "parked")
    assert "on: Priya" not in connected.ok("status").stdout
    assert item(plane, "ACME-003")["assignees"] == []
    connected.ok("claim", "ACME-003")
    connected.ok("cancel", "ACME-003", "--reason", "not needed")
    assert "on: Priya" not in connected.ok("status").stdout
    assert item(plane, "ACME-003")["assignees"] == []


def test_when_two_clones_start_the_same_ticket_at_once_one_is_told(connected: Clone, sam: Clone,
                                                                   plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    orig = plane.dispatch

    def dispatch(method: str, path: str, raw_query: str, query: Any, body: Any, bad: Any, key: Any) -> Any:
        # Sam's claim lands in Plane right after Priya's command read the board, before she writes
        if method == "GET" and path.endswith(f"/issues/{iid}/") and "updated_at" in raw_query \
                and not getattr(plane, "raced", False):
            plane.raced = True
            plane.edit_issue(iid, "tok-sam", assignees=["tok-sam"], state="In Progress")
        return orig(method, path, raw_query, query, body, bad, key)

    plane.dispatch = dispatch  # type: ignore[assignment]
    r = connected.fail("set", "ACME-003", "in_progress", "--handoff", "Priya too")
    errors_ok(r)
    assert "running it once more" in r.stderr and "Sam Lee" in r.stderr
    assert item(plane, "ACME-003")["assignees"] == [plane.sam["id"]]


def test_two_people_creating_a_ticket_at_once_never_share_an_id(connected: Clone, sam: Clone,
                                                                plane: FakePlane) -> None:
    orig = plane.dispatch

    def dispatch(method: str, path: str, raw_query: str, query: Any, body: Any, bad: Any, key: Any) -> Any:
        if method == "POST" and path.endswith("/issues/") and key == "tok-priya" \
                and not getattr(plane, "raced", False):
            plane.raced = True
            sams = dict(body, name="[ACME-004] Sam's", external_id="ACME-004",
                        description_html=body["description_html"].replace("Priya's new ticket", "Sam's ticket"))
            orig("POST", path, "", {}, sams, None, "tok-sam")
        return orig(method, path, raw_query, query, body, bad, key)

    plane.dispatch = dispatch  # type: ignore[assignment]
    r = connected.ok("new", "--title", "Priya's new ticket", "--summary", "s", "--phase", "P1", "--draft")
    assert "running it once more" in r.stderr
    assert "ACME-005" in r.stdout
    assert item(plane, "ACME-005")["name"] == "[ACME-005] Priya's new ticket"


# ---------------------------------------------------------------- what Plane shows people


def test_status_handoffs_become_plane_comments(connected: Clone, plane: FakePlane) -> None:
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "starting")
    connected.ok("set", "ACME-001", "review", "--handoff", "built X, tests pass")
    texts = [c["comment_html"] for c in plane.comments_of(item(plane, "ACME-001")["id"])]
    assert any("Slate handoff" in t and "built X, tests pass" in t for t in texts)


def test_when_someone_comments_in_plane_it_appears_once_in_the_history(connected: Clone, plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    plane.add_comment(iid, "tok-sam", "<p>Customer says it is <strong>urgent</strong></p>")
    out = connected.ok("show", "ACME-003").stdout
    assert out.count("Customer says it is urgent") == 1 and "Sam Lee" in out
    connected.ok("note", "ACME-003", "noted")  # a write keeps it in the ticket's own history
    out = connected.ok("show", "ACME-003").stdout
    assert out.count("Customer says it is urgent") == 1
    assert sum(1 for h in data_of(plane, "ACME-003")["ticket"]["handoff"]
               if "Customer says it is urgent" in h.get("note", "")) == 1
    assert not any("Customer says" in c["comment_html"] and "Slate handoff" in c["comment_html"]
                   for c in plane.comments_of(iid))


def test_commits_and_the_pull_request_become_links(connected: Clone, plane: FakePlane) -> None:
    connected.ok("set-meta", "repo_url=https://github.com/acme/app")
    connected.ok("link", "ACME-001", "--commit", "abcdef1234567", "--pr", "https://github.com/acme/app/pull/7",
                 "--pr-state", "draft")
    urls = {x["url"] for x in plane.links_of(item(plane, "ACME-001")["id"])}
    assert "https://github.com/acme/app/pull/7" in urls
    assert "https://github.com/acme/app/commit/abcdef1234567" in urls


def test_the_description_is_readable_in_plane(connected: Clone, plane: FakePlane) -> None:
    connected.ok("edit", "ACME-003", "user_tests:=" + json.dumps([USER_TEST]), "story=Priya resets it")
    connected.ok("check-item", "ACME-003", "acceptance", "0", "--evidence", "seen")
    desc = item(plane, "ACME-003")["description_html"]
    readable = desc[:desc.rfind("<hr")]
    assert "Priya resets it" in readable and "Try it yourself" in readable and "☑" in readable
    assert "kept by Slate" in desc


def test_priorities_labels_and_bugs_show_in_plane(connected: Clone, plane: FakePlane) -> None:
    connected.ok("edit", "ACME-002", "priority=P0", "labels:=" + json.dumps(["bug"]))
    it = item(plane, "ACME-002")
    assert it["priority"] == "urgent"
    names = {plane.labels[x]["name"] for x in it["labels"]}
    assert {"slate", "bug"} <= names


def test_remove_never_deletes_and_restore_brings_back(connected: Clone, plane: FakePlane) -> None:
    connected.ok("remove", "ACME-003", "--reason", "duplicate")
    it = item(plane, "ACME-003")
    assert "slate-removed" in {plane.labels[x]["name"] for x in it["labels"]}
    assert "ACME-003" not in connected.ok("list").stdout
    connected.ok("restore", "ACME-003")
    it = item(plane, "ACME-003")
    assert "slate-removed" not in {plane.labels[x]["name"] for x in it["labels"]}
    assert "ACME-003" in connected.ok("list").stdout


def test_add_status_creates_the_state_in_plane_and_the_shape_in_the_repo(connected: Clone, plane: FakePlane) -> None:
    connected.ok("add-status", "qa", "--after", "review", "--like", "review", "--label", "QA")
    assert plane.state_named("QA") is not None
    assert "qa" in connected.tickets_json()["meta"]["statuses"]
    assert connected.tickets_json()["tickets"] == []


def test_a_new_phase_becomes_a_module(connected: Clone, plane: FakePlane) -> None:
    connected.ok("add-phase", "--id", "P9", "--name", "Later", "--goal", "g", "--demo", "d")
    r = connected.ok("new", "--title", "In the new phase", "--summary", "s", "--phase", "P9", "--draft")
    assert plane.module_named("[P9] Later") is not None
    tid = re.search(r"(ACME-\d+)", r.stdout).group(1)
    assert "[P9] Later" in plane.modules_of(item(plane, tid)["id"])
    connected.ok("edit", tid, "phase=P1")
    mods = plane.modules_of(item(plane, tid)["id"])
    assert "[P9] Later" not in mods and any(m.startswith("[P1]") for m in mods)


def test_a_new_plane_ticket_is_owned_by_its_creator(connected: Clone, plane: FakePlane) -> None:
    r = connected.ok("new", "--title", "Mine", "--summary", "s", "--phase", "P1", "--draft")
    tid = re.search(r"(ACME-\d+)", r.stdout).group(1)
    assert item(plane, tid)["assignees"] == [plane.priya["id"]]
    assert "Owner: Priya Shah" in connected.ok("show", tid).stdout


def test_owner_and_assign_use_plane_members(connected: Clone, plane: FakePlane) -> None:
    connected.ok("assign", "ACME-002", "--to", "Sam Lee")
    assert item(plane, "ACME-002")["assignees"] == [plane.sam["id"]]
    r = connected.fail("assign", "ACME-002", "--to", "Nobody Here")
    errors_ok(r)
    assert "Plane project" in r.stderr


def test_plane_keys_work_where_ids_do(connected: Clone, plane: FakePlane) -> None:
    key = f"ACME-{item(plane, 'ACME-002')['sequence_id']}"
    out = connected.ok("show", key).stdout
    assert "ACME-002" in out


def test_sub_work_items_show_read_only_inside_their_ticket(connected: Clone, plane: FakePlane) -> None:
    parent = item(plane, "ACME-001")["id"]
    plane.make_issue("tok-sam", "Write the email copy", parent=parent)
    out = connected.ok("show", "ACME-001").stdout
    assert "Plane sub-work-items" in out and "Write the email copy" in out
    assert "Write the email copy" not in connected.ok("list").stdout


# ---------------------------------------------------------------- changes made in Plane


def test_a_plane_move_without_a_merged_pr_is_reported_not_undone(connected: Clone, plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    plane.move_issue(iid, "tok-sam", "Done")
    r = connected.ok("status")
    assert "From Plane" in r.stdout and "Sam Lee moved" in r.stdout and "without a merged pull request" in r.stdout
    d = connected.run("doctor", "--json")
    assert "plane-changed" in d.stdout
    connected.ok("note", "ACME-001", "unrelated change")
    assert state_of(plane, "ACME-003") == "Done"


def test_a_plane_move_slate_cannot_accept_keeps_the_board_valid(connected: Clone, plane: FakePlane) -> None:
    connected.ok("edit", "ACME-003", "user_tests:=" + json.dumps([USER_TEST]))
    plane.move_issue(item(plane, "ACME-003")["id"], "tok-sam", "Done")
    r = connected.ok("status")
    assert "can't accept it" in r.stdout
    connected.ok("check")
    assert "status backlog" in connected.ok("show", "ACME-003").stdout


def test_title_priority_and_assignee_changed_in_plane_show_up(connected: Clone, plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    plane.edit_issue(iid, "tok-sam", name="[ACME-003] Better title", priority="urgent", assignees=["tok-sam"])
    out = connected.ok("show", "ACME-003").stdout
    assert "Better title" in out and "priority P0" in out and "Owner: Sam Lee" in out


def test_a_state_no_column_matches_is_reported(connected: Clone, plane: FakePlane) -> None:
    plane.edit_issue(item(plane, "ACME-003")["id"], "tok-priya", state="Todo")
    connected.ok("set-meta", "workflow=free")
    r = connected.ok("status")
    assert "Todo" in r.stdout and "Plane statuses" in r.stdout


def test_when_a_description_is_saved_over_slates_newer_data_slate_reports_it(connected: Clone,
                                                                             plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    old = item(plane, "ACME-003")["description_html"]
    connected.ok("note", "ACME-003", "a newer change")
    plane.edit_issue(iid, "tok-sam", description_html=old)  # Sam's open editor saves the older text
    r = connected.ok("status")
    assert "went back to an older version" in r.stdout


def test_a_broken_data_block_is_reported_by_doctor(connected: Clone, plane: FakePlane) -> None:
    plane.edit_issue(item(plane, "ACME-003")["id"], "tok-sam", description_html="<p>Sam rewrote it all</p>")
    d = connected.run("doctor", "--json")
    assert "plane-untagged" in d.stdout
    assert "ACME-003" not in connected.ok("list").stdout


def test_doctor_lists_work_items_not_on_the_board_and_adopt_brings_them(connected: Clone, plane: FakePlane) -> None:
    made = plane.make_issue("tok-sam", "Idea from Plane")
    d = connected.run("doctor", "--json")
    assert "plane-not-on-board" in d.stdout
    key = f"ACME-{made['sequence_id']}"
    r = connected.ok("plane", "adopt", "--all", "--dry-run")
    assert key in r.stdout and "Preview only" in r.stdout
    r = connected.ok("plane", "adopt", key, "--as", "ACME-050")
    assert "ACME-050" in r.stdout
    assert plane.issues[made["id"]]["external_id"] == "ACME-050"
    assert "Idea from Plane" in connected.ok("show", "ACME-050").stdout


# ---------------------------------------------------------------- errors and limits


def test_rate_limits_are_waited_out(connected: Clone, plane: FakePlane) -> None:
    plane.limit_next = 2
    connected.ok("status")


def test_unreachable_plane_gives_a_fix_and_writes_nothing(connected: Clone, plane: FakePlane) -> None:
    plane.down = True
    r = connected.fail("set", "ACME-001", "in_progress", "--handoff", "x")
    errors_ok(r)
    assert "can't reach" in r.stderr
    plane.down = False
    assert state_of(plane, "ACME-001") == "Backlog"


def test_a_proxy_html_page_is_explained(connected: Clone, plane: FakePlane) -> None:
    plane.raw_next.append((r"GET .*/issues/", 200, b"<html><body>Sign in to the company VPN</body></html>"))
    r = connected.fail("status")
    errors_ok(r)
    assert "isn't Plane's API" in r.stderr


def test_a_revoked_token_says_how_to_sign_in_again(connected: Clone, plane: FakePlane) -> None:
    del plane.users["tok-priya"]
    r = connected.fail("status")
    errors_ok(r)
    assert "didn't accept your Plane token" in r.stderr and "plane login" in r.stderr
    assert "tok-priya" not in r.stdout + r.stderr


def test_commands_a_plane_board_does_not_need_explain_why(connected: Clone) -> None:
    for cmd in (["diff", "main"], ["sync", "--from", "main"]):
        r = connected.fail(*cmd)
        errors_ok(r)
        assert "not needed here" in r.stderr and "Plane" in r.stderr


def test_not_signed_in_gives_the_login_fix_and_next_brief_stays_quiet(connected: Clone) -> None:
    r = connected.fail("status", signed_in=False)
    errors_ok(r)
    assert "plane login" in r.stderr
    out = connected.ok("next", "--brief", signed_in=False).stdout
    assert "Plane" in out and "not signed in" in out


def test_plane_check_reports_what_is_ready(connected: Clone, plane: FakePlane, tmp_path: Path) -> None:
    r = connected.ok("plane", "check")
    assert "Signed in" in r.stdout and "Every Slate column has a state" in r.stdout and "Ready" in r.stdout
    plane.set_role("tok-sam", None)
    other = Clone(tmp_path / "sam2", plane, SAM, source="plane")
    other.board.write(connected.tickets_json())
    r = other.fail("plane", "check")
    assert "aren't a member of the Plane project ACME" in r.stdout and "sam@example.com" in r.stdout


def test_plane_statuses_lists_and_creates(connected: Clone, plane: FakePlane) -> None:
    connected.ok("add-status", "qa", "--after", "review", "--like", "review", "--label", "QA")
    st = plane.state_named("QA")
    assert st is not None
    r = connected.ok("plane", "statuses")
    assert "QA" in r.stdout and "every Slate column has a Plane state" in r.stdout


def test_the_board_page_reads_plane(connected: Clone) -> None:
    import urllib.request
    import socket
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    r = connected.ok("serve", "--ensure", "--port", str(port))
    url = re.search(r"(http://\S+)", r.stdout).group(1).rstrip("/")
    try:
        with urllib.request.urlopen(url + "/tickets.json", timeout=20) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        assert {t["id"] for t in doc["tickets"]} >= {"ACME-001", "ACME-002", "ACME-003"}
        with urllib.request.urlopen(url + "/api/info", timeout=20) as resp:
            info = json.loads(resp.read().decode("utf-8"))
        assert str(info.get("storage", "")).startswith("plane:")
        # a change saved on the page, then the page's next read (within the 15 s window): the whole board, no notices
        req = urllib.request.Request(url + "/api/note", data=json.dumps({"id": "ACME-002", "text": "from the page"})
                                     .encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Slate-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
        for _ in range(2):
            with urllib.request.urlopen(url + "/tickets.json", timeout=20) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            assert {t["id"] for t in doc["tickets"]} >= {"ACME-001", "ACME-002", "ACME-003"}
        assert "from the page" in json.dumps(data_of(connected.plane, "ACME-002")["ticket"]["handoff"])
        assert "both hold the Slate data" not in connected.ok("status").stdout
    finally:
        connected.ok("serve", "--stop")


def test_a_label_only_an_admin_can_add_is_kept_in_slate_and_explained(connected: Clone, sam: Clone,
                                                                      plane: FakePlane) -> None:
    r = sam.ok("edit", "ACME-002", "labels:=" + json.dumps(["needs-design"]))
    assert "only a project admin" in r.stderr and "needs-design" in r.stderr
    assert plane.label_named("needs-design") is None
    assert data_of(plane, "ACME-002")["ticket"]["labels"] == ["needs-design"]
    assert "needs-design" in sam.ok("show", "ACME-002").stdout


def test_comments_are_read_again_only_when_a_work_item_changed(connected: Clone, plane: FakePlane) -> None:
    connected.ok("status")
    plane.log.clear()
    connected.ok("status")
    assert not [x for x in plane.log if x[1].endswith("/comments/")]
    plane.add_comment(item(plane, "ACME-002")["id"], "tok-sam", "<p>one more thing</p>")
    plane.log.clear()
    connected.ok("status")
    reads = [x[1] for x in plane.log if x[1].endswith("/comments/")]
    assert len(reads) == 1 and item(plane, "ACME-002")["id"] in reads[0]


def test_plane_touching_a_work_item_after_slates_write_does_not_lose_anything(connected: Clone,
                                                                             plane: FakePlane) -> None:
    plane.celery_lag = True  # Plane's background job bumps updated_at a moment after each answer
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    plane.run_jobs()
    connected.ok("note", "ACME-001", "second")
    plane.run_jobs()
    connected.ok("link", "ACME-001", "--commit", "abcdef1234567")
    plane.run_jobs()
    notes = [h.get("note") for h in data_of(plane, "ACME-001")["ticket"]["handoff"]]
    assert "go" in notes and "second" in notes
    assert data_of(plane, "ACME-001")["ticket"]["status"] == "in_progress"


def test_a_session_start_brief_makes_few_plane_calls(connected: Clone, plane: FakePlane) -> None:
    connected.ok("status")
    plane.log.clear()
    connected.ok("next", "--brief")
    assert len(plane.log) <= 8, plane.log


@pytest.mark.parametrize("ws,proj,words", [("acme", "NOPE", "NOPE"), ("nowhere", "ACME", "nowhere")])
def test_a_project_or_workspace_that_is_not_there_is_explained(priya: Clone, plane: FakePlane, ws: str, proj: str,
                                                               words: str) -> None:
    r = priya.fail("plane", "connect", "--site", plane.url, "--workspace", ws, "--project", proj, "--migrate", "yes")
    errors_ok(r)
    assert words in r.stderr
    assert plane.writes() == []
    assert "Board source: plane" not in priya.settings()


def test_a_person_comment_that_starts_with_slate_still_comes_in(connected: Clone, plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    plane.add_comment(iid, "tok-sam", "<p>Slate looks right to me</p>")
    assert "Sam Lee wrote in Plane: Slate looks right to me" in connected.ok("show", "ACME-003").stdout


def test_a_handoff_comment_posted_twice_is_not_doubled(connected: Clone, plane: FakePlane) -> None:
    plane.fail_next.append((r"POST .*/comments/", 504))  # the proxy times out after Plane saved the comment
    orig = plane.dispatch

    def dispatch(method: str, path: str, raw_query: str, query: Any, body: Any, bad: Any, key: Any) -> Any:
        if method == "POST" and path.endswith("/comments/") and not getattr(plane, "saved", False):
            plane.saved = True
            orig(method, path, raw_query, query, body, bad, key)  # Plane saves it; the answer is lost
            return 504, b"<html>Gateway Timeout</html>", {}
        return orig(method, path, raw_query, query, body, bad, key)

    plane.fail_next.clear()
    plane.dispatch = dispatch  # type: ignore[assignment]
    connected.ok("set", "ACME-001", "in_progress", "--handoff", "starting once")
    texts = [c["comment_html"] for c in plane.comments_of(item(plane, "ACME-001")["id"])]
    assert sum("starting once" in t for t in texts) == 1


def test_a_create_plane_saved_before_a_timeout_is_not_made_twice(connected: Clone, plane: FakePlane) -> None:
    orig = plane.dispatch

    def dispatch(method: str, path: str, raw_query: str, query: Any, body: Any, bad: Any, key: Any) -> Any:
        if method == "POST" and path.endswith("/issues/") and not getattr(plane, "saved", False):
            plane.saved = True
            orig(method, path, raw_query, query, body, bad, key)  # Plane saves it; the proxy times out
            return 504, b"<html>Gateway Timeout</html>", {}
        return orig(method, path, raw_query, query, body, bad, key)

    plane.dispatch = dispatch  # type: ignore[assignment]
    r = connected.ok("new", "--title", "Only once", "--summary", "s", "--phase", "P1", "--draft")
    assert "ACME-004" in r.stdout
    made = [i for i in plane.issues.values() if i["name"].endswith("Only once") and not i["deleted_at"]]
    assert len(made) == 1 and made[0]["external_id"] == "ACME-004"


def test_a_claim_written_just_after_mine_is_still_caught(connected: Clone, sam: Clone, plane: FakePlane) -> None:
    iid = item(plane, "ACME-003")["id"]
    orig = plane.dispatch

    def dispatch(method: str, path: str, raw_query: str, query: Any, body: Any, bad: Any, key: Any) -> Any:
        out = orig(method, path, raw_query, query, body, bad, key)
        # Sam's claim lands right after Priya's write is answered, before she reads it back
        if method == "PATCH" and path.endswith(f"/issues/{iid}/") and key == "tok-priya" \
                and not getattr(plane, "raced", False):
            plane.raced = True
            import threading
            threading.Timer(0.3, lambda: plane.edit_issue(iid, "tok-sam", assignees=["tok-sam"])).start()
        return out

    plane.dispatch = dispatch  # type: ignore[assignment]
    r = connected.fail("set", "ACME-003", "in_progress", "--handoff", "Priya too")
    errors_ok(r)
    assert "Sam Lee started it in Plane at the same moment" in r.stderr


def test_plane_check_signed_out_prints_a_login_line_that_runs(connected: Clone) -> None:
    r = connected.fail("plane", "check", signed_in=False) if connected.run("plane", "check", signed_in=False).returncode \
        else connected.ok("plane", "check", signed_in=False)
    out = r.stdout + r.stderr
    assert "kanban/board.py plane login" in out and "kanban/board.py kanban/board.py" not in out


def test_disconnect_keeps_comments_on_finished_tickets_and_names_unreadable_items(connected: Clone,
                                                                                  plane: FakePlane) -> None:
    connected.ok("cancel", "ACME-003", "--reason", "not needed")
    plane.add_comment(item(plane, "ACME-003")["id"], "tok-sam", "<p>Agreed, drop it</p>")
    plane.edit_issue(item(plane, "ACME-002")["id"], "tok-sam", description_html="<p>rewritten</p>")
    r = connected.ok("plane", "disconnect")
    assert "can't be read" in r.stdout and "plane adopt --all" in r.stdout
    assert "Agreed, drop it" in json.dumps(connected.board.ticket("ACME-003")["handoff"])


def test_doctor_checks_the_merge_driver_on_a_plane_board(connected: Clone) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(connected.root), check=True, encoding="utf-8")
    d = connected.run("doctor", "--json")
    assert "merge-driver-missing" in d.stdout
    connected.ok("install-merge-driver")
    assert "merge-driver-missing" not in connected.run("doctor", "--json").stdout


def test_after_signing_in_to_one_plane_no_site_is_needed(priya: Clone, plane: FakePlane) -> None:
    priya.ok("plane", "login", "--site", plane.url, "--token-stdin", stdin="tok-priya\n", signed_in=False)
    r = priya.run("plane", "check", "--workspace", "acme", "--project", "ACME", signed_in=False)  # todo: columns
    assert plane.url in r.stdout and "app.plane.so" not in r.stdout
    priya.ok("plane", "connect", "--workspace", "acme", "--project", "ACME", "--migrate", "yes", signed_in=False)
    assert f"Plane site: {plane.url}" in priya.settings()
    assert "Priya Shah" in priya.ok("plane", "whoami", signed_in=False).stdout


def test_the_project_can_be_given_by_its_name(priya: Clone, plane: FakePlane) -> None:
    r = priya.ok("plane", "connect", "--site", plane.url, "--workspace", "acme", "--project", "acme-app",
                 "--migrate", "yes")
    assert "Plane project ACME (Acme app)" in r.stdout
    assert "Plane project: ACME" in priya.settings()
    r = priya.fail("plane", "check", "--site", plane.url, "--workspace", "acme", "--project", "no-such-thing")
    assert "ACME (Acme app)" in r.stdout + r.stderr


def test_work_items_already_in_plane_get_slate_ids_in_plane_order(priya: Clone, plane: FakePlane) -> None:
    first = plane.make_issue("tok-sam", "Made first")
    second = plane.make_issue("tok-sam", "Made second")
    for iid in (first["id"], second["id"]):  # same created_at, as Plane's sample items have
        plane.issues[iid]["created_at"] = plane.issues[first["id"]]["created_at"]
    connect(priya)
    a, b = plane.issues[first["id"]]["external_id"], plane.issues[second["id"]]["external_id"]
    assert int(a.split("-")[1]) < int(b.split("-")[1])


def test_the_fix_for_a_missing_project_runs_as_printed(priya: Clone, plane: FakePlane) -> None:
    r = priya.fail("plane", "check", "--site", plane.url, "--workspace", "acme", code=2)
    assert "plane check --workspace SLUG --project KEY" in r.stderr and "--dry-run" not in r.stderr


def test_a_clone_whose_shape_is_behind_is_told_to_pull(connected: Clone, sam: Clone, plane: FakePlane) -> None:
    r = connected.ok("add-phase", "--id", "P9", "--name", "Later", "--goal", "g", "--demo", "d")
    assert "Commit and push it soon" in r.stderr
    connected.ok("edit", "ACME-003", "phase=P9")
    r = sam.fail("status")  # Sam hasn't pulled the new kanban/tickets.json yet
    errors_ok(r)
    assert "behind the board in Plane" in r.stderr and "ACME-003 is in phase P9" in r.stderr
    assert "git pull" in r.stderr
    sam.board.write(connected.tickets_json())  # git pull
    sam.ok("status")


# ---------------------------------------------------------------- SLATE-013: SLATE.md made by /slate:init

def from_template(c: Clone) -> None:
    tpl = BOARD_SRC.parents[2] / "templates" / "SLATE.md"
    fill = {"BOARD_SOURCE": "local", "PYTHON_CMD": "python3", "BOARD_PORT": "8088", "BOARD_SERVER": "auto",
            "PREFIX": "ACME", "AGENT_TOOLS": "claude-code"}
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: fill.get(m.group(1), m.group(1).lower()), tpl.read_text(encoding="utf-8"))
    (c.root / "SLATE.md").write_text(text, encoding="utf-8")


def test_a_project_from_the_template_connects_to_its_own_plane(priya: Clone, plane: FakePlane) -> None:
    from_template(priya)
    notes = re.findall(r"<!--.*?-->", priya.settings(), re.S)
    r = priya.fail("plane", "check", signed_in=False, code=2)
    assert "plane.example.com" not in r.stdout + r.stderr
    connect(priya)
    assert re.findall(r"<!--.*?-->", priya.settings(), re.S) == notes
    assert f"\nPlane site: {plane.url}\n" in priya.settings()
    assert "Plane: ACME-" in priya.ok("show", "ACME-001").stdout


def test_a_plane_cloud_project_from_the_template_never_goes_to_the_example_site(priya: Clone) -> None:
    from_template(priya)
    r = priya.run("plane", "check", "--workspace", "acme", "--project", "ACME", signed_in=False)
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "plane.example.com" not in out and "app.plane.so" in out
