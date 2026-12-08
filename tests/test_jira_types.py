"""SLATE-006 and SLATE-007: Jira issue types (Bug, mapped types, per-type workflows) and read-only sub-tasks,
against the fake Jira (tests/fake_jira.py)."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any, Iterator, List

import pytest

from conftest import BOARD_SRC
from fake_jira import FakeJira
from test_jira import PRIYA, SAM, Clone, connect, errors_ok, seeded_doc


@pytest.fixture
def jira() -> Iterator[FakeJira]:
    fake = FakeJira().start()
    fake.priya = fake.add_user(*PRIYA, admin=True)
    fake.sam = fake.add_user(*SAM)
    yield fake
    fake.stop()


@pytest.fixture
def classic() -> Iterator[FakeJira]:
    """A company-managed project."""
    fake = FakeJira(style="classic").start()
    fake.priya = fake.add_user(*PRIYA, admin=True)
    fake.sam = fake.add_user(*SAM)
    yield fake
    fake.stop()


def clone(tmp_path: Path, jira: FakeJira, who: tuple = PRIYA, name: str = "p", source: str = "local") -> Clone:
    c = Clone(tmp_path / name, jira, who, source=source)
    if source == "local":
        c.board.write(seeded_doc())
        c.ok("migrate")
    return c


def add_setting(c: Clone, line: str) -> None:
    with open(c.root / "SLATE.md", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def check(c: Clone, ok: bool = False) -> str:
    args = ["jira", "check", "--site", c.jira.url, "--project", c.jira.project]
    return (c.ok(*args) if ok else c.run(*args)).stdout


def flat(text: str) -> str:
    return " ".join(text.split())


def writes_to(jira: FakeJira, path_rx: str) -> List[Any]:
    return [(m, p, b) for m, p, b in jira.writes() if re.search(path_rx, p)]


FULL = ["--summary", "x", "--phase", "P1", "--areas", "backend", "--story", "Sam hits it", "--description", "d",
        "--acceptance", "It works", "--test", "When x, then y"]


def new_bug(c: Clone, title: str = "Bug check") -> str:
    out = c.ok("new", "--bug", "--title", title, *FULL).stdout
    return re.search(r"ACME-\d{3}", out).group(0)


def to_review(c: Clone, tid: str) -> None:
    c.ok("set", tid, "in_progress", "--handoff", "go")
    c.ok("set", tid, "review", "--handoff", "built")


def issue_type(jira: FakeJira, tid: str) -> str:
    return jira.ticket_issue(tid)["fields"]["issuetype"]["name"]


# ---------------------------------------------------------------- SLATE-006: jira check and a missing Bug type


def test_jira_check_names_a_missing_bug_type_with_the_team_managed_steps_and_changes_nothing(
        tmp_path: Path, jira: FakeJira) -> None:
    jira.remove_issue_type("Bug")
    c = clone(tmp_path, jira)
    out = flat(check(c))
    assert "todo" in out and "no 'Bug' issue type" in out
    assert "Project settings" in out and "Issue types" in out and "Add issue type" in out
    assert "jira statuses --create" in out
    assert "filed as 'Story' issues until then" in out
    assert "bug=Story" in out                         # the way out when the team wants no Bug type
    assert jira.writes() == []


def test_jira_check_on_company_managed_without_bug_tells_a_jira_admin_and_others_what_to_do(
        tmp_path: Path, classic: FakeJira) -> None:
    classic.remove_issue_type("Bug")
    admin = flat(check(clone(tmp_path, classic)))
    assert "no 'Bug' issue type" in admin and "jira statuses --create" in admin and "(you may" in admin
    other = flat(check(clone(tmp_path, classic, SAM, name="s")))
    assert "no 'Bug' issue type" in other and "ask the user:" in other and "Jira admin" in other
    assert "issue type scheme" in other and "filed as 'Story' issues until then" in other
    assert classic.writes() == []


def test_jira_check_with_a_bug_type_says_nothing_about_adding_one(tmp_path: Path, jira: FakeJira) -> None:
    out = check(clone(tmp_path, jira), ok=True)
    assert "Story, Bug, Epic" in out and "Add issue type" not in out


# ---------------------------------------------------------------- SLATE-006: jira statuses / connect add the type


def test_a_jira_admins_statuses_create_adds_the_bug_type_to_a_company_managed_project(
        tmp_path: Path, classic: FakeJira) -> None:
    classic.scheme_default = False                   # the project has its own issue type scheme
    c = clone(tmp_path, classic)
    connect(c)
    classic.remove_issue_type("Bug")                 # its scheme has no Bug type
    before = len(classic.writes())
    r = c.fail("jira", "statuses", "--create", "--dry-run")
    assert "Would create the issue type 'Bug'" in r.stdout and "issue type scheme" in r.stdout
    assert len(classic.writes()) == before
    r = c.ok("jira", "statuses", "--create")
    made = writes_to(classic, r"^/rest/api/3/issuetype$")
    assert len(made) == 1 and made[0][0] == "POST"
    assert made[0][2]["name"] == "Bug" and made[0][2]["hierarchyLevel"] == 0 and made[0][2]["description"]
    bug = classic.type_named("Bug")
    assert bug is not None
    scheme = writes_to(classic, r"^/rest/api/3/issuetypescheme/")
    assert scheme == [("PUT", "/rest/api/3/issuetypescheme/10100/issuetype", {"issueTypeIds": [bug["id"]]})]
    flow = [classic.statuses[s]["name"] for s in classic.workflow_of(bug["id"])]
    assert {"Draft", "Backlog", "Review", "Waiting for merge", "Cancelled"} <= set(flow)  # Slate's columns too
    assert "Bug" in r.stdout
    tid = new_bug(c)
    assert issue_type(classic, tid) == "Bug"
    assert classic.ticket_issue(tid)["fields"]["parent"]["key"]  # under the phase's epic
    to_review(c, tid)
    assert classic.ticket_issue(tid)["fields"]["status"]["name"] == "Review"
    assert "ok" in c.ok("jira", "statuses").stdout


def test_an_existing_site_bug_type_is_only_added_to_the_scheme(tmp_path: Path, classic: FakeJira) -> None:
    classic.remove_issue_type("Bug")
    classic.scheme_default = False
    site_bug = classic.add_issue_type("Bug", in_project=False)
    c = clone(tmp_path, classic)
    connect(c)                                       # connect shares the setup: the type comes in on connect
    assert [m for m, p, b in writes_to(classic, r"^/rest/api/3/issuetype$")] == []
    assert writes_to(classic, r"^/rest/api/3/issuetypescheme/")[0][2] == {"issueTypeIds": [site_bug["id"]]}
    assert classic.type_named("Bug") is not None
    tid = new_bug(c)
    assert issue_type(classic, tid) == "Bug"


def test_on_the_default_scheme_a_new_type_needs_no_scheme_change(tmp_path: Path, classic: FakeJira) -> None:
    classic.remove_issue_type("Bug")
    c = clone(tmp_path, classic)
    connect(c)
    assert len(writes_to(classic, r"^/rest/api/3/issuetype$")) == 1
    assert writes_to(classic, r"^/rest/api/3/issuetypescheme/") == []
    assert classic.type_named("Bug") is not None


def test_a_non_admin_on_company_managed_gets_the_steps_to_ask_for(tmp_path: Path, classic: FakeJira) -> None:
    c = clone(tmp_path, classic)
    connect(c)
    classic.remove_issue_type("Bug")
    s = Clone(tmp_path / "s", classic, SAM, source="jira")
    before = len(classic.writes())
    r = s.fail("jira", "statuses", "--create")
    out = flat(r.stdout + r.stderr)
    assert "ask the user:" in out and "Jira admin" in out and "'Bug'" in out
    assert len(classic.writes()) == before


def test_team_managed_statuses_cannot_add_a_type_so_it_gives_the_clicks(tmp_path: Path, jira: FakeJira) -> None:
    jira.remove_issue_type("Bug")
    c = clone(tmp_path, jira)
    r = connect(c)                                   # connecting never fails over a missing Bug type
    assert "bugs as Story" in r.stdout
    r = c.fail("jira", "statuses", "--create")
    out = flat(r.stdout)
    assert "Project settings" in out and "Add issue type" in out
    assert writes_to(jira, r"^/rest/api/3/issuetype") == []
    tid = new_bug(c)
    assert issue_type(jira, tid) == "Story"          # until then, bugs are the story type


# ---------------------------------------------------------------- SLATE-006: per-issue-type workflows


def test_a_bug_type_added_later_gets_slates_columns_in_its_own_workflow_only(tmp_path: Path, jira: FakeJira) -> None:
    jira.remove_issue_type("Bug")
    c = clone(tmp_path, jira)
    connect(c)
    bug = jira.add_issue_type("Bug")                 # added in Project settings: Jira's default workflow
    story_flow = list(jira.workflow)
    r = c.fail("jira", "statuses")
    assert "Bug" in r.stdout and "lacks" in r.stdout and "jira statuses --create" in r.stdout
    before = len(jira.writes())
    c.fail("jira", "statuses", "--create", "--dry-run")
    assert len(jira.writes()) == before
    r = c.ok("jira", "statuses", "--create")
    bodies = [b for m, p, b in jira.writes() if p == "/rest/api/3/workflows/update"][-1:]
    assert len(bodies) == 1 and [w["id"] for w in bodies[0]["workflows"]] == [f"wf-{bug['id']}"]
    assert jira.workflow_update_problems(bodies[0]) == []
    assert all(t["type"] == "GLOBAL" for t in bodies[0]["workflows"][0]["transitions"][3:])
    assert jira.workflow == story_flow               # the story workflow was not sent
    names = {jira.statuses[s]["name"] for s in jira.workflow_of(bug["id"])}
    assert {"Draft", "Backlog", "Ready", "Review", "User testing", "Waiting for merge", "Cancelled"} <= names
    assert not writes_to(jira, r"^/rest/api/3/statuses$")[1:]  # no status made twice: they existed
    assert "every Slate column" in c.ok("jira", "statuses").stdout
    tid = new_bug(c)
    assert issue_type(jira, tid) == "Bug"
    to_review(c, tid)
    assert jira.ticket_issue(tid)["fields"]["status"]["name"] == "Review"


def test_a_read_only_workflow_is_never_sent_and_the_refusal_asks_for_an_editable_one(
        tmp_path: Path, jira: FakeJira) -> None:
    jira.remove_issue_type("Bug")
    c = clone(tmp_path, jira)
    connect(c)
    bug = jira.add_issue_type("Bug")
    jira.locked_workflows.add(f"wf-{bug['id']}")    # Jira's system workflow: nobody may edit it
    r = c.fail("jira", "statuses", "--create")
    errors_ok(r)
    assert "Jira doesn't let anyone edit" in r.stderr and "workflow scheme" in r.stderr
    assert [p for m, p, b in jira.writes() if p == "/rest/api/3/workflows/update"][1:] == []
    assert issue_type(jira, new_bug(c)) == "Story"


def test_a_bug_before_its_workflow_has_the_columns_is_filed_as_the_story_type(tmp_path: Path, jira: FakeJira) -> None:
    jira.remove_issue_type("Bug")
    c = clone(tmp_path, jira)
    connect(c)
    bug = jira.add_issue_type("Bug")                 # Bug exists now, but its workflow lacks Backlog
    key = jira.make_issue("A bug made in Jira", issuetype="Bug")
    tid = new_bug(c)
    assert issue_type(jira, tid) == "Story"          # never a create that can't reach its column
    to_review(c, tid)
    r = jira.route("POST", f"/rest/api/3/issue/{key}/transitions", {},  # Jira refuses a move outside the workflow
                   {"transition": {"id": jira.status_named("Review")["id"]}}, jira.priya)
    assert r[0] == 400 and jira.status_named("Review")["id"] not in jira.workflow_of(bug["id"])
    out = flat(check(c))
    assert "'Bug' issue type's workflow lacks" in out and "jira statuses --create" in out


# ---------------------------------------------------------------- SLATE-006: SLATE.md `Jira issue types:`


def test_jira_issue_types_bug_defect_files_a_bug_ticket_as_defect(tmp_path: Path, jira: FakeJira) -> None:
    jira.add_issue_type("Defect", own_workflow=False)
    jira.add_issue_type("Task", own_workflow=False)
    c = clone(tmp_path, jira)
    add_setting(c, "Jira issue types: story=Task, bug=Defect")
    connect(c)
    assert issue_type(jira, "ACME-001") == "Task"
    tid = new_bug(c)
    assert issue_type(jira, tid) == "Defect"
    to_review(c, tid)


def test_a_mapped_label_type_is_used_and_read_back_as_the_label(tmp_path: Path, jira: FakeJira) -> None:
    jira.add_issue_type("Spike", own_workflow=False)
    c = clone(tmp_path, jira)
    add_setting(c, "Jira issue types: spike=Spike")
    connect(c)
    out = c.ok("new", "--title", "Try a cache", "--labels", "spike", *FULL).stdout
    tid = re.search(r"ACME-\d{3}", out).group(0)
    assert issue_type(jira, tid) == "Spike"
    assert issue_type(jira, new_bug(c)) == "Bug"     # bug=Bug stays the default
    k2 = jira.ticket_issue("ACME-002")["key"]
    jira.edit_in_jira(k2, issuetype=dict(jira.type_named("Spike"), hierarchyLevel=0))  # changed in Jira
    labels = json.loads(c.ok("show", "ACME-002", "--json").stdout).get("labels") or []
    assert "spike" in labels
    key = jira.make_issue("Look into search speed", issuetype="Spike")
    c.ok("jira", "adopt", key)
    drafts = json.loads(c.ok("export", "--json", "--drafts").stdout)
    assert "spike" in next(t for t in drafts if t["title"] == "Look into search speed")["labels"]


def test_a_mapped_type_the_project_lacks_falls_back_and_check_says_so(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    add_setting(c, "Jira issue types: bug=Defect")
    connect(c)
    tid = new_bug(c)
    assert issue_type(jira, tid) == "Story"          # never a failed create
    out = flat(check(c))
    assert "no 'Defect' issue type" in out and "Jira issue types: bug=Defect" in out


@pytest.mark.parametrize("line", ["bug Defect", "bug=", "=Defect", "bug=Defect, bug=Bug", "my label=Bug",
                                  "bug=" + "x" * 61])
def test_a_bad_jira_issue_types_line_is_refused_with_a_question(tmp_path: Path, jira: FakeJira, line: str) -> None:
    c = clone(tmp_path, jira)
    connect(c)
    add_setting(c, f"Jira issue types: {line}")
    r = c.fail("status")
    errors_ok(r)
    assert "Jira issue types" in r.stderr and "ask the user:" in r.stderr


def test_the_issue_types_line_is_read_in_order_with_bug_first_by_default() -> None:
    spec = importlib.util.spec_from_file_location("slate_board_types", str(BOARD_SRC))
    bp = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(bp)
    m = bp.jira_issue_type_map("story=Task, spike=Spike, epic=Initiative")
    assert m["story"] == "Task" and m["epic"] == "Initiative"
    assert m["labels"] == [("bug", "Bug"), ("spike", "Spike")]
    assert bp.jira_issue_type_map("task=Task, bug=Defect")["labels"] == [("task", "Task"), ("bug", "Defect")]
    assert bp.jira_issue_type_map(None) == {"story": None, "epic": None, "labels": [("bug", "Bug")]}


# ---------------------------------------------------------------- SLATE-007: read-only sub-tasks


def test_show_lists_a_tickets_two_jira_subtasks_with_status_and_assignee(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    connect(c)
    key = jira.ticket_issue("ACME-001")["key"]
    s1 = jira.make_subtask(key, "Write the copy", status="In Progress", assignee=jira.sam)
    s2 = jira.make_subtask(key, "Pick the icons")
    before = len(jira.writes())
    out = c.ok("show", "ACME-001").stdout
    assert "Jira sub-tasks (read only" in out and "managed in Jira" in out
    lines = out[out.index("Jira sub-tasks"):].splitlines()
    one = next(ln for ln in lines if s1 in ln)
    two = next(ln for ln in lines if s2 in ln)
    assert "Write the copy" in one and "In Progress" in one and "Sam Lee" in one
    assert "Pick the icons" in two and "To Do" in two and "unassigned" in two
    assert len(jira.writes()) == before
    assert json.loads(c.ok("show", "ACME-001", "--json").stdout)["id"] == "ACME-001"  # --json: the ticket only
    assert "sub-task" not in c.ok("show", "ACME-001", "--json").stdout


def test_show_without_subtasks_prints_nothing_extra(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    connect(c)
    assert "sub-task" not in c.ok("show", "ACME-002").stdout.lower()


def test_doctor_and_adopt_never_list_subtasks(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    connect(c)
    key = jira.ticket_issue("ACME-001")["key"]
    subs = [jira.make_subtask(key, "Sub one"), jira.make_subtask(key, "Sub two")]
    other = jira.make_issue("Made in Jira later")
    doc = c.run("doctor", "--json").stdout
    assert other in doc and not any(s in doc for s in subs)
    r = c.ok("jira", "adopt", "--all", "--dry-run")
    assert other in r.stdout and not any(s in r.stdout for s in subs)
    r = c.fail("jira", "adopt", subs[0])
    errors_ok(r)
    assert "sub-task" in r.stderr
    assert "Brought 1 issue(s)" in c.ok("jira", "adopt", "--all").stdout
    assert "sub-task" not in c.ok("status").stdout.lower()


def test_changing_a_ticket_with_subtasks_writes_no_subtask(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    connect(c)
    key = jira.ticket_issue("ACME-001")["key"]
    subs = [jira.make_subtask(key, "Sub one", assignee=jira.sam), jira.make_subtask(key, "Sub two")]
    before = {s: json.dumps(jira.issues[s], sort_keys=True) for s in subs}
    start = len(jira.log)
    c.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    c.ok("edit", "ACME-001", "title=Renamed with sub-tasks")
    c.ok("note", "ACME-001", "a note")
    c.ok("show", "ACME-001")
    c.run("doctor")
    c.ok("jira", "adopt", "--all")
    for m, p, b in jira.log[start:]:
        if m != "GET" and not p.startswith("/rest/api/3/search"):
            assert not any(s in p or s in json.dumps(b) for s in subs), (m, p, b)
    assert {s: json.dumps(jira.issues[s], sort_keys=True) for s in subs} == before


def test_a_local_board_shows_no_subtasks_and_calls_no_jira(tmp_path: Path, jira: FakeJira) -> None:
    c = clone(tmp_path, jira)
    c.slate_md("local", site=jira.url)
    out = c.ok("show", "ACME-001").stdout
    assert "sub-task" not in out.lower()
    assert jira.log == []
