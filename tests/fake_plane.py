"""An in-memory fake of the parts of Plane's REST API (v1) that board.py uses (Board source: plane).

It runs in a thread on 127.0.0.1 and records every request, so tests can check what board.py sent
(and that a dry run sends no writes). Shapes, status codes and error bodies follow Plane's own source
(makeplane/plane, branch `preview`, apps/api/plane/api/...: views, serializers, paginator, permissions,
the API-key authentication and throttle, bgtasks/issue_activities_task.py) as read on 2026-12-19.
The real endpoints are checked by hand against a live Plane site (TEST.md).

What real Plane does that this fake copies on purpose (board.py must cope with each):

* Auth: no `X-API-Key` -> 401 {"detail": "Authentication credentials were not provided."} (Plane's
  exception handler turns DRF's NotAuthenticated into 401); an unknown key -> 403
  {"detail": "Given API token is not valid"}. Auth and permission checks run before the throttle,
  so 401/403 never count against the rate limit and never carry X-RateLimit-* headers.
* Roles (20 admin, 15 member, 5 guest; `add_user(role=...)` sets the workspace and the project role):
  states and labels: read by any project member, written by project admins only (a workspace admin
  who is a project member counts as admin); modules, work items, links: read by any member, written
  by admins and members; comments: written by any project member, guests too; project members list:
  any member. A refusal is 403 {"detail": "You do not have permission to perform this action."}.
  Deleting a work item or module: its creator or a project admin, else 403 {"error": ...}.
  A guest on a project without `guest_view_all_features` (the default) only sees work items they
  created: lists leave the others out and reading one answers 404.
* Missing trailing slash: Django's APPEND_SLASH answers 301 to the slashed path (query kept) for
  EVERY method when DEBUG is off (production; Django 5.2 CommonMiddleware). urllib turns a POST into
  a GET when it follows a 301 and refuses to follow PATCH/DELETE, so a missing slash on a write never
  works. With `debug = True` (a self-hosted dev server) POST/PUT/PATCH/DELETE get a 500 HTML page
  (Django's RuntimeError) instead. Unknown paths -> 404 {"error": "Page not found."} (Plane's
  handler404); path ids must be lowercase UUIDs (Django's <uuid:> converter) or the path is unknown.
* Pagination (plane/utils/paginator.py): cursor "per_page:page:is_prev"; default and maximum
  per_page 1000 (not 100); keys grouped_by, sub_grouped_by, total_count, next_cursor, prev_cursor,
  next_page_results, prev_page_results, count, total_pages, total_results, extra_stats, results.
  Bad per_page / cursor -> 400 {"detail": ...}. `page_size` forces smaller pages. Order: work items
  -created_at (archived, draft and deleted ones left out); states by sequence; labels, modules,
  comments, links -created_at (comments newest first); activities created_at (oldest first).
* Rate limit: Plane allows 60 requests a minute per API key and answers 429
  {"error_code": 5900, "error_message": "RATE_LIMIT_EXCEEDED"} with Retry-After (whole seconds,
  at least 1). `limit_next = N` makes the next N authorised requests answer that; Retry-After is
  `retry_after` (default "0" so tests stay fast, which real Plane never sends). Successful answers
  carry X-RateLimit-Remaining / X-RateLimit-Reset (counted on a real one-minute window per key;
  `enforce_rate_limit = True` also refuses the 61st request in a minute).
* Work items: POST answers 201; an external_id + external_source pair already used in the project
  (archived items included, deleted ones not) -> 409 {"error": "Issue with the same external id and
  external source already exists", "id": <that item>}. PATCH is partial; labels/assignees replace
  the whole set; it sets updated_at and updated_by. PATCH changing external_id to a taken pair ->
  409 with "id" of the item being patched (sic). Validation errors are DRF's: field errors
  {"name": ["This field is required."]}, {"assignees": {"0": ['Invalid pk "..." - object does not
  exist.']}} and non_field_errors such as "Assignees [UUID('...')] are not active members of this
  project" (guests are not assignable) or "Labels [UUID('...')] do not belong to this project".
  An empty description_html is refused (400 non_field_errors "Invalid HTML passed").
  Reading an archived item, or by its readable key, is 404; PATCH, comments, links and the
  external_id lookup still find it. `GET .../issues/?external_id=..&external_source=..` answers one
  object (not a page), 404 {"error": "The requested resource does not exist."} when none.
* Background work (Plane runs it in Celery after answering): every work-item activity -- create,
  PATCH, comment, link, module add/remove -- sets the item's updated_at again. So the updated_at in
  a POST/PATCH answer is older than what the next GET shows, and adding a comment or link changes
  updated_at too. Activities (field "state" with old_value/new_value = state names and
  old_identifier/new_identifier = state ids, plus name, priority, description, labels, assignees,
  parent, start_date, target_date, link, modules) are written by that background work. By default
  it runs right after each answer; with `celery_lag = True` it waits for `run_jobs()`.
  Consecutive description edits by the same person update one activity (its created_at moves).
  The activities list leaves out comment activities. There is no `actor_detail`: the actor is an
  id, or a user object with `expand=actor`.
* Modules: POST 201; same name -> 400 {"id", "code": "MODULE_NAME_ALREADY_EXISTS", "error",
  "message"}; an external pair already used -> 409. A work item CAN be in several modules: adding
  it to a second module keeps the first (Plane's "move" branch compares a str to UUIDs and never
  runs; ModuleIssue is unique per (issue, module) only). POST module-issues answers 200 with every
  module-issue row of that module; empty "issues" -> 400 {"error": "Issues are required"}.
  Modules must be enabled on the project (`module_view`, on by default here as in Plane's create
  form) or POST answers 400 non_field_errors "Modules are not enabled for this project".
* States: POST answers 200 (not 201); same name -> 409 {"error": "State with the same name already
  exists in the project", "id"}; group "triage" -> 400. New projects get Backlog (backlog,
  default), Todo (unstarted), In Progress (started), Done (completed), Cancelled (cancelled); the
  hidden Triage state is not listed (and a new state named "Triage" makes Plane answer 500).
* Links: same URL twice on one item -> 400 {"error": "URL already exists for this Issue"}; bad URL
  -> 400 {"url": ["Invalid URL format."]}; non-http(s) -> {"url": ["Invalid URL scheme."]}.
* Comments: the answer has no comment_stripped (Plane's serializer excludes it); is_member only in
  the list. comment_html goes through nh3 only.
* Timestamps: DRF ISO 8601 with microseconds and "Z" ("2026-12-19T09:00:01.007920Z"), in the
  caller's own timezone when the user set one (`add_user(utc_offset=330)` -> "+05:30"). A fake
  clock makes every timestamp strictly later than the one before. Dates are "YYYY-MM-DD".
* Users: UserLite {id, first_name, last_name, email, avatar, avatar_url, display_name}; workspace
  guests don't see other people's email (left out of the object).

description_html is cleaned like Plane (lxml.html.fromstring + tostring, then nh3.clean with Plane's
allow-lists), imitated with html.parser -- an approximation:
  * lxml: several top-level nodes (comments count) are wrapped in one <div> (or <span> when none of
    them is block-level); text before any element starts an implied <p>; whitespace before and
    after a single top-level element is dropped (lxml keeps a trailing tail; libxml2's handling of
    blank text is not imitated). Entities are decoded, then text is re-escaped with only &amp; &lt;
    &gt; (and &nbsp;), so `&quot;` in text comes back as a raw `"`.
  * nh3: comments removed; script/style removed with their content; unknown tags removed but their
    content kept; attributes outside Plane's allow-list dropped; href/src with a scheme other than
    http/https/mailto/tel dropped; <a> gets rel="noopener noreferrer"; style keeps only color,
    background-color, text-align, width, min-width; <tr> directly in <table> gets a <tbody>
    (html5ever); void tags written as <br>. <pre> and <code> (with language) are kept.
  Not imitated: html5ever/libxml2 tree repairs beyond <p> auto-closing, the leading newline in <pre>,
  attribute-value edge cases.

Not served: project create/update, cycles, intake, attachments, relations, estimates, issue types.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

ADMIN, MEMBER, GUEST = 20, 15, 5
DEFAULT_STATES = [  # plane/db/models/state.py DEFAULT_STATES (Triage left out: never listed)
    {"name": "Backlog", "color": "#60646C", "sequence": 15000.0, "group": "backlog", "default": True},
    {"name": "Todo", "color": "#60646C", "sequence": 25000.0, "group": "unstarted"},
    {"name": "In Progress", "color": "#F59E0B", "sequence": 35000.0, "group": "started"},
    {"name": "Done", "color": "#46A758", "sequence": 45000.0, "group": "completed"},
    {"name": "Cancelled", "color": "#9AA4BC", "sequence": 55000.0, "group": "cancelled"},
]
STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled", "triage")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
MODULE_STATUSES = ("backlog", "planned", "in-progress", "paused", "completed", "cancelled")
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UUID_RX = re.compile(rf"^{UUID}$")
MAX_PER_PAGE = 1000

NO_KEY = {"detail": "Authentication credentials were not provided."}
BAD_KEY = {"detail": "Given API token is not valid"}
NO_PERMISSION = {"detail": "You do not have permission to perform this action."}
NOT_EXIST = {"error": "The requested resource does not exist."}
PAGE_NOT_FOUND = {"error": "Page not found."}
RATE_LIMITED = {"error_code": 5900, "error_message": "RATE_LIMIT_EXCEEDED"}
SERVER_ERROR = {"error": "Something went wrong please try again later"}
ISSUE_READ_ONLY = {"id", "workspace", "project", "created_by", "updated_by", "updated_at", "completed_at",
                   "deleted_at", "archived_at", "sequence_id"}

# ---- HTML cleaning (lxml.html.fromstring/tostring, then nh3.clean with plane/utils/content_validator.py)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
        "track", "wbr"}
LXML_BLOCK = {"address", "blockquote", "center", "dir", "div", "dl", "fieldset", "form", "h1", "h2", "h3",
              "h4", "h5", "h6", "hr", "isindex", "menu", "noframes", "noscript", "ol", "p", "pre", "table", "ul"}
P_CLOSERS = LXML_BLOCK | {"article", "aside", "details", "dialog", "figcaption", "figure", "footer", "header",
                          "hgroup", "main", "nav", "section", "summary"}
NH3_TAGS = {"a", "abbr", "acronym", "area", "article", "aside", "b", "bdi", "bdo", "blockquote", "br", "caption",
            "center", "cite", "code", "col", "colgroup", "data", "dd", "del", "details", "dfn", "div", "dl", "dt",
            "em", "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hgroup", "hr",
            "i", "img", "ins", "kbd", "li", "map", "mark", "nav", "ol", "p", "pre", "q", "rp", "rt", "rtc",
            "ruby", "s", "samp", "small", "span", "strike", "strong", "sub", "summary", "sup", "table", "tbody",
            "td", "th", "thead", "time", "tr", "tt", "u", "ul", "var", "wbr",
            "mention-component", "label", "input", "image-component"}
NH3_DROP_WITH_CONTENT = {"script", "style"}
NH3_ATTRS: Dict[str, set] = {
    "*": {"class", "id", "title", "role", "aria-label", "aria-hidden", "style", "start", "type", "xmlns",
          "data-tight", "data-node-type", "data-type", "data-checked", "data-background-color",
          "data-text-color", "data-name", "data-id", "data-icon-name", "data-icon-color", "data-background",
          "data-emoji-unicode", "data-emoji-url", "data-logo-in-use", "data-block-type"},
    "a": {"href", "target"},
    "image-component": {"id", "width", "height", "aspectratio", "src", "alignment", "status"},
    "img": {"width", "height", "aspectratio", "alignment", "src", "alt", "title"},
    "mention-component": {"id", "entity_identifier", "entity_name"},
    "th": {"colspan", "rowspan", "colwidth", "background", "style"},
    "td": {"colspan", "rowspan", "colwidth", "background", "textcolor", "style"},
    "tr": {"background", "textcolor", "style"},
    "pre": {"language"},
    "code": {"language", "spellcheck"},
    "input": {"type", "checked"},
}
SAFE_SCHEMES = {"http", "https", "mailto", "tel"}
STYLE_PROPS = {"color", "background-color", "text-align", "width", "min-width"}

Node = Dict[str, Any]  # {"tag": str, "attrs": [(k, v)], "children": [...]} | {"tag": "#text"|"#comment", "text": str}


class InvalidHTML(Exception):
    pass


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root: Node = {"tag": "#root", "attrs": [], "children": []}
        self.stack: List[Node] = [self.root]

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag in P_CLOSERS:  # a block start closes an open <p> (HTML and libxml2 both do)
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i]["tag"] == "p":
                    del self.stack[i:]
                    break
        node: Node = {"tag": tag, "attrs": [(k, v if v is not None else "") for k, v in attrs], "children": []}
        self.stack[-1]["children"].append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        kids = self.stack[-1]["children"]
        if kids and kids[-1]["tag"] == "#text":
            kids[-1]["text"] += data
        else:
            kids.append({"tag": "#text", "text": data})

    def handle_comment(self, data: str) -> None:
        self.stack[-1]["children"].append({"tag": "#comment", "text": data})


def _parse(html: str) -> List[Node]:
    t = _Tree()
    t.feed(html)
    t.close()
    return t.root["children"]


def _has_block(nodes: List[Node]) -> bool:
    return any(n["tag"] in LXML_BLOCK or _has_block(n.get("children") or []) for n in nodes)


def _lxml_roundtrip(html: str) -> List[Node]:
    """lxml.html.fromstring(html) then tostring: one element back, wrapping several in <div>/<span>."""
    kids = _parse(html)
    if not any(k["tag"] != "#text" or k["text"].strip() for k in kids):
        raise InvalidHTML("Document is empty")
    first = next(i for i, k in enumerate(kids) if k["tag"] != "#text" or k["text"].strip())
    if kids[first]["tag"] == "#text":  # libxml2 implies a <p> for text before any element
        end = next((i for i in range(first + 1, len(kids)) if kids[i]["tag"] in P_CLOSERS), len(kids))
        kids = kids[:first] + [{"tag": "p", "attrs": [], "children": kids[first:end]}] + kids[end:]
    elems = [k for k in kids if k["tag"] != "#text"]
    loose_text = [k for k in kids if k["tag"] == "#text" and k["text"].strip()]
    if len(elems) == 1 and not loose_text:
        return elems
    return [{"tag": "div" if _has_block(kids) else "span", "attrs": [],
             "children": [k for k in kids if not (k["tag"] == "#text" and not k["text"].strip()
                                                  and (k is kids[0] or k is kids[-1]))]}]


def _clean_style(value: str) -> str:
    keep = []
    for decl in value.split(";"):
        if ":" in decl:
            prop, val = decl.split(":", 1)
            if prop.strip().lower() in STYLE_PROPS and val.strip():
                keep.append(f"{prop.strip().lower()}: {val.strip()}")
    return "; ".join(keep)


def _nh3(nodes: List[Node]) -> List[Node]:
    out: List[Node] = []
    for n in nodes:
        tag = n["tag"]
        if tag == "#text":
            out.append(dict(n))
        elif tag == "#comment" or tag in NH3_DROP_WITH_CONTENT:
            continue
        elif tag not in NH3_TAGS:
            out.extend(_nh3(n["children"]))
        else:
            allowed = NH3_ATTRS["*"] | NH3_ATTRS.get(tag, set())
            attrs = []
            for k, v in n["attrs"]:
                k = k.lower()
                if k not in allowed:
                    continue
                if k in ("href", "src"):
                    m = re.match(r"^\s*([a-zA-Z][a-zA-Z0-9+.\-]*):", v)
                    if m and m.group(1).lower() not in SAFE_SCHEMES:
                        continue
                if k == "style":
                    v = _clean_style(v)
                    if not v:
                        continue
                attrs.append((k, v))
            if tag == "a":
                attrs.append(("rel", "noopener noreferrer"))
            kids = _nh3(n["children"])
            if tag == "table" and any(k["tag"] == "tr" for k in kids):
                kids = [{"tag": "tbody", "attrs": [], "children": kids} if k["tag"] == "tr" else k for k in kids]
            out.append({"tag": tag, "attrs": attrs, "children": kids})
    return out


def _esc_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("\xa0", "&nbsp;").replace("<", "&lt;").replace(">", "&gt;")


def _esc_attr(s: str) -> str:
    return s.replace("&", "&amp;").replace("\xa0", "&nbsp;").replace('"', "&quot;")


def _serialize(nodes: List[Node]) -> str:
    parts = []
    for n in nodes:
        if n["tag"] == "#text":
            parts.append(_esc_text(n["text"]))
        elif n["tag"] == "#comment":
            parts.append(f"<!--{n['text']}-->")
        else:
            attrs = "".join(f' {k}="{_esc_attr(v)}"' for k, v in n["attrs"])
            parts.append(f"<{n['tag']}{attrs}>")
            if n["tag"] not in VOID:
                parts.append(_serialize(n["children"]) + f"</{n['tag']}>")
    return "".join(parts)


def nh3_clean(html: str) -> str:
    """What Plane's validate_html_content stores (comment_html goes through this alone)."""
    return _serialize(_nh3(_parse(html)))


def clean_description(html: str) -> str:
    """What Plane stores for a work item's description_html (raises InvalidHTML like lxml would)."""
    return _serialize(_nh3(_lxml_roundtrip(html)))


def _slugify(value: str) -> str:  # django.utils.text.slugify
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^\w\s-]", "", value.lower())
    return re.sub(r"[-\s]+", "-", value).strip("-_")


_URL_RX = re.compile(  # roughly django.core.validators.URLValidator
    r"^(?:http|https|ftp|ftps)://(?:[^\s:@/]+(?::[^\s:@/]*)?@)?"
    r"(?:localhost|\d{1,3}(?:\.\d{1,3}){3}|\[[0-9a-f:.]+\]|"
    r"(?:[a-z0-9¡-￿](?:[a-z0-9¡-￿-]{0,61}[a-z0-9¡-￿])?\.)+"
    r"(?:[a-z¡-￿-]{2,63}|xn--[a-z0-9]{1,59})\.?)(?::\d{1,5})?(?:[/?#]\S*)?\Z", re.I)


class _NotFound(Exception):
    pass


def _uuid_repr(ids: List[str]) -> str:
    return "[" + ", ".join(f"UUID('{i}')" for i in sorted(ids)) + "]"


class FakePlane:
    def __init__(self, workspace: str = "acme", identifier: str = "ACME", name: str = "Acme app",
                 module_view: bool = True, guest_view_all: bool = False) -> None:
        self.workspace = workspace
        self.lock = threading.RLock()
        self._ids = itertools.count(1)
        self._ticks = itertools.count(1)
        self._t0 = datetime(2026, 12, 19, 9, 0, 0, tzinfo=timezone.utc)
        self.workspace_id = self.new_id()
        self.users: Dict[str, Dict[str, Any]] = {}            # token -> user
        self.user_offsets: Dict[str, int] = {}                # user id -> minutes east of UTC
        self.ws_roles: Dict[str, int] = {}                    # user id -> workspace role
        self.members: Dict[Tuple[str, str], int] = {}         # (project id, user id) -> role (active only)
        self.projects: Dict[str, Dict[str, Any]] = {}
        self.states: Dict[str, Dict[str, Any]] = {}
        self.labels: Dict[str, Dict[str, Any]] = {}
        self.modules: Dict[str, Dict[str, Any]] = {}
        self.module_issues: List[Dict[str, Any]] = []
        self.issues: Dict[str, Dict[str, Any]] = {}
        self.comments: Dict[str, Dict[str, Any]] = {}
        self.links: Dict[str, Dict[str, Any]] = {}
        self.activities: Dict[str, Dict[str, Any]] = {}
        self.jobs: List[Callable[[], None]] = []              # Plane's Celery work, run after each answer
        self.celery_lag = False                               # True: jobs wait for run_jobs()
        self.log: List[Tuple[str, str, Any]] = []             # (method, path without query, JSON body)
        self.full_paths: List[str] = []                       # the path with its query, per request
        self.auth_seen: List[Optional[str]] = []              # the X-API-Key of every request
        self.fail_next: List[Tuple[str, int]] = []            # (regex on "METHOD /path", status) to answer once
        self.raw_next: List[Tuple[str, int, bytes]] = []      # (regex, status, raw HTML body) to answer once
        self.redirect_next: List[Tuple[str, str]] = []        # (regex, Location) to answer once with a 302
        self.page_size: Optional[int] = None                  # force smaller pages than per_page
        self.down = False
        self.debug = False                                    # Django DEBUG: unslashed writes -> 500 HTML
        self.limit_next = 0                                   # the next N authorised requests answer 429
        self.retry_after = 0
        self.rate_limit = 60
        self.enforce_rate_limit = False
        self._hits: Dict[str, List[float]] = {}
        self.project = self.add_project(identifier, name, module_view=module_view, guest_view_all=guest_view_all)
        self.project_id = self.project["id"]
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    # ---- setup helpers
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    @property
    def api(self) -> str:
        return f"{self.url}/api/v1"

    def start(self) -> "FakePlane":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def new_id(self) -> str:
        return f"00000000-0000-4000-8000-{next(self._ids):012x}"

    def now(self) -> datetime:
        n = next(self._ticks)  # strictly increasing, never a whole second (isoformat would drop the micros)
        return self._t0 + timedelta(seconds=n, microseconds=(n * 7919) % 999999 + 1)

    def add_project(self, identifier: str, name: Optional[str] = None, module_view: bool = True,
                    guest_view_all: bool = False) -> Dict[str, Any]:
        with self.lock:
            pid = self.new_id()
            at = self.now()
            p = {"id": pid, "identifier": identifier, "name": name or identifier, "module_view": module_view,
                 "guest_view_all_features": guest_view_all, "network": 2, "created_at": at, "updated_at": at,
                 "archived_at": None}
            self.projects[pid] = p
            for s in DEFAULT_STATES:
                self._new_state(pid, None, dict(s))
            return p

    def add_user(self, token: str, name: str, email: str, role: int = MEMBER, workspace_role: Optional[int] = None,
                 in_project: bool = True, project: Optional[str] = None, utc_offset: int = 0) -> Dict[str, Any]:
        """A person in the workspace (role 20 admin, 15 member, 5 guest) and, by default, in the project."""
        with self.lock:
            first, _, last = name.partition(" ")
            u = {"id": self.new_id(), "first_name": first, "last_name": last, "email": email, "avatar": "",
                 "avatar_url": None, "display_name": name}
            self.users[token] = u
            self.user_offsets[u["id"]] = utc_offset
            self.ws_roles[u["id"]] = workspace_role if workspace_role is not None else role
            if in_project:
                self.members[(project or self.project_id, u["id"])] = role
            return dict(u)

    def set_role(self, token: str, role: Optional[int], project: Optional[str] = None) -> None:
        """Change someone's project role; None removes them from the project (Plane deactivates them)."""
        with self.lock:
            key = (project or self.project_id, self.users[token]["id"])
            if role is None:
                self.members.pop(key, None)
            else:
                self.members[key] = role

    def user_of(self, token: str) -> Dict[str, Any]:
        return self.users[token]

    def state_named(self, name: str, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.lock:
            s = self._state_by_name(project or self.project_id, name)
            return self.state_json(s) if s else None

    def label_named(self, name: str, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.lock:
            pid = project or self.project_id
            lb = next((x for x in self.labels.values() if x["project"] == pid and x["name"] == name
                       and not x["deleted_at"]), None)
            return self.label_json(lb) if lb else None

    def module_named(self, name: str, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.lock:
            pid = project or self.project_id
            m = next((x for x in self.modules.values() if x["project"] == pid and x["name"] == name
                      and not x["deleted_at"]), None)
            return self.module_json(m, None) if m else None

    def modules_of(self, iid: str) -> List[str]:
        """Names of the modules a work item is in."""
        with self.lock:
            return [self.modules[r["module"]]["name"] for r in self.module_issues if r["issue"] == iid]

    def issue_by_external(self, ext_id: str, source: str = "slate") -> Optional[Dict[str, Any]]:
        with self.lock:
            iss = next((i for i in self.issues.values() if i["external_id"] == ext_id
                        and i["external_source"] == source and not i["deleted_at"]), None)
            return self.issue_json(iss, None) if iss else None

    def issue_by_key(self, key: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            ident, _, seq = key.rpartition("-")
            p = next((x for x in self.projects.values() if x["identifier"] == ident), None)
            iss = next((i for i in self.issues.values() if p and i["project"] == p["id"]
                        and str(i["sequence_id"]) == seq and not i["deleted_at"]), None)
            return self.issue_json(iss, None) if iss else None

    def make_issue(self, as_token: str, name: str, **fields: Any) -> Dict[str, Any]:
        """Someone creates a work item in Plane's UI (no external id). state/labels/assignees may be names/tokens."""
        with self.lock:
            body = self._friendly(dict(fields, name=name))
            code, out = self.create_issue(self.users[as_token], self.project_id, body)
            if code != 201:
                raise ValueError(f"make_issue refused: {code} {out}")
            self._after_helper()
            return self.issue_json(self.issues[out["id"]], None)

    def edit_issue(self, iid: str, as_token: str, **fields: Any) -> Dict[str, Any]:
        """Someone changes a work item in Plane's UI: validated, updated_at/updated_by and activity like PATCH."""
        with self.lock:
            try:
                code, out = self.patch_issue(self.users[as_token], self.issues[iid]["project"], iid,
                                             self._friendly(fields))
            except _NotFound:
                code, out = 404, NOT_EXIST
            if code != 200:
                raise ValueError(f"edit_issue refused: {code} {out}")
            self._after_helper()
            return self.issue_json(self.issues[iid], None)

    def move_issue(self, iid: str, as_token: str, state_name: str) -> Dict[str, Any]:
        return self.edit_issue(iid, as_token, state=state_name)

    def add_comment(self, iid: str, as_token: str, html: str) -> Dict[str, Any]:
        with self.lock:
            iss = self.issues[iid]
            try:
                code, out = self.create_comment(self.users[as_token], iss["project"], iid, {"comment_html": html})
            except _NotFound:
                code, out = 404, NOT_EXIST
            if code != 201:
                raise ValueError(f"add_comment refused: {code} {out}")
            self._after_helper()
            return out

    def archive_issue(self, iid: str) -> None:
        """Someone archives the work item in Plane (the v1 API can't: archived_at is read-only there)."""
        with self.lock:
            self.issues[iid]["archived_at"] = self.now().date().isoformat()
            self.issues[iid]["updated_at"] = self.now()

    def delete_issue(self, iid: str) -> None:
        with self.lock:
            self._soft_delete_issue(iid)

    def activities_of(self, iid: str) -> List[Dict[str, Any]]:
        with self.lock:
            return [self.activity_json(a, None) for a in self._activities(iid)]

    def comments_of(self, iid: str) -> List[Dict[str, Any]]:
        with self.lock:
            return [self.comment_json(c, None) for c in self._comments(iid)]

    def links_of(self, iid: str) -> List[Dict[str, Any]]:
        with self.lock:
            return [self.link_json(x, None) for x in self._links(iid)]

    def writes(self) -> List[Tuple[str, str, Any]]:
        return [x for x in self.log if x[0] != "GET"]

    def run_jobs(self) -> None:
        """Let Plane's background work (activities, updated_at bumps) catch up."""
        with self.lock:
            while self.jobs:
                self.jobs.pop(0)()

    def _after_helper(self) -> None:
        if not self.celery_lag:
            self.run_jobs()

    def _friendly(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Let helpers name states, labels and people instead of passing ids."""
        pid = self.project_id
        if isinstance(body.get("state"), str) and not UUID_RX.match(body["state"]):
            s = self._state_by_name(pid, body["state"])
            body["state"] = s["id"] if s else body["state"]
        if isinstance(body.get("labels"), list):
            body["labels"] = [self._label_id(pid, x) for x in body["labels"]]
        if isinstance(body.get("assignees"), list):
            body["assignees"] = [self.users[x]["id"] if x in self.users else x for x in body["assignees"]]
        return body

    def _label_id(self, pid: str, x: str) -> str:
        if UUID_RX.match(x):
            return x
        lb = next((v for v in self.labels.values() if v["project"] == pid and v["name"] == x and not v["deleted_at"]), None)
        if lb is None:
            lb = self._new_label(pid, None, {"name": x})
        return lb["id"]

    # ---- rendering (what Plane's serializers answer)
    def ts(self, dt: Optional[datetime], viewer: Optional[Dict[str, Any]]) -> Optional[str]:
        if dt is None:
            return None
        off = self.user_offsets.get(viewer["id"], 0) if viewer else 0
        s = dt.astimezone(timezone(timedelta(minutes=off))).isoformat()
        return s[:-6] + "Z" if s.endswith("+00:00") else s

    def user_lite(self, uid: Optional[str], viewer: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        u = next((x for x in self.users.values() if x["id"] == uid), None)
        if u is None:
            return None
        out = dict(u)
        if viewer and viewer["id"] != uid and self.ws_roles.get(viewer["id"], 0) <= GUEST:
            out.pop("email")  # workspace guests don't get other people's email
        return out

    def _audit(self, obj: Dict[str, Any], viewer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        return {"created_at": self.ts(obj["created_at"], viewer), "updated_at": self.ts(obj["updated_at"], viewer),
                "deleted_at": self.ts(obj.get("deleted_at"), viewer), "created_by": obj.get("created_by"),
                "updated_by": obj.get("updated_by")}

    def project_lite(self, pid: str) -> Dict[str, Any]:
        p = self.projects[pid]
        return {"id": pid, "identifier": p["identifier"], "name": p["name"], "cover_image": None, "icon_prop": None,
                "emoji": None, "description": "", "cover_image_url": None, "archived_at": None}

    def project_json(self, p: Dict[str, Any], viewer: Dict[str, Any]) -> Dict[str, Any]:
        pid = p["id"]
        return {"id": pid, "total_members": sum(1 for (q, _) in self.members if q == pid), "total_cycles": 0,
                "total_modules": sum(1 for m in self.modules.values() if m["project"] == pid and not m["deleted_at"]),
                "is_member": (pid, viewer["id"]) in self.members, "sort_order": 65535.0,
                "member_role": self.members.get((pid, viewer["id"])), "is_deployed": False, "cover_image_url": None,
                "created_at": self.ts(p["created_at"], viewer), "updated_at": self.ts(p["updated_at"], viewer),
                "deleted_at": None, "name": p["name"], "description": "", "description_text": None,
                "description_html": None, "network": p["network"], "identifier": p["identifier"], "emoji": None,
                "icon_prop": None, "module_view": p["module_view"], "cycle_view": True, "issue_views_view": True,
                "page_view": True, "intake_view": False, "is_time_tracking_enabled": False,
                "is_issue_type_enabled": False, "guest_view_all_features": p["guest_view_all_features"],
                "cover_image": None, "archive_in": 0, "close_in": 0, "logo_props": {}, "archived_at": None,
                "timezone": "UTC", "external_source": None, "external_id": None, "created_by": None,
                "updated_by": None, "workspace": self.workspace_id, "default_assignee": None, "project_lead": None,
                "cover_image_asset": None, "estimate": None, "default_state": None}

    def state_json(self, s: Dict[str, Any], viewer: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {"id": s["id"], **self._audit(s, viewer), "name": s["name"], "description": s["description"],
                "color": s["color"], "slug": s["slug"], "sequence": s["sequence"], "group": s["group"],
                "is_triage": False, "default": s["default"], "external_source": s["external_source"],
                "external_id": s["external_id"], "project": s["project"], "workspace": self.workspace_id}

    def label_json(self, lb: Dict[str, Any], viewer: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {"id": lb["id"], **self._audit(lb, viewer), "name": lb["name"], "description": lb["description"],
                "color": lb["color"], "sort_order": lb["sort_order"], "external_source": lb["external_source"],
                "external_id": lb["external_id"], "project": lb["project"], "workspace": self.workspace_id,
                "parent": None}

    def module_json(self, m: Dict[str, Any], viewer: Optional[Dict[str, Any]], counts: bool = True) -> Dict[str, Any]:
        out: Dict[str, Any] = {"id": m["id"]}
        if counts:
            groups = [self.states[self.issues[r["issue"]]["state"]]["group"] for r in self.module_issues
                      if r["module"] == m["id"] and self._live(self.issues[r["issue"]])]
            out.update({"total_issues": len(groups), "cancelled_issues": groups.count("cancelled"),
                        "completed_issues": groups.count("completed"), "started_issues": groups.count("started"),
                        "unstarted_issues": groups.count("unstarted"), "backlog_issues": groups.count("backlog")})
        out.update({**self._audit(m, viewer), "name": m["name"], "description": m["description"],
                    "description_text": None, "description_html": None, "start_date": m["start_date"],
                    "target_date": m["target_date"], "status": m["status"], "view_props": {},
                    "sort_order": m["sort_order"], "external_source": m["external_source"],
                    "external_id": m["external_id"], "archived_at": None, "logo_props": {},
                    "project": m["project"], "workspace": self.workspace_id, "lead": m["lead"],
                    "members": list(m["members"])})
        return out

    def issue_json(self, iss: Dict[str, Any], viewer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        return {"id": iss["id"], "type_id": None, **{k: v for k, v in self._audit(iss, viewer).items()
                                                      if k not in ("created_by", "updated_by")},
                "point": None, "name": iss["name"], "description_html": iss["description_html"],
                "description_binary": None, "priority": iss["priority"], "start_date": iss["start_date"],
                "target_date": iss["target_date"], "sequence_id": iss["sequence_id"], "sort_order": iss["sort_order"],
                "completed_at": self.ts(iss["completed_at"], viewer), "archived_at": iss["archived_at"],
                "is_draft": False, "external_source": iss["external_source"], "external_id": iss["external_id"],
                "created_by": iss["created_by"], "updated_by": iss["updated_by"], "project": iss["project"],
                "workspace": self.workspace_id, "parent": iss["parent"], "state": iss["state"],
                "estimate_point": None, "type": None, "assignees": list(iss["assignees"]),
                "labels": list(iss["labels"])}

    def comment_json(self, c: Dict[str, Any], viewer: Optional[Dict[str, Any]], is_member: Optional[bool] = None
                     ) -> Dict[str, Any]:
        out: Dict[str, Any] = {"id": c["id"]}
        if is_member is not None:
            out["is_member"] = is_member
        out.update({**self._audit(c, viewer), "comment_html": c["comment_html"], "attachments": [],
                    "access": c["access"], "external_source": c["external_source"], "external_id": c["external_id"],
                    "edited_at": None, "project": c["project"], "workspace": self.workspace_id, "issue": c["issue"],
                    "actor": c["actor"], "parent": None, "description": c["description"]})
        return out

    def link_json(self, x: Dict[str, Any], viewer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        return {"id": x["id"], **self._audit(x, viewer), "title": x["title"], "url": x["url"], "metadata": {},
                "project": x["project"], "workspace": self.workspace_id, "issue": x["issue"]}

    def activity_json(self, a: Dict[str, Any], viewer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        return {"id": a["id"], "created_at": self.ts(a["created_at"], viewer),
                "updated_at": self.ts(a["updated_at"], viewer), "deleted_at": None, "verb": a["verb"],
                "field": a["field"], "old_value": a["old_value"], "new_value": a["new_value"], "comment": a["comment"],
                "attachments": [], "old_identifier": a["old_identifier"], "new_identifier": a["new_identifier"],
                "epoch": a["epoch"], "project": a["project"], "workspace": self.workspace_id, "issue": a["issue"],
                "issue_comment": a["issue_comment"], "actor": a["actor"]}

    def shape(self, d: Dict[str, Any], fields: Optional[List[str]], expand: List[str],
              viewer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """BaseSerializer: `fields=` keeps only the named keys (unknown names ignored), then `expand=`."""
        if fields:
            d = {k: v for k, v in d.items() if k in fields}
        for e in expand:
            if e not in d:
                continue
            v = d[e]
            if e in ("created_by", "updated_by", "actor", "lead"):
                d[e] = self.user_lite(v, viewer) if e != "lead" else v
            elif e == "assignees":
                d[e] = [self.user_lite(x, viewer) for x in v]
            elif e == "labels" and isinstance(v, list):
                d[e] = [self.label_json(self.labels[x], viewer) for x in v]
            elif e == "state":
                s = self.states.get(v or "")
                d[e] = {k: s[k] for k in ("id", "name", "color", "group")} if s else None
            elif e == "project":
                d[e] = self.project_lite(v) if v in self.projects else None
            elif e == "workspace":
                d[e] = {"name": self.workspace, "slug": self.workspace, "id": self.workspace_id}
            elif e == "parent":
                p = self.issues.get(v or "")
                d[e] = {"id": p["id"], "sequence_id": p["sequence_id"], "project_id": p["project"]} if p else None
            elif e == "issue":
                i = self.issues.get(v or "")
                d[e] = self.issue_json(i, viewer) if i else None
        return d

    # ---- lookups
    def _live(self, iss: Dict[str, Any]) -> bool:  # Issue.issue_objects: not archived, draft or deleted
        return not iss["deleted_at"] and not iss["archived_at"]

    def _state_by_name(self, pid: str, name: str) -> Optional[Dict[str, Any]]:
        return next((s for s in self.states.values() if s["project"] == pid and s["name"] == name
                     and not s["deleted_at"]), None)

    def _project_states(self, pid: str) -> List[Dict[str, Any]]:
        return sorted((s for s in self.states.values() if s["project"] == pid and not s["deleted_at"]),
                      key=lambda s: s["sequence"])

    def _issue_any(self, pid: str, iid: str) -> Dict[str, Any]:  # Issue.objects (archived included)
        iss = self.issues.get(iid)
        if iss is None or iss["project"] != pid or iss["deleted_at"]:
            raise _NotFound(iid)
        return iss

    def _restricted(self, pid: str, user: Dict[str, Any]) -> bool:
        return self.members.get((pid, user["id"])) == GUEST and not self.projects[pid]["guest_view_all_features"]

    def _guest_check(self, pid: str, iss: Dict[str, Any], user: Dict[str, Any]) -> None:
        if iss["created_by"] != user["id"] and self._restricted(pid, user):
            raise _NotFound(iss["id"])

    def _activities(self, iid: str) -> List[Dict[str, Any]]:
        return sorted((a for a in self.activities.values() if a["issue"] == iid
                       and a["field"] not in ("comment", "vote", "reaction", "draft")), key=lambda a: a["created_at"])

    def _comments(self, iid: str) -> List[Dict[str, Any]]:
        return sorted((c for c in self.comments.values() if c["issue"] == iid and not c["deleted_at"]),
                      key=lambda c: c["created_at"], reverse=True)

    def _links(self, iid: str) -> List[Dict[str, Any]]:
        return sorted((x for x in self.links.values() if x["issue"] == iid and not x["deleted_at"]),
                      key=lambda x: x["created_at"], reverse=True)

    # ---- background work (Plane's issue_activity Celery task)
    def _touch(self, iid: str) -> None:
        iss = self.issues.get(iid)
        if iss and not iss["deleted_at"]:
            iss["updated_at"] = self.now()

    def _activity(self, iid: str, actor: Optional[str], verb: str, field: Optional[str], comment: str,
                  old: Optional[str] = None, new: Optional[str] = None, old_id: Optional[str] = None,
                  new_id: Optional[str] = None, issue_comment: Optional[str] = None,
                  created_at: Optional[datetime] = None) -> None:
        at = created_at or self.now()
        aid = self.new_id()
        self.activities[aid] = {"id": aid, "issue": iid, "project": self.issues[iid]["project"], "verb": verb,
                                "field": field, "old_value": old, "new_value": new, "comment": comment,
                                "old_identifier": old_id, "new_identifier": new_id, "actor": actor,
                                "issue_comment": issue_comment, "created_at": at, "updated_at": at,
                                "epoch": float(int(at.timestamp()))}

    def _track_update(self, iid: str, actor: str, requested: Dict[str, Any], current: Dict[str, Any]) -> None:
        """update_issue_activity: one activity per changed field that Plane tracks, in request order."""
        pid = self.issues[iid]["project"]
        for key in requested:
            new, old = requested.get(key), current.get(key)
            if key in ("name", "priority") and old != new:
                self._activity(iid, actor, "updated", key, f"updated the {key} to", old, new)
            elif key == "state":
                new = new if isinstance(new, str) and UUID_RX.match(new) else None
                old = old if isinstance(old, str) and UUID_RX.match(old) else None
                if old != new:
                    so = self.states.get(old or "")
                    sn = self.states.get(new or "")
                    so = so if so and so["project"] == pid else None
                    sn = sn if sn and sn["project"] == pid else None
                    self._activity(iid, actor, "updated", "state", "updated the state to",
                                   so["name"] if so else None, sn["name"] if sn else None,
                                   so["id"] if so else None, sn["id"] if sn else None)
            elif key == "description_html" and old != new:
                last = max((a for a in self.activities.values() if a["issue"] == iid),
                           key=lambda a: a["created_at"], default=None)
                if last is not None and last["field"] == "description" and last["actor"] == actor:
                    last["created_at"] = self.now()
                else:
                    self._activity(iid, actor, "updated", "description", "updated the description to", old, new)
            elif key in ("start_date", "target_date") and old != new:
                self._activity(iid, actor, "updated", key, f"updated the {key.replace('_', ' ')} to",
                               old if old is not None else "", new if new is not None else "")
            elif key == "parent":
                if (old is not None and not UUID_RX.match(str(old))) or (new is not None and not UUID_RX.match(str(new))):
                    continue
                if old != new:
                    po, pn = self.issues.get(old or ""), self.issues.get(new or "")
                    if new is not None and (pn is None or pn["project"] != pid):
                        continue
                    key_of = (lambda i: f"{self.projects[i['project']]['identifier']}-{i['sequence_id']}")
                    self._activity(iid, actor, "updated", "parent", "updated the parent issue to",
                                   key_of(po) if po else "", key_of(pn) if pn else "",
                                   po["id"] if po else None, pn["id"] if pn else None)
            elif key in ("labels", "assignees"):
                want = {str(x) for x in (new or [])} if isinstance(new, list) else set()
                have = {str(x) for x in (old or [])}
                for x in sorted(want - have):
                    if key == "labels":
                        lb = self.labels.get(x)
                        if lb and lb["project"] == pid:
                            self._activity(iid, actor, "updated", "labels", "added label ", "", lb["name"], None, x)
                    else:
                        u = self.user_lite(x, None)
                        if u and (self.members.get((pid, x)) or 0) >= MEMBER:
                            self._activity(iid, actor, "updated", "assignees", "added assignee ", "",
                                           u["display_name"], None, x)
                for x in sorted(have - want):
                    if key == "labels":
                        lb = self.labels.get(x)
                        if lb and lb["project"] == pid:
                            self._activity(iid, actor, "updated", "labels", "removed label ", lb["name"], "", x, None)
                    else:
                        u = self.user_lite(x, None)
                        if u:
                            self._activity(iid, actor, "updated", "assignees", "removed assignee ",
                                           u["display_name"], "", x, None)

    # ---- writes shared by the HTTP views and the helpers
    def _new_state(self, pid: str, user: Optional[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
        sid = self.new_id()
        at = self.now()
        seqs = [s["sequence"] for s in self.states.values() if s["project"] == pid and not s["deleted_at"]]
        if user is None and "sequence" in data:  # a new project's default states keep their sequences
            seq = float(data["sequence"])
        else:  # State.save(): the last sequence + 15000 (the hidden Triage state, 65000, is not counted)
            seq = (max(seqs) + 15000.0) if seqs else 65535.0
        s = {"id": sid, "project": pid, "name": data["name"], "description": data.get("description") or "",
             "color": data.get("color") or "", "slug": _slugify(data["name"]), "sequence": seq,
             "group": data.get("group") or "backlog", "default": bool(data.get("default")),
             "external_source": data.get("external_source"), "external_id": data.get("external_id"),
             "created_at": at, "updated_at": at, "deleted_at": None,
             "created_by": user["id"] if user else None, "updated_by": None}
        self.states[sid] = s
        if s["default"]:
            for o in self.states.values():
                if o["project"] == pid and o["id"] != sid:
                    o["default"] = False
        return s

    def _new_label(self, pid: str, user: Optional[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
        lid = self.new_id()
        at = self.now()
        orders = [x["sort_order"] for x in self.labels.values() if x["project"] == pid and not x["deleted_at"]]
        lb = {"id": lid, "project": pid, "name": data["name"], "description": data.get("description") or "",
              "color": data.get("color") or "", "sort_order": (max(orders) + 10000.0) if orders else 65535.0,
              "external_source": data.get("external_source"), "external_id": data.get("external_id"),
              "created_at": at, "updated_at": at, "deleted_at": None,
              "created_by": user["id"] if user else None, "updated_by": None}
        self.labels[lid] = lb
        return lb

    def _check_issue(self, pid: str, body: Any, partial: bool) -> Tuple[Optional[Dict[str, Any]], Any]:
        """IssueSerializer: field validation, then validate(). Returns (clean data, None) or (None, errors)."""
        if not isinstance(body, dict):
            return None, {"non_field_errors": [f"Invalid data. Expected a dictionary, but got {type(body).__name__}."]}
        errors: Dict[str, Any] = {}
        data: Dict[str, Any] = {}

        def pk(name: str, value: Any, pool: Dict[str, Dict[str, Any]]) -> Any:
            if not isinstance(value, str) or not UUID_RX.match(value.lower()):
                return [f"“{value}” is not a valid UUID."]
            if value.lower() not in pool or pool[value.lower()].get("deleted_at"):
                return [f'Invalid pk "{value}" - object does not exist.']
            return None

        if not partial and "name" not in body:
            errors["name"] = ["This field is required."]
        for k, v in body.items():
            if k in ISSUE_READ_ONLY:
                continue
            if k == "name":
                if v is None:
                    errors[k] = ["This field may not be null."]
                elif not isinstance(v, str) or not v.strip():
                    errors[k] = ["This field may not be blank."]
                elif len(v) > 255:
                    errors[k] = ["Ensure this field has no more than 255 characters."]
                else:
                    data[k] = v
            elif k == "description_html":
                if v is None:
                    errors[k] = ["This field may not be null."]
                elif not isinstance(v, str):
                    errors[k] = ["Not a valid string."]
                else:
                    data[k] = v
            elif k == "priority":
                if v not in PRIORITIES:
                    errors[k] = [f'"{v}" is not a valid choice.']
                else:
                    data[k] = v
            elif k in ("state", "parent"):
                if v is None:
                    data[k] = None
                else:
                    e = pk(k, v, self.states if k == "state" else self.issues)
                    if e:
                        errors[k] = e
                    else:
                        data[k] = v.lower()
            elif k in ("assignees", "labels"):
                if not isinstance(v, list):
                    errors[k] = [f'Expected a list of items but got type "{type(v).__name__}".']
                    continue
                pool = {u["id"]: u for u in self.users.values()} if k == "assignees" else self.labels
                bad = {str(i): e for i, x in enumerate(v) for e in [pk(k, x, pool)] if e}
                if bad:
                    errors[k] = bad
                else:
                    data[k] = list(dict.fromkeys(x.lower() for x in v))
            elif k in ("start_date", "target_date"):
                if v is None:
                    data[k] = None
                elif not isinstance(v, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
                    errors[k] = ["Date has wrong format. Use one of these formats instead: YYYY-MM-DD."]
                else:
                    data[k] = v
            elif k in ("external_id", "external_source"):
                if v is not None and not isinstance(v, (str, int)):
                    errors[k] = ["Not a valid string."]
                elif v is not None and len(str(v)) > 255:
                    errors[k] = ["Ensure this field has no more than 255 characters."]
                else:
                    data[k] = None if v is None else str(v)
            elif k == "sort_order":
                try:
                    data[k] = float(v)
                except (TypeError, ValueError):
                    errors[k] = ["A valid number is required."]
            elif k in ("estimate_point", "type_id") and v is not None:
                errors[k] = [f'Invalid pk "{v}" - object does not exist.']
        if errors:
            return None, errors
        # IssueSerializer.validate(), first failure wins
        if data.get("start_date") and data.get("target_date") and data["start_date"] > data["target_date"]:
            return None, {"non_field_errors": ["Start date cannot exceed target date"]}
        if data.get("description_html") is not None:
            try:
                data["description_html"] = clean_description(data["description_html"])
            except InvalidHTML:
                return None, {"non_field_errors": ["Invalid HTML passed"]}
        if data.get("assignees"):
            bad_ids = [x for x in data["assignees"] if (self.members.get((pid, x)) or 0) < MEMBER]
            if bad_ids:
                return None, {"non_field_errors": [f"Assignees {_uuid_repr(bad_ids)} are not active members of this project"]}
        if data.get("labels"):
            bad_ids = [x for x in data["labels"] if self.labels[x]["project"] != pid]
            if bad_ids:
                return None, {"non_field_errors": [f"Labels {_uuid_repr(bad_ids)} do not belong to this project"]}
        if data.get("state") and self.states[data["state"]]["project"] != pid:
            return None, {"non_field_errors": ["State is not valid please pass a valid state_id"]}
        if data.get("parent") and self.issues[data["parent"]]["project"] != pid:
            return None, {"non_field_errors": ["Parent is not valid issue_id please pass a valid issue_id"]}
        return data, None

    def create_issue(self, user: Dict[str, Any], pid: str, body: Any) -> Tuple[int, Any]:
        data, errors = self._check_issue(pid, body, partial=False)
        if errors is not None:
            return 400, errors
        assert data is not None
        if body.get("external_id") and body.get("external_source"):
            dup = next((i for i in self.issues.values() if i["project"] == pid and not i["deleted_at"]
                        and i["external_id"] == str(body["external_id"])
                        and i["external_source"] == str(body["external_source"])), None)
            if dup:
                return 409, {"error": "Issue with the same external id and external source already exists",
                             "id": dup["id"]}
        states = self._project_states(pid)
        state = data.get("state") or next((s["id"] for s in states if s["default"]), states[0]["id"] if states else None)
        same = [i["sort_order"] for i in self.issues.values() if i["project"] == pid and i["state"] == state
                and not i["deleted_at"]]
        iid = self.new_id()
        created = self.now()
        iss = {"id": iid, "name": data["name"], "description_html": data.get("description_html", "<p></p>"),
               "priority": data.get("priority", "none"), "state": state, "assignees": data.get("assignees", []),
               "labels": data.get("labels", []), "parent": data.get("parent"),
               "sequence_id": 1 + max([i["sequence_id"] for i in self.issues.values() if i["project"] == pid] or [0]),
               "project": pid, "external_id": data.get("external_id"), "external_source": data.get("external_source"),
               "created_at": created, "updated_at": self.now(), "deleted_at": None, "created_by": user["id"],
               "updated_by": None, "archived_at": None, "start_date": data.get("start_date"),
               "target_date": data.get("target_date"),
               "sort_order": data.get("sort_order", (max(same) + 10000.0) if same else 65535.0),
               "completed_at": None}
        if state and self.states[state]["group"] == "completed":
            iss["completed_at"] = self.now()
        self.issues[iid] = iss
        out = self.issue_json(iss, user)

        def job() -> None:
            self._touch(iid)
            self._activity(iid, user["id"], "created", None, "created the issue", created_at=iss["created_at"])
        self.jobs.append(job)
        return 201, out

    def patch_issue(self, user: Dict[str, Any], pid: str, iid: str, body: Any) -> Tuple[int, Any]:
        iss = self._issue_any(pid, iid)
        current = self.issue_json(iss, None)
        data, errors = self._check_issue(pid, body, partial=True)
        if errors is not None:
            return 400, errors
        assert data is not None
        ext = body.get("external_id")
        if ext and iss["external_id"] != str(ext):
            source = body.get("external_source", iss["external_source"])
            if any(i["project"] == pid and not i["deleted_at"] and i["external_id"] == str(ext)
                   and i["external_source"] == source for i in self.issues.values()):
                return 409, {"error": "Issue with the same external id and external source already exists",
                             "id": iss["id"]}
        old_state = iss["state"]
        for k, v in data.items():
            iss[k] = v
        if "state" in data and data["state"] != old_state:
            st = self.states.get(iss["state"] or "")
            iss["completed_at"] = self.now() if st and st["group"] == "completed" else None
        iss["updated_at"] = self.now()
        iss["updated_by"] = user["id"]
        out = self.issue_json(iss, user)
        requested = {k: v for k, v in body.items() if k not in ISSUE_READ_ONLY}

        def job() -> None:
            self._touch(iid)
            self._track_update(iid, user["id"], requested, current)
        self.jobs.append(job)
        return 200, out

    def _soft_delete_issue(self, iid: str) -> None:
        self.issues[iid]["deleted_at"] = self.now()
        self.module_issues = [r for r in self.module_issues if r["issue"] != iid]

    def create_comment(self, user: Dict[str, Any], pid: str, iid: str, body: Any) -> Tuple[int, Any]:
        iss = self._issue_any(pid, iid)
        self._guest_check(pid, iss, user)
        if not isinstance(body, dict):
            return 400, {"non_field_errors": [f"Invalid data. Expected a dictionary, but got {type(body).__name__}."]}
        if body.get("external_id") and body.get("external_source"):
            dup = next((c for c in self.comments.values() if c["project"] == pid and not c["deleted_at"]
                        and c["external_id"] == str(body["external_id"])
                        and c["external_source"] == str(body["external_source"])), None)
            if dup:
                return 409, {"error": "Work item comment with the same external id and external source already exists",
                             "id": dup["id"]}
        html = body.get("comment_html", "<p></p>")
        if not isinstance(html, str):
            return 400, {"comment_html": ["Not a valid string."]}
        access = body.get("access", "INTERNAL")
        if access not in ("INTERNAL", "EXTERNAL"):
            return 400, {"access": [f'"{access}" is not a valid choice.']}
        cid = self.new_id()
        at = self.now()
        c = {"id": cid, "issue": iid, "project": pid, "comment_html": nh3_clean(html) if html else html,
             "access": access, "external_source": body.get("external_source"), "external_id": body.get("external_id"),
             "actor": user["id"], "created_by": user["id"], "updated_by": None, "created_at": at,
             "updated_at": at, "deleted_at": None, "description": self.new_id()}
        self.comments[cid] = c

        def job() -> None:
            self._touch(iid)
            self._activity(iid, user["id"], "created", "comment", "created a comment", None, c["comment_html"],
                           None, cid, issue_comment=cid)
        self.jobs.append(job)
        return 201, self.comment_json(c, user)

    # ---- HTTP
    def handler(self) -> Any:
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def send(self, code: int, body: Any = None, headers: Optional[Dict[str, str]] = None,
                     ctype: str = "application/json") -> None:
                if isinstance(body, bytes):
                    data = body
                elif body is None:
                    data = b""
                else:
                    data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                self.send_response(code)
                if code != 204:
                    self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if data:
                    self.wfile.write(data)

            def handle_any(self, method: str) -> None:
                if fake.down:
                    self.close_connection = True
                    self.connection.close()
                    return
                parts = urlsplit(self.path)
                path, query = unquote(parts.path), parse_qs(parts.query, keep_blank_values=True)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                body: Any = None
                bad_json: Optional[str] = None
                if raw:
                    try:
                        body = json.loads(raw.decode("utf-8"))
                    except ValueError as e:
                        bad_json = str(e)
                key = self.headers.get("X-API-Key")
                with fake.lock:
                    fake.log.append((method, path, body))
                    fake.full_paths.append(self.path)
                    fake.auth_seen.append(key)
                    for i, (rx, loc) in enumerate(fake.redirect_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.redirect_next[i]
                            self.send(302, b"", {"Location": loc}, "text/html; charset=utf-8")
                            return
                    for i, (rx, code) in enumerate(fake.fail_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.fail_next[i]
                            self.send(code, {"error": "fake failure"})
                            return
                    for i, (rx, code, rawbody) in enumerate(fake.raw_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.raw_next[i]
                            self.send(code, rawbody, None, "text/html; charset=utf-8")
                            return
                    code, out, headers = fake.dispatch(method, path, parts.query, query, body, bad_json, key)
                    if not fake.celery_lag:
                        fake.run_jobs()
                if isinstance(out, bytes):
                    self.send(code, out, headers, "text/html; charset=utf-8")
                else:
                    self.send(code, out, headers)

            def do_GET(self) -> None:
                self.handle_any("GET")

            def do_POST(self) -> None:
                self.handle_any("POST")

            def do_PUT(self) -> None:
                self.handle_any("PUT")

            def do_PATCH(self) -> None:
                self.handle_any("PATCH")

            def do_DELETE(self) -> None:
                self.handle_any("DELETE")

        return H

    def routes(self) -> List[Tuple[str, str, Dict[str, Tuple[str, Callable[..., Tuple[int, Any]]]]]]:
        W = r"workspaces/(?P<slug>[^/]+)"
        P = rf"{W}/projects/(?P<project_id>{UUID})"
        I = rf"{P}/(?:issues|work-items)/(?P<issue_id>{UUID})"
        return [
            ("users/me/", "me", {"GET": ("auth", self.v_me)}),
            (rf"{W}/projects/", "projects", {"GET": ("ws_member", self.v_projects)}),
            (rf"{W}/projects/(?P<pk>{UUID})/", "project", {"GET": ("ws_member", self.v_project)}),
            (rf"{P}/(?:members|project-members)/", "members", {"GET": ("member_perm", self.v_members)}),
            (rf"{P}/states/", "states", {"GET": ("entity", self.v_states), "POST": ("admin", self.v_state_create)}),
            (rf"{P}/states/(?P<state_id>{UUID})/", "state",
             {"GET": ("entity", self.v_state), "PATCH": ("admin", self.v_state_patch),
              "DELETE": ("admin", self.v_state_delete)}),
            (rf"{P}/labels/", "labels", {"GET": ("member_perm", self.v_labels), "POST": ("admin", self.v_label_create)}),
            (rf"{P}/labels/(?P<pk>{UUID})/", "label",
             {"GET": ("member_perm", self.v_label), "DELETE": ("admin", self.v_label_delete)}),
            (rf"{P}/modules/", "modules", {"GET": ("entity", self.v_modules), "POST": ("entity", self.v_module_create)}),
            (rf"{P}/modules/(?P<pk>{UUID})/", "module",
             {"GET": ("entity", self.v_module), "PATCH": ("entity", self.v_module_patch),
              "DELETE": ("entity", self.v_module_delete)}),
            (rf"{P}/modules/(?P<module_id>{UUID})/module-issues/", "module_issues",
             {"GET": ("entity", self.v_module_issues), "POST": ("entity", self.v_module_issues_add)}),
            (rf"{P}/modules/(?P<module_id>{UUID})/module-issues/(?P<issue_id>{UUID})/", "module_issue",
             {"DELETE": ("entity", self.v_module_issue_delete)}),
            (rf"{P}/(?:issues|work-items)/", "issues",
             {"GET": ("entity", self.v_issues), "POST": ("entity", self.v_issue_create)}),
            (rf"{I}/", "issue", {"GET": ("entity", self.v_issue), "PATCH": ("entity", self.v_issue_patch),
                                 "DELETE": ("entity", self.v_issue_delete)}),
            (rf"{I}/links/", "links", {"GET": ("entity", self.v_links), "POST": ("entity", self.v_link_create)}),
            (rf"{I}/comments/", "comments", {"GET": ("lite", self.v_comments), "POST": ("lite", self.v_comment_create)}),
            (rf"{I}/activities/", "activities", {"GET": ("entity", self.v_activities)}),
            (rf"{W}/(?:issues|work-items)/(?P<ident>[^/]+)-(?P<seq>[^/]+)/", "issue_by_key",
             {"GET": ("entity_ident", self.v_issue_by_key)}),
        ]

    def match(self, sub: str) -> Optional[Tuple[Dict[str, Tuple[str, Callable[..., Tuple[int, Any]]]], Dict[str, str]]]:
        for rx, _, methods in self.routes():
            m = re.fullmatch(rx, sub)
            if m:
                return methods, m.groupdict()
        return None

    def allowed(self, perm: str, method: str, user: Dict[str, Any], kw: Dict[str, str]) -> bool:
        uid = user["id"]
        if perm == "auth":
            return True
        if kw.get("slug") != self.workspace:
            return False
        if perm == "ws_member":
            return uid in self.ws_roles
        if perm == "entity_ident":
            p = next((x for x in self.projects.values() if x["identifier"] == kw["ident"]), None)
            return p is not None and (p["id"], uid) in self.members
        role = self.members.get((kw.get("project_id", ""), uid))
        if perm == "lite":
            return role is not None
        if perm in ("entity", "member_perm"):
            return role is not None if method == "GET" else role in (ADMIN, MEMBER)
        if perm == "admin":
            return role == ADMIN or (role is not None and self.ws_roles.get(uid) == ADMIN)
        return False

    def dispatch(self, method: str, path: str, raw_query: str, query: Dict[str, List[str]], body: Any,
                 bad_json: Optional[str], key: Optional[str]) -> Tuple[int, Any, Dict[str, str]]:
        found = self.match(path[len("/api/v1/"):]) if path.startswith("/api/v1/") else None
        if found is None:
            if not path.endswith("/") and path.startswith("/api/v1/") and self.match(path[len("/api/v1/"):] + "/"):
                if self.debug and method in ("DELETE", "POST", "PUT", "PATCH"):
                    return 500, (b"<!DOCTYPE html><html><head><title>RuntimeError</title></head><body><h1>"
                                 b"RuntimeError at " + path.encode("utf-8") + b"</h1><p>You called this URL via "
                                 + method.encode("ascii") + b", but the URL doesn't end in a slash and you have "
                                 b"APPEND_SLASH set.</p></body></html>"), {}
                return 301, b"", {"Location": path + "/" + (f"?{raw_query}" if raw_query else "")}
            return 404, PAGE_NOT_FOUND, {}
        methods, kw = found
        if not key:
            return 401, NO_KEY, {}
        user = self.users.get(key)
        if user is None:
            return 403, BAD_KEY, {}
        if method not in methods:
            return 405, {"detail": f'Method "{method}" not allowed.'}, {}
        perm, view = methods[method]
        if not self.allowed(perm, method, user, kw):
            return 403, NO_PERMISSION, {}
        if self.limit_next > 0:
            self.limit_next -= 1
            return 429, RATE_LIMITED, {"Retry-After": str(self.retry_after)}
        nowt = time.time()
        hits = [t for t in self._hits.get(key, []) if t > nowt - 60]
        if self.enforce_rate_limit and len(hits) >= self.rate_limit:
            return 429, RATE_LIMITED, {"Retry-After": str(max(1, math.ceil(hits[0] + 60 - nowt)))}
        hits.append(nowt)
        self._hits[key] = hits
        headers = {"X-RateLimit-Remaining": str(max(0, self.rate_limit - len(hits))),
                   "X-RateLimit-Reset": str(int(nowt + 60))}
        if bad_json is not None:
            return 400, {"detail": f"JSON parse error - {bad_json}"}, headers
        if method in ("POST", "PUT", "PATCH"):
            if body is None:
                body = {}
            if not isinstance(body, (dict, list)):
                return 400, {"detail": "Request body must be a JSON object or array."}, headers
        try:
            code, out = view(user, kw, query, body)
        except _NotFound:
            code, out = 404, NOT_EXIST
        return code, out, headers

    # ---- paging and query helpers
    @staticmethod
    def q(query: Dict[str, List[str]], name: str, default: Optional[str] = None) -> Optional[str]:
        return (query.get(name) or [default])[0]

    def fields(self, query: Dict[str, List[str]]) -> Optional[List[str]]:
        f = [x for x in (self.q(query, "fields", "") or "").split(",") if x]
        return f or None

    def expand(self, query: Dict[str, List[str]]) -> List[str]:
        return [x for x in (self.q(query, "expand", "") or "").split(",") if x]

    def paginate(self, query: Dict[str, List[str]], items: List[Any], render: Callable[[Any], Any]) -> Tuple[int, Any]:
        try:
            per_page = int(self.q(query, "per_page", str(MAX_PER_PAGE)) or "")
        except ValueError:
            return 400, {"detail": "Invalid per_page parameter."}
        if per_page <= 0:
            return 400, {"detail": "Invalid per_page value. Must be greater than zero."}
        if per_page > MAX_PER_PAGE:
            return 400, {"detail": f"Invalid per_page value. Cannot exceed {MAX_PER_PAGE}."}
        bits = (self.q(query, "cursor") or f"{per_page}:0:0").split(":")
        try:
            if len(bits) != 3:
                raise ValueError
            value = float(bits[0]) if "." in bits[0] else int(bits[0])
            page = int(bits[1])
            int(bits[2])
        except ValueError:
            return 400, {"detail": "Invalid cursor parameter."}
        if not (0 <= value <= MAX_PER_PAGE) or page < 0:
            return 400, {"detail": "Invalid cursor parameter."}
        limit = min(per_page, self.page_size) if self.page_size else per_page
        chunk = items[page * limit:page * limit + limit + 1]
        total = len(items)
        return 200, {"grouped_by": None, "sub_grouped_by": None, "total_count": total,
                     "next_cursor": f"{limit}:{page + 1}:0", "prev_cursor": f"{limit}:{page - 1}:1",
                     "next_page_results": len(chunk) > limit, "prev_page_results": page > 0,
                     "count": len(chunk[:limit]), "total_pages": math.ceil(total / limit),
                     "total_results": total, "extra_stats": None, "results": [render(x) for x in chunk[:limit]]}

    # ---- views
    def v_me(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return 200, dict(user)

    def _visible_projects(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [p for p in self.projects.values() if (p["id"], user["id"]) in self.members
                or (p["network"] == 2 and self.ws_roles.get(user["id"], 0) > GUEST)]

    def v_projects(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        f, e = self.fields(query), self.expand(query)
        return self.paginate(query, self._visible_projects(user), lambda p: self.shape(self.project_json(p, user), f, e, user))

    def v_project(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        p = next((x for x in self._visible_projects(user) if x["id"] == kw["pk"]), None)
        if p is None:
            raise _NotFound(kw["pk"])
        return 200, self.project_json(p, user)

    def v_members(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        ids = [uid for (pid, uid) in self.members if pid == kw["project_id"]]
        return 200, [self.user_lite(uid, user) for uid in ids]

    def v_states(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        f, e = self.fields(query), self.expand(query)
        return self.paginate(query, self._project_states(kw["project_id"]),
                             lambda s: self.shape(self.state_json(s, user), f, e, user))

    def _state(self, kw: Dict[str, str]) -> Dict[str, Any]:
        s = self.states.get(kw["state_id"])
        if s is None or s["project"] != kw["project_id"] or s["deleted_at"]:
            raise _NotFound(kw["state_id"])
        return s

    def v_state(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return 200, self.shape(self.state_json(self._state(kw), user), self.fields(query), self.expand(query), user)

    def _state_errors(self, body: Dict[str, Any], partial: bool) -> Dict[str, Any]:
        errors: Dict[str, Any] = {}
        for k in ("name", "color"):
            if k in body:
                if body[k] is None:
                    errors[k] = ["This field may not be null."]
                elif not isinstance(body[k], str) or not body[k].strip():
                    errors[k] = ["This field may not be blank."]
            elif not partial:
                errors[k] = ["This field is required."]
        if "group" in body and body["group"] not in STATE_GROUPS:
            errors["group"] = [f'"{body["group"]}" is not a valid choice.']
        if not errors and body.get("group") == "triage":
            errors["non_field_errors"] = ["Cannot create triage state"]
        return errors

    def v_state_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        if not isinstance(body, dict):
            return 400, {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}
        errors = self._state_errors(body, partial=False)
        if errors:
            return 400, errors
        if body.get("external_id") and body.get("external_source"):
            dup = next((s for s in self.states.values() if s["project"] == pid and not s["deleted_at"]
                        and s["external_id"] == str(body["external_id"])
                        and s["external_source"] == str(body["external_source"])), None)
            if dup:
                return 409, {"error": "State with the same external id and external source already exists",
                             "id": dup["id"]}
        if body["name"] == "Triage":  # clashes with the hidden triage state; Plane's 409 handler then crashes
            return 500, SERVER_ERROR
        dup = self._state_by_name(pid, body["name"])
        if dup:
            return 409, {"error": "State with the same name already exists in the project", "id": dup["id"]}
        data = {k: body[k] for k in ("name", "color", "group", "description", "default", "external_source",
                                     "external_id") if k in body}
        s = self._new_state(pid, user, data)
        return 200, self.state_json(s, user)

    def v_state_patch(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        s = self._state(kw)
        errors = self._state_errors(body, partial=True)
        if errors:
            return 400, errors
        if "name" in body and body["name"] != s["name"] and (self._state_by_name(s["project"], body["name"])
                                                             or body["name"] == "Triage"):
            return 400, {"error": "The payload is not valid"}
        for k in ("name", "color", "group", "description", "external_source", "external_id"):
            if k in body:
                s[k] = body[k]
        if "sequence" in body:
            s["sequence"] = float(body["sequence"])
        if "name" in body:
            s["slug"] = _slugify(s["name"])
        if body.get("default"):
            for o in self.states.values():
                if o["project"] == s["project"]:
                    o["default"] = o["id"] == s["id"]
        s["updated_at"] = self.now()
        s["updated_by"] = user["id"]
        return 200, self.state_json(s, user)

    def v_state_delete(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        s = self._state(kw)
        if s["default"]:
            return 400, {"error": "Default state cannot be deleted"}
        if any(i["state"] == s["id"] and not i["deleted_at"] for i in self.issues.values()):
            return 400, {"error": "The state is not empty, only empty states can be deleted"}
        s["deleted_at"] = self.now()
        return 204, None

    def _project_labels(self, pid: str) -> List[Dict[str, Any]]:
        return sorted((x for x in self.labels.values() if x["project"] == pid and not x["deleted_at"]),
                      key=lambda x: x["created_at"], reverse=True)

    def v_labels(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        f, e = self.fields(query), self.expand(query)
        return self.paginate(query, self._project_labels(kw["project_id"]),
                             lambda x: self.shape(self.label_json(x, user), f, e, user))

    def _label(self, kw: Dict[str, str]) -> Dict[str, Any]:
        lb = self.labels.get(kw["pk"])
        if lb is None or lb["project"] != kw["project_id"] or lb["deleted_at"]:
            raise _NotFound(kw["pk"])
        return lb

    def v_label(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return 200, self.label_json(self._label(kw), user)

    def v_label_delete(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        lb = self._label(kw)
        lb["deleted_at"] = self.now()
        for i in self.issues.values():
            if lb["id"] in i["labels"]:
                i["labels"].remove(lb["id"])
        return 204, None

    def v_label_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        if not isinstance(body, dict):
            return 400, {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}
        name = body.get("name")
        if "name" not in body:
            return 400, {"name": ["This field is required."]}
        if not isinstance(name, str) or not name.strip():
            return 400, {"name": ["This field may not be blank." if name is not None else "This field may not be null."]}
        if body.get("external_id") and body.get("external_source"):
            dup = next((x for x in self.labels.values() if x["project"] == pid and not x["deleted_at"]
                        and x["external_id"] == str(body["external_id"])
                        and x["external_source"] == str(body["external_source"])), None)
            if dup:
                return 409, {"error": "Label with the same external id and external source already exists",
                             "id": dup["id"]}
        dup = next((x for x in self.labels.values() if x["project"] == pid and x["name"] == name
                    and not x["deleted_at"]), None)
        if dup:
            return 409, {"error": "Label with the same name already exists in the project", "id": dup["id"]}
        lb = self._new_label(pid, user, body)
        return 201, self.label_json(lb, user)

    def _module(self, pid: str, mid: str) -> Dict[str, Any]:
        m = self.modules.get(mid)
        if m is None or m["project"] != pid or m["deleted_at"]:
            raise _NotFound(mid)
        return m

    def v_modules(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        f, e = self.fields(query), self.expand(query)
        mods = sorted((m for m in self.modules.values() if m["project"] == kw["project_id"] and not m["deleted_at"]),
                      key=lambda m: m["created_at"], reverse=True)
        return self.paginate(query, mods, lambda m: self.shape(self.module_json(m, user), f, e, user))

    def v_module(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        m = self._module(kw["project_id"], kw["pk"])
        return 200, self.shape(self.module_json(m, user), self.fields(query), self.expand(query), user)

    def _module_errors(self, body: Any, partial: bool) -> Optional[Dict[str, Any]]:
        if not isinstance(body, dict):
            return {"non_field_errors": [f"Invalid data. Expected a dictionary, but got {type(body).__name__}."]}
        if not partial and "name" not in body:
            return {"name": ["This field is required."]}
        if "name" in body and (not isinstance(body["name"], str) or not body["name"].strip()):
            return {"name": ["This field may not be blank."]}
        if "status" in body and body["status"] not in MODULE_STATUSES:
            return {"status": [f'"{body["status"]}" is not a valid choice.']}
        for k in ("start_date", "target_date"):
            v = body.get(k)
            if v is not None and (not isinstance(v, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", v)):
                return {k: ["Date has wrong format. Use one of these formats instead: YYYY-MM-DD."]}
        if body.get("start_date") and body.get("target_date") and body["start_date"] > body["target_date"]:
            return {"non_field_errors": ["Start date cannot exceed target date"]}
        return None

    def v_module_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        errors = self._module_errors(body, partial=False)
        if errors:
            return 400, errors
        if not self.projects[pid]["module_view"]:
            return 400, {"non_field_errors": ["Modules are not enabled for this project"]}
        if body.get("external_id") and body.get("external_source"):
            dup = next((m for m in self.modules.values() if m["project"] == pid and not m["deleted_at"]
                        and m["external_id"] == str(body["external_id"])
                        and m["external_source"] == str(body["external_source"])), None)
            if dup:
                return 409, {"error": "Module with the same external id and external source already exists",
                             "id": dup["id"]}
        dup = next((m for m in self.modules.values() if m["project"] == pid and m["name"] == body["name"]
                    and not m["deleted_at"]), None)
        if dup:
            return 400, {"id": dup["id"], "code": "MODULE_NAME_ALREADY_EXISTS",
                         "error": "Module with this name already exists",
                         "message": "Module with this name already exists"}
        orders = [m["sort_order"] for m in self.modules.values() if m["project"] == pid and not m["deleted_at"]]
        mid = self.new_id()
        at = self.now()
        m = {"id": mid, "project": pid, "name": body["name"], "description": body.get("description") or "",
             "start_date": body.get("start_date"), "target_date": body.get("target_date"),
             "status": body.get("status", "planned"), "lead": body.get("lead"),
             "members": [x for x in body.get("members") or [] if (pid, x) in self.members],
             "sort_order": (min(orders) - 10000.0) if orders else 65535.0,
             "external_source": body.get("external_source"), "external_id": body.get("external_id"),
             "created_at": at, "updated_at": at, "deleted_at": None, "created_by": user["id"], "updated_by": None}
        self.modules[mid] = m
        return 201, self.module_json(m, user, counts=False)

    def v_module_patch(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        m = self._module(pid, kw["pk"])
        errors = self._module_errors(body, partial=True)
        if errors:
            return 400, errors
        ext = body.get("external_id")
        if ext and m["external_id"] != ext:
            source = body.get("external_source", m["external_source"])
            if any(o["project"] == pid and not o["deleted_at"] and o["external_id"] == ext
                   and o["external_source"] == source for o in self.modules.values()):
                return 409, {"error": "Module with the same external id and external source already exists",
                             "id": m["id"]}
        if body.get("name") and any(o["project"] == pid and o["name"] == body["name"] and o["id"] != m["id"]
                                    and not o["deleted_at"] for o in self.modules.values()):
            return 400, {"error": "Module with this name already exists"}
        for k in ("name", "description", "start_date", "target_date", "status", "lead", "external_source",
                  "external_id", "sort_order"):
            if k in body:
                m[k] = body[k]
        if "members" in body and isinstance(body["members"], list):
            m["members"] = list(body["members"])
        m["updated_at"] = self.now()
        m["updated_by"] = user["id"]
        return 200, {"id": m["id"], **{k: m[k] for k in ("name", "description", "start_date", "target_date",
                                                          "status", "lead", "external_source", "external_id",
                                                          "sort_order")}}

    def v_module_delete(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        m = self._module(pid, kw["pk"])
        if m["created_by"] != user["id"] and self.members.get((pid, user["id"])) != ADMIN:
            return 403, {"error": "Only admin or creator can delete the module"}
        gone = [r["issue"] for r in self.module_issues if r["module"] == m["id"]]
        self.module_issues = [r for r in self.module_issues if r["module"] != m["id"]]
        m["deleted_at"] = self.now()
        for iid in gone:
            self.jobs.append(lambda iid=iid: (self._touch(iid), self._activity(
                iid, user["id"], "deleted", "modules", f"removed this issue from {m['name']}", m["name"], "",
                m["id"], None)))
        return 204, None

    def _module_issue_rows(self, mid: str) -> List[Dict[str, Any]]:
        return sorted((r for r in self.module_issues if r["module"] == mid), key=lambda r: r["created_at"],
                      reverse=True)

    def v_module_issues(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        f, e = self.fields(query), self.expand(query)
        items = [self.issues[r["issue"]] for r in self.module_issues if r["module"] == kw["module_id"]]
        items = sorted((i for i in items if self._live(i) and i["project"] == pid
                        and not (self._restricted(pid, user) and i["created_by"] != user["id"])),
                       key=lambda i: i["created_at"])
        return self.paginate(query, items, lambda i: self.shape(self.issue_json(i, user), f, e, user))

    def v_module_issues_add(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        if not isinstance(body, dict):
            return 500, SERVER_ERROR
        wanted = body.get("issues", [])
        if not wanted:
            return 400, {"error": "Issues are required"}
        m = self._module(pid, kw["module_id"])
        found = [i["id"] for i in self.issues.values() if i["id"] in {str(x).lower() for x in wanted}
                 and i["project"] == pid and not i["deleted_at"]]
        for iid in found:
            if not any(r["module"] == m["id"] and r["issue"] == iid for r in self.module_issues):
                at = self.now()
                self.module_issues.append({"id": self.new_id(), "module": m["id"], "issue": iid, "project": pid,
                                           "created_at": at, "updated_at": at, "created_by": user["id"],
                                           "updated_by": user["id"]})
        for iid in found:
            self.jobs.append(lambda iid=iid: (self._touch(iid), self._touch(iid), self._activity(
                iid, user["id"], "created", "modules", f"added module {m['name']}", "", m["name"], None, m["id"])))
        rows = []
        for r in self._module_issue_rows(m["id"]):
            rows.append({"id": r["id"], "sub_issues_count": sum(1 for i in self.issues.values()
                                                                if i["parent"] == r["issue"] and self._live(i)),
                         "created_at": self.ts(r["created_at"], user), "updated_at": self.ts(r["updated_at"], user),
                         "deleted_at": None, "created_by": r["created_by"], "updated_by": r["updated_by"],
                         "project": pid, "workspace": self.workspace_id, "module": r["module"], "issue": r["issue"]})
        return 200, rows

    def v_module_issue_delete(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid, iid = kw["project_id"], kw["issue_id"]
        row = next((r for r in self.module_issues if r["module"] == kw["module_id"] and r["issue"] == iid
                    and r["project"] == pid), None)
        if row is None:
            raise _NotFound(iid)
        self.module_issues.remove(row)
        name = self.modules[row["module"]]["name"]
        self.jobs.append(lambda: (self._touch(iid), self._activity(
            iid, user["id"], "deleted", "modules", f"removed this issue from {name}", name, "", row["module"], None)))
        return 204, None

    ISSUE_ORDER = {"created_at", "updated_at", "sequence_id", "sort_order", "name", "priority", "target_date",
                   "start_date"}

    def v_issues(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        f, e = self.fields(query), self.expand(query)
        for bad in ("pql", "filters"):
            if self.q(query, bad):
                return 400, {"pql": ("PQL and structured filters are not supported on this Plane edition. Remove the "
                                     "pql/filters parameter and filter results client-side, or use a Plane edition "
                                     "that supports work item query filtering."),
                             "unsupported_parameters": [x for x in ("pql", "filters") if self.q(query, x)]}
        ext_id, ext_src = self.q(query, "external_id"), self.q(query, "external_source")
        if ext_id and ext_src:
            iss = next((i for i in self.issues.values() if i["project"] == pid and not i["deleted_at"]
                        and i["external_id"] == ext_id and i["external_source"] == ext_src), None)
            if iss is None:
                raise _NotFound(ext_id)
            self._guest_check(pid, iss, user)
            return 200, self.shape(self.issue_json(iss, user), f, e, user)
        items = [i for i in self.issues.values() if i["project"] == pid and self._live(i)
                 and not (self._restricted(pid, user) and i["created_by"] != user["id"])]
        order = self.q(query, "order_by", "-created_at") or "-created_at"
        name = order.lstrip("-")
        if name not in self.ISSUE_ORDER:
            order, name = "-created_at", "created_at"
        if name == "priority":
            items.sort(key=lambda i: PRIORITIES.index(i["priority"]), reverse=order.startswith("-"))
        else:
            present = [i for i in items if i[name] is not None]
            present.sort(key=lambda i: i[name], reverse=order.startswith("-"))
            items = present + [i for i in items if i[name] is None]  # nulls last
        return self.paginate(query, items, lambda i: self.shape(self.issue_json(i, user), f, e, user))

    def v_issue_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return self.create_issue(user, kw["project_id"], body)

    def _issue_live(self, pid: str, iid: str, user: Dict[str, Any]) -> Dict[str, Any]:
        iss = self._issue_any(pid, iid)
        if not self._live(iss):
            raise _NotFound(iid)
        self._guest_check(pid, iss, user)
        return iss

    def v_issue(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        iss = self._issue_live(kw["project_id"], kw["issue_id"], user)
        return 200, self.shape(self.issue_json(iss, user), self.fields(query), self.expand(query), user)

    def v_issue_by_key(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        if not kw["seq"].isdecimal():
            return 404, {"error": "Work item not found"}
        p = next(x for x in self.projects.values() if x["identifier"] == kw["ident"])
        iss = next((i for i in self.issues.values() if i["project"] == p["id"] and i["sequence_id"] == int(kw["seq"])
                    and self._live(i)), None)
        if iss is None:
            raise _NotFound(kw["seq"])
        self._guest_check(p["id"], iss, user)
        return 200, self.shape(self.issue_json(iss, user), self.fields(query), self.expand(query), user)

    def v_issue_patch(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return self.patch_issue(user, kw["project_id"], kw["issue_id"], body)

    def v_issue_delete(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid, iid = kw["project_id"], kw["issue_id"]
        iss = self._issue_any(pid, iid)
        if iss["created_by"] != user["id"] and self.members.get((pid, user["id"])) != ADMIN:
            return 403, {"error": "Only admin or creator can delete the work item"}
        self._soft_delete_issue(iid)
        self.jobs.append(lambda: self._activity(iid, user["id"], "deleted", "issue", "deleted the issue"))
        return 204, None

    def v_links(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        iss = self._issue_any(pid, kw["issue_id"])
        self._guest_check(pid, iss, user)
        f, e = self.fields(query), self.expand(query)
        return self.paginate(query, self._links(iss["id"]), lambda x: self.shape(self.link_json(x, user), f, e, user))

    def v_link_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        iss = self._issue_any(pid, kw["issue_id"])
        if not isinstance(body, dict):
            return 400, {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}
        url, title = body.get("url"), body.get("title")
        if "url" not in body:
            return 400, {"url": ["This field is required."]}
        if not isinstance(url, str) or not url.strip():
            return 400, {"url": ["This field may not be blank." if url is not None else "This field may not be null."]}
        if not _URL_RX.match(url):
            return 400, {"url": ["Invalid URL format."]}
        if not url.startswith(("http://", "https://")):
            return 400, {"url": ["Invalid URL scheme."]}
        if title is not None and (not isinstance(title, str) or len(title) > 255):
            return 400, {"title": ["Ensure this field has no more than 255 characters."]}
        if any(x["url"] == url for x in self._links(iss["id"])):
            return 400, {"error": "URL already exists for this Issue"}
        lid = self.new_id()
        at = self.now()
        link = {"id": lid, "issue": iss["id"], "project": pid, "url": url, "title": title, "created_at": at,
                "updated_at": at, "deleted_at": None, "created_by": user["id"], "updated_by": None}
        self.links[lid] = link
        self.jobs.append(lambda: (self._touch(iss["id"]), self._activity(
            iss["id"], user["id"], "created", "link", "created a link", None, url, None, lid)))
        return 201, self.link_json(link, user)

    def v_comments(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        iss = self._issue_any(pid, kw["issue_id"])
        self._guest_check(pid, iss, user)
        f, e = self.fields(query), self.expand(query)
        return self.paginate(query, self._comments(iss["id"]),
                             lambda c: self.shape(self.comment_json(c, user, is_member=True), f, e, user))

    def v_comment_create(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        return self.create_comment(user, kw["project_id"], kw["issue_id"], body)

    def v_activities(self, user: Dict[str, Any], kw: Dict[str, str], query: Any, body: Any) -> Tuple[int, Any]:
        pid = kw["project_id"]
        iss = self._issue_any(pid, kw["issue_id"])
        self._guest_check(pid, iss, user)
        f, e = self.fields(query), self.expand(query)
        items = self._activities(iss["id"])
        if (self.q(query, "order_by") or "").startswith("-"):
            items = list(reversed(items))
        return self.paginate(query, items, lambda a: self.shape(self.activity_json(a, user), f, e, user))
