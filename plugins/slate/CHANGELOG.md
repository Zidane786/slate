# Changelog

All notable changes to Slate. Versions follow the plugin's `plugin.json`; the board's schema
version is noted when it changes. Each release lists **Highlights**, then **Added**, **Changed**,
**Fixed**, **Security**, **Removed** and **Upgrade notes** (a section is left out when it has
nothing). Merging a version bump into `main` publishes a GitHub Release with that version's
section. Each section lists only what changed since the previous version, and a released
section is never edited afterwards (CI enforces both).

## 0.7.2 — 2026-12-29

### Highlights

- **New Plane boards go to the right Plane.** A project set up with Slate 0.7 looked for
  `plane.example.com`, the example in SLATE.md's notes, instead of the team's own Plane or Plane
  Cloud. Slate now reads only real settings, never the examples in the notes.

### Fixed

- SLATE.md's settings (`Board source:`, `Plane …:`, `Jira …:`) are read only from lines outside its
  `<!-- … -->` notes. The 0.7 template's notes show `Plane site: https://plane.example.com`,
  `Plane workspace: acme` and `Plane project: ACME` as examples; with no real Plane lines above
  them, Slate took them as the settings. `plane check` and `plane connect` then went to the example
  site, and a Plane Cloud board kept doing so after `connect` (Cloud writes no site line).
- `plane connect` and `jira connect` write their lines below `Board source:`, outside the notes.
  Before, `plane connect` wrote the real values over the example lines, inside the notes. A
  SLATE.md connected that way keeps working, and its lines move out of the notes the next time
  Slate writes SLATE.md.

### Upgrade notes

Run `/slate:upgrade` in each project. A project connected to Plane with 0.7.0 or 0.7.1 can have
its `Plane …:` lines inside SLATE.md's notes; the upgrade moves them below `Board source:`.

## 0.7.1 — 2026-12-29

### Highlights

- **A claim shows as the assignee in Jira and Plane in every column.** Claim a ticket that is
  still in Backlog and Jira or Plane shows you on it straight away, just like the board.

### Fixed

- On a Jira or Plane board, claiming a ticket that is still in Backlog or Ready (`claim <ID>`) now
  makes you its assignee there too, and `release` clears it again (or puts the owner back). Before,
  the assignee followed the claim only from In progress on, so the board said "on: <you>" while
  Jira or Plane showed nobody. Clearing the assignee in Jira or Plane drops such a claim too.
  `/slate:work` wasn't affected: it moves the ticket to In progress as it claims it.

### Upgrade notes

Run `/slate:upgrade` in each project on a Jira or Plane board. Local boards don't change.

## 0.7.0 — 2026-12-19

Board schema **3** (unchanged).

### Highlights

- **A team can share one Slate board in Plane.** Plane (plane.so, the open-source Jira
  alternative) is a third place a board's tickets can live, beside `kanban/tickets.json` and Jira.
  It works with Plane Cloud and with a team's own Plane. Claims, moves, notes and ticks reach
  everyone at once, and every board command, the board page and every Slate rule work the same.
  Slate talks to Plane's API from `board.py` itself, so there is nothing extra to install.
- **The board's shape stays in the repo.** On a Plane board only the tickets live in Plane. The
  team list, columns, rules, priorities and phases stay in `kanban/tickets.json` (with no tickets)
  and go through git and PRs like code.

### Added

- `board.py plane login | logout | whoami | check | connect | disconnect | statuses | adopt`.
  - `login` asks for the person's own Plane personal access token in their own terminal, without
    showing it (`--site URL` for a self-hosted Plane; `--token-stdin` for scripts).
  - `check` is read-only and says what is in place in Plane and what to ask for: login, project,
    membership, columns, work items already there, whether this clone uses the board, and the
    team list. It ends with the `plane connect … --dry-run` line to run next.
  - `connect --workspace SLUG --project KEY [--site URL] --migrate yes|no [--dry-run]` creates
    the missing Plane states, one module per phase and one work item per ticket, brings work items
    already in the project in as drafts, writes SLATE.md's Plane lines and leaves
    `kanban/tickets.json` with only the board's shape. A connect that stopped half-way carries on
    when run again. `disconnect` brings the tickets back into `kanban/tickets.json`; the work items
    stay in Plane.
  - `statuses [--create]` compares Slate's columns with the project's states and (for a project
    admin) adds the missing ones: draft and backlog → backlog, ready → unstarted, in progress,
    review, user testing and waiting for merge → started, done → completed, cancelled → cancelled.
  - `adopt KEY… | --all [--as ID]` brings work items that aren't on the board in as drafts.
- Each ticket is a Plane work item named `[ACME-014] Title`, with the label `slate`. Its state is
  the column, its assignee the owner and claim, its priority urgent / high / medium / low for
  P0–P3, its labels Slate's labels and areas (`area-<name>`, `bug`). Commits and the PR are links.
  Handoff notes are comments, and comments written in Plane come into the ticket's history (read
  when a ticket is shown, written or changed). Sub-work-items show, read only, in `show <ID>`.
- Each work item's description is the ticket in plain words, then a "Slate data" block at the end
  that holds the whole ticket: visible, and marked "kept by Slate, please don't edit".
- SLATE.md settings: `Board source: plane`, `Plane site:` (only for a self-hosted Plane; left out
  = Plane Cloud, and `app.plane.so` is read as Plane Cloud), `Plane workspace:`, `Plane project:`,
  and optional `Plane statuses: review=In Review` and `Plane priorities: P0=urgent`.
- Changes made in Plane come back to the board: title, state, assignee, priority and a `bug`
  label. A move that skipped a Slate gate is reported with an `ask the user:` line ("From Plane")
  and never undone; a move that breaks a Slate rule is put back and reported.
- Two people at once: the next id is the highest in Plane + 1, and Plane refuses a duplicate, so
  two people creating a ticket together never share an id (one run goes again). Before a write
  Slate checks that nobody changed the same work items in Plane in between (if someone did, the
  command runs once more). Two claims on one ticket have exactly one winner. Each Slate data block
  carries a revision, and Slate reports when one goes back (someone saved the description in
  Plane over Slate's write).
- Plane allows 60 requests a minute per token: Slate waits out a "slow down" answer and carries
  on. The board page server reads Plane at most every 15 seconds.
- `doctor` on a Plane board: `plane-login-missing`, `plane-unreachable`, `plane-statuses-missing`,
  `plane-untagged`, `plane-changed`, and the note `plane-not-on-board`.
- `/slate:init` offers local, Jira or Plane. For Plane it asks Plane Cloud or the team's own
  address, the workspace and the project, has the person sign in in their own terminal, then runs
  `plane check`, `plane connect --dry-run` and `plane connect`. A teammate whose clone says
  `Board source: plane` is walked through joining.

### Changed

- `Board source:` accepts `plane`. `init`, `diff` and `sync` say they aren't needed on a Plane
  board; the merge driver and `unlock` still work there, for the shape file.
- `add-member`, `edit-member --email` and `assign` on a Plane board check that the person is
  exactly one member of the Plane project. Changing the team list needs no Plane admin: it is in
  the repo.
- The board page server records `plane:SITE/WORKSPACE/PROJECT` as its storage, and is restarted
  on the same port by `plane connect` and `plane disconnect`.
- `show <ID>` names who wrote a comment that came from Jira or Plane ("Sam Lee wrote in Plane: …").
- In Plane only project admins add labels. When a member's ticket uses a label Plane doesn't have
  yet, the ticket keeps it in its Slate data and Slate says to ask an admin to add it; the command
  still goes through.
- After `plane login --site URL`, the Plane you signed in to is the default for `plane check`,
  `plane connect` and `plane whoami` while SLATE.md names no Plane yet, so `--site` is typed once.
  `--site` still picks another Plane, and once a board is connected SLATE.md's `Plane site:` decides.
- `--project` takes the project's name as well as its identifier (`--project "Slate-Test"` finds
  `SLATE`). Work items already in the project become drafts in Plane's own order (ACME-1 first).
- A command that changes a Plane board's shape (a phase, a column, the team list) reminds you to
  commit and push `kanban/tickets.json`. A clone that hasn't pulled it yet, while Plane already has
  tickets using the change, is told exactly that ("TRY-003 is in phase P2, which this copy …
  doesn't have"), with `git pull` as the fix, instead of being told the board is broken.
- `doctor` checks the merge driver on a Plane board too (git still merges the shape file).
  `plane disconnect` also brings in comments on finished tickets, and names any work item whose
  Slate data can't be read (`plane adopt --all` brings those in as drafts first).

### Fixed

- The sign-in hint printed by `jira check`, `plane check` and a missing login named
  `kanban/board.py` twice (`python3 kanban/board.py kanban/board.py jira login`); it runs now.

### Security

- The guard hook also keeps the Plane login private: agents can't read or change
  `~/.slate/credentials.json` or `SLATE_PLANE_TOKEN`, in Claude Code, Copilot CLI and OpenCode.
- `SLATE_PLANE_TOKEN` is sent only to Plane Cloud, this machine, or the site `SLATE_PLANE_SITE`
  names, so a cloned repo's SLATE.md can't send it elsewhere. Redirects to another host are
  refused, and certificate checks are never switched off.

### Upgrade notes

Run `/slate:upgrade` in each project; nothing else is needed, and a board that stays local or in
Jira makes no Plane calls. Projects that use OpenCode get the refreshed guard from the upgrade. To
move a board to Plane: `plane login` in your own terminal, `plane check`, `plane connect
--dry-run`, then `plane connect`, and commit SLATE.md and `kanban/tickets.json`. A board in Jira
goes through local first (`jira disconnect`, then `plane connect`). Not in this version: keeping a
repo board and Plane in step both ways, Plane's paid custom properties, and webhooks.

## 0.6.1 — 2026-12-16

### Highlights

- **No more flashing windows on Windows.** While the board page was open, a terminal window
  flashed open and shut every few seconds on Windows, even with Claude idle, and it kept going
  after the terminal was closed. Slate now starts everything it runs on Windows without a window.

### Fixed

- On Windows the background board server now has a hidden console instead of none. Before, Windows
  opened a new console window for every `git` it ran while the page polled (who you are, the
  health check). Every program Slate starts (the board server, `git`, the session-start hook's
  `board.py next`, `migrate`) now passes `CREATE_NO_WINDOW` on Windows, and a test fails when a
  new one doesn't. In OpenCode, the guard and the status line start Python with `windowsHide`.
- Two Slate commands replacing the same board server at once (the session-start hook and
  `/slate:work`, say) no longer fail with "can't stop process": the second finds it already gone.
- The board page asks `git` who you are at most once every 10 seconds instead of on every poll.
- `serve --ensure` restarts a running board server that runs an older Slate, on the same port, so
  after `/slate:upgrade` the next Slate command replaces it. Before, a server from before the
  upgrade kept running the old code until it was stopped by hand.

### Upgrade notes

Run `/slate:upgrade` in each project. The next Slate command restarts the board page with the new
code (or run `python3 kanban/board.py serve --ensure`), then reload the page. On Windows, a brief
window once per Claude action comes from Claude Code itself, which opens one for every plugin hook;
updating Claude Code brings its own fixes for that.

## 0.6.0 — 2026-12-07

Board schema **3** (unchanged; `meta.members` and a ticket's `owner` are new optional fields).

### Highlights

- **A team can share one Slate board in Jira.** `/slate:init` and `/slate:upgrade` ask where the
  board lives: the Slate board (`kanban/tickets.json` in git, as before), Jira, or both. On a Jira
  board, claims, moves, notes and ticks reach everyone at once. Every board command, the board
  page and every Slate rule work the same. It uses Jira's REST API from `board.py` itself, so
  there is no extra service or package to install.
- **Team members and owners.** The board knows who is on the team and what each person does. A
  ticket can have an owner, and planning suggests owners by role ("the game developer does
  this").
- **Only the AI tools you use.** `/slate:init` asks whether the team uses Claude Code, GitHub
  Copilot CLI or OpenCode, and adds OpenCode's files only when someone will use OpenCode.

### Added

- `board.py jira login | logout | whoami | check | connect | disconnect | statuses | adopt`.
  - `check` is read-only and says what is in place in Jira and what to ask for: login, project
    (team- or company-managed), issue types, permissions, assignable, columns and who may add
    them, the board, and the team list.
  - `connect --dry-run` previews the move. `connect` creates Slate's columns as Jira statuses (or
    maps them onto existing ones with SLATE.md `Jira statuses:`), makes an epic for each phase,
    and makes one issue per ticket, titled `[ACME-014] Title` with labels `slate` and
    `slate-ACME-014`.
  - Each issue has a readable description and "blocks" links for dependencies. Its full Slate
    data is kept in a hidden issue property.
  - Existing Jira issues come in as drafts.
  - `--migrate yes|no` decides whether the current tickets move. `--join` uses a board that
    is already in the project. `disconnect` brings the board back to `tickets.json` unchanged.
- SLATE.md settings: `Board source: local | jira | both`, `Board primary: jira | local` (with
  both: the main board, which commands read first; init and upgrade ask it), `Jira site:`, `Jira project:`,
  `Jira match:` (how an issue is paired with a ticket: hidden data, Jira key, label, title, in
  that order by default), `Jira statuses:` and `Jira priorities:`.
- Changes made in Jira come back to the board:
  - title, status, assignee, priority and epic, plus comments as history notes;
  - a move that skipped a Slate gate (done without a merged PR) is reported with an
    `ask the user:` line and never undone;
  - a move that breaks a Slate rule (a required user test not passed) is put back and
    reported;
  - `status` shows these under "From Jira", and `doctor` adds `jira-login-missing`,
    `jira-unreachable`, `jira-statuses-missing`, `jira-untagged`, `jira-changed` and
    `jira-not-on-board`.
- A Jira issue key works anywhere a ticket id does. Two people claiming the same ticket at once:
  the later write notices the change in Jira, reruns on the fresh board and refuses the claim; if
  both land at the same moment, each reads the assignee back and the one Jira didn't keep is told.
- A write that stops half-way says what reached Jira, and the next change to a half-written ticket
  finishes it. A `jira connect` that stopped half-way carries on when run again, without making
  issues or epics twice. Labels and descriptions people wrote in Jira are kept.
- `members`, `add-member`, `edit-member`, `remove-member`, `assign ID --to NAME|me | --nobody`,
  `new --owner`, `next --mine`. On a Jira board, `me` is your Jira name, the owner is the
  issue's assignee, and a new ticket is owned by whoever creates it.
- The board page works on a Jira board: it shows the Jira board and saves clicks to Jira, picking
  up changes made in Jira within a few seconds.
- The board page shows who owns each ticket: on its card, in its details ("Owner: Sam" or "Nobody
  yet"), and through an Owner filter (everyone who owns a ticket, the team list, and Nobody).
  Search finds tickets by owner too.
- On a Jira board, the next command always sees what the last one did, although Jira's search
  catches up a few seconds late. Slate remembers the issues it changed in the last 10 minutes
  (ids only, in `~/.slate/recent.json`) and asks Jira for their latest state. Two tickets made
  back to back no longer risk getting the same id. A search that keeps sending the same page is
  refused instead of looping.
- Tests: a fake Jira server (`tests/fake_jira.py`) with failure injection. There are tests for
  every Jira request and answer (good, empty, 401, 403, 404, 400 with Jira's messages, HTML
  error pages, non-JSON, rate limits and busy answers retried, unreachable, pagination), for
  every command in both modes, and for the guard.
- Joining a Jira board: a teammate who isn't signed in sees "this board lives in Jira and you're
  not signed in yet; run /slate:init" at session start, and `/slate:init` walks them through the
  API token (made without scopes), `jira login`, `jira check` and the team list.
- `TEST.md` level 7: a hands-on check against a real Jira Cloud site.
- Jira issue types: bug tickets become Jira Bugs, and SLATE.md `Jira issue types: story=Task,
  bug=Defect, spike=Spike` maps ordinary tickets, phases (`epic=`) and labelled tickets onto the
  project's own type names. A type the project lacks is never a failed create: those tickets are
  the story type until it exists. `jira check` says how to add a missing type: the clicks in a
  team-managed project (Jira has no API for it), or `jira statuses --create` for a Jira admin of
  a company-managed project, which creates the type and adds it to the project's issue type
  scheme (`jira connect` does too). An issue whose type is changed in Jira to a mapped type gets
  that label.
- Every issue type's own workflow gets Slate's columns: `jira statuses` lists the workflows that
  lack them, and `--create` (or `connect`) adds them, each reachable from any status, to those
  workflows only. A Bug type added later can use every column.
- Jira sub-tasks, read only: `show <ID>` lists the ticket's sub-tasks (key, title, status,
  assignee). Slate never creates, edits, moves or stores them, and `doctor` and `jira adopt` no
  longer treat them as issues missing from the board.
- Everyone on the team list, matched to their Jira account. `add-member me --role ROLE` adds
  the person running it: on a Jira board their Jira name and login email, on a local board git's
  user.name and user.email. On a Jira board `add-member` and `edit-member --email` check that the
  email (or the name) finds exactly one Jira user who can be assigned issues in the project, and
  refuse with who matched otherwise; nothing is saved. Without "Administer projects" the refusal
  prints the exact `add-member` line for a project admin. `me` (`assign --to me`, `new --owner
  me`, `next --mine`, `jira check`) is matched to a team member by email first, then name, so a
  member listed under another name is still found and still gets the right Jira account.
  `members --me [--json]` says, read-only, whether you are on the list. `/slate:init` always asks
  who is on the team (one person is fine), a teammate joining a Jira board is asked only their
  role, `/slate:upgrade` asks when the team list is empty, and `/slate:work` and `/slate:status`
  offer once to add you when you aren't on it.

### Changed

- `/slate:init` and `/slate:upgrade` ask where the board lives and who is on the team. A Jira
  board is set up through `jira connect --dry-run` first.
- `/slate:init` asks which AI coding tools the team uses and records them in SLATE.md
  (`Agent tools: claude-code, copilot-cli, opencode`). OpenCode's files (`.opencode/`,
  `opencode.jsonc`) are set up only when OpenCode is picked, and `/slate:upgrade` refreshes them
  only for projects that use it. A project set up earlier keeps its OpenCode files and is asked
  once. To add a tool later, put it on the line and run `/slate:upgrade`.
- `/slate:plan` asks who owns each ticket and suggests owners by role. `/slate:work` uses
  `next --mine` on shared boards. `/slate:status` reports "From Jira" changes. `/slate:sync`
  explains that a Jira board needs no syncing.
- `show` prints the owner and the Jira key. `edit ID owner=…` points to `assign`.
- Adding columns in Jira sends the workflow update as Jira's API reference describes it: every
  status the workflow uses, the new ones with a fresh reference, and a transition to each from
  any status.
- A rejected Jira login says the token may have expired or been made "with scopes", and where to
  make a new one. Changing the board's settings without "Administer projects" in Jira says who
  to ask.

### Fixed

- Signing in to Jira works on a Mac whose Python came from python.org and trusts no certificates
  yet (`CERTIFICATE_VERIFY_FAILED`). Slate then uses the certificates the Mac itself trusts.
  Certificate checks are never switched off. A certificate problem it can't solve says how to fix
  it (Install Certificates, another Python, or `SSL_CERT_FILE` for a company proxy). Windows and
  Linux use their system certificates as before.
- Every sign-in hint now says to run `jira login` in a separate terminal window. The agent's `!`
  prompt can't type answers, so the login can't run there.
- The board page follows the board. `jira connect` and `jira disconnect` restart a running board
  page server on its port, so the open page shows the board from its new place (reload it).
  `serve --ensure` also restarts a server that shows the board from its old place, or that
  doesn't say where its board lives (one started by an older Slate). `kanban/.slate-serve.json`
  and `/api/info` now say where the board lives (`storage`).
- A restarted board page gets its usual port back. On macOS and Linux, connections closed a
  moment ago made a free port look taken, so the page moved to the next port for a minute. On
  Windows, a port another program listens on for every address (`0.0.0.0`) is still seen as taken.
- `serve --ensure` no longer calls a slow board page "stale". On a Jira board the page checks Jira
  before it answers, so `--ensure` gave up on it, dropped its record, and `serve --stop` then
  couldn't find it. It now waits for a slow page.
- The guard no longer refuses reading the board over HTTP with `curl -o FILE` or `wget -O FILE`
  (for example `curl -s -o /dev/null http://127.0.0.1:8088/tickets.json` after restarting the
  board page). Downloading over `kanban/tickets.json` itself is still refused.

### Security

- The Jira login (`~/.slate/credentials.json`, owner-only permissions, or `SLATE_JIRA_EMAIL` /
  `SLATE_JIRA_TOKEN`) is typed by the person in their own terminal and never printed. The
  guard hook now stops agents from reading or changing it, by Read, Grep, Bash, PowerShell,
  Edit or Write in Claude Code, `view` in Copilot CLI, and read, edit or shell in OpenCode.
- Only `https://` Jira sites are accepted (plain `http://` only for localhost).
- `SLATE_JIRA_EMAIL` / `SLATE_JIRA_TOKEN` are sent only to Jira Cloud sites (`*.atlassian.net`), unless
  `SLATE_JIRA_SITE` names another site. A `Jira site:` line in a cloned repo can't send them elsewhere,
  and a redirect to another host is refused rather than followed with the login.
- The guard also stops searches over the home folder, `~/.slate` in any form, and commands that print
  every environment variable (`env`, `printenv`, `export -p`, PowerShell's `env:` drive).

### Upgrade notes

Run `/slate:upgrade` in each project. It asks where the board should live and, optionally, who is
on the team. A board that stays local needs nothing else and makes no Jira calls. To move a
board into Jira, each person runs `python3 kanban/board.py jira login` once in their own terminal,
then `jira connect --dry-run` shows the move before anything changes. In OpenCode, the upgrade
refreshes `.opencode/plugins/slate/`; restart OpenCode afterwards.

## 0.5.0 — 2026-11-23

Board schema **3** (unchanged).

### Highlights

- **OpenCode V2 is now a first-class Slate host.** The same skills, board and one-time unlock work
  in OpenCode 2.x alongside Claude Code and GitHub Copilot CLI. `/slate:init` copies a local plugin
  into the project, so there is no npm package and nothing to install globally.
- **The guard holds in OpenCode too.** Direct edits to `kanban/tickets.json` are denied with the
  actionable `fix:` message. OpenCode cannot tell a human card click from `--auto`'s automatic
  reply, so unlocks are approved only by a code the user types in their own terminal; one unlock
  allows exactly one edit.

### Added

- **OpenCode V2 support** for the whole plugin: all seven skills (`/slate-init`, `/slate-plan`,
  `/slate-work`, `/slate-review`, `/slate-status`, `/slate-sync`, `/slate-upgrade`), the session
  status line, the write guard and the one-time unlock.
- OpenCode-only files at `plugins/slate/opencode/` — a dependency-free `index.js`, its
  `package.json` and seven command stubs. `/slate:init` assembles those with the installed
  plugin's skills, guard, board assets, templates, upgrades, reference, CHANGELOG and
  `plugin.json` into `.opencode/plugins/slate/`, and adds `SLATE.md` to `opencode.jsonc`.
- `scripts/assemble_opencode.py`: a stand-alone OpenCode install from a release download/clone, with
  `--project` and `--global` paths; no Claude Code, Copilot or npm install is needed.
- `guard_tickets.py --opencode`: a JSON-in/JSON-out dialect for OpenCode permission decisions.
- `TEST.md` level 6: an OpenCode-in-tmux hands-on check, including the refusal of agent-run
  unlocks, one unlock = one edit through the second-pane typed code, and the board server.

### Changed

- `board.py unlock` now explains the typed-code path in the user's own terminal when it runs inside
  OpenCode; Claude Code and Copilot CLI messages are unchanged.
- `CLAUDE.md` / `AGENTS.md` now describe the three hosts and the new plugin folder.

### Fixed

- Skill registration uses the same `slate-*` names as the command stubs, so "use the slate-init
  skill" resolves in OpenCode.
- OpenCode's `unlock` output now prints the reason and says plainly that the permission card is not
  used; the skills and the project template tell the agent to ask the user, not run `unlock` itself.
- OpenCode finds its Python interpreter once at setup (`py -3` first on Windows) and caches the
  board status line for ~30 s, instead of probing and running `board.py next` on every hook call.
- The OpenCode context line is composed into the existing system text as one part, instead of
  adding a part on every model call; title-generation calls are not touched.
- Init/upgrade now work from a real install, where only `plugins/slate` exists: they assemble the
  OpenCode folder from the installed plugin plus `plugins/slate/opencode/`, and stop with an
  actionable error if the OpenCode files are missing. Windows/PowerShell copy steps are included.

### Security

- An agent in OpenCode could previously approve its own unlock: `opencode run --auto` replies
  `once` to every permission card, and the post-tool hook activated the unlock. The plugin now
  refuses every unlock command from the agent (plain, chained or split by OpenCode) and registers
  no activation hook, so only the code typed by a person in their own terminal can unlock a board.

### Upgrade notes

Run `/slate:upgrade` in each project (in OpenCode use `/slate-upgrade`). It refreshes
`.opencode/plugins/slate/` and `.opencode/commands/slate-*.md`, and adds `"SLATE.md"` to
`instructions` in `opencode.jsonc` without dropping your other settings. No board migration is
needed and no global OpenCode config is touched.

## 0.4.0 — 2026-10-09

Board schema **3** (unchanged).

### Highlights

- **GitHub Copilot CLI:** Slate now works in Copilot CLI as well as Claude Code. It's the same
  plugin, with the same commands (`/slate:plan`, `/slate:work`, …), hooks and board, so one team
  can use both tools on one board. Install with `copilot plugin marketplace add Zidane786/slate`
  and `copilot plugin install slate@slate`.
- **The guard holds in Copilot, even in Autopilot with Allow all:** direct edits to
  `kanban/tickets.json` are blocked, and a `board.py unlock` still needs your Yes on Copilot's
  approval card.

### Added

- **Copilot CLI support** for the whole plugin. Verified by hand in Copilot CLI 1.0.94:
  - The skills appear as `/slate:init`, `/slate:plan` and so on. Copilot's own `/plan` and
    `/review` are separate commands.
  - The session-start status line reaches Copilot.
  - The guard blocks Copilot's edit tool, which sends one patch that can touch several files.
  - Refusals tell Copilot the fix ("Change tickets through kanban/board.py…"), not just "hook
    exited with code 2".
  - `board.py unlock` asks for approval on Copilot's "Hook permission request" card. The card
    shows in every interactive mode, including Autopilot with Allow all. A non-interactive
    `copilot -p` run refuses it, and you type the code in your own terminal instead.
- **Windows hooks for Copilot CLI:** each hook has a PowerShell command that runs the new
  `hooks/run.cmd` launcher, which finds `py -3`, `python` or `python3`. When no Python is found,
  the hook is skipped rather than blocking every tool call.
- **PowerShell commands are guarded:** `Set-Content`, `Out-File`, `Copy-Item`, `Remove-Item`,
  `[IO.File]::WriteAllText` and the like on `tickets.json` are blocked. This covers Copilot on
  Windows, and Claude Code's PowerShell tool too.

### Changed

- `board.py unlock` names the tool you're actually in: "Approve it in Copilot CLI's permission
  card…" inside Copilot. The Claude Code text is unchanged.
- The skills say "filled in by Claude Code or Copilot CLI", look for `kanban/board.py` in the
  project rather than the plugin folder, and give the Copilot update commands
  (`copilot plugin update slate@slate`, then `/restart`) next to Claude Code's.
- Claude Code's behaviour is unchanged. Refusals there still exit 2 with the reason on stderr,
  and the session-start line is still plain text.

### Upgrade notes

Update the plugin. Nothing in the project has to change: the board files only change their
version number. `/slate:upgrade` offers to replace the old "Copilot CLI support: planned" line
in `SLATE.md`.

## 0.3.0 — 2026-09-27

Board schema **3**. Older boards keep working; `/slate:upgrade` (or `board.py migrate`) adds
the new state by adding only.

### Highlights

- **Cancelled:** a built-in state for work you've decided not to do. It never counts as done,
  and it doesn't block the tickets that depend on it.
- **State behaviours for any state:** "resolves dependencies", "reachable from any state",
  "counts as done / left out / open", "finished", "tell dependents", "folded column" — so a team
  can add its own states like **Won't fix**, **Duplicate** or **On hold** that behave exactly as
  it wants.

### Added

- **Cancel a ticket:** `board.py cancel ID --reason "why"` (or move it to Cancelled on the board
  page, or "Cancel ticket…" in the drawer). Allowed from any state — no workflow or dependency
  rule applies — and a reason is always required. The ticket is finished: `/slate:work`, `next`
  and `list` never pick it.
- **Dependents aren't blocked:** a ticket that depends on a cancelled one can still move on, up to
  Waiting for merge and Done. Each dependent gets a note: "depended on GURU-046, Cancelled:
  <reason>". The dependency link stays.
- **Undo:** `board.py uncancel ID --handoff "why"` moves it back to where it was (or `--to`), and
  notes each dependent. If a dependent already finished while it was cancelled, Slate asks first
  (`--keep-dependents` keeps them as they are and records why).
- **Progress shows it separately:** "P1 Reset 3/15 done · 1 cancelled" — cancelled tickets are
  left out of the total.
- **Board page:** a Cancelled column after Done, folded by default; cancelled cards are muted and
  struck through; "Cancel ticket…" and "Undo cancel" actions in live mode.
- **Per-state behaviours** (`edit-status NAME flag=value`, inherited with `add-status … --like`):
  `resolves_deps`, `from_any`, `progress=done|excluded|open`, `terminal`, `notify_dependents`,
  `folded`. Done and Cancelled are simply states with these switched on. Example:
  `board.py add-status wontfix --after done --like cancelled --label "Won't fix"`. States and
  their behaviours are set up from the command line or by Claude (after showing you and asking),
  never from the board page.

### Changed

- New boards have 9 states by default: Cancelled comes after Done.

### Upgrade notes

`/slate:upgrade` replaces the board files and migrates the board to schema 3: it adds the
Cancelled state after Done (a state already named "cancelled" becomes the built-in one), then,
with your OK, regenerates the `## Workflow` section of `SLATE.md`. Nothing is removed.

## 0.2.2 — 2026-09-27

Board schema **2** (unchanged).

### Highlights

- **Per-state dependency rule:** say which states a ticket's dependencies must be in before a
  ticket can move into each state. By default, tickets in the same PR no longer block each other
  on the way to **Waiting for merge**.
- The live board page now acts as **you** everywhere, so a ticket you took from the page can be
  moved, ticked and noted by you.

### Added

- `edit-status NAME deps=a,b` (and `add-status … --deps a,b`): the states — or roles — a ticket's
  dependencies must be in before a ticket may move into NAME. `deps=none` turns the check off for
  that state; `deps=` goes back to the default. Defaults: In progress, Review and User testing
  need dependencies Done (`--ignore-deps "why"` still overrides); **Waiting for merge accepts
  dependencies in Waiting for merge or Done**; Done needs them Done. `check`, the board page's
  allowed moves, `export --json --statuses`, `/api/info` and `workflow --markdown` all follow the
  same rule.

### Fixed

- **Board page acted as the git branch, not you:** "Take" claimed a ticket with your name, but
  moves, ticks, user tests and notes were sent without it, so the server refused your own move
  ("being worked on by <name>, not by <branch>"). Every write from the page — and the check of
  which moves are allowed — now carries the same saved name. Moving, promoting and releasing
  check who's on the ticket; ticks, user tests and notes stay open to anyone (they record
  evidence, as on the command line), so you can test a ticket an agent's branch is working on.
- **Tickets in the same PR deadlocked before Waiting for merge:** moving to Waiting for merge
  required every dependency to be Done, but a fix ticket in the same PR is only Done after the
  merge. Waiting for merge now accepts dependencies in Waiting for merge or Done; Done still
  needs them Done.

### Upgrade notes

`/slate:upgrade` replaces the board files (0.2.1 → 0.2.2) and, with your OK, regenerates the
`## Workflow` section of `SLATE.md` (it gains a "Dependencies must be in" column). The new
dependency defaults apply automatically, and existing boards stay valid.

## 0.2.1 — 2026-09-26

Board schema **2** (unchanged).

### Highlights

- **Clone and go:** every Slate project now carries the settings that give anyone who clones it
  the Slate plugin, kept up to date automatically.
- Slate offers to update your plugin for you when a teammate has already upgraded the board.

### Added

- **Everyone who clones a Slate project gets Slate:** `/slate:init` (and `/slate:upgrade` for
  existing projects) always adds Slate to the **project's** `.claude/settings.json` (in the repo;
  never your user settings) — the `slate`
  marketplace with `"autoUpdate": true` and `slate@slate` enabled — merging with existing
  settings. After the folder-trust prompt, Claude Code loads Slate and keeps it updated. If
  `.claude/settings.json` is ignored by git, Slate says so and leaves `.gitignore` alone.
- `doctor` reports `team-settings-missing` (setup), and notes `team-settings-ignored` without
  counting it as a problem.
- When the project's board is newer than your plugin (a teammate upgraded), Slate offers to run
  `claude plugin marketplace update slate` and `claude plugin update slate@slate` for you, then
  asks you to `/reload-plugins`.

### Changed

- Install and update steps in the README, plugin README and release notes: install/upgrade first,
  every command in a code block, accurate plugin-update and auto-update steps.

### Fixed

- The guard blocked shell commands that only **mention** a protected file while writing a
  different one — for example adding the `kanban/.slate-unlock*.json` lines to `.gitignore`
  (which `/slate:init` does) or a `kanban/tickets.json` line to `.gitattributes`. It now checks
  what a redirect or `tee` actually writes; writing `tickets.json` or the unlock files themselves
  is still blocked.
- Scripts used by CI and releases print UTF-8 on Windows (a `→` crashed them on Windows
  runners); a new test keeps every Slate script UTF-8-safe.

### Upgrade notes

`/slate:upgrade` replaces the board files (0.2.0 → 0.2.1) and adds Slate to the project's
`.claude/settings.json` if it's missing (the project file, never your personal settings). Commit
that file so people who clone the repo get Slate.

## 0.2.0 — 2026-09-26

Board schema **2**. Older boards keep working; `/slate:upgrade` (or `board.py migrate`) upgrades
them by adding only. Most of this release came from using Slate on a real project with about 60
tickets, stacked PRs, parallel agents and git worktrees.

### Highlights

- **Live board page:** `board.py serve` — drag cards, tick items, pass user tests, add notes in
  the browser and they save to the board, through the same checks as the commands.
- **Branches and merges that just work:** a git merge driver merges `tickets.json` ticket by
  ticket; `diff`, `sync`, `copy-to` and board-of-record warnings keep worktrees in step.
- **Your own columns and workflow:** custom states with roles, optional "can only come from"
  rules, per-state note rules.
- **Safe parallel work:** claims ("who's on it") and a write lock so agents never collide.
- **A new "Waiting for merge" column**, ticks with evidence, bug tickets, and a supervised
  one-edit unlock for rare hand fixes.
- **Runs on Windows, macOS and Linux**, tested on all three.

### Added

**Planning and editing tickets**

- `edit-phase ID name=… goal=… demo=…` changes a phase after it was created.
- `rename-phase OLD NEW` changes a phase id and moves its tickets with it.
- `remove-phase ID [--move-to OTHER]` removes a phase (refused while tickets use it, unless
  they're moved).
- `reorder-phases` sets the order phases are shown in.
- **Unscheduled phases** (`add-phase … --unscheduled`, e.g. `BACKLOG`) for someday ideas:
  `next`, `list` and `/slate:work` skip them; they show last and folded; phase ids don't need
  a P-number.
- `edit ID description+="…"` appends to a text field (also `summary`, `story`, `technical`,
  `visual`) instead of replacing it.
- **Bug tickets:** `new --bug --fixes ACME-004` labels it `bug` and `fixes-ACME-004`, ranks it
  before the ticket it fixes and makes that ticket wait for it; `--reopen` (with your OK) for a
  fixed ticket that was already done.
- `edit … --rerank` moves a ticket after its dependencies automatically.
- `set ID STATUS --ignore-deps "why"` for stacked work (up to Review / User testing; Waiting for
  merge and Done stay strict); the reason is kept in the ticket's history.
- **Bulk changes:** `set ID1,ID2 …`, `link ID1,ID2 --pr URL`, `edit ID1,ID2 …`, `note ID1,ID2 …`
  — all or nothing.
- `export --json` with `--phase`, `--status`, `--label`, `--area`, `--drafts`, `--removed`,
  `--statuses`, so agents never read `tickets.json` directly; the same filters on `list` and
  `status`.
- `check --quiet-optional` (or `set-meta check_quiet_optional:=true`) hides optional-field
  warnings and says how many.
- **Ticks with evidence:** `check-item ID acceptance|test N --evidence "…"` / `uncheck-item`;
  `show` and the board show each ticked item with its evidence.
- **Waiting for merge:** new `merge_ready` status and column. Reached only after user tests pass
  and the commit (and PR, when there's a remote) are linked; `done` then needs the PR marked
  merged (`link ID --pr-state merged`) or your OK to close without one (`--no-pr "why"`).
- `remove` / `restore` (archive in `meta.removed`; ids never reused), `unlink` (a wrong commit or
  PR link), `usertest ID N reset`, `note ID "…"` (history note without a status change),
  `set-meta priorities:=[…]`.

**Columns and workflow**

- **Custom states with roles:** `add-status NAME --after X --like ROLE [--label … --note …]`,
  `rename-status`, `edit-status NAME label=… role=… from=… note=…`, `reorder-statuses`,
  `remove-status [--move-to]`. Rules follow roles, so renamed or added columns keep working.
- **Optional workflow rules:** per-state `from=` lists or `set-meta workflow=strict|free`; a
  refused move names the next allowed step; moving back needs a note.
- **Per-state note rule:** whether moving into a state needs a note for the ticket's history
  (`--note required|optional`); defaults: Review, User testing, Waiting for merge, Done.
- `flow` shows the moves your tickets really made and suggests rules; `workflow --markdown`
  generates the `## Workflow` section of `SLATE.md`.

**Branches, worktrees and merges**

- `diff OTHER` compares with a file, folder, git ref or worktree (rank-only changes and history
  dates ignored).
- `sync --from OTHER [--dry-run --only --prefer]` brings another board's changes in through the
  normal checks.
- **Merge driver:** `merge-driver` + `install-merge-driver` (`.gitattributes`:
  `kanban/tickets.json merge=slate text eol=lf`) — field-level merges, only real conflicts
  reported.
- **Board-of-record warnings** when writing from a secondary worktree, outside
  `SLATE_BOARD_OF_RECORD`, or behind the default branch's board.
- `copy-to PATH` / `export-file` writes a checked copy, refusing to overwrite newer changes
  unless `--force`.
- **Repair writes:** a broken board accepts writes that fix errors and add none.

**Parallel work and health**

- **Claims:** starting a ticket records who's on it (branch or `--as`); `next`/`list` skip
  others' tickets; `claim`, `release`, `--take-over "why"` (with your OK).
- **Write lock** (`kanban/.slate-write.lock`) so simultaneous writes never lose data;
  `unlock-write` clears a stale lock.
- `doctor [--json --brief --against]`: one health report, each problem with a code, a kind
  (`setup` → `/slate:upgrade`, `tickets` → `/slate:sync`) and a fix.

**Board server and board page**

- `board.py serve [--ensure --status --stop --port --strict-port --host --open --idle-exit]`:
  serves the board plus a token-protected local API; `--ensure` starts it once and reuses it
  (even one you started yourself), picks a free port, stops after 8 idle hours. Skills start it
  automatically unless `SLATE.md` says `Board server: off`.
- **Live mode:** every board-page action saves — drag / status, ticks, user test Pass / Fail /
  Clear, notes, Promote, Take / Release; disallowed moves are greyed with the reason.
- **View-only mode** (opened any other way): changes marked "local only", plus "Copy as
  board.py commands" (grouped, safe order).
- **Auto-refresh:** polls every 5 s while visible (30 s when idle, conditional requests), keeps
  your place and open ticket, shows "Board updated".
- Folding phases (empty ones folded, unscheduled last); card chips for PR, `bug`, `fixes …`,
  "blocked by …", "on: …"; custom column titles; panels for removed tickets and unlock history;
  compact banners for doctor, unlock and preview.

**Skills, setup and docs**

- **New `/slate:sync` skill:** differences in plain words, sync with your yes, merge conflicts
  one at a time, repairs, claims across branches.
- **`/slate:init` asks more:** parallel work and board of record, repo address, `BACKLOG`
  phase, who merges PRs, Python command, board server and port, columns and workflow rules
  (recommended, shown as a picture first).
- **Upgrades explain themselves:** `upgrades/<version>.md` ("What's new" + steps);
  `/slate:upgrade` shows it first, runs each step with your OK, records a dated `## Slate
  updates` line in `SLATE.md`, and runs `doctor` until healthy.
- **Shared command reference** (`reference/commands.md`) linked by every skill; a test keeps
  docs and board.py in step.
- `SLATE.md` gains `Python:`, `Board server:`, `Board port:`, `## Workflow` and
  `## Slate updates`.
- Agents always add a note for the ticket's history on their own status moves.

**Unlock (supervised escape hatch)**

- `board.py unlock --reason "…"` / `lock`: approval is Claude Code's own permission card in
  Manual, Accept edits and Auto mode, or a code you type in your own terminal (works over SSH
  and in tmux). Refused in Plan, Bypass permissions and Don't-ask mode. **One unlock = one
  direct edit**, expiring after at most 30 minutes; every step logged in `meta.unlock_log`.

### Changed

- Hooks run through `hooks/run.sh`, which finds `python3`, `python` or `py -3`; fix lines print
  the Python command that ran board.py.
- Skills speak in roles (not column names), create the ticket branch before claiming, respect
  claims and workflow rules, and allow the `python3`, `python` and `py -3` forms.
- `/slate:work` stops at Waiting for merge and closes only after you confirm the merge.
- `/slate:status` shows waiting-for-merge tickets, claims, unscheduled and archived counts,
  the workflow mode, doctor's summary and the board link; `/slate:review` and `/slate:status`
  read tickets via `export --json`.
- `install-merge-driver`'s `.gitattributes` line now includes `text eol=lf` (older lines are
  updated).
- `board.py check` calls older tickets "older-format ticket (no summary/story)".

### Fixed

- Repeating `--labels a --labels b` on `new` kept only the last value; all values are kept now.
- The guard treated any `open(` in a Bash command as a write, blocking read-only commands like
  `python3 -c "json.load(open('kanban/tickets.json'))"`.
- Changing `depends_on` to a later-ranked ticket failed with no way forward; the error now
  offers `--rerank`.
- Done tickets showed their checklists as 0/N ticked on the board page.
- **Windows:** `serve --ensure` thought free ports were taken (a refused connect is slow there);
  ports are now checked by binding first.
- **Windows:** hook messages reached Claude Code garbled; hooks and board.py now read and write
  UTF-8.
- **Windows:** `tickets.json` showed as changed after every write (CRLF checkouts); files are
  written with LF and `.gitattributes` keeps them that way.
- A slow-to-answer web server on the board port was reported as "port taken" instead of "not a
  Slate server".
- The board page no longer logs a "not found" error every 5 s when there is no preview.

### Security

- The guard now also blocks direct writes via `curl -o`, `wget -O`, `rsync`, `sponge`,
  `shutil.copy`/`move`, `os.replace`/`rename` and `Path.replace`/`rename`, and matches file names
  case-insensitively (macOS and Windows file systems).
- The unlock files and the write lock can't be written directly; an agent alone can only request
  an unlock.
- The board server listens on 127.0.0.1 by default (loud warning otherwise), checks Host/Origin,
  requires a per-run token for writes, and serves only files inside `kanban/`.

### Removed

- Nothing removed. The desktop pop-up approval that was considered for the unlock was not
  shipped (it can't work over SSH); its design is archived in the repo under `docs/archive/`.

### Upgrade notes

`/slate:upgrade` shows "What's new", then asks before each step:

- migrates the board to schema 2 (adds the Waiting for merge status; nothing is removed);
- installs the merge driver (every clone runs this once; `.gitattributes` is committed, the git
  config isn't);
- adds the new `.gitignore` lines (`kanban/.slate-unlock*.json`, `kanban/.slate-write.lock`,
  `kanban/.slate-serve.json`, `kanban/.slate-serve.log`);
- adds the new `SLATE.md` sections (`## Workflow`, `## Slate updates`, `Python:`, `Board server:`,
  `Board port:`);
- offers custom columns and workflow rules (default: keep as is), a `BACKLOG` phase and the repo
  address;
- runs `doctor` until it reports no problems.

After upgrading, open the board with `python3 kanban/board.py serve` (live mode); the old
`python3 -m http.server` still works as view-only. Copilot CLI support is planned, not included.

## 0.1.0 — 2026-09-26

First release. Board schema **1**.

### Highlights

- Plan ideas into plain-language tickets on a kanban board inside your repo, then build them one
  ticket at a time with tests, review, your own check, and the commit/PR recorded on the ticket
  — always with a human in the loop.

### Added

- **Plugin and marketplace:** `/plugin marketplace add Zidane786/slate`,
  `/plugin install slate@slate`.
- **Six commands:** `/slate:init`, `/slate:plan`, `/slate:work`, `/slate:review`,
  `/slate:status`, `/slate:upgrade`.
- **Board page** (`kanban/index.html`): board and implementation-order views, plain-language
  ticket drawer (summary, story, picture, done when, try it yourself, automated tests, details,
  collapsed technical notes, history), Draft and User testing columns, "needs you" badge, and a
  preview of unsaved tickets from `kanban/preview.json`.
- **`kanban/board.py`**, the only writer of `tickets.json`: `init`, `next`, `list`, `show`,
  `status`, `check`, `version`, `new`, `add` (batch files, `--dry-run` preview, `--as-draft`),
  `batch-check`, `discard-preview`, `set`, `edit`, `rerank`, `promote`, `add-phase`,
  `usertest`, `link`, `set-meta`, `upgrade`, `migrate`. Every write is validated and atomic.
- **Tickets for non-developers:** plain title and summary, story, visual, "When …, then …" test
  scenarios, required user tests for anything visible.
- **Drafts:** saved-but-unfinished tickets that `/slate:work` never picks.
- **Human in the loop:** `/slate:work` builds one ticket per request and stops.
- **Code on the ticket:** `link` records commits and the PR; `done` needs a linked commit (and a
  PR when there's a remote), or `--no-code` / `--no-pr` with your OK.
- **Actionable errors:** every refusal prints `fix:` lines or `ask the user:`.
- **`SLATE.md`:** living per-project context written by `/slate:init`.
- **Hooks:** a session-start board summary, and a guard blocking direct edits to
  `kanban/tickets.json`.
- **Versioning:** every copied file carries its version; skills offer `/slate:upgrade` when the
  board is behind the plugin.

### Upgrade notes

First release — nothing to upgrade from.
