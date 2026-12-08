"""SLATE-009: everyone on the team list, matched to their Jira account.

`add-member me`, the Jira check behind add-member / edit-member --email, who `me` is (email first, then name),
`members --me`, and what the skills say about it. Jira behaviour runs against tests/fake_jira.py.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from conftest import REPO
from fake_jira import FakeJira
from test_jira import PRIYA, SAM, Clone, connect, errors_ok
from test_jira import connected, jira, priya, sam  # noqa: F401  (pytest fixtures)


def members(c: Clone, env: Optional[Dict[str, str]] = None) -> Any:
    return json.loads(run(c, env, "members", "--json").stdout if env else c.ok("members", "--json").stdout)


def git_identity(c: Clone, name: Optional[str], email: Optional[str]) -> Dict[str, str]:
    """The clone as a git repo whose only git settings are this user.name / user.email (no global or system ones)."""
    home = c.root.parent / (c.root.name + "-git-home")
    home.mkdir(exist_ok=True)
    empty = home / "gitconfig"
    empty.write_text("", encoding="utf-8")
    env = c.env(signed_in=False)
    env.update({"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(home),
                "USERPROFILE": str(home), "XDG_CONFIG_HOME": str(home)})
    git = ["git", "-C", str(c.root)]
    kw: Dict[str, Any] = {"env": env, "capture_output": True, "text": True, "encoding": "utf-8", "check": True}
    subprocess.run(git + ["init", "-q"], **kw)
    for key, value in (("user.name", name), ("user.email", email)):
        if value:
            subprocess.run(git + ["config", key, value], **kw)
        else:
            subprocess.run(git + ["config", "--unset-all", key], env=env, capture_output=True, text=True,
                           encoding="utf-8")
    return env


def run(c: Clone, env: Optional[Dict[str, str]], *args: str, code: int = 0) -> subprocess.CompletedProcess:
    r = subprocess.run([sys.executable, str(c.board.script), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(c.root), timeout=60, env=env or c.env())
    assert r.returncode == code, f"{args} expected {code}, got {r.returncode}:\n{r.stdout}\n{r.stderr}"
    return r


def next_part(out: str) -> str:
    return out.split("Next ticket:")[1] if "Next ticket:" in out else ""


# ---------------------------------------------------------------- add-member me


def test_when_add_member_me_runs_on_a_jira_board_then_the_member_has_the_jira_name_and_login_email(
        connected: Clone, jira: FakeJira) -> None:
    jira.priya["emailAddress"] = ""          # Jira hides the account's email: the login email is used
    r = connected.ok("add-member", "me", "--role", "game developer")
    assert "Priya Shah" in r.stdout
    assert PRIYA[2] not in r.stdout + r.stderr  # never the token
    assert members(connected) == [{"name": "Priya Shah", "roles": ["game developer"], "email": PRIYA[1]}]
    r = connected.fail("add-member", "me", "--role", "lead")
    errors_ok(r)
    assert "already on the team" in r.stderr and "edit-member" in r.stderr
    assert PRIYA[2] not in r.stdout + r.stderr


def test_when_add_member_me_runs_and_the_login_email_is_listed_under_another_name_then_it_is_refused(
        connected: Clone) -> None:
    connected.ok("add-member", "Pri Shah", "--role", "developer", "--email", PRIYA[1])
    r = connected.fail("add-member", "me", "--role", "lead")
    errors_ok(r)
    assert "Pri Shah" in r.stderr and "edit-member" in r.stderr
    assert [m["name"] for m in members(connected)] == ["Pri Shah"]


def test_when_add_member_me_gets_an_email_then_it_is_a_usage_error(connected: Clone) -> None:
    r = connected.fail("add-member", "me", "--email", "x@example.com", code=2)
    errors_ok(r)
    assert members(connected) == []


def test_when_add_member_me_runs_on_a_local_board_then_the_member_has_gits_name_and_email(
        priya: Clone, jira: FakeJira) -> None:
    env = git_identity(priya, "Priya Shah", "priya@home.example")
    r = run(priya, env, "add-member", "me", "--role", "developer")
    assert "Priya Shah" in r.stdout
    assert members(priya) == [{"name": "Priya Shah", "roles": ["developer"], "email": "priya@home.example"}]
    r = run(priya, env, "add-member", "me", code=1)
    errors_ok(r)
    assert "already on the team" in r.stderr and "edit-member" in r.stderr
    assert jira.log == []


def test_when_add_member_me_runs_on_a_local_board_without_a_git_email_then_it_adds_no_email(
        priya: Clone, jira: FakeJira) -> None:
    env = git_identity(priya, "Priya Shah", None)
    run(priya, env, "add-member", "me", "--role", "developer")
    assert members(priya) == [{"name": "Priya Shah", "roles": ["developer"]}]
    assert jira.log == []


def test_when_add_member_me_runs_on_a_local_board_without_a_git_name_then_it_is_refused_with_the_git_fix(
        priya: Clone, jira: FakeJira) -> None:
    env = git_identity(priya, None, None)
    r = run(priya, env, "add-member", "me", "--role", "developer", code=1)
    errors_ok(r)
    assert "git config user.name" in r.stderr
    assert members(priya) == []


# ---------------------------------------------------------------- the Jira check on add-member / edit-member


def test_when_add_member_gives_an_email_no_jira_user_in_the_project_has_then_it_is_refused_and_nothing_is_saved(
        connected: Clone, jira: FakeJira) -> None:
    before = len(jira.writes())
    r = connected.fail("add-member", "Leila Khan", "--role", "designer", "--email", "leila@example.com")
    errors_ok(r)
    assert "ask the user:" in r.stderr and "leila@example.com" in r.stderr and "nobody" in r.stderr
    assert len(jira.writes()) == before
    assert members(connected) == []
    jira.unassignable.add(jira.sam["accountId"])  # in Jira, but can't be assigned issues in the project
    r = connected.fail("add-member", "Sam Lee", "--email", SAM[1])
    errors_ok(r)
    assert len(jira.writes()) == before


def test_when_add_member_gives_a_name_two_jira_users_match_then_it_is_refused_naming_both(
        connected: Clone, jira: FakeJira) -> None:
    jira.add_user("Sam Leeds", "leeds@example.com", "tok-leeds")
    before = len(jira.writes())
    r = connected.fail("add-member", "Sam", "--role", "designer")
    errors_ok(r)
    assert "Sam Lee" in r.stderr and "Sam Leeds" in r.stderr and "ask the user:" in r.stderr
    assert len(jira.writes()) == before and members(connected) == []
    connected.ok("add-member", "Sam Lee", "--role", "designer")   # the exact Jira name finds one user
    connected.ok("add-member", "Sammy", "--email", "leeds@example.com")  # another name, but one email
    assert [m["name"] for m in members(connected)] == ["Sam Lee", "Sammy"]


def test_when_edit_member_gives_an_email_no_jira_user_has_then_it_is_refused_and_nothing_is_saved(
        connected: Clone, jira: FakeJira) -> None:
    connected.ok("add-member", "Sam Lee", "--role", "designer")
    before = len(jira.writes())
    r = connected.fail("edit-member", "Sam Lee", "--email", "nobody@example.com")
    errors_ok(r)
    assert "ask the user:" in r.stderr and "nobody@example.com" in r.stderr
    assert len(jira.writes()) == before
    assert members(connected) == [{"name": "Sam Lee", "roles": ["designer"]}]
    connected.ok("edit-member", "Sam Lee", "--email", SAM[1])
    assert members(connected)[0]["email"] == SAM[1]


def test_when_add_member_runs_on_a_local_board_then_no_jira_call_is_made(priya: Clone, jira: FakeJira) -> None:
    priya.ok("add-member", "Leila Khan", "--role", "designer", "--email", "leila@example.com")
    priya.ok("edit-member", "Leila Khan", "--email", "leila@elsewhere.example")
    assert jira.log == []


def test_when_someone_without_administer_projects_adds_themselves_then_the_line_for_an_admin_is_printed(
        sam: Clone, jira: FakeJira) -> None:
    r = sam.fail("add-member", "me", "--role", "designer")
    errors_ok(r)
    assert "Administer projects" in r.stderr
    assert f'add-member "Sam Lee" --role "designer" --email {SAM[1]}' in r.stderr
    assert SAM[2] not in r.stdout + r.stderr
    assert members(sam) == []   # Jira refused the change: nothing saved


# ---------------------------------------------------------------- who `me` is


def test_when_the_team_list_has_the_login_email_under_another_name_then_next_mine_and_assign_to_me_find_that_member(
        priya: Clone, jira: FakeJira, tmp_path: Path) -> None:
    # on the local board first: Priya is "Pri Shah" on the team list, with her Jira login email
    priya.ok("add-member", "Pri Shah", "--role", "developer", "--email", PRIYA[1])
    priya.ok("add-member", "Sam Lee", "--role", "designer", "--email", SAM[1])
    priya.ok("assign", "ACME-001", "--to", "Pri Shah")
    connect(priya)
    sam = Clone(tmp_path / "sam", jira, SAM, source="jira")
    # the owner's Jira account is Priya's, though her team-list name isn't her Jira name
    assert jira.ticket_issue("ACME-001")["fields"]["assignee"]["accountId"] == jira.priya["accountId"]
    assert "ACME-001" in next_part(priya.ok("next", "--mine").stdout)
    assert "ACME-001" not in next_part(sam.ok("next", "--mine").stdout)
    priya.ok("assign", "ACME-003", "--to", "me")
    assert jira.ticket_issue("ACME-003")["fields"]["assignee"]["accountId"] == jira.priya["accountId"]
    assert json.loads(priya.ok("members", "--me", "--json").stdout)["me"]["name"] == "Pri Shah"
    assert "You are on the team list as Pri Shah" in priya.ok("jira", "check").stdout


def test_when_the_team_list_has_gits_email_under_another_name_then_me_on_a_local_board_is_that_member(
        priya: Clone, jira: FakeJira) -> None:
    priya.ok("add-member", "Pri", "--role", "developer", "--email", "priya@home.example")
    priya.ok("add-member", "Sam Lee", "--role", "designer")
    env = git_identity(priya, "Priya Shah", "priya@home.example")
    run(priya, env, "assign", "ACME-001", "--to", "me")
    assert priya.board.ticket("ACME-001")["owner"] == "Pri"
    assert "ACME-001" in next_part(run(priya, env, "next", "--mine").stdout)
    other = git_identity(priya, "Someone Else", "else@example.com")
    assert "ACME-001" not in next_part(run(priya, other, "next", "--mine").stdout)
    by_name = git_identity(priya, "pri", None)   # no email: matched by name
    assert json.loads(run(priya, by_name, "members", "--me", "--json").stdout)["me"]["name"] == "Pri"
    assert jira.log == []


# ---------------------------------------------------------------- members --me


def test_when_members_me_runs_on_a_jira_board_then_it_says_whether_you_are_on_the_list(
        connected: Clone, jira: FakeJira) -> None:
    before = len(jira.writes())
    r = connected.ok("members", "--me")
    assert "not on the team list" in r.stdout and "Priya Shah" in r.stdout and PRIYA[1] in r.stdout
    assert 'add-member me --role "<your role>"' in r.stdout
    assert json.loads(connected.ok("members", "--me", "--json").stdout) == {
        "me": None, "name": "Priya Shah", "email": PRIYA[1]}
    assert len(jira.writes()) == before   # read-only
    connected.ok("add-member", "me", "--role", "developer")
    assert "You are on the team list as Priya Shah" in connected.ok("members", "--me").stdout
    assert json.loads(connected.ok("members", "--me", "--json").stdout)["me"] == {
        "name": "Priya Shah", "roles": ["developer"], "email": PRIYA[1]}
    assert PRIYA[2] not in connected.ok("members", "--me", "--json").stdout


def test_when_members_me_runs_on_a_local_board_then_it_uses_gits_name_and_email(
        priya: Clone, jira: FakeJira) -> None:
    env = git_identity(priya, "Priya Shah", "priya@home.example")
    r = run(priya, env, "members", "--me")
    assert "not on the team list" in r.stdout and 'add-member me --role "<your role>"' in r.stdout
    assert json.loads(run(priya, env, "members", "--me", "--json").stdout) == {
        "me": None, "name": "Priya Shah", "email": "priya@home.example"}
    assert jira.log == []


def test_when_jira_check_runs_for_someone_off_the_list_then_it_offers_add_member_me_or_the_admin_line(
        connected: Clone, sam: Clone) -> None:
    out = " ".join(connected.ok("jira", "check").stdout.split())
    assert 'add-member me --role "<your role>"' in out
    out = " ".join(sam.ok("jira", "check").stdout.split())
    assert f'add-member "Sam Lee" --role "<your role>" --email {SAM[1]}' in out


# ---------------------------------------------------------------- the skills


def _read(rel: str) -> str:
    return (REPO / "plugins" / "slate" / rel).read_text(encoding="utf-8")


def test_when_the_init_and_work_skills_are_read_then_init_always_asks_about_the_team_and_work_offers_add_member_me(
        ) -> None:
    init = " ".join(_read("skills/init/SKILL.md").split())
    assert "**Team members** (ask always" in init
    assert "one person is a fine answer" in init.lower()
    assert "add-member me" in init
    join = init[init.index("### Join a Jira board"):]
    join = join[:join.index("## Step 1")]
    assert "What's your role on the team? (or skip)" in join
    assert 'add-member me --role "<role>"' in join
    assert "Administer projects" in join
    for name in ("work", "status"):
        text = " ".join(_read(f"skills/{name}/SKILL.md").split())
        assert "members --me" in text, name
        assert "once per conversation" in text, name
        assert "Add you to the team list? What's your role?" in text, name
        assert "add-member me --role" in text, name
        assert "never block" in text.lower(), name
    up = " ".join(_read("upgrades/0.6.0.md").split())
    assert "add-member me" in up and "team list is empty" in up
