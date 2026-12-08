# Team boards in Jira

Date: 2026-12-07 · Planned with /slate:plan · Board prefix `SLATE`

## Story

**Priya and Sam build the same app.** Today each has a copy of the Slate board in git: Sam's
agent started ACME-14 an hour ago, and Priya only finds out when she pulls, after her agent
started it too.

With this release Priya runs `/slate:init` (or `/slate:sync` → "move the board to Jira"), picks
Jira, and Slate asks for her Jira site, her login and the project. It sets up the columns in
Jira and moves the tickets there. Sam pulls; his first Slate command asks him to sign in to Jira
once, and he is on the same board. When Sam's agent starts ACME-14, Jira shows it assigned to Sam
at once, and Priya's `/slate:work` skips it. Their manager Leila never opens a terminal: she
watches the Jira board, with the same columns, and reads each ticket's story and "try it
yourself" steps in the Jira issue.

Projects that don't want Jira keep the board in the repo, exactly as today.

## Flow

```
  /slate:init  /slate:plan  /slate:work  /slate:status  /slate:review   board page clicks
        └────────────┴────────────┴─────────────┴─────────────┘                │
                                   │  (skills don't change)                    │
                                   ▼                                           ▼
                        ┌──────────────────────────────────────────────────────────┐
                        │ board.py — same commands, same rules, same error/fix text │
                        │ reads SLATE.md "Board source:", picks where the board is  │
                        └───────────────┬─────────────────────────────┬────────────┘
                                        │ Board source: local         │ Board source: jira
                                        ▼                             ▼
                              kanban/tickets.json            Jira (its REST API, with
                              (write lock, git,              YOUR token from ~/.slate/)
                               merge driver)                         │
                                                                     ▼
                                                     Jira board — live for everyone
```

Three choices, asked in /slate:init and /slate:upgrade: `Board source: local` (the default, the repo
board), `Board source: jira` (Jira is the one board; nothing writes `kanban/tickets.json`) or
`Board source: both` (the repo board and Jira kept in step both ways). Moving between them is a
deliberate step with a `--dry-run` preview and a "migrate the tickets?" question.

Technical view: `board.py` keeps every rule; only the storage changes. `read_board` /
`load_for_write` / `write_board` go behind a store: the local file store (today's code) or a
Jira store that turns the before/after board into Jira REST v3 calls (urllib, standard library
only). Each ticket's full Slate data is kept in a hidden issue property; board settings in a
project property; Jira's own fields (summary, status, assignee, priority, epic, links,
comments) are filled so people who only use Jira can read and follow the work.

## Phases

| Phase | Name | What you can demo after it |
|---|---|---|
| TEAM | Team boards | Two people in two clones work from one Jira board; each sees who is on what at once |

## Out of scope

- Jira Server / Data Center (Cloud first)
- GitHub Projects; our own hosted board; an MCP server
- Working offline in Jira mode (every command needs Jira reachable)
- More than one Jira project per board; real-time push from Jira (webhooks)
- Installing Jira automations or validators to enforce Slate's gates in Jira's own screens
  (Slate reports gates skipped in Jira instead)
- Rewriting old plan docs to the new Jira ids (old ids still resolve)

## Decisions

- 2026-12-07: Three choices, asked in /slate:init and /slate:upgrade with a migrate question:
  `Board source: local` (repo board), `Board source: jira` (Jira is the one board), `Board source: both` (repo board
  and Jira synced both ways, SLATE-002). Jira settings (`Jira site`, `Jira project`,
  `Jira match`, `Jira sync`) sit in SLATE.md next to Board server and Board port.
- 2026-12-07: Every Jira issue carries its Slate id in hidden data, as a label (`slate-<ID>`) and
  at the start of its title (`[<ID>] …`). Pairing follows `Jira match` (default: hidden data,
  key, label, title); disagreements are reported with a fix, never guessed.
- 2026-12-07: Both mode syncs on start, before a claim, every few minutes while the board server
  runs, and by hand; a ticket changed on both sides waits for /slate:sync and the user.
- 2026-12-07: The same `board.py` talks to Jira directly (its REST API, standard library only);
  no separate server and no MCP server.
- 2026-12-07: Jira Cloud first; sign-in is each person's own email + API token, kept in
  `~/.slate/` (or `SLATE_JIRA_TOKEN`), never in the repo; agents may not read it.
- 2026-12-07: Slate's columns become Jira statuses (created, or mapped onto existing ones after
  asking); phases become Epics; handoff notes become comments. Jira's transitions are global
  (any to any); Slate keeps enforcing its own path rules in every command.
- 2026-12-07 (changed while building): ticket ids stay Slate ids in every mode; a Jira key works
  anywhere an id does. Keeps docs, commits and plan docs stable when a board moves.
- 2026-12-07: The SLATE.md key is `Board source:` (the template already has a `Board:` line).
- 2026-12-07: Team members (`meta.members`: name, roles, email) and a ticket `owner` (the Jira
  assignee). A ticket created on Jira is owned by its creator unless the user names someone;
  planning suggests owners by role.
- 2026-12-07: Jira wins for the fields Jira shows; Slate's hidden data wins for the rest; changes
  made in Jira that skip a Slate gate are reported, never silently undone.
- 2026-12-07: Two stories at the user's request: SLATE-001 (choices, Jira mode, migration,
  about 10 days) and SLATE-002 (both, synced, about 6 days).
- open: the exact Jira endpoints for statuses and workflows are confirmed against a live Jira
  Cloud site before release (needs a test site and a token from the user).

## Tickets

| Id | Title | Phase | Status when saved |
|---|---|---|---|
| SLATE-001 | Teams can share one Slate board in Jira | TEAM | backlog |
| SLATE-002 | Teams can keep the Slate board and Jira in step, both ways | TEAM | backlog |
