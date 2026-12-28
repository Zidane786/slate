# Team boards in Plane (Cloud or self-hosted)

Date: 2026-12-19 · Planned with /slate:plan · Board prefix `SLATE` · Ships as Slate 0.7.0

## Story

**Priya's company runs its own Plane at `plane.acme.com`.** She runs `/slate:init` (or
`board.py plane connect`), picks Plane, gives the address, the workspace and the project, and
signs in once with a Plane personal access token typed in her own terminal. Slate creates the
missing columns as Plane states and one module per phase, and moves the tickets in as work items.

Sam pulls the repo; his first Slate command asks him to sign in to Plane once, and he is on the
same board. When Sam's agent starts ACME-014, Plane shows Sam as its assignee at once, and Priya's
`/slate:work` skips it. Their manager only opens Plane: each work item shows the story, "done when"
and "try it yourself", the PR link, and the handoff notes as comments. A comment she writes in
Plane shows up in the ticket's history in Slate.

A team on Plane Cloud does exactly the same and leaves the Plane address out.

## Flow

```
  /slate:* commands · board page clicks          (skills and rules unchanged)
                     │
                     ▼
   board.py ── SLATE.md "Board source:" ──┬── local  → kanban/tickets.json
                                          ├── jira   → Jira Cloud
                                          └── plane  → Plane Cloud (no "Plane site:" line)
                                                       or "Plane site: https://plane.acme.com"
  With Board source: plane
   repo   kanban/tickets.json   the board's shape: meta (team list, columns, rules, priorities…)
                                and phases; "tickets": [] (reviewed in PRs like code)
   Plane  one work item per ticket (shared, live)
           name "[ACME-014] title" · state = column · assignee = claim/owner · priority · labels
           description: summary · story · done when · try it yourself      ← for people
                        ▸ Slate data (kept by Slate, don't edit) block     ← the whole ticket, for Slate
           links: commits and the PR · comments: handoff notes, both ways
           modules: one per phase · sub-work-items: shown read-only inside their ticket
```

## Phases

| Phase | Name | What you can demo after it |
|---|---|---|
| TEAM | Team boards | Two clones work from one Plane project (Cloud or self-hosted); each sees who is on what at once |

## Out of scope

- Keeping a repo board and Plane in step both ways (`Board source: both` stays Jira/local, SLATE-002)
- Plane's paid-only custom properties and the v2 API
- Plane webhooks (real-time push); working offline in Plane mode
- Moving a board straight from Jira to Plane (go through local: `jira disconnect`, then `plane connect`)
- Plane dependency relations (dependencies stay in Slate's data and show in the description)

## Decisions

- 2026-12-19: Plane is a third `Board source:` (`plane`), beside local and jira, through the same
  store seam (`read_board` / `write_board` → `STORE`). Commands, rules and messages are unchanged.
- 2026-12-19: No `Plane site:` line = Plane Cloud (`https://api.plane.so`). A self-hosted Plane is
  its own address; the API path is the same (`/api/v1/`). `app.plane.so` is read as Plane Cloud.
- 2026-12-19: The v1 API with the `/issues/` paths: every Plane edition serves them (Cloud, Community
  and Commercial self-hosted, v0.23 of Oct 2024 up to v1.5). v2 is Cloud/Commercial only.
- 2026-12-19 (the user): the board's **shape** (meta and phases) stays in the repo's
  `kanban/tickets.json` with an empty ticket list; only tickets live in Plane. No settings card
  in Plane; team and column changes travel with git like code. The id counter is never stored:
  the next id is the highest id in Plane + 1, and Plane refuses a second work item with the same
  `external_id`, so two people creating at once never get the same id (one is told to run again).
- 2026-12-19 (the user): each ticket's Slate data lives in a marked block at the bottom of the
  work item's description (option a). Plane's list answer carries descriptions, so one request
  reads 100 tickets. Plane has no hidden field on free/Community editions; the block is visible
  and marked "kept by Slate, don't edit".
- 2026-12-19 (the user): comments both ways, as on Jira. Plane needs one request per work item
  for comments, so Slate reads them for a ticket when it is shown, written, or changed in Plane.
- 2026-12-19: Sign-in is each person's own Plane personal access token (Profile settings →
  Personal access tokens), typed in their own terminal, kept in `~/.slate/credentials.json`
  under `plane`, or `SLATE_PLANE_TOKEN` (sent only to Plane Cloud, this machine, or the site
  `SLATE_PLANE_SITE` names). The guard keeps agents away from both.
- 2026-12-19: Plane allows 60 requests a minute per token (the user: enough). Slate waits out a
  429 (`Retry-After`) and goes on; the board server reads Plane at most every 15 s.
- 2026-12-19: Plane has no locking. Before a write Slate checks each changed work item's
  `updated_at` against what it read (a change in between → run once more, like Jira). Each data
  block carries a revision; this machine remembers the revisions it wrote for 10 minutes and
  reports a block that went back (someone saved the description in Plane over Slate's write).
- 2026-12-19: Columns map to Plane states by name (`Plane statuses:` overrides), created when
  missing with these groups: draft/backlog → backlog, ready → unstarted, in progress/review/
  user testing/waiting for merge → started, done → completed, cancelled → cancelled.
  Priorities P0–P3 → urgent/high/medium/low (`Plane priorities:` overrides).

## Technical contract (what board.py sends; the fake in tests/fake_plane.py mirrors it)

Base `{site}/api/v1/`, header `X-API-Key: <token>`, JSON, **every path ends with `/`**.
Paginated answers: `{results, next_cursor, next_page_results, …}`; send `per_page=100` and
`cursor=` until `next_page_results` is false. Some lists (project members) answer a plain list.

| Need | Call |
|---|---|
| who am I | `GET users/me/` → `{id, display_name, first_name, last_name, email}` |
| the project | `GET workspaces/{ws}/projects/` (paginated) → match `identifier` → `id` |
| members | `GET workspaces/{ws}/projects/{p}/members/` → list of users |
| states | `GET/POST …/projects/{p}/states/` (`{name, color, group}`; same name → 409) |
| labels | `GET/POST …/projects/{p}/labels/` (`{name}`) |
| modules (phases) | `GET/POST …/modules/`, `PATCH …/modules/{m}/`, `POST …/modules/{m}/module-issues/` `{"issues":[id]}`, `DELETE …/modules/{m}/module-issues/{i}/` |
| work items | `GET …/issues/` (paginated), `POST …/issues/` (`external_source: "slate"`, `external_id: <ticket id>`; taken → 409 `{error, id}`), `GET/PATCH …/issues/{i}/` |
| by Plane key | `GET workspaces/{ws}/issues/{IDENT}-{n}/` |
| comments | `GET/POST …/issues/{i}/comments/` (`{comment_html}`) |
| links | `GET/POST …/issues/{i}/links/` (`{url, title}`; same URL twice → 400) |
| who moved it | `GET …/issues/{i}/activities/` (`field == "state"`, `new_value`, `actor_detail`) |

Errors: 401 no key; 403 `{"detail": "Given API token is not valid"}` (a bad token) or a
permission refusal; 404 `{"error": …}`; 400 field errors; 409 `{error, id}`; 429
`{"error_code": 5900, …}` + `Retry-After`; HTML from a proxy. Each becomes an `error:` + `fix:`.

Data block (end of `description_html`):

```html
<hr><p><strong>Slate data</strong> · kept by Slate, please don't edit (SLATE-014)</p>
<pre><code>slate-data:{…JSON, ASCII only, HTML-escaped…}</code></pre>
```

JSON: `{"v": 1, "rev": N, "ticket": {…as in tickets.json…}, "last": {what Slate last wrote to
Plane's own fields}, "pending"?: true, "removed"?: true, "removed_at"?, "reason"?}`.

## Tickets

| Id | Title | Phase | Status when saved |
|---|---|---|---|
| SLATE-011 | Teams can keep the Slate board in Plane, Cloud or self-hosted | TEAM | backlog |

## Local, Jira and Plane side by side

"(instead)" marks what Slate does where Plane lacks what Jira has.

| Capability | Slate board (`tickets.json` + page) | Jira | Plane (Cloud or self-hosted) |
|---|---|---|---|
| Where tickets live | `kanban/tickets.json` in git | Jira issues | Plane work items |
| Shared live, no git pull | no (after pull/push) | yes | yes |
| Slate's full ticket data | the ticket's JSON | hidden issue property | (instead) "Slate data" block at the bottom of the description, visible, marked "don't edit" |
| Board shape (team, columns, rules, priorities, phases) | `meta` in `tickets.json` | hidden project property (live) | (instead) `meta` in the repo's `tickets.json`, through git and PRs |
| Next ticket id | highest + 1 | highest + 1, label check | highest + 1; Plane refuses a duplicate id, that run goes again |
| Readable ticket for people | board page drawer | Jira description | Plane description (HTML) |
| Columns | `meta.statuses` | Jira statuses (Jira admin; per issue type workflows) | Plane states (project admin; a group per role; any move allowed) |
| Workflow rules, deps, user tests, merged-PR gate | board.py | board.py; moves in Jira that skip a gate are reported | same as Jira |
| Phases | `phases` | Epics | Modules |
| Claims / owner | branch | Jira assignee (person + branch) | Plane assignee (person + branch) |
| Team list | `meta.members` | checked against Jira assignable users | checked against Plane project members |
| Priorities | P0–P3 | Highest/High/Medium/Low | urgent/high/medium/low |
| Labels and areas | labels | Jira labels | Plane labels (made when needed) |
| Bugs | `bug` + `fixes-ID` labels | Bug issue type | (instead) `bug` label (issue types are paid-only in Plane) |
| Sub-tasks | none | Jira sub-tasks, read-only | sub-work-items, read-only |
| Handoff notes and comments | history | comments both ways | comments both ways; (instead) read when a ticket is shown, written or changed |
| Commits and PR | ticket fields | remote links | links |
| Dependencies | `depends_on` | "is blocked by" links | (instead) Slate data + the description |
| Ticket order | `rank` | Jira rank (best effort) | (instead) Slate's rank only |
| Removed tickets | `meta.removed` | `slate-removed` label + data | `slate-removed` label + data flag |
| Two people at once | write lock + git merge driver | change check, run again; claim race check | same, plus a revision check for overwritten descriptions |
| Board page | live, from the file | live, reads Jira (~4 s) | live, reads Plane (at most every 15 s) |
| Login | none | email + API token | personal access token |
| Self-hosted | n/a | no (Cloud only) | yes (`Plane site:`) |
| Bring in existing items | n/a | `jira adopt` | `plane adopt` |
| Rate limits | none | waited out | 60 a minute, waited out |
| Offline | yes | no | no |
| Commands not needed | none | init, diff, sync, merge driver, unlock | init, diff, sync |
| Health checks | `doctor` | `doctor`, `jira check` | `doctor`, `plane check` |
