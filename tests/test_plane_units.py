"""SLATE-011: the small helpers behind a Plane board (no server needed).

The address rules (Plane Cloud by default, a self-hosted Plane by its address), the Slate data block in a work
item's description, and where a Plane token may be sent.
"""

from __future__ import annotations

import importlib.util
import json
from typing import Any

import pytest

from conftest import BOARD_SRC, USER_TEST, full_ticket


@pytest.fixture(scope="module")
def bp() -> Any:
    spec = importlib.util.spec_from_file_location("slate_board_plane_units", str(BOARD_SRC))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- where Plane is


@pytest.mark.parametrize("given", [None, "", "  ", "app.plane.so", "https://app.plane.so/", "api.plane.so",
                                   "https://api.plane.so/api/v1"])
def test_when_no_plane_site_is_set_then_plane_cloud_is_used(bp: Any, given: Any) -> None:
    assert bp.plane_site(given) == "https://api.plane.so"
    assert bp.plane_web(bp.plane_site(given)) == "https://app.plane.so"


@pytest.mark.parametrize("given,want", [
    ("plane.acme.com", "https://plane.acme.com"),
    ("https://plane.acme.com/", "https://plane.acme.com"),
    ("https://plane.acme.com/api/v1/", "https://plane.acme.com"),
    ("https://acme.com/plane", "https://acme.com/plane"),
    ("http://localhost:8000", "http://localhost:8000"),
])
def test_a_self_hosted_plane_is_its_own_address(bp: Any, given: str, want: str) -> None:
    assert bp.plane_site(given) == want
    assert bp.plane_web(want) == want


def test_a_plane_site_without_https_is_refused(bp: Any) -> None:
    with pytest.raises(bp.UsageError) as e:
        bp.plane_site("http://plane.acme.com")
    assert "https://" in e.value.message and e.value.fix


def test_paths_always_end_with_a_slash(bp: Any) -> None:
    c = bp.PlaneClient("https://plane.acme.com", "tok")
    assert c.url("users/me") == "https://plane.acme.com/api/v1/users/me/"
    assert c.url("/workspaces/acme/projects/", {"per_page": 100}) == \
        "https://plane.acme.com/api/v1/workspaces/acme/projects/?per_page=100"


# ---------------------------------------------------------------- the token


def test_the_env_token_goes_only_to_plane_cloud_or_this_machine(bp: Any, monkeypatch: Any, tmp_path: Any) -> None:
    monkeypatch.setenv("SLATE_HOME", str(tmp_path))
    monkeypatch.setenv("SLATE_PLANE_TOKEN", "secret-env")
    monkeypatch.delenv("SLATE_PLANE_SITE", raising=False)
    assert bp.plane_token_for("https://api.plane.so") == "secret-env"
    assert bp.plane_token_for("http://127.0.0.1:9") == "secret-env"
    with pytest.raises(bp.Refused) as e:
        bp.plane_token_for("https://plane.evil.example")
    assert "SLATE_PLANE_SITE" in " ".join(e.value.fix) and "secret-env" not in e.value.message
    monkeypatch.setenv("SLATE_PLANE_SITE", "https://plane.acme.com")
    assert bp.plane_token_for("https://plane.acme.com") == "secret-env"


def test_a_saved_token_is_per_site(bp: Any, monkeypatch: Any, tmp_path: Any) -> None:
    monkeypatch.setenv("SLATE_HOME", str(tmp_path))
    monkeypatch.delenv("SLATE_PLANE_TOKEN", raising=False)
    (tmp_path / "credentials.json").write_text(json.dumps({"sites": {}, "plane": {
        "https://plane.acme.com": {"token": "acme-tok"}}}), encoding="utf-8")
    assert bp.plane_token_for("https://plane.acme.com") == "acme-tok"
    assert bp.plane_token_for("https://api.plane.so") is None


# ---------------------------------------------------------------- the Slate data block


def ticket() -> dict:
    t = full_ticket(7, story="Priya <b>forgets</b> & \"resets\" it", user_tests=[USER_TEST])
    t["description"] = "Line one\nline two\n\nNew paragraph with </code> and slate-data: inside"
    t["visual"] = "```\nA ──▶ B\n```"
    t["title"] = "Ünïcödé title — with ☑ and 日本語"
    return t


def test_the_data_block_round_trips_every_character(bp: Any) -> None:
    t = ticket()
    data = {"v": 1, "rev": 3, "ticket": t, "last": {"state": "Backlog"}}
    html = bp.plane_description(t, data)
    assert html.count(">slate-data:") == 1  # the ticket text mentions it too, but never right after a tag
    assert bp.plane_data(html) == data


def test_the_data_block_survives_plane_wrapping_and_reescaping(bp: Any) -> None:
    t = ticket()
    data = {"v": 1, "rev": 1, "ticket": t, "last": {}}
    html = bp.plane_description(t, data)
    # what Plane's cleaner does: one <div> around several top-level tags, quotes left raw in text
    wrapped = "<div>" + html.replace("&quot;", '"') + "</div>"
    assert bp.plane_data(wrapped) == data
    # an editor that splits the code block's text over lines
    i = wrapped.rfind("slate-data:")
    split = wrapped[:i] + wrapped[i:].replace(",", ",<br>", 3)
    assert bp.plane_data(split) == data
    # numeric entities (another HTML writer) decode the same
    j = split.rfind("slate-data:")
    numeric = split[:j] + split[j:].replace("&lt;", "&#60;").replace("&amp;", "&#38;")
    assert bp.plane_data(numeric) == data


def test_a_broken_or_missing_block_reads_as_none(bp: Any) -> None:
    assert bp.plane_data(None) is None
    assert bp.plane_data("<p>written in Plane</p>") is None
    assert bp.plane_data("<pre><code>slate-data:{not json</code></pre>") is None
    assert bp.plane_data("<pre><code>slate-data:{\"ticket\": 3}</code></pre>") is None
    assert bp.plane_data("<pre><code>slate-data:{\"ticket\": {\"id\": \"A-1\"}}") is None  # cut off


def test_the_readable_part_shows_the_ticket_for_people(bp: Any) -> None:
    t = ticket()
    t.setdefault("item_checks", {})["acceptance:0"] = {"by": "x", "at": "2026-12-19"}
    html = bp.plane_description(t, {"v": 1, "rev": 1, "ticket": t, "last": {}})
    readable = html[:html.rfind("<hr>")]
    assert "<h3>Story</h3>" in readable and "Priya &lt;b&gt;forgets&lt;/b&gt; &amp;" in readable
    assert "<h3>Done when</h3>" in readable and "Try it yourself" in readable
    assert "Line one<br>line two" in readable and "A ──▶ B" in readable
    assert "kept by Slate" in html[html.rfind("<hr>"):]


def test_plane_text_reads_comments_as_plain_text(bp: Any) -> None:
    assert bp.plane_text("<p>Customer says <strong>urgent</strong> &amp; soon</p><p>Second</p>") == \
        "Customer says urgent & soon\nSecond"
    assert bp.plane_text("<p>a<br>b</p>") == "a\nb"
    assert bp.plane_text(None) == ""


def test_a_plane_user_is_named_by_full_name_then_display_name(bp: Any) -> None:
    assert bp.plane_name({"first_name": "Priya", "last_name": "Shah", "display_name": "priya"}) == "Priya Shah"
    assert bp.plane_name({"first_name": "", "last_name": "", "display_name": "sam"}) == "sam"
    assert bp.plane_name({"email": "x@example.com"}) == "x@example.com"
    assert bp.plane_name(None) == "someone"


def test_the_board_shape_has_no_tickets_and_no_removed(bp: Any) -> None:
    doc = {"meta": {"prefix": "ACME", "removed": [{"ticket": {"id": "ACME-001"}}], "members": []},
           "phases": [{"id": "P1"}], "tickets": [full_ticket(1)]}
    shape = bp.shape_of(doc)
    assert shape == {"meta": {"prefix": "ACME", "members": []}, "phases": [{"id": "P1"}], "tickets": []}
    assert "removed" in doc["meta"]  # the board itself is untouched


def test_commands_printed_as_fixes_name_board_py_once() -> None:
    """CMD already is `python3 kanban/board.py`: a hint must never print the path twice."""
    src = BOARD_SRC.read_text(encoding="utf-8")
    assert "{CMD} kanban/board.py" not in src


# ---------------------------------------------------------------- SLATE-013: SLATE.md's notes are not settings

TEMPLATE = BOARD_SRC.parents[2] / "templates" / "SLATE.md"


def template_text(source: str = "local") -> str:
    import re
    fill = {"BOARD_SOURCE": source, "PYTHON_CMD": "python3", "BOARD_PORT": "8088", "BOARD_SERVER": "auto",
            "PREFIX": "ACME", "AGENT_TOOLS": "claude-code"}
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fill.get(m.group(1), m.group(1).lower()),
                  TEMPLATE.read_text(encoding="utf-8"))


def notes_of(text: str) -> list:
    import re
    return re.findall(r"<!--.*?-->", text, re.S)


def test_the_template_has_example_plane_lines_in_its_notes() -> None:
    notes = "\n".join(notes_of(template_text()))
    assert "Plane site: https://plane.example.com" in notes and "Plane workspace: acme" in notes


def test_when_slate_md_is_the_template_then_no_plane_setting_is_read(bp: Any) -> None:
    s = bp.settings_from_text(template_text("plane"))
    assert s.get("board source") == "plane"
    assert "plane site" not in s and "plane workspace" not in s and "plane project" not in s


def test_connect_writes_the_plane_lines_outside_the_notes(bp: Any) -> None:
    before = template_text("local")
    after = bp.settings_text_with(before, {"Board source": "plane", "Plane site": "https://plane.acme.com",
                                           "Plane workspace": "team", "Plane project": "WEB"})
    assert notes_of(after) == notes_of(before)
    s = bp.settings_from_text(after)
    assert (s["board source"], s["plane site"], s["plane workspace"], s["plane project"]) == \
        ("plane", "https://plane.acme.com", "team", "WEB")
    lines = after.split("\n")
    assert lines.index("Plane site: https://plane.acme.com") == lines.index("Board source: plane") + 1


def test_a_plane_cloud_board_from_the_template_has_no_site(bp: Any) -> None:
    after = bp.settings_text_with(template_text("local"), {"Board source": "plane", "Plane workspace": "team",
                                                           "Plane project": "WEB"})
    s = bp.settings_from_text(after)
    assert "plane site" not in s
    assert bp.plane_site(s.get("plane site")) == bp.PLANE_CLOUD


def old_connect(text: str) -> str:
    """What connect in Slate 0.7.0 / 0.7.1 wrote: the real value over the example line, inside the notes."""
    out = []
    for ln in text.split("\n"):
        for key, val in (("Plane site", "https://plane.acme.com"), ("Plane workspace", "team"),
                         ("Plane project", "WEB")):
            if ln.strip().startswith(key + ":"):
                ln = f"{key}: {val}"
        out.append(ln)
    return "\n".join(out).replace("Board source: local", "Board source: plane", 1)


def test_a_slate_md_connected_by_0_7_1_still_works_and_moves_its_lines_out(bp: Any) -> None:
    old = old_connect(template_text("local"))
    s = bp.settings_from_text(old)
    assert (s["plane site"], s["plane workspace"], s["plane project"]) == ("https://plane.acme.com", "team", "WEB")
    fixed = bp.settings_text_with(old, {"Board source": "plane", "Plane workspace": "team", "Plane project": "WEB",
                                        "Plane site": "https://plane.acme.com"})
    assert "Plane site: https://plane.acme.com" not in "\n".join(notes_of(fixed))
    assert "Plane workspace: team" not in "\n".join(notes_of(fixed))
    s = bp.settings_from_text(fixed)
    assert (s["plane site"], s["plane workspace"], s["plane project"]) == ("https://plane.acme.com", "team", "WEB")
    assert fixed.count("Plane workspace: team") == 1


def test_a_setting_line_a_person_indents_in_a_list_still_counts(bp: Any) -> None:
    s = bp.settings_from_text("# Slate\n\n- Board source: plane\n  - Plane workspace: team\n")
    assert s["board source"] == "plane" and s["plane workspace"] == "team"


def test_a_setting_on_the_first_line_wins_over_one_in_the_notes(bp: Any) -> None:
    s = bp.settings_from_text("Plane workspace: team\n<!--\nPlane workspace: old\n-->\n")
    assert s["plane workspace"] == "team"
