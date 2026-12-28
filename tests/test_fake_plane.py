"""Smoke tests for tests/fake_plane.py: the fake answers like Plane's v1 API where board.py relies on it."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, Iterator, Optional, Tuple

import pytest

from fake_plane import ADMIN, GUEST, FakePlane, clean_description

PRIYA = "tok-priya"
GUS = "tok-gus"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a: Any, **kw: Any) -> None:
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def call(fake: FakePlane, method: str, path: str, body: Any = None, key: Optional[str] = PRIYA
         ) -> Tuple[int, Any, Dict[str, str]]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(fake.api + path, data=data, method=method)
    if key is not None:
        req.add_header("x-api-key", key)  # any case
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with OPENER.open(req, timeout=10) as r:
            raw, code, headers = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw, code, headers = e.read(), e.code, dict(e.headers)
    try:
        return code, json.loads(raw.decode("utf-8")) if raw else None, headers
    except ValueError:
        return code, raw, headers


@pytest.fixture
def plane() -> Iterator[FakePlane]:
    fake = FakePlane(workspace="acme", identifier="ACME").start()
    fake.priya = fake.add_user(PRIYA, "Priya Shah", "priya@example.com", role=ADMIN)
    fake.gus = fake.add_user(GUS, "Gus Guest", "gus@example.com", role=GUEST)
    yield fake
    fake.stop()


def issues_path(fake: FakePlane) -> str:
    return f"/workspaces/acme/projects/{fake.project_id}/issues/"


def test_auth_errors_and_roles(plane: FakePlane) -> None:
    assert call(plane, "GET", "/users/me/", key=None)[:2] == (401, {"detail": "Authentication credentials were not provided."})
    assert call(plane, "GET", "/users/me/", key="nope")[:2] == (403, {"detail": "Given API token is not valid"})
    code, me, _ = call(plane, "GET", "/users/me/")
    assert code == 200 and me["email"] == "priya@example.com" and me["display_name"] == "Priya Shah"
    assert plane.auth_seen[-1] == PRIYA
    # guests read but may not create work items, states or labels; they may comment
    assert call(plane, "GET", issues_path(plane), key=GUS)[0] == 200
    refused = call(plane, "POST", issues_path(plane), {"name": "x"}, key=GUS)
    assert refused[:2] == (403, {"detail": "You do not have permission to perform this action."})
    states = f"/workspaces/acme/projects/{plane.project_id}/states/"
    assert call(plane, "POST", states, {"name": "Review", "color": "#000", "group": "started"}, key=GUS)[0] == 403
    code, page, _ = call(plane, "GET", states)
    assert [s["name"] for s in page["results"]] == ["Backlog", "Todo", "In Progress", "Done", "Cancelled"]
    # guests can't see other people's email in the member list
    code, members, _ = call(plane, "GET", f"/workspaces/acme/projects/{plane.project_id}/members/", key=GUS)
    assert code == 200 and isinstance(members, list)
    assert {m.get("email") for m in members} == {None, "gus@example.com"}


def test_pagination_over_250_items(plane: FakePlane) -> None:
    for n in range(250):
        plane.make_issue(PRIYA, f"Item {n}")
    plane.page_size = 100
    seen, cursor, pages = [], None, 0
    while True:
        code, page, _ = call(plane, "GET", issues_path(plane) + "?per_page=1000" + (f"&cursor={cursor}" if cursor else ""))
        assert code == 200
        pages += 1
        seen += [i["sequence_id"] for i in page["results"]]
        assert page["total_count"] == page["total_results"] == 250 and page["total_pages"] == 3
        if not page["next_page_results"]:
            break
        cursor = page["next_cursor"]
    assert pages == 3 and cursor == "100:2:0"
    assert seen == list(range(250, 0, -1))  # newest first
    assert call(plane, "GET", issues_path(plane) + "?per_page=1001")[:2] == (
        400, {"detail": "Invalid per_page value. Cannot exceed 1000."})
    assert call(plane, "GET", issues_path(plane) + "?cursor=bad")[:2] == (400, {"detail": "Invalid cursor parameter."})


def test_duplicate_external_id_is_409_and_lookup(plane: FakePlane) -> None:
    body = {"name": "Login page", "external_source": "slate", "external_id": "ACME-001"}
    code, made, _ = call(plane, "POST", issues_path(plane), body)
    assert code == 201 and made["sequence_id"] == 1 and made["updated_by"] is None
    code, out, _ = call(plane, "POST", issues_path(plane), body)
    assert (code, out) == (409, {"error": "Issue with the same external id and external source already exists",
                                 "id": made["id"]})
    code, one, _ = call(plane, "GET", issues_path(plane) + "?external_id=ACME-001&external_source=slate")
    assert code == 200 and one["id"] == made["id"]
    assert call(plane, "GET", issues_path(plane) + "?external_id=ACME-999&external_source=slate")[:2] == (
        404, {"error": "The requested resource does not exist."})
    code, by_key, _ = call(plane, "GET", "/workspaces/acme/issues/ACME-1/")
    assert code == 200 and by_key["id"] == made["id"]


def test_patch_bumps_updated_at_and_records_the_move(plane: FakePlane) -> None:
    made = plane.make_issue(PRIYA, "Login page")
    done = plane.state_named("Done")
    path = issues_path(plane) + made["id"] + "/"
    code, patched, _ = call(plane, "PATCH", path, {"state": done["id"], "labels": []})
    assert code == 200 and patched["state"] == done["id"] and patched["updated_by"] == plane.priya["id"]
    assert patched["updated_at"] > made["updated_at"] and patched["updated_at"].endswith("Z")
    assert patched["completed_at"] is not None
    code, again, _ = call(plane, "GET", path)
    assert again["updated_at"] > patched["updated_at"]  # Plane's background task sets it once more
    code, acts, _ = call(plane, "GET", path + "activities/?expand=actor")
    moved = [a for a in acts["results"] if a["field"] == "state"]
    assert len(moved) == 1 and moved[0]["old_value"] == "Backlog" and moved[0]["new_value"] == "Done"
    assert moved[0]["new_identifier"] == done["id"] and moved[0]["actor"]["display_name"] == "Priya Shah"
    # a comment changes updated_at too, and is not in the activities list
    before = plane.issue_by_key("ACME-1")["updated_at"]
    with pytest.raises(ValueError):  # a guest only sees work items they created
        plane.add_comment(made["id"], GUS, "<p>Looks good</p>")
    plane.add_comment(made["id"], PRIYA, "<p>Looks good</p>")
    assert plane.issue_by_key("ACME-1")["updated_at"] > before
    assert all(a["field"] != "comment" for a in plane.activities_of(made["id"]))


def test_description_is_cleaned_like_plane() -> None:
    sent = ('<hr><p><strong>Slate data</strong> · kept by Slate</p><!-- note -->'
            '<pre><code>slate-data:{&quot;v&quot;: 1, &quot;a&quot;: &quot;x &amp; y &lt;z&gt;&quot;}</code></pre>'
            '<script>alert(1)</script><blink>hi</blink>')
    assert clean_description(sent) == (
        '<div><hr><p><strong>Slate data</strong> · kept by Slate</p>'
        '<pre><code>slate-data:{"v": 1, "a": "x &amp; y &lt;z&gt;"}</code></pre>hi</div>')
    assert clean_description("<p>one</p>") == "<p>one</p>"
    assert clean_description('<a href="javascript:x()" onclick="y">go</a>') == '<a rel="noopener noreferrer">go</a>'


def test_description_through_the_api(plane: FakePlane) -> None:
    code, made, _ = call(plane, "POST", issues_path(plane), {"name": "x", "description_html": "<p>a</p><p>b</p>"})
    assert code == 201 and made["description_html"] == "<div><p>a</p><p>b</p></div>"
    code, out, _ = call(plane, "PATCH", issues_path(plane) + made["id"] + "/", {"description_html": ""})
    assert (code, out) == (400, {"non_field_errors": ["Invalid HTML passed"]})


def test_trailing_slash_and_unknown_paths(plane: FakePlane) -> None:
    code, _, headers = call(plane, "GET", "/users/me?x=1")
    assert code == 301 and headers["Location"] == "/api/v1/users/me/?x=1"
    assert call(plane, "POST", issues_path(plane)[:-1], {"name": "x"})[0] == 301  # production: every method
    plane.debug = True
    code, raw, headers = call(plane, "POST", issues_path(plane)[:-1], {"name": "x"})
    assert code == 500 and raw.startswith(b"<!DOCTYPE html>")
    assert call(plane, "GET", "/nothing/here/")[:2] == (404, {"error": "Page not found."})
    assert plane.writes() and all(w[0] != "GET" for w in plane.writes())


def test_rate_limit_then_success(plane: FakePlane) -> None:
    plane.limit_next = 2
    for _ in range(2):
        code, body, headers = call(plane, "GET", "/users/me/")
        assert (code, body) == (429, {"error_code": 5900, "error_message": "RATE_LIMIT_EXCEEDED"})
        assert headers["Retry-After"] == "0"
    code, _, headers = call(plane, "GET", "/users/me/")
    assert code == 200 and int(headers["X-RateLimit-Remaining"]) == 59 and "X-RateLimit-Reset" in headers


def test_modules_keep_an_item_in_both(plane: FakePlane) -> None:
    made = plane.make_issue(PRIYA, "Login page")
    mods = f"/workspaces/acme/projects/{plane.project_id}/modules/"
    a = call(plane, "POST", mods, {"name": "Phase 1"})[1]
    b = call(plane, "POST", mods, {"name": "Phase 2", "external_source": "slate", "external_id": "P2"})[1]
    assert call(plane, "POST", mods, {"name": "Phase 1"})[1]["code"] == "MODULE_NAME_ALREADY_EXISTS"
    assert call(plane, "POST", mods, {"name": "Other", "external_source": "slate", "external_id": "P2"})[0] == 409
    for m in (a, b):
        code, rows, _ = call(plane, "POST", f"{mods}{m['id']}/module-issues/", {"issues": [made["id"]]})
        assert code == 200 and [r["issue"] for r in rows] == [made["id"]]
    assert plane.modules_of(made["id"]) == ["Phase 1", "Phase 2"]
    assert call(plane, "DELETE", f"{mods}{a['id']}/module-issues/{made['id']}/")[0] == 204
    assert plane.modules_of(made["id"]) == ["Phase 2"]
