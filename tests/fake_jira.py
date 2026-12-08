"""An in-memory fake of the parts of Jira Cloud's REST API that board.py uses (Board source: jira).

It runs in a thread on 127.0.0.1 and records every request, so tests can check what board.py sent
(and that a dry run sends no writes). It mirrors the real API's shapes closely enough for board.py's
client; the real endpoints are checked by hand against a live Jira Cloud site (TEST.md).
"""

from __future__ import annotations

import base64
import copy
import itertools
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

DEFAULT_STATUSES = [("To Do", "new"), ("In Progress", "indeterminate"), ("Done", "done")]
CATEGORY_KEY = {"TODO": "new", "IN_PROGRESS": "indeterminate", "DONE": "done"}
CATEGORY_NAME = {v: k for k, v in CATEGORY_KEY.items()}


class FakeJira:
    def __init__(self, project: str = "ACME", style: str = "next-gen", epics: bool = True) -> None:
        self.project = project
        self.project_id = "10000"
        self.style = style
        self.users: Dict[str, Dict[str, Any]] = {}      # token -> user
        self.admins: set = set()                          # Jira admins: may create statuses, and everything below
        self.project_admins: set = set()                  # Administer projects: may change project properties
        self.issues: Dict[str, Dict[str, Any]] = {}       # key -> issue
        self.project_props: Dict[str, Any] = {}
        self.statuses: Dict[str, Dict[str, Any]] = {}     # id -> {id, name, category}
        self.workflow: List[str] = []                     # status ids in the project's workflow
        self.issue_types = [{"id": "1", "name": "Story", "subtask": False}, {"id": "2", "name": "Bug", "subtask": False},
                            {"id": "3", "name": "Subtask", "subtask": True}]
        if epics:
            self.issue_types.append({"id": "4", "name": "Epic", "subtask": False})
        self.links: Dict[str, Dict[str, Any]] = {}
        self.remote_links: Dict[str, List[Dict[str, Any]]] = {}
        self.ranks: List[Tuple[str, str]] = []
        self.log: List[Tuple[str, str, Any]] = []
        self.counter = itertools.count(1)
        self.ids = itertools.count(20000)
        self.clock = itertools.count(1)
        self.fail_next: List[Tuple[str, int]] = []        # (path regex, status) to answer once
        self.raw_next: List[Tuple[str, int, bytes]] = []  # (path regex, status, raw body) to answer once
        self.page_size: Optional[int] = None              # force small search pages
        self.redirect_next: List[Tuple[str, str]] = []    # (path regex, Location) to answer once with a 302
        self.auth_seen: List[Optional[str]] = []          # the Authorization header of every request
        self.down = False
        self.denied: set = set()                          # permission names nobody has (e.g. TRANSITION_ISSUES)
        self.lag = False                                  # search shows issues as they were at the last index()
        self.snapshot: Dict[str, Dict[str, Any]] = {}     # key -> issue, as search sees it while lag is on
        self.reconciled: List[List[int]] = []             # the reconcileIssues of every search
        self.unassignable: set = set()                    # accountIds that can't be assigned issues in the project
        self.lock = threading.RLock()
        for name, cat in DEFAULT_STATUSES:
            sid = str(next(self.ids))
            self.statuses[sid] = {"id": sid, "name": name, "category": cat}
            self.workflow.append(sid)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def workflow_update_problems(self, body: Any) -> List[str]:
        """What Jira's POST /rest/api/3/workflows/update would reject (WorkflowUpdateRequest in its OpenAPI spec)."""
        bad: List[str] = []
        tops = body.get("statuses") if isinstance(body, dict) else None
        if not isinstance(tops, list):
            return ["statuses: required"]
        refs = set()
        for s in tops:
            miss = [k for k in ("name", "statusCategory", "statusReference") if not s.get(k)]
            if miss:
                bad.append(f"statuses: {', '.join(miss)} required")
            if s.get("statusCategory") not in CATEGORY_KEY:
                bad.append(f"statuses: bad statusCategory {s.get('statusCategory')!r}")
            if self.style == "next-gen" and not s.get("id") and not re.match(r"^[0-9a-f-]{36}$", str(s.get("statusReference"))):
                bad.append("statuses: a new status in a team-managed workflow needs a UUID statusReference")
            refs.add(s.get("statusReference"))
        for w in body.get("workflows") or []:
            miss = [k for k in ("id", "statuses", "transitions", "version") if k not in w]
            if miss:
                bad.append(f"workflows: {', '.join(miss)} required")
                continue
            for s in w["statuses"]:
                if "properties" not in s or "statusReference" not in s:
                    bad.append("workflows.statuses: statusReference and properties required")
                elif s["statusReference"] not in refs:
                    bad.append(f"workflows.statuses: {s['statusReference']} isn't in the request's statuses")
            for t in w["transitions"]:
                if t.get("type") not in ("INITIAL", "GLOBAL", "DIRECTED"):
                    bad.append(f"workflows.transitions: bad type {t.get('type')!r}")
                if t.get("toStatusReference") not in refs:
                    bad.append(f"workflows.transitions: {t.get('toStatusReference')} isn't in the request's statuses")
            ids = [t.get("id") for t in w["transitions"] if t.get("id")]
            if len(ids) != len(set(ids)):
                bad.append("workflows.transitions: two transitions share an id")
        return bad

    # ---- setup helpers
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def start(self) -> "FakeJira":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def add_user(self, name: str, email: str, token: str, admin: bool = False) -> Dict[str, Any]:
        u = {"accountId": f"acc-{len(self.users) + 1}", "displayName": name, "emailAddress": email}
        self.users[f"{email}:{token}"] = u
        if admin:
            self.admins.add(u["accountId"])
        return u

    def add_status(self, name: str, category: str = "indeterminate") -> str:
        sid = str(next(self.ids))
        self.statuses[sid] = {"id": sid, "name": name, "category": category}
        self.workflow.append(sid)
        return sid

    def status_named(self, name: str) -> Optional[Dict[str, Any]]:
        return next((s for s in self.statuses.values() if s["name"].lower() == name.lower()), None)

    def make_issue(self, summary: str, labels: Optional[List[str]] = None, status: str = "To Do",
                   issuetype: str = "Story", assignee: Optional[Dict[str, Any]] = None,
                   props: Optional[Dict[str, Any]] = None) -> str:
        with self.lock:
            key = f"{self.project}-{next(self.counter)}"
            st = self.status_named(status)
            self.issues[key] = {"key": key, "id": str(next(self.ids)), "fields": {
                "summary": summary, "labels": list(labels or []), "status": self.status_view(st),
                "assignee": assignee, "priority": {"name": "Medium"}, "parent": None,
                "issuetype": {"name": issuetype}, "description": None, "updated": self.tick(),
                "comment": {"comments": []}}, "properties": dict(props or {}), "changelog": []}
            return key

    def tick(self) -> str:
        return f"2026-12-07T10:{next(self.clock) % 60:02d}:00.000+0000"

    def status_view(self, st: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        st = st or self.statuses[self.workflow[0]]
        return {"id": st["id"], "name": st["name"], "statusCategory": {"key": st["category"]}}

    def move_in_jira(self, key: str, status: str, by: Dict[str, Any]) -> None:
        """A person drags the issue to another column in Jira's own UI."""
        with self.lock:
            iss = self.issues[key]
            iss["fields"]["status"] = self.status_view(self.status_named(status))
            iss["fields"]["updated"] = self.tick()
            iss["changelog"].append({"author": {"displayName": by["displayName"]}, "created": "2026-12-07T11:00:00.000+0000",
                                     "items": [{"field": "status", "toString": status}]})

    def edit_in_jira(self, key: str, **fields: Any) -> None:
        with self.lock:
            iss = self.issues[key]
            iss["fields"].update(fields)
            iss["fields"]["updated"] = self.tick()

    def comment_in_jira(self, key: str, text: str, by: Dict[str, Any]) -> None:
        with self.lock:
            iss = self.issues[key]
            iss["fields"]["comment"]["comments"].append({
                "id": str(next(self.ids)), "author": {"displayName": by["displayName"]},
                "created": "2026-12-07T12:00:00.000+0000",
                "body": {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [
                    {"type": "text", "text": text}]}]}})
            iss["fields"]["updated"] = self.tick()

    def by_label(self, label: str) -> List[Dict[str, Any]]:
        return [i for i in self.issues.values() if label in i["fields"]["labels"]]

    def ticket_issue(self, tid: str) -> Dict[str, Any]:
        found = self.by_label(f"slate-{tid}")
        assert len(found) == 1, f"{tid}: {len(found)} issues"
        return found[0]

    def writes(self) -> List[Tuple[str, str, Any]]:
        return [x for x in self.log if x[0] != "GET" and not x[1].startswith("/rest/api/3/search")]

    def index(self) -> None:
        """Search catches up: from now on (while lag is on) it shows the issues as they are now."""
        with self.lock:
            self.snapshot = copy.deepcopy(self.issues)

    def searchable(self, reconcile: List[int]) -> List[Dict[str, Any]]:
        """What search sees: everything when it doesn't lag; else the last index, except reconciled issues."""
        if not self.lag:
            return list(self.issues.values())
        out = []
        for key, iss in self.issues.items():
            if int(iss["id"]) in reconcile:
                out.append(iss)
            elif key in self.snapshot:
                out.append(self.snapshot[key])
        return out

    # ---- JQL (only the forms board.py sends)
    def jql(self, q: str, pool: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        q = re.sub(r"\s+ORDER BY.*$", "", q.strip(), flags=re.I)
        out = list(self.issues.values()) if pool is None else pool
        for clause in re.split(r"\s+AND\s+", q):
            m = re.match(r'project\s*=\s*"?([A-Z0-9_]+)"?$', clause)
            if m:
                out = [i for i in out if i["key"].startswith(m.group(1) + "-")]
                continue
            m = re.match(r'labels\s*=\s*"([^"]+)"$', clause)
            if m:
                out = [i for i in out if m.group(1) in i["fields"]["labels"]]
                continue
            m = re.match(r'labels\s+in\s+\((.*)\)$', clause)
            if m:
                want = set(re.findall(r'"([^"]+)"', m.group(1)))
                out = [i for i in out if want & set(i["fields"]["labels"])]
                continue
            m = re.match(r'key\s+in\s+\((.*)\)$', clause)
            if m:
                want = {k.strip() for k in m.group(1).split(",")}
                out = [i for i in out if i["key"] in want]
                continue
            raise ValueError(f"fake Jira can't read JQL clause: {clause}")
        return sorted(out, key=lambda i: int(i["key"].split("-")[1]))

    # ---- HTTP
    def handler(self) -> Any:
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def user(self) -> Optional[Dict[str, Any]]:
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Basic "):
                    return None
                return fake.users.get(base64.b64decode(auth[6:]).decode("utf-8"))

            def reply(self, code: int, body: Any = None) -> None:
                data = b"" if body is None else json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                if code == 429:
                    self.send_header("Retry-After", "0")
                self.end_headers()
                if data:
                    self.wfile.write(data)

            def handle_any(self, method: str) -> None:
                if fake.down:
                    self.close_connection = True
                    self.connection.close()
                    return
                parts = urlsplit(self.path)
                path, query = unquote(parts.path), parse_qs(parts.query)
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8")) if n else None
                with fake.lock:
                    fake.log.append((method, path, body))
                    fake.auth_seen.append(self.headers.get("Authorization"))
                    for i, (rx, loc) in enumerate(fake.redirect_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.redirect_next[i]
                            self.send_response(302)
                            self.send_header("Location", loc)
                            self.send_header("Content-Length", "0")
                            self.end_headers()
                            return
                    for i, (rx, code) in enumerate(fake.fail_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.fail_next[i]
                            self.reply(code, {"errorMessages": ["fake failure"]})
                            return
                    for i, (rx, code, raw) in enumerate(fake.raw_next):
                        if re.search(rx, f"{method} {path}"):
                            del fake.raw_next[i]
                            self.send_response(code)
                            self.send_header("Content-Length", str(len(raw)))
                            self.end_headers()
                            self.wfile.write(raw)
                            return
                    u = self.user()
                    if u is None:
                        self.reply(401, {"errorMessages": ["Unauthorized"]})
                        return
                    try:
                        code, out = fake.route(method, path, query, body, u)
                    except KeyError as e:
                        code, out = 404, {"errorMessages": [f"not found: {e}"]}
                    self.reply(code, out)

            def do_GET(self) -> None:
                self.handle_any("GET")

            def do_POST(self) -> None:
                self.handle_any("POST")

            def do_PUT(self) -> None:
                self.handle_any("PUT")

            def do_DELETE(self) -> None:
                self.handle_any("DELETE")

        return H

    def route(self, method: str, path: str, query: Dict[str, List[str]], body: Any,
              u: Dict[str, Any]) -> Tuple[int, Any]:
        P = self.project
        if path == "/rest/api/3/myself":
            return 200, u
        if path == f"/rest/api/3/project/{P}" and method == "GET":
            return 200, {"id": self.project_id, "key": P, "name": "Acme app", "style": self.style,
                         "issueTypes": self.issue_types}
        if path.startswith("/rest/api/3/project/") and not path.startswith(f"/rest/api/3/project/{P}"):
            raise KeyError(path)
        if path == "/rest/api/3/mypermissions":
            admin = u["accountId"] in self.admins
            padmin = admin or u["accountId"] in self.project_admins
            names = (query.get("permissions") or [""])[0].split(",")
            return 200, {"permissions": {n: {"havePermission": n not in self.denied
                                                          and (admin or (padmin and n == "ADMINISTER_PROJECTS")
                                                               or not n.startswith("ADMINISTER"))}
                                             for n in names}}
        if path == f"/rest/api/3/project/{P}/statuses":
            sts = [{"id": s, "name": self.statuses[s]["name"], "statusCategory": {"key": self.statuses[s]["category"]}}
                   for s in self.workflow]
            return 200, [{"id": t["id"], "name": t["name"], "statuses": sts} for t in self.issue_types]
        m = re.match(rf"^/rest/api/3/project/{P}/properties/(.+)$", path)
        if m:
            if method == "GET":
                if m.group(1) not in self.project_props:
                    return 404, {"errorMessages": ["no property"]}
                return 200, {"key": m.group(1), "value": self.project_props[m.group(1)]}
            if method == "PUT":
                if u["accountId"] not in self.admins | self.project_admins:  # Administer projects / Jira only
                    return 403, {"errorMessages": ["You do not have permission to set this project property."]}
                self.project_props[m.group(1)] = body
                return 200, None
        if path == "/rest/api/3/statuses" and method == "POST":
            if u["accountId"] not in self.admins:
                return 403, {"errorMessages": ["You must be a Jira admin"]}
            out = []
            for s in body["statuses"]:
                sid = str(next(self.ids))
                self.statuses[sid] = {"id": sid, "name": s["name"], "category": CATEGORY_KEY[s["statusCategory"]]}
                out.append({"id": sid, "name": s["name"]})
            return 200, out
        if path == "/rest/api/3/workflows" and method == "POST":
            return 200, {"statuses": [{"id": s, "name": self.statuses[s]["name"], "statusReference": s,
                                       "statusCategory": CATEGORY_NAME[self.statuses[s]["category"]],
                                       "scope": {"type": "GLOBAL"}} for s in self.workflow],
                         "workflows": [{"id": "wf-1", "version": {"versionNumber": 1, "id": "v1"},
                                        "name": "Software workflow", "isEditable": True,
                                        "statuses": [{"statusReference": s, "properties": {}, "deprecated": False}
                                                     for s in self.workflow],
                                        "transitions": [{"id": str(i), "name": self.statuses[s]["name"],
                                                         "toStatusReference": s, "type": "GLOBAL", "links": []}
                                                        for i, s in enumerate(self.workflow)]}]}
        if path == "/rest/api/3/workflows/update" and method == "POST":
            if u["accountId"] not in self.admins:
                return 403, {"errorMessages": ["You must be a Jira admin"]}
            bad = self.workflow_update_problems(body)
            if bad:
                return 400, {"errorMessages": bad}
            ref_to_id = {s["statusReference"]: s["id"] for s in body["statuses"]}
            for w in body["workflows"]:
                for s in w["statuses"]:
                    sid = ref_to_id[s["statusReference"]]
                    if sid not in self.workflow and sid in self.statuses:
                        self.workflow.append(sid)
            return 200, {}
        if path == "/rest/api/3/search/jql" and method == "POST":
            rec = body.get("reconcileIssues") or []
            if len(rec) > 50 or not all(isinstance(i, int) for i in rec):
                return 400, {"errorMessages": ["reconcileIssues takes at most 50 issue ids (numbers)"]}
            self.reconciled.append(list(rec))
            found = self.jql(body["jql"], self.searchable(rec))
            start = int(body.get("nextPageToken") or 0)
            page = found[start:start + int(self.page_size or body.get("maxResults") or 50)]
            want = body.get("fields") or []
            props = body.get("properties") or []
            issues = [{"key": i["key"], "id": i["id"],
                       "fields": {k: copy.deepcopy(v) for k, v in i["fields"].items() if k in want},
                       **({"properties": {k: copy.deepcopy(i["properties"][k]) for k in props if k in i["properties"]}}
                          if props else {})} for i in page]
            for iss in issues:
                if "issuelinks" in want:
                    iss["fields"]["issuelinks"] = [dict(l, outwardIssue={"key": l["outward"]}) for l in self.links.values()
                                                   if l["inward"] == iss["key"]]
            nxt = start + len(page)
            return 200, {"issues": issues, **({"nextPageToken": str(nxt)} if nxt < len(found) else {"isLast": True})}
        if path == "/rest/api/3/issue" and method == "POST":
            f = body["fields"]
            if f.get("project", {}).get("key") != P:
                return 400, {"errors": {"project": "valid project is required"}}
            types = [t["name"] for t in self.issue_types]
            if f.get("issuetype", {}).get("name") not in types:
                return 400, {"errors": {"issuetype": "invalid"}}
            key = self.make_issue(f["summary"], f.get("labels"), issuetype=f["issuetype"]["name"])
            iss = self.issues[key]
            self.apply_fields(iss, f)
            return 201, {"key": key, "id": iss["id"]}
        m = re.match(r"^/rest/api/3/issue/([A-Z0-9_]+-\d+)(/.*)?$", path)
        if m:
            key, rest = m.group(1), m.group(2) or ""
            iss = self.issues[key]
            if rest == "" and method == "PUT":
                self.apply_fields(iss, body["fields"])
                iss["fields"]["updated"] = self.tick()
                return 204, None
            if rest == "" and method == "GET":
                return 200, {"key": key, "fields": copy.deepcopy(iss["fields"])}
            if rest == "/assignee" and method == "PUT":
                acc = body.get("accountId")
                iss["fields"]["assignee"] = next((dict(x) for x in self.users.values() if x["accountId"] == acc), None)
                iss["fields"]["updated"] = self.tick()
                return 204, None
            if rest == "/transitions" and method == "GET":
                cur = iss["fields"]["status"]["id"]
                return 200, {"transitions": [{"id": s, "name": self.statuses[s]["name"],
                                              "to": {"id": s, "name": self.statuses[s]["name"]}}
                                             for s in self.workflow if s != cur]}
            if rest == "/transitions" and method == "POST":
                sid = body["transition"]["id"]
                if sid not in self.workflow:
                    return 400, {"errorMessages": ["transition not valid"]}
                iss["fields"]["status"] = self.status_view(self.statuses[sid])
                iss["fields"]["updated"] = self.tick()
                return 204, None
            if rest == "/comment" and method == "POST":
                iss["fields"]["comment"]["comments"].append({"id": str(next(self.ids)), "author": dict(u),
                                                             "created": "2026-12-07T10:00:00.000+0000",
                                                             "body": body["body"]})
                return 201, {"id": "c"}
            if rest == "/remotelink" and method == "POST":
                lst = self.remote_links.setdefault(key, [])
                lst[:] = [x for x in lst if x["globalId"] != body["globalId"]] + [body]
                return 201, {"id": 1}
            if rest == "/changelog" and method == "GET":
                return 200, {"values": iss["changelog"]}
            pm = re.match(r"^/properties/(.+)$", rest)
            if pm:
                if method == "PUT":
                    iss["properties"][pm.group(1)] = body
                    return 200, None
                if method == "GET":
                    if pm.group(1) not in iss["properties"]:
                        return 404, {"errorMessages": ["no property"]}
                    return 200, {"key": pm.group(1), "value": iss["properties"][pm.group(1)]}
        if path == "/rest/api/3/issueLink" and method == "POST":
            lid = str(next(self.ids))
            self.links[lid] = {"id": lid, "type": body["type"], "inward": body["inwardIssue"]["key"],
                               "outward": body["outwardIssue"]["key"]}
            return 201, None
        m = re.match(r"^/rest/api/3/issueLink/(\d+)$", path)
        if m and method == "DELETE":
            self.links.pop(m.group(1), None)
            return 204, None
        if path == "/rest/api/3/user/assignable/search":
            q = (query.get("query") or [""])[0].lower()
            acc = (query.get("accountId") or [""])[0]
            return 200, [x for x in self.users.values() if x["accountId"] not in self.unassignable
                         and (x["accountId"] == acc if acc else
                              q in x["displayName"].lower() or q == x["emailAddress"].lower())]
        if path == "/rest/agile/1.0/issue/rank" and method == "PUT":
            self.ranks.append((body["issues"][0], body.get("rankAfterIssue") or body.get("rankBeforeIssue")))
            return 204, None
        raise KeyError(f"{method} {path}")

    def apply_fields(self, iss: Dict[str, Any], f: Dict[str, Any]) -> None:
        for k, v in f.items():
            if k in ("project", "issuetype"):
                continue
            if k == "assignee":
                acc = (v or {}).get("accountId")
                iss["fields"]["assignee"] = next((dict(x) for x in self.users.values() if x["accountId"] == acc), None)
            else:
                iss["fields"][k] = copy.deepcopy(v)
        for k, v in (f.get("properties") or {}).items():
            iss["properties"][k] = v
