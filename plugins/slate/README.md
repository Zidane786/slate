# Slate

Plan ideas into plain-language tickets on a kanban board in your repo, then build them one at
a time with tests, review, your own check and the commit/PR recorded on the ticket. You stay
in charge: the agent (Claude Code, GitHub Copilot CLI or OpenCode V2) builds one ticket per request, parks it
in **Waiting for merge**, and stops; it moves to Done only after you say the PR is merged.
The board lives in git (`kanban/tickets.json`) or, for a team working at once, in a Jira project
(`board.py jira connect`) or a Plane project, Plane Cloud or self-hosted (`board.py plane
connect`), with the same commands and rules either way. `board.py jira check` and `plane check`
say what is still missing, and teammates join with `/slate:init` (it adds them to the team list
with their Jira or Plane name and email, asking only their role).

## Install

In a terminal:

```
claude plugin marketplace add Zidane786/slate
claude plugin install slate@slate
```

Or inside Claude Code:

```
/plugin marketplace add Zidane786/slate
/plugin install slate@slate
```

Then, inside your project:

```
/slate:init
```

## Update

**Easiest — turn on auto-update once.** Inside Claude Code run:

```
/plugin
```

then open the **Marketplaces** tab → **slate** → **Enable auto-update**. Slate then updates itself
when a session starts (third-party marketplaces have auto-update off by default).

**Or update by hand.** In a terminal:

```
claude plugin marketplace update slate
claude plugin update slate@slate
```

Or inside Claude Code:

```
/plugin marketplace update slate
/plugin
```

and in `/plugin` open the **Installed** tab → **slate** → **Update now**. (Updating the
marketplace only refreshes the list of versions; the plugin update installs the new one.)

**Then** load the new version (or restart Claude Code):

```
/reload-plugins
```

and in each project run:

```
/slate:upgrade
```

What changed in each version: https://github.com/Zidane786/slate/releases

| Command | What it does |
|---|---|
| `/slate:init` | Set Slate up in this repo: `kanban/` board + `SLATE.md` (project context, workflow, Python command, board server) |
| `/slate:plan [idea]` | Brainstorm into tickets: story → flow picture → phases → cards → board preview → save as ready or draft. Also bug tickets (`fixes-<ID>`), someday ideas, notes, priorities, remove/restore, phases, custom columns and workflow rules |
| `/slate:work [ID]` | Build one ticket end to end (claimed for its branch), then stop |
| `/slate:review [ID]` | Re-run the review step on the current changes |
| `/slate:status` | Progress, who is on what, waiting for you to test, waiting for merge, drafts, health, next |
| `/slate:sync [branch]` | Sort the board out across branches and worktrees: differences, merge conflicts, repairs |
| `/slate:upgrade` | Update this project's board to the plugin's version, showing what's new first |

**Open the board:** `python3 kanban/board.py serve --ensure` (Slate commands start it for you,
never twice) prints the URL, e.g. http://localhost:8088. That board is **live**: ticks,
Pass/Fail, dragging cards, notes, Promote and Take/Release save to the board through board.py.
Opened any other way (`python3 -m http.server`, the file itself) it is **view-only**, and "Copy
as board.py commands" turns your clicks into commands. Over SSH: `ssh -L 8088:localhost:8088
you@host`.

**Columns and rules:** add, rename, relabel, reorder or remove columns (`add-status qa --after
review --like review --label "QA"`); each follows a built-in role and says whether moving into
it needs a note for the ticket's history (`--note required|optional`, `edit-status NAME note=…`). Optional workflow rules
(`set-meta workflow=strict`, `edit-status qa from=review`) stop tickets skipping steps.
**Parallel work:** `set ID in_progress` claims a ticket for your branch (others skip it); board
writes take turns through a write lock; `/slate:sync`, `board.py diff` / `sync --from` /
`copy-to` and the git merge driver (`install-merge-driver`) keep copies of the board in step.
**Health:** `board.py doctor` lists setup problems (→ `/slate:upgrade`) and board problems
(→ `/slate:sync`). **Hand edits** are blocked; the rare exception is `board.py unlock`, approved
on Claude Code's own permission card (Manual / Accept edits / Auto mode) or by typing a code in
your own terminal (Plan / Bypass / Don't-ask mode). One unlock = one edit.

Every board command for agents: [reference/commands.md](reference/commands.md). Works on macOS,
Linux and Windows (`python3`, `python` or `py -3`).

**GitHub Copilot CLI:** the same plugin works there (skills, hooks and board):
`copilot plugin marketplace add Zidane786/slate`, then `copilot plugin install slate@slate`.
The commands are the same (`/slate:plan`, `/slate:work`, …); the unlock card shows in every mode,
even Autopilot with Allow all.

**OpenCode V2:** no Claude Code, Copilot or npm is needed. Clone or download a Slate release and
run `python3 scripts/assemble_opencode.py --root <download>/plugins/slate --global` once (or
`--project <dir>` for one project). It writes the plugin to `~/.config/opencode/plugins/slate/`
(or `$XDG_CONFIG_HOME/opencode/plugins/slate/`) and the stubs to `~/.config/opencode/commands/`.
Restart OpenCode, then run `/slate-init` in your project (or `/slate-init` inside OpenCode). It
copies a local plugin into `.opencode/plugins/slate/` and command stubs into `.opencode/commands/`;
commit that folder so teammates get the guard. Use `/slate-upgrade` to refresh it, then restart
OpenCode again — a stale background service hides plugin changes. Commands have no colon
(`/slate-plan`, `/slate-work`, …) and the status line shows the next ticket. The agent cannot
approve its own unlock here: run `board.py unlock` in your own terminal and type the code it shows.
OpenCode V1 is not supported yet.

`/slate:init` asks which AI tools the team uses and sets up OpenCode's files only when OpenCode is
one of them (SLATE.md `Agent tools:`). Started without it? Add `opencode` to that line and run
`/slate:upgrade`.

## Where the board lives: local, Jira or Plane

`SLATE.md`'s `Board source:` line says where the tickets are: `local` (`kanban/tickets.json` in
git), `jira` (a Jira Cloud project) or `plane` (a Plane project, on Plane Cloud or your own
Plane). `/slate:init` asks; `board.py jira connect` or `plane connect` moves a board, and
`disconnect` brings it back. "(instead)" marks what Slate does where Plane lacks what Jira has.

| Capability | Slate board (`tickets.json` + page) | Jira | Plane (Cloud or self-hosted) |
|---|---|---|---|
| Where tickets live | `kanban/tickets.json` in git | Jira issues | Plane work items |
| Shared live, no git pull | no (after pull/push) | yes | yes |
| Slate's full ticket data | the ticket's JSON | hidden issue property | (instead) "Slate data" block at the bottom of the description, visible, marked "don't edit" |
| Board shape (team, columns, rules, priorities, phases) | `meta` in `tickets.json` | hidden project property (live) | (instead) `meta` in the repo's `tickets.json`, through git and PRs |
| Next ticket id | highest + 1 | highest + 1, label check | highest + 1; Plane refuses a duplicate id, that run goes again |
| Readable ticket for people | board page drawer | Jira description | Plane description |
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

Each person signs in to Jira or Plane once, in their own terminal (`jira login`, `plane login`);
the login stays in `~/.slate/credentials.json` on their machine, and the plugin stops agents from
reading it. Not yet: keeping a repo board and Plane in step both ways (`Board source: both` is
local + Jira), and moving a board straight from Jira to Plane (go through local).

Full docs, design and source: https://github.com/Zidane786/slate · Changes: [CHANGELOG.md](CHANGELOG.md)
