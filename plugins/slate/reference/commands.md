# Slate board commands — reference for agents

Every command is run from the repo root as `<python> kanban/board.py <command> …`, where
`<python>` is the command in `SLATE.md` ("Python: `…`": `python3`, `python` or `py -3`),
`python3` when it says nothing. Below it is written `python3`. Skills link here instead of
repeating the list.

Rules that hold for every command:

- `kanban/tickets.json` changes **only** through these commands. Never edit it by hand, never
  write it with a script; a hook blocks that. Don't read it directly either: use `show --json`,
  `export --json`, `list --json`, `status --json` (they add labels, claims and derived state).
- Every write validates the whole board and writes atomically; if anything is wrong nothing is
  written. A refusal prints `error: <ID> <field>: …` followed by `fix: <command>` (run it, or
  adapt it) or `ask the user: …` (stop and ask, never guess the answer).
- **Speak in roles, not names.** Every status has a role (`draft backlog ready in_progress
  review user_testing merge_ready done cancelled`); a project may rename statuses or add its own
  ("qa" with the review role, "wontfix" with the cancelled role). Before moving tickets, run `export --json --statuses` once and use
  the status **name** whose role you mean. Show the user the **label** (column title).
- Exit codes: `0` ok, `1` refused / validation errors / problems found (`doctor`) / merge
  conflicts (`merge-driver`), `2` wrong usage.
- A warning that this is not the board of record (secondary worktree, `SLATE_BOARD_OF_RECORD`
  elsewhere, default branch has newer tickets) means **stop and ask the user** before writing
  more (see `/slate:sync`).
- Writes take turns through `kanban/.slate-write.lock` (up to ~10 s). "board is busy" → wait a
  few seconds and retry; `unlock-write` only when the error says the lock is stale.
- `<cmd> --help` is the final word on flags. A command marked **(pending)** is specified but not
  in `board.py --help` yet. A project whose board is older than the plugin may lack newer
  commands (`serve`, `flow`, `workflow`): check `--help`, use the fallback the entry gives, and
  offer `/slate:upgrade`.
- **Claude Code, GitHub Copilot CLI or OpenCode V2?** The skills and board commands are the same in
  all three. Where a step differs (plugin update commands, reload, how the unlock is approved), the
  step names the host; follow the one for the tool you are running in. If unsure: `COPILOT_CLI=1`
  means Copilot CLI, `OPENCODE=1` means OpenCode, otherwise it is Claude Code. In OpenCode the
  skills are named `slate-init`, `slate-plan`, … and the command stubs are `/slate-init`,
  `/slate-plan`, … (no colon); the rest of this reference still applies unchanged. After an
  upgrade restart OpenCode (or its background service): a stale service hides plugin changes.
- **Where the board lives.** `SLATE.md`'s `Board source:` line says it: `local` (or no line) is
  `kanban/tickets.json` in git; `jira` is a Jira project (see **Jira boards** below); `plane` is a
  Plane project, Plane Cloud or self-hosted (see **Plane boards** below); `both` is local and Jira.
  Every command, rule and message is the same either way; only the storage changes. On a Jira board
  there is no `tickets.json`, `init`/`diff`/`sync`/`merge-driver`/`unlock`/`lock` say they aren't
  needed, a Jira key (`ACME-123`) works wherever a ticket id does, and changes people make in Jira
  show up in `status` and `doctor` ("From Jira"). On a Plane board `kanban/tickets.json` keeps only
  the board's shape (team list, columns, rules, priorities, phases; no tickets) and goes through git
  like code; `init`/`diff`/`sync` say they aren't needed, the merge driver and `unlock` still work
  for the shape file, a Plane work item id (`ACME-12`) works wherever a ticket id does, and changes
  people make in Plane show up in `status` and `doctor` ("From Plane").

## Read (never changes anything)

#### `next`
What to work on: open tickets to resume (in_progress / review / user_testing roles) first, then
"Waiting for merge" (a question for the user, not work to resume), then the lowest-rank ready
ticket. Tickets claimed by someone else are shown as "on: <name>" and never offered; tickets in
a finished state (flag `terminal`: done, cancelled and states like them) never are either.
Flags: `--brief` (one line, used by the session hook), `--json`, `--against PLUGIN_ROOT`,
`--as NAME` (who you are for claims; default the git branch; on a Jira or Plane board "Your Name (branch)"),
`--mine` (only tickets owned by you or by nobody; "you" is your name and the team member matched
to you by email, then name: see "Who `me` is").
Use it when: picking or resuming work, or starting a session. On a shared (Jira or Plane) board, `--mine`.

#### `list`
Next N ready tickets in build order; unscheduled phases and others' claims are skipped.
Flags: `[N]`, `--json`, `--as NAME`, filters `--phase --status --label --area` (comma lists).
Use it when: showing the user what comes after the next ticket.

#### `show`
One ticket in full, plain text: fields, `[x]` ticks with evidence, user-test results, commits,
PR, claim, history. On a Jira board it ends with the issue's Jira sub-tasks (key, title, status,
assignee) under "Jira sub-tasks (read only …)": they are managed in Jira, and Slate never changes
or stores them (no sub-tasks, no extra lines). On a Plane board it reads the ticket's Plane
comments first (so they are in its history) and ends with the work item's sub-work-items under
"Plane sub-work-items (read only …)", the same way. Flags: `ID`, `--json` (the ticket as Slate
keeps it, without sub-tasks or sub-work-items).
Use it when: reading a ticket before working, reviewing or answering about it.

#### `status`
Progress per phase, counts per status (with labels and the workflow mode), claims, tickets
waiting for the user and for merge, drafts, unscheduled count, archived count. Cancelled tickets
(and any state with `progress=excluded`) are left out of a phase's total and shown after it:
`P1 Name   3/15 done · 2 in flight · 1 cancelled`. `--json` phases carry `total` (without the
excluded ones), `done`, `in_flight`, `cancelled`, `excluded` and `excluded_by` `{status: count}`.
Flags: `--json`, filters `--phase --status --label --area`.
Use it when: the user asks "where are we", or for `/slate:status`.

#### `export`
Full tickets as JSON, filtered; drafts left out unless `--drafts`; `status_label` added when
labels are set. `--removed` lists archived tickets instead; `--statuses` prints the status
setup instead: `{workflow, statuses: [{name, role, label, from, note, deps, flags}]}` (`flags`:
the effective behaviour flags, see `edit-status`).
Flags: `--json`, `--drafts`, `--removed`, `--statuses`, `--phase --status --label --area`.
Use it when: you need many tickets' details at once (instead of reading tickets.json), or the
status names for each role (`--statuses`).

#### `check`
Validate the whole board; exit 1 on errors. Every error line comes with a `fix:` line.
Flags: `--json`, `--quiet-optional` (hide missing visual/technical warnings; also
`meta.check_quiet_optional`).
Use it when: before and after a batch of writes, at step 0 of a skill, and after any merge.

#### `version`
Board, schema and tickets.json versions; with `--against` compares with the plugin
(`same` / `behind` / `ahead`).
Flags: `--against PLUGIN_ROOT`, `--json`.
Use it when: step 0 of every skill.

#### `flow`
Reads every ticket's handoff history and prints the status transitions actually used, with
counts (`review → user_testing 31`, `in_progress → done 2`). Flags: `--json` (also
`suggested_from`: a rule set built from what was seen).
Use it when: recommending workflow rules from how the team really works (`/slate:upgrade`, or
`/slate:plan` when asked). Turn it into a plain recommendation; apply rules only on a yes.

#### `workflow`
`workflow --markdown` prints the `## Workflow` section for `SLATE.md` from the board: each
state (name, column title, role, allowed "from" states, whether a move into it needs a note
for the ticket's history, its dependency rule and how it behaves — its flags in words), the
workflow mode, and the project
settings board.py knows. Flags: `--markdown`.
Use it when: after `/slate:init`, `/slate:upgrade`, or any change to states, rules or phases —
regenerate SLATE.md's `## Workflow` section from it (with the user's OK), never hand-write it.
On an older board without it, write the section by hand from `export --json --statuses`.

## Board page server

#### `serve`
Serves the `kanban/` folder **plus** a small JSON API, so clicks on the board page become real
board changes through the same code paths as the CLI (checks, gates, path rules, write lock;
refusals come back with their fix text; history notes carry `via: "board page"`). Binds
127.0.0.1; a per-run token is required on writes. Writes `kanban/.slate-serve.json`
{pid, host, port, url, storage, …} while running (`storage`: `local`, `jira:SITE/PROJECT` or
`plane:SITE/WORKSPACE/PROJECT`, also
in `/api/info`) and logs background runs to `kanban/.slate-serve.log`.
Flags:
- `--port N` (default 8088, or `Board port:` in SLATE.md); a taken port → the next free one,
  unless `--strict-port` (then it refuses, naming the port). Every message prints the real URL.
  A port is taken only while something listens on it: connections closed a moment ago (a server
  just stopped) don't move the page to the next port.
- `--host HOST` (default `127.0.0.1`; anything else warns loudly — the page can change tickets).
- `--open` open the page in a browser.
- `--ensure` reuse a running Slate server for this board (print its URL, exit 0) or start one
  in the background; cleans up a stale runtime file. If the port answers but isn't Slate (e.g.
  `python3 -m http.server`), it says the board is view-only there and gives the live URL. A
  running server that shows the board from its old place (started before `jira connect` /
  `jira disconnect` / `plane connect` / `plane disconnect`, or from an older Slate that doesn't
  say) is restarted on the same port, and
  so is one that runs an older Slate than this board (after an upgrade).
  On Windows the background server runs with a hidden console, so neither it nor the `git` it runs
  flashes a window.
- `--status` report only (read-only). `--stop` stop the recorded server and remove its file.
  (`--ensure`, `--status` and `--stop` exclude each other.)
- `--idle-exit HOURS` (default 8; 0 = never) stop by itself after that long without a request.
- API claims: every write (`/api/set`, `/api/cancel`, `/api/uncancel`, `/api/usertest`,
  `/api/check-item`, `/api/uncheck-item`, `/api/note`, `/api/promote`, `/api/claim`,
  `/api/release`) takes an optional `"as": "NAME"` in
  its JSON body, and `GET /api/allowed?id=ID&as=NAME` the same as a query parameter (default: the
  server's git branch). `set`, `promote`, `claim` and `release` check claims with it as `set --as`
  does: a ticket claimed by someone else is refused (`claimed_by: being worked on by …`) unless the
  request carries their name. User test results, ticks and notes are evidence and are never
  claim-gated (the user tests from the page while an agent's branch holds the claim); history
  entries written from the page record `"via": "board page"` and, when given, `"as": "NAME"`.
  `/api/info` lists each status as `{name, role, label, from, note, deps, flags}`; `flags` holds
  the effective values `{resolves_deps, from_any, progress, terminal, notify_dependents, folded}`.
- Cancel from the page: `POST /api/cancel {id, reason, as?}` runs `cancel`;
  `POST /api/uncancel {id, to?, handoff, keep_dependents?, as?}` runs `uncancel`. `/api/set` into a
  state reachable from anywhere (`from_any`, e.g. a custom "wontfix") skips path and dependency
  rules but needs the note (`409` with `code: "needs_handoff"` without one); `/api/allowed` always
  lists those states.
Use it when: step 0 of `plan`, `work`, `status`, `sync` —
`python3 kanban/board.py serve --ensure --port <Board port>` unless SLATE.md says
`Board server: off`; show the link once. Over SSH the user forwards the port:
`ssh -L <port>:localhost:<port> <host>`. Plain `python3 -m http.server` / opening the file gives
a **view-only** board (clicks stay in that browser; "Copy as board.py commands" turns them into
commands).

## Plan tickets

#### `new`
Create one ticket from flags (or a draft with `--draft`).
Flags: `--title --summary --phase` (required), `--story --description --visual --technical
--plan-doc --priority --estimate --after ID`, repeatable `--acceptance TEXT --test TEXT
--user-test-json JSON`, repeatable or comma lists `--areas --depends --labels`; bugs:
`--bug --fixes ID,… [--reopen]`; `--owner NAME|me [--not-member]`; `--dry-run`.
On a Jira or Plane board a new ticket is owned by whoever creates it unless `--owner` names someone.
Use it when: one quick ticket, or a bug found while working another ticket (`--bug --fixes`).
`--reopen` only after the user agreed to reopen a done / merge_ready ticket. No draft-role status
on the board → `--draft` refuses with an `add-status` fix.

#### `add`
Add many tickets (and phases) from a batch file with short keys instead of ids.
Flags: `--file BATCH`, `--after ID`, `--as-draft`, `--dry-run` (writes `kanban/preview.json`).
Use it when: saving the cards from `/slate:plan`; always `--dry-run` first so the user sees
the preview.

#### `batch-check`
Validate a batch file on its own. Flags: `--file BATCH`, `--as-draft`, `--json`.
Use it when: before `add --dry-run`, to fix the batch without touching the board.

#### `discard-preview`
Remove `kanban/preview.json`. Use it when: the user rejects a preview.

#### `edit`
Change ticket fields: `key=value`, `key+=text` (append a paragraph to description, technical,
story, summary, visual), `key:=JSON` (lists, objects, booleans). `ID1,ID2` edits several at
once, all or nothing.
Flags: `ID[,ID…]`, assignments, `--file PATCH.json`, `--rerank` (move after its latest
dependency). Can't change id, rank, status, handoff, checks, commits, pr or claims.
Use it when: correcting or extending a ticket, moving tickets to another phase
(`edit ACME-004,ACME-005 phase=P3`), changing priority or `depends_on` (add `--rerank` if the
rank error says so).

#### `rerank`
Move a ticket in the build order; renumbers only what must move, keeps ranks after deps.
Flags: `ID`, `--after OTHER` or `--first`.
Use it when: the user wants a different order.

#### `promote`
Turn a draft into a backlog ticket; full checks run and list what is still missing.
Flags: `ID`, `--handoff NOTE`. Use it when: a draft is finished (`/slate:plan <ID>`).

#### `remove` / `restore`
`remove` archives tickets into `meta.removed` (not deleted; ids are never reused); `restore`
brings one back. Refuses while other tickets depend on it unless `--detach` (drops it from their
`depends_on`); a done ticket needs `--force-done "why"`.
Flags: `remove ID[,ID…] --reason "…" [--detach] [--force-done REASON]`, `restore ID`.
Use it when: the user wants a ticket gone (duplicate, dropped idea). **Ask first**, naming the
tickets; list archived ones with `export --json --removed`. Once work started on a ticket or
other tickets depend on it, prefer `cancel` (it stays on the board, with its history).

#### `note`
Add a history note without changing the status. Flags: `ID[,ID…] "text"`.
Use it when: recording "waiting on …", a decision, or a hand-off while the status stays.

## Work tickets

#### `set`

> Agents: always pass `--handoff "…"` on every status move you make, even when the target state's note is optional (project rule in SLATE.md).

Change status. A note for the ticket's history (`--handoff`, the handoff note) is required when
the target state asks for one — by default the review, user_testing, merge_ready and done states;
any state can be changed with `edit-status NAME note=required|optional` — and for any backward
move while path rules exist. `ID1,ID2` changes several, all or nothing.
Flags: `ID[,ID…] STATUS`, `--handoff NOTE`, `--ignore-deps REASON` (in_progress / review /
user_testing roles only, the user's reason), `--no-code REASON` or `--no-pr REASON` (only after
the user agreed), `--as NAME` (who claims it; default the git branch), `--take-over REASON`
(move a ticket someone else claimed — only with the user's OK).
Use it when: moving a ticket through the build loop.
- in_progress **claims** the ticket for the current branch (create the ticket branch first);
  review / user_testing / merge_ready keep the claim; every other status clears it.
- merge_ready needs passed required user tests, a linked commit and (with a remote) a linked
  PR; done needs the linked PR `merged`.
- **Dependencies** must be in the states the target's dependency rule names (`edit-status
  NAME deps=…`; a dependency's state or its role counts). Defaults: in_progress / review /
  user_testing / done need every dependency done; merge_ready accepts dependencies in
  merge_ready or done (tickets that ship in the same PR); draft / backlog / ready: no check.
  Refused as `can't move to <State> until these are done: ID (status)` (or `… are in A or B`).
  `--ignore-deps` never works for merge_ready or done.
- **Path rules** (`meta.status_from`, `workflow=strict`): a forward move that isn't allowed is
  refused as `can't move A → B` with the allowed previous statuses and a `fix:` for the next
  allowed step. Follow that step; change the rule only if the user says so.

#### `cancel`
Stop a ticket for good while keeping it on the board: `set ID cancelled` with the note. It goes
to the state named `cancelled` (else the first cancelled-role state), from **any** state — path
rules and dependency rules don't apply — and records where it came from (`cancelled_from` on the
ticket, `from` on the history entry). The claim is cleared. Every ticket that depends on it (and
isn't finished) gets a history note `depended on ID, Cancelled: <reason>`; for them the
dependency now counts as resolved, so they can go ahead and reach Waiting for merge and Done.
Refused when the ticket is already in a cancelled-role state. A ticket claimed by someone else
needs `--as NAME` (if you are them) or `--take-over REASON` (the user's OK). `ID1,ID2` cancels
several, all or nothing. A board from before 0.3.0 (schema 2) has no Cancelled state: the refusal
says `migrate`.
Flags: `ID[,ID…]`, `--reason TEXT` (required), `--as NAME`, `--take-over REASON`.
Use it when: the user decides a ticket won't be done (dropped scope, done elsewhere, duplicate).
Ask first; move it to another cancel-like state (`set ID wontfix --handoff "…"`) when the board
has one and the user names it.

#### `uncancel`
Bring a cancelled ticket back: to the state it was cancelled from (`cancelled_from`; backlog when
none was recorded), or `--to STATUS`. The target's dependency rule applies (path rules don't).
Every dependent gets a note `ID is back (<State>): <why>`. If a dependent went ahead while it was
cancelled and its state's dependency rule would now fail (e.g. it is Done), the command refuses
and lists them (`fix:` move them back first); `--keep-dependents` — only on the user's yes —
keeps them where they are and records `dep_exceptions: {ID: "<why>"}` on each, which every
dependency rule (and `check`) treats as resolved.
Flags: `ID`, `--to STATUS`, `--handoff NOTE` (required), `--keep-dependents`, `--as NAME`,
`--take-over REASON`.
Use it when: the user wants cancelled work back on the board.

#### `claim` / `release`
Mark a ticket as yours / remove the claim, without changing status.
Flags: `ID`, `--as NAME`, `--take-over REASON`.
Use it when: you work on a ticket without moving it (e.g. review help), or you stop working on
one you claimed. Never take over someone else's claim without the user's OK.
On a Jira or Plane board the claim is the issue's or work item's assignee in every column (a claim
on a Backlog or Ready ticket too); `release` puts the owner back, or nobody.

#### `usertest`
Record a user test result; a fail moves a user_testing ticket back to in_progress with the
note; `reset` clears a wrongly recorded result (noted in the history).
Flags: `ID INDEX pass|fail|reset`, `--note NOTE`.
Use it when: the user answers a "try it yourself" (or says a recorded answer was wrong).

#### `check-item` / `uncheck-item`
Tick (or untick) one "Done when" / "Automated tests" item, with evidence.
Flags: `ID acceptance|test INDEX` (0 is the first), `--evidence TEXT` (check-item only).
Use it when: an item is proven (test passes, behaviour seen), not all at the end.

#### `link`
Record commits (sha, subject, branch, date from git) and the PR on a ticket; idempotent.
`ID1,ID2` for one PR covering several tickets.
Flags: `ID[,ID…]`, repeatable `--commit SHA_OR_REF`, `--message`, `--pr URL`,
`--pr-state draft|open|merged|closed`, `--pr-title`.
Use it when: right after each code commit (`--commit HEAD`), after opening the PR, and when the
user says the PR is merged (`--pr-state merged`).

#### `unlink`
Remove a wrongly linked commit or PR (noted in the history).
Flags: `ID[,ID…]`, repeatable `--commit SHA_OR_PREFIX`, `--pr`, `--reason TEXT`.
Use it when: you linked the wrong commit (e.g. the bookkeeping commit) or the wrong PR.

## Team members and owners

The team lives in the board (`meta.members`: name, roles, email). A ticket's `owner` is the
person who should build it; the claim (`claimed_by`) is who is building it right now. Members
are optional: with none, `--to`/`--owner` take any name.

**Who `me` is.** The person running the command: on a Jira board the signed-in Jira user (their
Jira name, their login email — the stored sign-in's email or `SLATE_JIRA_EMAIL` — and the
account's email when Jira shows it); on a Plane board the signed-in Plane user (their full name in
Plane, else their display name, and their Plane email); on a local board git's `user.name` and
`user.email`. They are
matched to a team member by **email first, then name**, so a member listed under another name
with the same email is still you. Used by `assign --to me`, `new --owner me`, `next --mine`,
`members --me`, `jira check` and `plane check`. On a Jira or Plane board `me` as an owner is always
your own account there.

On a Jira board, changing the team list needs **Administer projects** in the project (tickets
don't). Without it, `add-member` refuses and prints the exact line a project admin runs:
`add-member "<Jira name>" --role "<role>" --email <email>`. On a Plane board the team list is in
the repo's `kanban/tickets.json`, so no Plane admin is needed: the change goes through git and PRs.

#### `members`
Who is on the team, their roles, and how many open tickets each owns.
Flags: `--role ROLE` (only people with it), `--json`, `--me` (read-only: are you on the team list?
Prints the member that is you, or says you aren't and prints `add-member me --role "<your role>"`;
exit 0 either way. With `--json`: `{"me": {member} or null, "name": …, "email": …}`).
Use it when: planning asks "who should do this?": `members --role "game developer"` gives the
names to offer the user as owners. `members --me --json`: `/slate:work` and `/slate:status` asking
whether to offer "add you to the team list".

#### `add-member`
Add a person. Flags: `NAME` (or `me`), repeatable `--role ROLE`, `--email EMAIL`.
`add-member me --role ROLE` adds the person running it: on a Jira board their Jira name and login
email (the token is never shown), on a Plane board their Plane name and email, on a local board
git's `user.name` and `user.email` (no git
email → added without one); it refuses `--email`, and refuses when you are already on the list
(same email, or same name; fix: `edit-member`). On a Jira board `add-member NAME` checks that the
email (or, without one, the name) finds **exactly one** Jira user who can be assigned issues in
the project (on a Plane board, exactly one member of the Plane project); otherwise it refuses
with `ask the user:` naming who matched, and nothing is saved. A local board makes no Jira or Plane
call. Refuses a name already on the team (fix: `edit-member`).
Use it when: the user names someone new, `/slate:init` / `/slate:upgrade` asks who is on the
team, or the user answers "add you to the team list?" (`add-member me`).

#### `edit-member`
Change a person. Flags: `NAME`, repeatable `--role ROLE` (replaces), `--add-role ROLE`,
`--email EMAIL` (`""` removes it; on a Jira board it must find exactly one assignable Jira user, on
a Plane board exactly one member of the Plane project,
as for `add-member`), `--rename NEW` (tickets they own follow).
Use it when: someone's roles, email or name change.

#### `remove-member`
Remove a person. Refuses while they own open tickets (fix: `assign … --to NAME`), unless
`--keep-owners` after the user agreed.
Use it when: someone leaves the team.

#### `assign`
Set or clear a ticket's owner (a history line records it).
Flags: `ID[,ID…]`, `--to NAME|me` or `--nobody`, `--not-member` (someone not on the team, only
after the user agreed). `me` is your own account on a Jira or Plane board; on a local board the team member
whose email (then name) matches git's `user.email` / `user.name`, else git's `user.name`. On a Jira
board the owner is the issue's assignee and must be a Jira user who can be assigned there (a team
member is found by their email); on a Plane board the owner is the work item's assignee and must
be a member of the Plane project.
`edit ID owner=…` refuses and points here.
Use it when: the user says who owns a ticket, or planning settled an owner.

## Phases

#### `add-phase`
Append a phase. Flags: `--id ID --name --goal --demo`, `--unscheduled` (someday phase, skipped
by `next` / `list`). Use it when: a plan needs a new phase, or a `BACKLOG` for someday ideas.

#### `edit-phase`
Change a phase: `name=`, `goal=`, `demo=`, `unscheduled:=true|false`. Flags: `ID`, assignments.

#### `rename-phase`
Change a phase id; every ticket in it moves along, atomically. Flags: `OLD NEW`.

#### `remove-phase`
Remove a phase; refuses while tickets use it unless `--move-to OTHER`. Flags: `ID`,
`--move-to OTHER`. Use it when: the user wants to drop or merge phases.

#### `reorder-phases`
Set the phase display order; list every phase exactly once. Flags: `ID ID …`.

## States (columns) and workflow rules

Every status has a role; board.py's rules follow the role, not the name. A done-role status and
a backlog- or ready-role status must always remain. Ask the user before adding, renaming or
removing a state, and regenerate SLATE.md's `## Workflow` afterwards (`workflow --markdown`).
States and their flags are changed only through these commands (by an agent, with the user's
OK) — never from the board page.

**Behaviour flags** (`meta.status_flags {status: {flag: value}}`): every state has them; the
defaults come from its role, and a flag set with `edit-status` overrides it.

| Flag | Values | Meaning | On by default for |
|---|---|---|---|
| `resolves_deps` | true/false | a dependency in this state counts as resolved for every dependency rule (`ready`, `set`, merge_ready, done, `check`) | done, cancelled |
| `from_any` | true/false | tickets may move in from any state; path rules and the target's dependency rule are skipped; a note is always required | cancelled |
| `progress` | done/excluded/open | phase progress: counts as done / left out of the total and shown separately / normal | done → done, cancelled → excluded |
| `terminal` | true/false | finished: `next`, `list`, ready and `/slate:work` never pick it; entering it clears the claim | done, cancelled |
| `notify_dependents` | true/false | entering it adds `depended on ID, <State>: <reason>` to each unfinished dependent | cancelled |
| `folded` | true/false | the board page folds this column by default | cancelled |

#### `add-status`
Add a column that follows a role's rules. Flags: `NAME`, `--after STATUS` or `--first`,
`--like ROLE_OR_STATUS` (required), `--label TEXT` (column title), `--note required|optional`
(must a move into it carry a note for the ticket's history? default: inherited from the `--like`
state or role), `--deps A,B` (the dependency rule, as `edit-status deps=`; default: by its role).
`--like` a state copies its effective flags too (only the ones that differ from its role are
stored).
Use it when: "add a QA column" → `add-status qa --after review --like review --label "QA"
--note required`. Ask the user whether a note is required for the new state. Other ways to close
a ticket without doing it, each behaving like Cancelled: "Won't fix" →
`add-status wontfix --after cancelled --like cancelled --label "Won't fix"`; "Duplicate" →
`add-status duplicate --after wontfix --like cancelled --label "Duplicate"`. A pause that isn't
the end: "On hold" → `add-status on_hold --after in_progress --like cancelled --label "On hold"`
then `edit-status on_hold terminal=false resolves_deps=false notify_dependents=true` (reachable
from anywhere, left out of progress, dependents are told and keep waiting).

#### `rename-status`
Rename a status; its tickets move with it (history keeps the old name). Flags: `OLD NEW`.

#### `edit-status`
Change a status: `label="…"` (column title), `role=…`, `from=a,b` (the path rule: which
statuses may come right before it; `from=` clears it), `note=required|optional` (whether a move
into it needs a note for the ticket's history; built-in states too — defaults: required for
review, user_testing, merge_ready, done; optional otherwise), `deps=a,b` (the dependency rule:
the statuses or roles every dependency must be in before a ticket may move into it; `deps=none`
turns the check off, `deps=` goes back to the default for its role — done for in_progress /
review / user_testing / done, merge_ready or done for merge_ready, no check otherwise), and the
behaviour flags (table above): `resolves_deps=true|false from_any=true|false
progress=done|excluded|open terminal=true|false notify_dependents=true|false folded=true|false`;
`FLAG=default` clears an override (back to the role's default). A change that would make
tickets invalid (e.g. `resolves_deps=false` while a Done ticket depends on a cancelled one) is
refused.
Flags: `NAME`, assignments. `rename-status` / `remove-status` keep `from`, `deps` and the flags
in step.
Use it when: "call In progress 'Doing'" → `edit-status in_progress label="Doing"`; "QA only
after review" → `edit-status qa from=review`; "no note needed for Review" →
`edit-status review note=optional`; "Waiting for merge may also wait on tickets still in QA"
→ `edit-status merge_ready deps=qa,merge_ready,done` (only with the user's OK); "don't fold the
Cancelled column" → `edit-status cancelled folded=false`; "tickets waiting on a Won't fix ticket
should hear about it" → `edit-status wontfix notify_dependents=true`.

#### `reorder-statuses`
Set the column order; list every status once. Flags: `STATUS STATUS …`.

#### `remove-status`
Remove a status; refuses while tickets are in it unless `--move-to OTHER`. Flags: `NAME`,
`--move-to OTHER`.

#### `set-meta` (workflow and priorities)
`set-meta workflow=strict` writes the usual path (backlog/ready → in progress → review → user
testing → waiting for merge → done, skipping statuses the board lacks); `workflow=free` removes
every rule. `set-meta priorities:='["P0","P1","P2"]'` sets the priority list (refused while a
ticket uses a dropped one). See also "Setup and health".

## Branches, worktrees and merges

#### `diff`
Compare this board with another: a git ref (`main`, `origin/main`), a tickets.json path, or a
folder holding `kanban/tickets.json`. Per ticket: added, removed, changed fields; ignores
rank-only changes and handoff dates.
Flags: `OTHER`, `--json`, `--include-rank`.
Use it when: a board-of-record warning appears, before `sync`, or the user asks how two boards
differ. Explain the result in plain words; changes nothing.

#### `sync`
Bring another board's differences into this one: new tickets and phases added, record lists
(handoff, commits, user_checks, item_checks) unioned, status takes the further-along one, other
changed fields take theirs (or ours). Claims come along with the tickets.
Flags: `--from OTHER`, `--dry-run`, `--only ID,…`, `--prefer ours|theirs`.
Use it when: the user agreed to bring changes across after `diff`. Always `--dry-run` first and
show the plan; run for real only on a yes.

#### `merge-driver`
Git's three-way merge driver for tickets.json (`%O %A %B`): merges ticket by ticket and field by
field (later claim wins), writes the result to OURS, reports real conflicts on stderr (kept as
ours), exit 1 when there are conflicts. Flags: `BASE OURS THEIRS`.
Use it when: never by hand; git runs it. Its conflict list is what `/slate:sync` walks through.

#### `install-merge-driver`
Add `kanban/tickets.json merge=slate` to `.gitattributes` and set `merge.slate.driver` /
`merge.slate.name` in this clone's git config (with the detected Python command). Safe to
re-run. Flags: `--python CMD` (how git should start Python).
Use it when: `/slate:init`, `/slate:upgrade`, or `doctor` says `merge-driver-missing` (each
clone needs it once).

#### `copy-to` / `export-file`
Write a validated copy of this board to PATH (a file, or `PATH/kanban/tickets.json` for a
folder). Refuses when the target has changes this board lacks, unless `--force`.
Flags: `PATH`, `--force`.
Use it when: the user confirmed this board should replace the one in another worktree or
checkout. `--force` only after the user saw what would be lost (`diff PATH`).

## Locks and unlock

#### `unlock-write`
Remove a stale write lock (`kanban/.slate-write.lock` older than 60 s, or its process gone);
refuses on a live lock.
Use it when: a write refused with "board is busy" **and** says the lock is stale, or `doctor`
reports `write-lock-stale`. A live lock means another command is writing: wait and retry.

#### `unlock`
The supervised escape hatch for ONE direct edit of tickets.json that no command covers.
Flags: `--reason "…"` (required), `--minutes N` (default 5, max 30).
- Run it exactly as `python3 kanban/board.py unlock --reason "…" --minutes 5` (no `cd … &&`, no
  pipes). Run by an agent it only writes a **request**; Claude Code then shows its own permission
  card, and the Yes activates it. The card appears in **Manual, Accept edits and Auto** permission
  modes. **Plan** mode refuses ("leave plan mode first"); **Bypass permissions**, **Don't-ask** and
  `-p` refuse ("nobody to approve"): then the user runs
  `python3 kanban/board.py unlock --reason "…"` in their own terminal (or tmux pane / second SSH
  session) and types the 4-letter code it shows.
- **GitHub Copilot CLI:** the same command shows Copilot's "Hook permission request" card in
  every mode, even Autopilot with Allow all, and the Yes activates it; a `copilot -p` run refuses
  it ("unable to ask user"), so the user types the code in their own terminal.
- One unlock = one edit, expiring after `--minutes` if unused. Everything is logged in
  `meta.unlock_log`.
Use it when: last resort only — after explaining to the user why no command (`edit`, `sync`,
`unlink`, repair fixes from `check`) can do it. If the user declines, stop.

#### `lock`
Remove any active unlock and pending request; logged. Use it when: an unlock is no longer
needed, or the user asks to cancel one.

## Jira boards

A board can live in a Jira project instead of `kanban/tickets.json`, so a team shares one board
at once (claims, moves and notes are seen by everyone straight away). It stays a Slate board:
every command and rule works the same. Mapping:

| Slate | Jira |
|---|---|
| ticket | issue (Story, Bug for `bug` tickets, or SLATE.md `Jira issue types:`), title `[ACME-014] Title`, label `slate` and `slate-ACME-014` |
| summary, story, picture, done when, tests, try it yourself | the issue description (readable in Jira); technical notes folded |
| everything else (ticks, history, claims, user-test results) | hidden issue property `slate` (Slate's own data) |
| status (column) | Jira status of the same name (created by `connect` / `statuses --create`, or mapped in SLATE.md `Jira statuses:`) |
| owner, claim | assignee: whoever holds the claim, else the owner |
| priority P0–P3 | Highest, High, Medium, Low (or `Jira priorities:` in SLATE.md) |
| phase | epic (label `slate-phase`) |
| handoff notes | comments; comments people write in Jira come back as history notes |
| commits, PR | issue links (remote links) |
| `remove` | label `slate-removed`; issues are never deleted |
| Jira sub-tasks | read only: listed by `show`, never written, stored or turned into tickets (`doctor` and `jira adopt` skip them) |

Ids stay Slate ids (`ACME-014`); a Jira key (`ACME-123`) works anywhere an id does. When Jira and
the board disagree on a field (title, status, assignee, priority, epic) and the change was made
in Jira, Jira wins. A Jira move that breaks a Slate rule (a required user test not passed) is
put back and reported; one that skipped a gate (done without a merged PR) is reported, never
undone: `status` and `doctor` print them under "From Jira" with `ask the user:` lines.

First-time setup in Jira (once per team, before `connect`): a Jira Cloud site, a Jira
Software project, the connecting person an admin of that project ("Administer projects": the
board's settings live in a project property), plus a Jira admin to add columns on a
company-managed project (or map columns with `Jira statuses:`), everyone able to see and be
assigned in the project, an API token each. `jira check --site URL --project KEY` checks all of
it, read-only, before anything changes. After connecting a company-managed project, a board admin
maps the new statuses to columns on Jira's own board. Full checklist: the board README,
"Setting up Jira the first time"; `/slate:init` step 4c asks it. Then **each person, once per
machine**: Jira access to the project, `git pull`, their own API token, `jira login` in their own
terminal, `jira check`, and `add-member me --role ROLE` (their Jira name and login email; a
project admin runs the `add-member` line it prints when they lack Administer projects) (board
README, "Each person, once"). `/slate:init` in a clone whose SLATE.md says `Board source: jira` walks a
teammate through it, and the session line points there when they aren't signed in. A missing or
expired login is the `jira-login-missing` doctor problem: ask the user to run `jira login` again.
Changing the board's settings (team list, phases, columns, rules) needs "Administer projects" in
the Jira project; tickets don't.

Signing in: each person runs `jira login` **in their own terminal** (an API token from
https://id.atlassian.com/manage-profile/security/api-tokens, made with "Create API token", not
"Create API token with scopes": a scoped token is refused with a 401. Tokens expire after 1 to 365
days, as chosen when making them; then make a new one and run `jira login` again). The login is kept in
`~/.slate/credentials.json` (private to the user; `SLATE_HOME` moves it; `SLATE_JIRA_EMAIL` +
`SLATE_JIRA_TOKEN` override it, for Jira Cloud sites only unless `SLATE_JIRA_SITE` names the site).
Agents never read it, search for it or ask for the token: the guard hook blocks it.
A command always sees what the previous one on this machine did, even though Jira's search
catches up a few seconds late: `board.py` keeps the ids of issues it changed in the last 10 minutes
in `~/.slate/recent.json` (ids only, never in the repo) and asks Jira to include their latest
state. A teammate's change on another machine can take a few seconds to show.
A write that stops half-way says what already reached Jira; `status` shows the board as it is, and
the next change to a half-written ticket finishes it. A `jira connect` that stopped half-way
carries on when run again. Labels and descriptions people wrote in Jira are kept.
With `Board source: both`, `Board primary: jira | local` names the main board: commands read it
first and the other only for what it lacks, and `kanban/tickets.json` stays committed in git
(people offline or without Jira access work on it; the two-way sync that carries their changes to
Jira comes in a later version, and until then both works like local). An unknown value is refused
with `ask the user:`. `jira check` on a both board checks the login and project and never
suggests `connect`.
SLATE.md lines (written by `connect`): `Board source: jira`, `Jira site: https://…`, `Jira project:
KEY`, optional `Jira match: property, key, label, title` (how an issue is paired with a ticket, in
order), `Jira statuses: review=Code review, …`, `Jira priorities: P0=Blocker, …`, `Jira issue types:
story=Task, bug=Defect, spike=Spike` (Jira issue types: `story` for ordinary tickets, `epic` for
phases, any other name for tickets with that label; the first matching label wins; `bug=Bug` is
built in). A type the project lacks: those tickets are filed as the story type and `jira check`
says how to add it; a type changed in Jira to a mapped one (or adopted) gets that label. A line
that isn't `label=Type, …` is refused with `ask the user:`.

#### `jira`
Sub-commands:
- `jira login [--site URL] [--email EMAIL] [--token-stdin]` — sign in (the person types the
  token). Without a terminal it refuses with "run it in your own terminal (`! …`)".
- `jira logout [--site URL]`, `jira whoami [--site URL]` — forget the login / show who you are.
- `jira check [--site URL --project KEY]` — read-only, never waits for the board lock: is
  everything Slate needs in place in Jira, for the person running it? One line per check (`ok`,
  `todo` with `fix:` / `ask the user:` lines, `note`): signed in, the project and whether it is
  team- or company-managed, issue types, permissions (Browse, Create, Edit, Transition, Assign,
  Comment, Schedule), assignable, the columns (and who may add them), whether a Slate board is
  in the project and this clone uses it, and whether you're on the team list (matched by your
login or account email first, then your Jira name; not on it → a `note` with `add-member me
--role "<your role>"`, or without Administer projects the exact `add-member "<Jira name>" --role
"<your role>" --email <email>` line for a project admin). Exit 0 ready, 1
  something to sort out. A missing Bug type (or any type `Jira issue types:` names) is a `todo`
  with the steps for the project's kind: team-managed has no API for it, so the clicks (Project
  settings > Issue types > Add issue type > Bug, then `jira statuses --create`); company-managed,
  `jira statuses --create` for a Jira admin, else what to ask a Jira admin for. An issue type
  whose own workflow lacks Slate's columns is a `todo` too.
- `jira connect --site URL --project KEY --migrate yes|no [--dry-run] [--join]` — move this board
  into the Jira project: creates the missing statuses, epics for phases, one issue per ticket
  (`--migrate yes`) with dependencies as "blocks" links, turns existing Jira issues into drafts,
  writes SLATE.md and removes `kanban/tickets.json`. Always `--dry-run` first and show the user
  the preview. The project already has a Slate board → refuses; `--join` (after the user agreed)
  only points this clone's SLATE.md at it (`--join --dry-run` previews that). Stopped half-way
  (Jira refused something) → fix what it names and run the same command again: it carries on. Without Jira admin rights it says what to ask an admin.
- `jira disconnect [--dry-run]` — bring the board back to `kanban/tickets.json` (Jira issues stay).
  `jira connect` (also `--join`) and `jira disconnect` restart a board page server running for
  this board on its port, so the open page shows the board from its new place (reload it);
  `--dry-run` leaves it alone.
- `jira statuses [--create] [--dry-run]` — compare columns with the project's statuses, issue
  types and each issue type's own workflow; `--create` adds what's missing (Jira admin; a
  project admin on team-managed): the statuses; on company-managed, the issue types (created on
  the site if needed, then added to the project's issue type scheme); and Slate's columns, each
  reachable from any status, in every issue type's workflow that lacks them (only those
  workflows are sent). `--dry-run` lists what `--create` would do. `jira connect` does the same
  setup. Exit 1 while something is missing.
- `jira adopt KEY… | --all [--as ID] [--dry-run]` — bring Jira issues that have no Slate data onto
  the board as drafts (paired by `Jira match:`; refuses to guess when tags disagree: `--as ID`).
  Sub-tasks are skipped (`--all`) or refused (by key).
Use it when: `/slate:init` or `/slate:upgrade` asks where the board lives and the user picks
Jira (`jira check` after `jira login`, before `connect --dry-run`); a teammate joins a Jira board
(`/slate:init` runs `jira check` for them); `doctor` reports a `jira-*` problem; teammates
created issues straight in Jira.

## Plane boards

A board can keep its tickets in a Plane project (plane.so, the open-source Jira alternative), on
Plane Cloud or on a team's own Plane. Like Jira, the team shares one live board: claims, moves and
notes are seen by everyone straight away, and every command and rule works the same. Unlike Jira,
the board's **shape** stays in the repo: `kanban/tickets.json` keeps `meta` (team list, columns,
rules, priorities) and `phases` with an empty ticket list, and changes to it travel through git
and PRs like code. Mapping:

| Slate | Plane |
|---|---|
| ticket | work item named `[ACME-014] Title` (external id = the Slate id), label `slate` |
| summary, story, picture, details, done when, tests, needs first, try it yourself, technical notes | the work item's description (readable in Plane; Slate rewrites it on every change) |
| everything else (ticks, history, claims, user-test results) | a "Slate data" block at the end of the description: visible, marked "kept by Slate, please don't edit" |
| status (column) | Plane state of the same name (created by `connect` / `statuses --create`, or mapped in SLATE.md `Plane statuses:`) |
| owner, claim | assignee: whoever holds the claim (in any column), else the owner |
| priority P0–P3 | urgent, high, medium, low (or `Plane priorities:` in SLATE.md) |
| phase | module `[PHASE] Name` |
| labels, areas | Plane labels (`bug`, `area-<name>`, …; made when needed) |
| bug tickets | the `bug` label (issue types are paid-only in Plane) |
| handoff notes | comments; comments people write in Plane come back as history notes |
| commits, PR | work item links |
| dependencies, rank | Slate data only (dependencies also show in the description) |
| `remove` | label `slate-removed` and a flag in the Slate data; work items are never deleted |
| sub-work-items | read only: listed by `show`, never written, stored or turned into tickets |

Ids stay Slate ids (`ACME-014`); a Plane work item id (`ACME-12`) works anywhere an id does. When
Plane and the board disagree on a field Plane shows (title, state, assignee, priority) and the
change was made in Plane, Plane wins; a `bug` label added in Plane makes the ticket a bug. A move
in Plane that breaks a Slate rule is put back and reported; one that skipped a gate (done without
a merged PR) is reported, never undone: `status` and `doctor` print them under "From Plane" with
`ask the user:` lines. Labels people add in Plane are kept. Plane's list has no comments, so Slate
reads a ticket's comments when it is shown (`show`), written, or changed in Plane.

The next id is the highest id in Plane + 1. Plane refuses a second work item with the same external
id, so two people creating a ticket at once never get the same id: one run is told and goes again.
Plane has no locking: before writing, Slate checks that each work item it changes wasn't changed in
Plane since it read it (changed → the command runs once more by itself). Two people starting the
same ticket at once: one wins, the other is told who has it. Each Slate data block carries a
revision; when one goes back (someone saved the description in Plane over Slate's write), Slate
reports it with the ticket to check.

Plane allows 60 requests a minute per token. When Plane says "slow down" (429), Slate waits as long
as Plane asks and carries on. The board page server reads Plane at most every 15 seconds.

First-time setup in Plane (once per team, before `connect`): a Plane workspace (Plane Cloud, or a
self-hosted Plane at its own address) and a project in it; the connecting person a project admin
(to add states for Slate's columns; or map columns with `Plane statuses:`); everyone who works the
board a member of the project; a personal access token each. `plane check` checks all of it,
read-only, before anything changes. Then **each person, once per machine**: membership of the
project, `git pull`, their own token, `plane login` in their own terminal, `plane check`, and
`add-member me --role ROLE` (board README, "A board in Plane"). `/slate:init` in a clone whose
SLATE.md says `Board source: plane` walks a teammate through it, and the session line points there
when they aren't signed in. A missing or revoked token is the `plane-login-missing` doctor problem:
ask the user to run `plane login` again in their own terminal.

Signing in: each person makes their own Plane personal access token (in Plane: avatar → Settings →
Personal access tokens; older Plane: the workspace's Settings → API tokens) and runs `plane login`
**in their own terminal** (`plane login --site https://plane.example.com` for a self-hosted Plane).
The token is kept in `~/.slate/credentials.json` (private to the user; `SLATE_HOME` moves it), one
per Plane site. `SLATE_PLANE_TOKEN` overrides it (for CI); it is sent only to Plane Cloud, this
machine (localhost), or the site `SLATE_PLANE_SITE` names, because SLATE.md comes with the repo.
Redirects to another host are refused. Agents never read it, search for it or ask for the token:
the guard hook blocks both.

SLATE.md lines (written by `connect`): `Board source: plane`, `Plane site: https://…` (only for a
self-hosted Plane; left out = Plane Cloud, and `app.plane.so` is read as Plane Cloud), `Plane
workspace: SLUG` (as in `app.plane.so/<slug>/`), `Plane project: KEY` (the identifier, ACME in
ACME-12); optional `Plane statuses: review=In Review, …` (use an existing Plane state for a column)
and `Plane priorities: P0=urgent, …`. Plane's paid custom properties, webhooks and its v2 API
aren't used; `Board source: both` stays local + Jira. To move a board from Jira to Plane, go through
local: `jira disconnect`, then `plane connect`.
Only lines outside SLATE.md's `<!-- … -->` notes count as settings: the examples there
(`Plane site: https://plane.example.com`, …) are never read, and `connect` writes its lines below
`Board source:`. A Plane line `connect` in 0.7.0 or 0.7.1 wrote inside the notes still counts and
moves out the next time Slate writes SLATE.md.

#### `plane`
Sub-commands (`--site URL` is a self-hosted Plane's address; default: SLATE.md's `Plane site:`;
before a board is in Plane, the one Plane you signed in to with `plane login --site` (or
`SLATE_PLANE_SITE`); else Plane Cloud. So after one `plane login --site …`, `check`, `connect` and
`whoami` need no `--site`. `--project` takes the project's identifier (ACME) or its name
(`--project "Acme app"`); SLATE.md always gets the identifier. Work items already in the project
come in as drafts in Plane's own order, ACME-1 first):
- `plane login [--site URL] [--token-stdin]` — sign in with a personal access token (the person
  types it; it isn't shown). Without a terminal it refuses and says to run it in a separate
  terminal window, not the agent's `!` prompt.
- `plane logout [--site URL]`, `plane whoami [--site URL]` — forget the token / show who you are.
- `plane check [--site URL --workspace SLUG --project KEY]` — read-only, never waits for the board
  lock: is everything Slate needs in place in Plane, for the person running it? One line per check
  (`ok`, `todo` with `fix:` / `ask the user:` lines, `note`): signed in, the project, you a member
  of it, every column a state, whether work items there already hold Slate data or would come in as
  drafts, whether this clone uses the Plane board, and whether you're on the team list. Exit 0
  ready (it prints the `plane connect … --dry-run` line to run next), 1 something to sort out.
- `plane connect --workspace SLUG --project KEY [--site URL] --migrate yes|no [--dry-run]` — move
  this board's tickets into the Plane project: creates the missing states, one module per phase,
  one work item per ticket (`--migrate yes`; `no` starts the Plane board empty, git keeps the
  tickets), turns work items already in the project into drafts, writes SLATE.md's Plane lines and
  leaves `kanban/tickets.json` with the board's shape only. Always `--dry-run` first and show the
  user the preview. Refuses on a board in Jira (`jira disconnect` first) and on a project that
  already holds another Slate board's tickets. Stopped half-way → fix what it names and run the
  same command again: it carries on. Then commit SLATE.md and `kanban/tickets.json`.
- `plane disconnect [--dry-run]` — bring the tickets back into `kanban/tickets.json` and set
  `Board source: local` (the Plane work items stay as they are). `plane connect` and
  `plane disconnect` restart a board page server running for this board on its port.
- `plane statuses [--create] [--dry-run]` — compare Slate's columns with the project's states;
  `--create` (a project admin) adds the missing ones in these groups: draft and backlog → backlog,
  ready → unstarted, in progress, review, user testing and waiting for merge → started, done →
  completed, cancelled → cancelled. Exit 1 while something is missing. Without `--create` it says
  what to run, or to map columns in `Plane statuses:`.
- `plane adopt KEY… | --all [--as ID] [--dry-run]` — bring Plane work items that aren't on the
  board onto it as drafts, each with a Slate id (the `[ID]` at the start of its name when free,
  else the next free one; `--as ID` for one work item). Sub-work-items are refused.
Use it when: `/slate:init` or `/slate:upgrade` asks where the board lives and the user picks
Plane (`plane check` after `plane login`, before `connect --dry-run`); a teammate joins a Plane
board (`/slate:init` runs `plane check` for them); `doctor` reports a `plane-*` problem;
teammates created work items straight in Plane.

## Setup and health

#### `init`
Create tickets.json for a project; refuses if one exists.
Flags: `--project --prefix` (required), `--areas a,b,c`, `--repo-url URL`.
Use it when: `/slate:init` only.

#### `set-meta`
Change allowed meta keys: `project`, `repo_url`, `areas`, `user_test_areas`,
`check_quiet_optional`, `priorities`, `workflow` (`strict|free`). Flags: `key=value …`,
`key:=JSON` for lists and booleans.
Use it when: init / upgrade questions (e.g. `repo_url` from `git remote get-url origin`), or the
user changes priorities or the workflow.

#### `doctor`
One health report for the project's Slate setup and board, each problem with a `code`, a `kind`
and `fix:` lines. Exit 0 healthy, 1 problems.
Flags: `--json`, `--brief` (one line), `--against PLUGIN_ROOT` (also compare with the plugin:
versions, SLATE.md sections).
- kind **`tickets`** (→ `/slate:sync`): `board-behind` (default branch has tickets or notes this
  board lacks; fixes `diff <ref>`, `sync --from <ref> --dry-run`), `board-errors`,
  `board-unreadable`.
- kind **`setup`** (→ `/slate:upgrade`, or run the fix): `schema-outdated`,
  `board-files-outdated`, `plugin-outdated` (update the plugin instead), `plugin-unreadable`,
  `python-cmd-missing`, `slate-md-missing`, `slate-md-sections`, `slate-md-workflow-stale`, `team-settings-missing` (plus the note `team-settings-ignored`, not counted as a problem)
  (SLATE.md's `## Workflow` doesn't match the board; regenerate with
  `workflow --markdown`, with the user's OK), `merge-driver-missing`, `gitignore-missing`,
  `repo-url-missing`, `write-lock-stale` (fix: `unlock-write`), `unlock-active` (fix: `lock`).
- On a Jira board (Board source: jira), kind `setup`: `jira-login-missing` (the person runs
  `jira login` in their own terminal), `jira-unreachable`, `jira-statuses-missing` (fix: `jira
  statuses --create`, Jira admin); kind `tickets`: `jira-untagged` (issues with wrong or broken
  Slate tags: ask the user to fix the title or label), `jira-changed` (changes made in Jira that
  skipped a gate: ask the user), and the note `jira-not-on-board` (issues without Slate data:
  `jira adopt --all --dry-run`). `merge-driver-missing` and `board-behind` don't apply there.
- On a Plane board (Board source: plane), kind `setup`: `plane-login-missing` (the person runs
  `plane login` in their own terminal), `plane-unreachable`, `plane-statuses-missing` (fix: `plane
  statuses --create`, a project admin); kind `tickets`: `plane-untagged` (work items marked as
  Slate's whose Slate data block can't be read: ask the user whether it was edited in Plane),
  `plane-changed` (changes made in Plane that skipped a gate, or a data block that went back: ask
  the user), and the note `plane-not-on-board` (work items not on the board: `plane adopt --all
  --dry-run`). `merge-driver-missing` is checked there too (git still merges the shape in
  `kanban/tickets.json`); `board-behind` isn't.
Use it when: after an upgrade (run until healthy), when something feels off, in `/slate:status`
(`--brief`), and at the start of `/slate:sync`.

#### `migrate`
Apply additive schema migrations in order (1 → 2 adds `merge_ready` before `done`; 2 → 3 adds
`cancelled` (label Cancelled) right after `done` — a state already named `cancelled` with the draft
role, or none, becomes the built-in one and moves after `done`), then check. Idempotent; a schema
2 board keeps loading and working until then, only `cancel` (and `set … cancelled`) say `migrate`.
Use it when: `doctor` or `version` says the schema is behind; `upgrade` runs it for you.

#### `upgrade`
Copy new `board.py`, `index.html`, `README.md` from the plugin, then migrate.
Flags: `--from ASSETS_DIR` (`<plugin root>/assets/board`).
Use it when: `/slate:upgrade` only, after the user said yes.
