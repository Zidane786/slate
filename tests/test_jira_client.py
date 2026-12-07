"""SLATE-001: Jira requests and answers, and the small helpers behind the Jira board.

The client must turn every kind of answer Jira (or something pretending to be Jira) can give into
either data or an actionable refusal: never a crash, never a silent wrong board.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any

import pytest

from conftest import BOARD_SRC, full_ticket
from fake_jira import FakeJira
from test_jira import PRIYA, SAM, Clone, connect, errors_ok, seeded_doc


@pytest.fixture(scope="module")
def bp() -> Any:
    spec = importlib.util.spec_from_file_location("slate_board_jira_client", str(BOARD_SRC))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def jira() -> Any:
    fake = FakeJira().start()
    fake.priya = fake.add_user(*PRIYA, admin=True)
    fake.sam = fake.add_user(*SAM)
    yield fake
    fake.stop()


@pytest.fixture
def client(bp: Any, jira: FakeJira) -> Any:
    return bp.JiraClient(jira.url, PRIYA[1], PRIYA[2])


def refused(bp: Any, fn: Any) -> Any:
    with pytest.raises(bp.Refused) as e:
        fn()
    r = e.value
    assert r.message and (r.fix or r.issues), r.message
    return r


# ---------------------------------------------------------------- answers, one kind at a time


def test_a_good_answer_is_data(client: Any) -> None:
    assert client.call("GET", "/rest/api/3/myself")["displayName"] == "Priya Shah"


def test_an_empty_answer_is_none(client: Any, jira: FakeJira) -> None:
    jira.raw_next.append(("GET /rest/api/3/myself", 204, b""))
    assert client.call("GET", "/rest/api/3/myself") is None


def test_401_says_sign_in_again(bp: Any, jira: FakeJira) -> None:
    r = refused(bp, lambda: bp.JiraClient(jira.url, "x@y.z", "bad").call("GET", "/rest/api/3/myself"))
    assert "didn't accept your login" in r.message and any("jira login" in f for f in r.fix)


def test_403_names_the_jira_message_and_asks_for_permission(bp: Any, client: Any, jira: FakeJira) -> None:
    jira.fail_next.append(("PUT /rest/api/3/issue/", 403))
    r = refused(bp, lambda: client.call("PUT", "/rest/api/3/issue/ACME-1", {"fields": {}}))
    assert "isn't allowed" in r.message and "fake failure" in r.message
    assert r.fix[0].startswith("ask the user: ")


def test_404_asks_whether_site_and_project_are_right(bp: Any, client: Any) -> None:
    r = refused(bp, lambda: client.call("GET", "/rest/api/3/project/NOPE"))
    assert "not found" in r.message and "Jira project" in r.fix[0]


def test_404_can_mean_nothing_there(client: Any) -> None:
    assert client.call("GET", "/rest/api/3/project/ACME/properties/missing", ok404=True) is None


def test_400_shows_jiras_field_errors(bp: Any, client: Any) -> None:
    r = refused(bp, lambda: client.call("POST", "/rest/api/3/issue", {"fields": {"project": {"key": "ZZZ"}}}))
    assert "HTTP 400" in r.message and "project: valid project is required" in r.message


def test_an_html_error_page_is_not_pasted_into_the_message(bp: Any, client: Any, jira: FakeJira) -> None:
    jira.raw_next.append(("GET /rest/api/3/myself", 500, b"<html><body>Oops</body></html>"))
    r = refused(bp, lambda: client.call("GET", "/rest/api/3/myself"))
    assert "HTTP 500" in r.message and "<html>" not in r.message


def test_a_non_json_success_says_the_site_looks_wrong(bp: Any, client: Any, jira: FakeJira) -> None:
    jira.raw_next.append(("GET /rest/api/3/myself", 200, b"<html>Log in to Atlassian</html>"))
    r = refused(bp, lambda: client.call("GET", "/rest/api/3/myself"))
    assert "isn't Jira's JSON" in r.message and any("Jira site" in f for f in r.fix)


@pytest.mark.parametrize("code", [429, 502, 503, 504])
def test_busy_answers_are_retried(client: Any, jira: FakeJira, code: int) -> None:
    jira.fail_next.append(("GET /rest/api/3/myself", code))
    assert client.call("GET", "/rest/api/3/myself")["displayName"] == "Priya Shah"


def test_busy_too_many_times_says_wait(bp: Any, client: Any, jira: FakeJira) -> None:
    jira.fail_next.extend([("GET /rest/api/3/myself", 429)] * 4)
    r = refused(bp, lambda: client.call("GET", "/rest/api/3/myself"))
    assert "busy" in r.message and "wait a minute" in r.fix[0]


def test_a_dead_site_says_check_the_network(bp: Any) -> None:
    r = refused(bp, lambda: bp.JiraClient("http://127.0.0.1:9", "a@b.c", "t").call("GET", "/rest/api/3/myself"))
    assert "can't reach" in r.message and "network" in r.fix[0]


def test_search_reads_every_page(client: Any, jira: FakeJira) -> None:
    for i in range(7):
        jira.make_issue(f"issue {i}", labels=["slate"])
    jira.page_size = 2
    found = client.search('project = "ACME" AND labels = "slate"', ["summary"])
    assert [i["fields"]["summary"] for i in found] == [f"issue {i}" for i in range(7)]
    assert sum(1 for m, p, _ in jira.log if p == "/rest/api/3/search/jql") == 4


def test_a_search_answer_of_the_wrong_shape_is_refused(bp: Any, client: Any, jira: FakeJira) -> None:
    jira.raw_next.append(("POST /rest/api/3/search/jql", 200, b'{"issues": "nope"}'))
    r = refused(bp, lambda: client.search('project = "ACME"', ["summary"]))
    assert "search answer" in r.message


def test_search_skips_entries_that_are_not_issues(client: Any, jira: FakeJira) -> None:
    jira.raw_next.append(("POST /rest/api/3/search/jql", 200,
                          b'{"issues": [{"key": "ACME-1", "fields": {}}, 5, {"nokey": 1}], "isLast": true}'))
    assert [i["key"] for i in client.search('project = "ACME"', ["summary"])] == ["ACME-1"]


def test_requests_carry_auth_json_and_a_generic_agent(bp: Any, jira: FakeJira) -> None:
    seen = {}
    orig = jira.handler()

    class H(orig):  # type: ignore[misc, valid-type]
        def do_POST(self) -> None:
            seen.update({k.lower(): v for k, v in self.headers.items()})
            super().do_POST()

    jira.server.RequestHandlerClass = H
    bp.JiraClient(jira.url, PRIYA[1], PRIYA[2]).call("POST", "/rest/api/3/search/jql",
                                                     {"jql": 'project = "ACME"', "fields": []})
    assert seen["authorization"].startswith("Basic ")
    assert seen["content-type"] == "application/json" and seen["accept"] == "application/json"
    assert seen["user-agent"].startswith("slate-board/")
    assert PRIYA[1] not in seen["user-agent"]


# ---------------------------------------------------------------- board-level handling of odd answers


def test_jira_not_saying_which_issue_it_created_is_refused(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    jira.raw_next.append(("POST /rest/api/3/issue$", 201, b"{}"))
    r = c.fail("new", "--title", "X thing", "--summary", "s", "--phase", "P1", "--draft")
    errors_ok(r)
    assert "didn't say which issue" in r.stderr


def test_a_failure_half_way_says_what_reached_jira(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    key = jira.ticket_issue("ACME-003")["key"]  # second in line
    jira.fail_next.append((f"PUT /rest/api/3/issue/{key}/properties", 403))
    r = c.fail("edit", "ACME-001,ACME-003", "estimate=2d")
    errors_ok(r)
    assert "Jira already has the changes to ACME-001" in r.stderr and "run the same command again" in r.stderr
    c.ok("edit", "ACME-001,ACME-003", "estimate=2d")
    assert "estimate 2d" in c.ok("show", "ACME-003").stdout


def test_a_column_jira_cannot_reach_points_at_jira_statuses(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    jira.workflow = [s for s in jira.workflow if jira.statuses[s]["name"] != "Review"]
    c.ok("set", "ACME-001", "in_progress", "--handoff", "go")
    r = c.fail("set", "ACME-001", "review", "--handoff", "built")
    errors_ok(r)
    assert "can't move" in r.stderr and "jira statuses" in r.stderr
    r = c.fail("jira", "statuses")
    assert "MISSING in Jira" in r.stdout and "Review" in r.stdout


def test_a_big_ticket_is_split_across_properties_and_read_back(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    doc = seeded_doc()
    doc["tickets"][2]["technical"] = "x" * 70000
    c.board.write(doc)
    connect(c)
    props = jira.ticket_issue("ACME-003")["properties"]
    assert {"slate", "slate-2", "slate-3"} <= set(props)
    c.ok("jira", "disconnect")
    assert c.board.ticket("ACME-003")["technical"] == "x" * 70000


def test_a_ticket_too_big_for_jira_is_refused_before_sending(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    # sent from a file: Linux caps one argument at 128 KB and Windows a whole command line at 32 KB
    batch = json.loads((Path(__file__).parent / "fixtures" / "batch-reset.json").read_text(encoding="utf-8"))
    batch["tickets"][0]["technical"] = "y" * 200000
    before = len(jira.writes())
    r = c.fail("add", "--file", c.board.batch(batch))
    errors_ok(r)
    assert "too big to store in Jira" in r.stderr
    assert not any(m == "POST" and p == "/rest/api/3/issue" for m, p, _ in jira.writes()[before:])


def test_broken_slate_data_is_reported_by_doctor(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA)
    c.board.write(seeded_doc())
    connect(c)
    jira.ticket_issue("ACME-003")["properties"]["slate"] = {"slate": 1, "parts": 2, "part": 1, "data": "{"}
    out = c.run("doctor", "--json").stdout
    assert "jira-untagged" in out and "jira adopt" in out


def test_a_corrupt_credentials_file_counts_as_signed_out(tmp_path: Path, jira: FakeJira) -> None:
    c = Clone(tmp_path / "p", jira, PRIYA, source="jira")
    c.home.mkdir(parents=True)
    (c.home / "credentials.json").write_text("{not json", encoding="utf-8")
    r = c.fail("status", signed_in=False)
    assert "not signed in" in r.stderr


def test_environment_login_wins_over_the_file(tmp_path: Path, jira: FakeJira, bp: Any) -> None:
    c = Clone(tmp_path / "p", jira, SAM)
    c.board.write(seeded_doc())
    c.home.mkdir(parents=True)
    (c.home / "credentials.json").write_text(json.dumps({"sites": {jira.url: {"email": PRIYA[1],
                                                                               "token": PRIYA[2]}}}), encoding="utf-8")
    r = c.ok("jira", "whoami", "--site", jira.url)
    assert "Sam Lee" in r.stdout


# ---------------------------------------------------------------- helpers


def test_board_settings_ignore_the_old_board_line(bp: Any, tmp_path: Path, monkeypatch: Any) -> None:
    (tmp_path / "SLATE.md").write_text("Board: `kanban/` · prefix `ACME` · open it\nBoard port: 9050\n"
                                       "Board source: Jira\nJira site: `https://x.atlassian.net`\nJira project: ACME\n",
                                       encoding="utf-8")
    monkeypatch.setattr(bp, "HERE", tmp_path / "kanban")
    s = bp.board_settings()
    assert s == {"board source": "Jira", "jira site": "https://x.atlassian.net", "jira project": "ACME"}
    assert bp.board_source(s) == "jira"
    assert bp.board_source({}) == "local"


def test_set_slate_md_settings_replaces_or_adds_after_the_port(bp: Any, tmp_path: Path, monkeypatch: Any) -> None:
    (tmp_path / "SLATE.md").write_text("# S\n\nBoard server: auto\nBoard port: 9050\n\n## Commands\nx\n",
                                       encoding="utf-8")
    monkeypatch.setattr(bp, "HERE", tmp_path / "kanban")
    bp.set_slate_md_settings({"Board source": "jira", "Jira site": "https://a.atlassian.net"})
    bp.set_slate_md_settings({"Board source": "local"})
    text = (tmp_path / "SLATE.md").read_text(encoding="utf-8")
    assert text == ("# S\n\nBoard server: auto\nBoard port: 9050\nBoard source: local\n"
                    "Jira site: https://a.atlassian.net\n\n## Commands\nx\n")


def test_parse_pairs_and_match_order(bp: Any) -> None:
    assert bp.parse_pairs("review=Code Review, done = Closed, junk") == {"review": "Code Review", "done": "Closed"}
    assert bp.jira_match_order("") == ["property", "key", "label", "title"]
    assert bp.jira_match_order("label, Title") == ["label", "title"]
    with pytest.raises(bp.Refused):
        bp.jira_match_order("label, guess")


@pytest.mark.parametrize("site,want", [("acme.atlassian.net", "https://acme.atlassian.net"),
                                       ("https://acme.atlassian.net/", "https://acme.atlassian.net"),
                                       ("https://acme.atlassian.net/jira/software", "https://acme.atlassian.net"),
                                       ("http://127.0.0.1:8080", "http://127.0.0.1:8080")])
def test_norm_site(bp: Any, site: str, want: str) -> None:
    assert bp.norm_site(site) == want


def test_norm_site_refuses_plain_http(bp: Any) -> None:
    with pytest.raises(bp.UsageError):
        bp.norm_site("http://acme.atlassian.net")


def test_tags(bp: Any) -> None:
    assert bp.ticket_tag("[ACME-014] Reset it") == "ACME-014"
    assert bp.ticket_tag("Reset it") is None
    assert bp.strip_tag("  [ACME-014]  Reset it") == "Reset it"
    assert bp.label_tag(["slate", "slate-ACME-014", "slate-removed", "area-x"]) == ["ACME-014"]
    assert bp.claim_person("Sam Lee (feat/x)") == "Sam Lee" and bp.claim_person("feat/x") == "feat/x"


def test_property_parts_round_trip(bp: Any) -> None:
    value = {"ticket": {"id": "ACME-001", "text": "é" * 20000 + "😀" * 9000 + "\"\\" * 9000}}
    parts = bp.prop_parts(value, "slate", 10, "ACME-001")
    assert len(parts) > 1 and all(len(json.dumps(p, ensure_ascii=False).encode("utf-8")) < 32768 for _, p in parts)
    assert bp.prop_join(dict(parts), "slate") == value
    assert bp.prop_join(dict(parts[:-1]), "slate") is None  # a missing part -> no data, never half a ticket
    assert bp.prop_join({}, "slate") is None


def test_adf_round_trip_of_comment_text(bp: Any) -> None:
    doc = bp.adf_doc([bp.adf_p("Hello"), bp.adf_list(["a", "b"]), bp.adf_p("")])
    assert [c["type"] for c in doc["content"]] == ["paragraph", "bulletList"]
    assert bp.adf_plain(doc) == "Hello\na\nb"


def test_description_has_every_part_and_stays_small(bp: Any) -> None:
    t = full_ticket(1, visual="```\nA -> B\n```", item_checks={"acceptance:0": {"evidence": "x"}},
                    user_tests=[{"title": "Try", "setup": "S", "steps": ["one", "two"], "expect": "E", "required": True}])
    text = json.dumps(bp.jira_description(t), ensure_ascii=False)
    for want in ("People get a thing.", "Story", "Picture", "A -> B", "Details", "Done when", "☑ It works",
                 "Tests", "☐ When X happens", "Try it yourself", "Setup: S", "You should see: E", "Technical notes",
                 "Kept by Slate (ACME-001)"):
        assert want in text, want
    big = full_ticket(2, description="z" * 50000)
    assert "Too long to show here" in json.dumps(bp.jira_description(big))


def test_status_names(bp: Any) -> None:
    doc = {"meta": {"status_labels": {"qa": "QA", "cancelled": "Cancelled"}}}
    assert bp.jira_status_name(doc, "merge_ready", {}) == "Waiting for merge"
    assert bp.jira_status_name(doc, "qa", {}) == "QA"
    assert bp.jira_status_name(doc, "on_hold", {}) == "On hold"
    assert bp.jira_status_name(doc, "review", {"review": "Code Review"}) == "Code Review"


def test_credentials_file_is_private(bp: Any, tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SLATE_HOME", str(tmp_path / "h"))
    bp.write_creds({"sites": {"https://a": {"email": "e", "token": "t"}}})
    monkeypatch.delenv("SLATE_JIRA_EMAIL", raising=False)
    monkeypatch.delenv("SLATE_JIRA_TOKEN", raising=False)
    assert bp.creds_for("https://a") == ("e", "t")
    if os.name == "posix":
        assert (tmp_path / "h" / "credentials.json").stat().st_mode & 0o077 == 0
        assert (tmp_path / "h").stat().st_mode & 0o077 == 0



def test_the_login_from_environment_variables_only_goes_to_jira_cloud(bp: Any, tmp_path: Path,
                                                                      monkeypatch: Any) -> None:
    monkeypatch.setenv("SLATE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SLATE_JIRA_EMAIL", "ci@example.com")
    monkeypatch.setenv("SLATE_JIRA_TOKEN", "tok")
    monkeypatch.delenv("SLATE_JIRA_SITE", raising=False)
    assert bp.creds_for("https://acme.atlassian.net") == ("ci@example.com", "tok")
    assert bp.creds_for("http://127.0.0.1:8123") == ("ci@example.com", "tok")
    r = refused(bp, lambda: bp.creds_for("https://jira.evil.example"))
    assert "SLATE_JIRA_SITE" in " ".join(r.fix)
    monkeypatch.setenv("SLATE_JIRA_SITE", "https://jira.evil.example")
    assert bp.creds_for("https://jira.evil.example") == ("ci@example.com", "tok")


def test_a_redirect_to_another_site_never_carries_the_login(bp: Any, client: Any, jira: FakeJira) -> None:
    other = FakeJira().start()
    try:
        jira.redirect_next.append((r"GET /rest/api/3/myself", other.url + "/rest/api/3/myself"))
        r = refused(bp, lambda: client.call("GET", "/rest/api/3/myself"))
        assert "another site" in r.message
        assert other.log == []
        jira.redirect_next.append((r"GET /rest/api/3/myself", jira.url + "/rest/api/3/myself"))
        assert client.call("GET", "/rest/api/3/myself")["displayName"] == "Priya Shah"
    finally:
        other.stop()
