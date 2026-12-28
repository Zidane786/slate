# Slate: design spec

Date: 2026-09-26 · Status: approved 2026-09-26 · Origin: generalised from the Forge build kit
(`forge/kanban/` + `forge/.claude/skills/forge-*`).

## 1. What Slate is

Slate is a Claude Code plugin that gives any project two things:

1. **A way to plan.** You brainstorm an idea with Claude in plain language, with examples and
   pictures, and it turns into well-written tickets on a local kanban board.
2. **A way to build.** Claude picks the next ready ticket, builds it, tests it, gets it
   reviewed, asks you to try it yourself when there is something to see, and writes a
   handoff note, then moves on.

The board is the Forge kanban (`index.html` + `tickets.json`), made project-neutral. It is
installed once as a plugin and set up per project with `/slate:init`. It never rebuilds the
board per project and never stores project knowledge inside the plugin.

**Not Slate:** a hosted service or a database. Everything is files in the project's repo, except
that since v0.6 a team may choose to keep the board in a Jira project (decision 27).

### Success looks like

- In a brand-new repo: install plugin → `/slate:init` → `/slate:plan "password reset"` →
  tickets on the board a non-developer can read and understand → `/slate:work` builds them in
  order, and asks the user to try UI tickets before closing them.
- The same board UI, the same commands and the same rules in every project; only the project
  name, prefix, commands and review checks differ, and those live in the project's own files.
- Forge could switch to Slate later with no ticket loss (separate step, out of scope here).

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| 1 | Name **Slate**; plugin, marketplace and repo all `slate` (`github.com/Zidane786/slate`). Commands `/slate:init`, `/slate:plan`, `/slate:work`, `/slate:review`, `/slate:status`, `/slate:upgrade` (v0.2 adds `/slate:sync`). | Short, neutral, "a clean slate of tickets". |
| 2 | Own board only (`tickets.json` + `index.html`). No Jira. *(v0.6: Jira is an optional place to keep the same board, decision 27; v0.7: so is Plane, decision 32; the local board stays the default.)* | Full control over fields and flow; no account needed. |
| 3 | Delivered as a Claude Code plugin; the repo is its own marketplace (the Plannotator pattern). | One install, versioned updates. |
| 4 | Installed once at user level; `/slate:init` per project **copies** the board and script into `kanban/`. | Teammates without the plugin can still open the board and run the script. |
| 5 | Skills only, no `.claude/commands/`. Skills are slash commands and can bundle files. | Current Claude Code format. |
| 6 | Slate's project context lives in **`SLATE.md`** at the repo root, written by `/slate:init`, never in the plugin. `CLAUDE.md` / `AGENTS.md` belong to the agent harness: Slate reads them for anything `SLATE.md` doesn't say, creates them only if missing, and never edits existing ones. | Slate's settings stay in one file Slate owns; the harness files stay yours. |
| 7 | Every ticket change (create, edit, rerank, status, user test) goes through `kanban/board.py`. Nobody hand-edits `tickets.json`; a plugin hook blocks Claude's Edit/Write on it. | Validation on every write; the board can't be broken. |
| 13 | **Human in the loop.** `/slate:work` builds one ticket per request: the one named, or the suggested next one after the user says yes. It stops after closing it and continues only on an explicit ask ("keep going", "next 3"). It never starts other tickets while waiting for a user test. | The user decides what gets built and when. |
| 14 | Tickets record their commits and PR (`commits`, `pr` fields) via `board.py link`; `/slate:work` links every commit and the draft PR it opens. The board shows them under "Code changes". `set ID done` refuses without a linked commit (verified in git), and without a PR when the repo has a remote; `--no-code "why"` / `--no-pr "why"` are the recorded escape hatches. | Anyone reading a card can jump to the code that did it, and nothing is "done" without code to show for it. |
| 12 | Every Slate-owned file carries its version (`board.py`, `index.html`, `SLATE.md`, `tickets.json` meta). Each skill compares it with the plugin's version first and offers `/slate:upgrade` when the project is behind. | Copied files can't silently fall out of date. |
| 8 | Folder name is always `kanban/` at the repo root. | One fixed place for skills; Forge already uses it. |
| 9 | Tickets are written for a non-technical reader first; technical detail is kept in its own collapsed section. | The user must be able to read and understand every card. |
| 10 | Tickets that change something a person can see or click must be tried by the user before they close. | Tests pass is not the same as "it works for me". |
| 11 | No project-level skills by default. `init` creates one only for a real extra command the project needs (Forge's seeded-bug E2E is the example). | YAGNI; the generic procedure is in the plugin. |
| 15 | *(v0.2)* A seventh skill, **`/slate:sync`**, sorts boards out across branches and worktrees (doctor → diff → explain → `sync --dry-run` → yes → `sync`; merge conflicts one at a time; repairs). Commands: `diff`, `sync`, `merge-driver` + `install-merge-driver`, `copy-to`; a board of record with warnings. | Parallel agents and stacked PRs made board copies drift; the user decides every change. |
| 16 | *(v0.2)* **Live board page:** `board.py serve` serves `kanban/` plus a local JSON API that calls the same code paths as the CLI (never writes JSON itself). 127.0.0.1 by default, per-run token on writes, `via: "board page"` in history. `serve --ensure` starts it once in the background and reuses it; skills run it in step 0 unless `SLATE.md` says `Board server: off`. Any other way of opening the page is view-only with "Copy as board.py commands". | Clicks on the board should count, without a second writer or a hosted service. |
| 17 | *(v0.2)* **States, roles, rules.** Statuses are configurable (`add-status`, `rename-status`, `edit-status`, `reorder-statuses`, `remove-status`); each has one of the eight built-in roles and every rule keys off the role. Optional path rules (`meta.status_from`, `set-meta workflow=strict|free`); default: no rules. Per state, whether a move into it needs a note for the ticket's history (`--note required|optional` / `note=`; defaults: required for review, user_testing, merge_ready, done; backward moves under rules always). `flow` shows observed transitions to recommend rules; `workflow --markdown` writes SLATE.md's `## Workflow`. Skills speak in roles. | Teams work differently (QA columns, strict review) but the loop and gates must keep working. |
| 18 | *(v0.2)* **Claims:** `set ID in_progress` claims the ticket for the current git branch (`claimed_by`); others' `next`/`list` skip it; touching it needs `--take-over` with the user's OK. `/slate:work` creates the branch before claiming. | Several agents at once must not pick the same ticket. |
| 19 | *(v0.2)* **Write lock:** every board write holds `kanban/.slate-write.lock` (O_EXCL, ~10 s wait); `unlock-write` removes only a stale lock. **Repair writes:** a broken board accepts writes that remove errors and add none. | Parallel writers never lose data; a broken board can be fixed with commands. |
| 20 | *(v0.2)* **`doctor`:** local health checks with a code, a kind (`setup` → `/slate:upgrade`, `tickets` → `/slate:sync`) and fix lines; `--brief` feeds the session-start line. | One place that says what's wrong and which skill fixes it. |
| 21 | *(v0.2)* **Upgrades explain themselves:** `upgrades/<version>.md` = "What's new" in plain words + idempotent steps; `/slate:upgrade` shows What's new first, runs each version's steps in order, records a line in SLATE.md's `## Slate updates`, runs `doctor` until healthy. `reference/commands.md` lists every command for agents; every skill links it. | Agents learn from the plugin at once; projects learn through a supervised, repeatable upgrade. |
| 22 | *(v0.2)* **No board action needs a hand edit** (`remove`/`restore`, `unlink`, `usertest … reset`, `note`, bulk `edit`, `set-meta priorities`). The one exception, `unlock`, is approved on the agent tool's own permission card (Manual / Accept edits / Auto) or by a code typed in the user's own terminal (Plan / Bypass / Don't-ask); one unlock = one edit. GitHub Copilot CLI uses the same unlock on its own approval card, in every interactive mode (added in v0.4, decision 24, §8.2); OpenCode V2 requires the user to type the code in their own terminal, because an "Allow once" card reply is indistinguishable from `--auto`'s automatic reply (added in v0.5, decision 26, §8.3). | The guard stays absolute without dead ends. |
| 23 | *(v0.2)* **Human in the loop is unchanged:** one ticket per request, `merge_ready` then stop, done only after the user says the PR is merged, never merge, every board-shape change (states, rules, removals, syncs) asked first. | The additions give the user more control, never less. |
| 24 | *(v0.4)* **One plugin for Claude Code and GitHub Copilot CLI.** Copilot CLI loads the same `.claude-plugin/` manifest, skills (`/slate:plan` …) and Claude-format `hooks.json`; the hook scripts adapt to Copilot's input and output (§8.2). No second plugin folder. VS Code Copilot Chat: not yet (its local agent ignores matchers and uses other tool names). | One copy to maintain and version; both tools share one board. Verified by hand in Copilot CLI 1.0.94, including Autopilot + Allow all. |
| 26 | *(v0.5)* **OpenCode V2 is a third host, with a local plugin folder.** OpenCode has no `hooks.json` and no Claude-style payload, so `plugins/slate/opencode/` ships a dependency-free `index.js`, `package.json` and `slate-*.md` command stubs. `/slate:init` assembles those with the installed plugin's skills, guard, board assets, templates, upgrades, reference, CHANGELOG and `plugin.json` into `<project>/.opencode/plugins/slate/`, and adds a `SLATE.md` instruction to `opencode.jsonc`; no npm package, no global config. The same assembly is available stand-alone via `scripts/assemble_opencode.py --root <release>/plugins/slate` (`--project` or `--global`), so OpenCode needs no Claude Code or Copilot install. Hosts share one board and one unlock contract. OpenCode V1 is deliberately out of scope (a dual `main`/`exports` npm entry can be added later, as Plannotator does). | Full parity without a second source of truth for skills, guard rules or board logic; V2 APIs are the only ones tested. |
| 27 | *(v0.6)* **A board can live in Jira** (SLATE.md `Board source: local | jira | both`). `board.py` keeps one storage seam: `read_board` / `load_for_write` / `write_board` go to a Jira store when the source is `jira`. The store turns the difference between the board as read and as written into Jira REST v3 calls (urllib, Basic auth with email + API token; no MCP server or service). Every command, rule and message is unchanged, and validation runs before anything is sent. Ticket = issue, titled `[ID] Title` with labels `slate` and `slate-ID`, and Slate's full data in a hidden issue property (`slate`, split into parts over 30 KB). Board meta, phases and removed tickets are in a project property. Columns = Jira statuses (created, with global transitions, or mapped with `Jira statuses:`). Owner = assignee. Phase = epic. Notes = comments. Commits and PR = remote links. `remove` = label `slate-removed` (never deleted). Ids stay Slate ids; a Jira key is an alias. Pairing order is `Jira match:` (hidden data, key, label, title); tags that disagree are reported and the user is asked. **Jira wins** for a field changed in Jira (title, status, assignee, priority, epic, against the last values Slate saw). A move that skipped a Slate gate is reported with `ask the user:` and never undone. A move that breaks validation is put back and reported. Writes check that every issue they touch is unchanged since it was read, and rerun once on a conflict, so two claims have one winner. Credentials live in `~/.slate/credentials.json` (0600) or env vars, are typed by the person in their own terminal, and the guard hook blocks agents from them. `both` (a local board kept in step with Jira) is the next story (SLATE-002): `Board primary: jira | local` names the main board, which commands read and write first, looking in the other only for what it lacks; `kanban/tickets.json` stays committed in git; changes made offline or without Jira access sync to Jira; an id taken in Jira meanwhile is renumbered with every reference. Until then it behaves like `local`. Because the board's settings are a project property, connecting and changing settings (team list, phases, columns) need "Administer projects"; tickets need only Browse, Create, Edit, Transition, Assign, Comment and Schedule. Jira's search catches up a few seconds after a write, so the store sends `reconcileIssues` with the ids of issues this machine changed in the last 10 minutes (`~/.slate/recent.json`, ids only) and the next command always sees the last one's changes. `jira check` (read-only) reports all of this per person, and `/slate:init` in a clone of a Jira board runs a teammate's join (token without scopes, `jira login`, `jira check`, `add-member`) instead of setting up a board. | Teams working at once need one shared board. Jira is where many teams already are. Keeping `board.py` as the only writer keeps every gate. |
| 30 | *(v0.6)* **Jira issue types, per-type workflows and read-only sub-tasks.** A ticket is created as the issue type of its first label that has one (SLATE.md `Jira issue types: story=Task, epic=Initiative, bug=Defect, spike=Spike`; `bug=Bug` built in), else the story type (Story, else Task). A type the project lacks, or one whose workflow lacks a Slate column yet, falls back to the story type: never a failed create or an issue that can't reach its column. An issue whose type is changed in Jira to a mapped type (or that is adopted) gets that label. `jira check` reports a missing type as a `todo` with steps for the project's kind: team-managed has no REST API to add an issue type, so it gives the clicks; company-managed, a Jira admin's `jira statuses --create` (and `connect`) creates the global type if the site has none (`POST /rest/api/3/issuetype`, hierarchy level 0) and adds it to the project's issue type scheme (`PUT /rest/api/3/issuetypescheme/{id}/issuetype`; nothing to do on the default scheme, which has every type). Each issue type can have its own workflow, so the status setup also puts every Slate column, with a global transition, into each non-sub-task type's workflow that lacks it (`POST /rest/api/3/workflows`, then `/workflows/update` with only those workflows, 20 per request). Epic-level types are never created. Sub-tasks stay Jira's: `show` lists them (one search, `parent = KEY`), and nothing about them is stored, written, adopted or reported by `doctor`. | Teams file bugs as Bugs and split work into sub-tasks in Jira; Slate fits that without owning it, and a type added later never breaks a move. |
| 29 | *(v0.6)* **Only the AI tools the team uses.** `/slate:init` asks which AI coding tools people use and SLATE.md records it (`Agent tools: claude-code, copilot-cli, opencode`). Claude Code and Copilot CLI need no project files of their own; OpenCode's copied plugin folder (`.opencode/plugins/slate/`, `.opencode/commands/slate-*.md`) and `opencode.jsonc` are written only when `opencode` is listed (always when init runs inside OpenCode), and `/slate:upgrade` refreshes them only then. A project without the line keeps its OpenCode files if it has them and is asked once. | A repo nobody opens in OpenCode shouldn't carry OpenCode's files. |
| 28 | *(v0.6)* **Team members and owners.** `meta.members` (`name`, `roles`, `email`) and a ticket's optional `owner`, changed only through `members`, `add-member`, `edit-member`, `remove-member`, `assign`, `new --owner`. An owner (who should build it) differs from a claim (who is building it now). Planning suggests owners by role. On a Jira board, `me` is the signed-in Jira user, a new ticket is owned by its creator, and the owner is the issue's assignee. `next --mine` hides tickets owned by others. No schema bump (optional fields). Everyone on the list, matched to their account (SLATE-009): `add-member me` adds the person running it (Jira board: their Jira display name and login email, the stored sign-in's or `SLATE_JIRA_EMAIL`, never the token; local board: git's `user.name` and `user.email`, no email → none) and refuses when they are already listed (same email or name). On a Jira board `add-member` and `edit-member --email` must find exactly one Jira user assignable in the project (by email, else name; the same search `assign` uses), else refuse with who matched and save nothing; a local board makes no Jira call. `me` is matched to a member by email first (login email or the account's, or git's `user.email`), then name, wherever it is resolved (`assign --to me`, `new --owner me`, `next --mine`, `jira check`); on a Jira board the owner stays the signed-in account. `members --me [--json]` is the read-only "am I on the list?" for skills. `/slate:init` always asks who is on the team; a teammate joining a Jira board is asked only their role; `/slate:upgrade` asks when the list is empty; `/slate:work` and `/slate:status` offer `add-member me` once per conversation, never blocking. Without Administer projects, the refusal prints the exact `add-member` line for a project admin. | "The game developer does this" should pick a person; a shared board needs to say whose ticket it is. A list typed by hand drifts from Jira: a name that differs from the Jira name, or a typo in an email, would silently assign the wrong person or nobody, so each entry is checked once against a real account and "me" is found by email. |
| 31 | *(v0.6.1)* **Nothing Slate starts shows a window on Windows.** Every process Slate starts (`git`, the background board server, `board.py` from the session-start hook) passes `creationflags=NO_WINDOW` (`CREATE_NO_WINDOW` on Windows, 0 elsewhere). The background server gets its own hidden console and process group, never `DETACHED_PROCESS`: a process with no console makes Windows open a new console window for each console program it starts, so each `git` run while the page polls flashed on screen. `/api/info` asks `git` who you are at most every 10 s. `serve --ensure` restarts a server that runs an older Slate, so an upgrade replaces it. The window Claude Code itself opens for each plugin hook on Windows is outside Slate. | Windows users saw a window flash every few seconds while the board page was open, even after closing the terminal. |
| 32 | *(v0.7)* **A board can keep its tickets in Plane** (SLATE.md `Board source: plane`), on Plane Cloud or a self-hosted Plane, through the same storage seam as Jira (`read_board` / `write_board` → a `PlaneStore`). Commands, rules and messages are unchanged. No `Plane site:` line = Plane Cloud (`https://api.plane.so`; `app.plane.so` is read as Cloud); a self-hosted Plane is its own address (https, or http on this machine), same API path. Plane's v1 REST API with the `/issues/` paths over urllib (`X-API-Key`, every path ending in `/`), because every edition serves it (Cloud, Community and Commercial self-hosted); v2 and paid custom properties aren't used. **Only tickets live in Plane:** the board's shape (meta: team list, columns, rules, priorities; and phases) stays in the repo's `kanban/tickets.json` with an empty ticket list, so team and column changes travel through git and PRs like code, need no Plane admin, and the merge driver and `unlock` still apply; `init`, `diff` and `sync` say they aren't needed. Ticket = work item named `[ID] Title` (`external_source: slate`, `external_id` = the id), label `slate`; state = column (by name, `Plane statuses:` overrides; missing ones created in a group per role: draft/backlog → backlog, ready → unstarted, in progress/review/user testing/waiting for merge → started, done → completed, cancelled → cancelled); assignee = owner and claim; priority P0–P3 → urgent/high/medium/low (`Plane priorities:` overrides); phase = module; areas and labels = labels; bug = the `bug` label (issue types are paid-only); commits and PR = links; notes = comments both ways (read per ticket when shown, written or changed, because Plane's list carries none); sub-work-items read only in `show`; `remove` = label `slate-removed` + a flag. Plane has no hidden field on free editions, so each work item's description is the readable ticket followed by a visible "Slate data" block (`slate-data:{JSON}`, marked "kept by Slate, please don't edit") holding the whole ticket, its revision and the values Slate last wrote to Plane's own fields; one list request reads 100 tickets. Plane wins for title, state, assignee and priority changed there; gate-skipping moves are reported, rule-breaking ones put back, as on Jira. The id counter is never stored: the next id is the highest in Plane + 1, and Plane's 409 on a duplicate `external_id` makes that run go again. Plane has no locking: before a write each changed work item's `updated_at` is checked against what was read (changed → the command reruns once); claims are read back so a race has one winner; this machine remembers the revisions it wrote for 10 minutes and reports a block that went back. 60 requests a minute per token: a 429 is waited out (`Retry-After`), and the board server reads Plane at most every 15 s. Sign-in is each person's own personal access token, typed in their own terminal (`plane login`), kept per site in `~/.slate/credentials.json` or `SLATE_PLANE_TOKEN`, which is sent only to Plane Cloud, this machine, or the site `SLATE_PLANE_SITE` names; redirects off the site are refused; the guard blocks agents from both. Out of scope: `Board source: both` with Plane, webhooks, offline Plane mode, and a straight Jira-to-Plane move (`jira disconnect`, then `plane connect`). | Plane is the open-source Jira alternative many teams run themselves; it gives them the same shared live board without Jira. Keeping the shape in git avoids a settings record Plane can't hide and lets the team review board changes like code. |
| 25 | *(v0.3)* **Cancelled, and behaviours any state can have.** A built-in `cancelled` role (`cancel ID --reason`, `uncancel ID --handoff`): reachable from any state, never counts as done, left out of progress, and it doesn't block dependents (each gets a note). Six per-state flags in `meta.status_flags` (`resolves_deps`, `from_any`, `progress=done|excluded|open`, `terminal`, `notify_dependents`, `folded`); Done and Cancelled are just states with them on, and `add-status X --like cancelled` makes Won't fix, Duplicate and the like. States are set up from the CLI or by the agent after asking, never from the board page. Schema 3 (`migrate` adds Cancelled after Done). | Teams drop work without faking "done" or deleting history, and add their own end states without new code. |

## 3. The pieces at a glance

```
            ┌──────────────── Slate plugin (installed once, same for everyone) ───────────────┐
            │  skills: init · plan · work · review · status · sync · upgrade                  │
            │  assets/board: index.html · board.py · README.md   templates: SLATE.md …      │
            └───────────────┬─────────────────────────────────────────────────────────────────┘
                            │ /slate:init copies board files, writes SLATE.md
                            ▼
 ┌──────────────────────── your project (all committed to git) ────────────────────────┐
 │  SLATE.md                ← Slate's context: commands, checks, rules, docs map        │
 │  CLAUDE.md / AGENTS.md   ← yours; Slate reads them, creates them only if missing     │
 │  kanban/index.html       ← the board you open in a browser                           │
 │  kanban/board.py         ← the only thing that changes tickets.json                  │
 │  kanban/tickets.json     ← meta + phases + tickets                                   │
 │  docs/plans/*.md         ← one file per brainstorm, linked from its tickets          │
 └──────────────────────────────────────────────────────────────────────────────────────┘
        ▲ you: open the board, run board.py        ▲ Claude: /slate:plan, /slate:work
```

### 3.1 Plugin repo layout

```
slate/
  .claude-plugin/
    marketplace.json      { "name": "slate", "owner": {...},
                            "plugins": [{ "name": "slate", "source": "./plugins/slate" }] }
  plugins/slate/
    .claude-plugin/plugin.json   { name, version, description, repository, keywords }
    skills/
      init/SKILL.md
      plan/SKILL.md
      work/SKILL.md
      review/SKILL.md
      status/SKILL.md
      upgrade/SKILL.md
    assets/board/
      index.html
      board.py
      README.md
    templates/
      SLATE.md             (skeleton init fills in)
      CLAUDE.md            (minimal, only used when the project has none)
      AGENTS.md            (minimal, only used when the project has none)
      plan-doc.md          (skeleton for docs/plans/<date>-<topic>.md)
    hooks/hooks.json       (SessionStart hint + tickets.json write guard, §8)
  tests/                   pytest for board.py; fixture projects for init
  docs/specs/              this file
  README.md  CHANGELOG.md  LICENSE
```

The plugin lives in `plugins/slate/` rather than the repo root so the marketplace can hold
more plugins later, as Plannotator does with `apps/hook`.

**Install:**

```
/plugin marketplace add Zidane786/slate
/plugin install slate@slate
```

Then `/slate:init` inside any repo. Skills find bundled files from the base directory Claude
Code reports when the skill loads (`<base>/../../assets/board/`).

### 3.2 A project after `/slate:init`

```
my-app/
  SLATE.md                  Slate's context for this project (written by init, §7.1)
  CLAUDE.md                 untouched if it existed; else a minimal one pointing to SLATE.md
  AGENTS.md                 untouched if it existed; else a minimal one pointing to SLATE.md
  kanban/
    index.html              same board, shows "Acme" and ACME- ids, version in the footer
    board.py                SLATE_VERSION at the top; `board.py version`
    tickets.json            meta { project, prefix, slate_version, schema_version, … } + phases + tickets
    README.md
  docs/plans/               created by /slate:plan
  .claude/settings.json     optional: enables the slate plugin for teammates
```

## 4. Tickets: what a card contains and how it reads

Every ticket must make sense to someone who doesn't write code. Plain language first, a
picture where it helps, then the checks, then technical notes out of the way.

### 4.1 Fields

| Field | Required | Who reads it | What goes in it |
|---|---|---|---|
| `id` | yes | all | `<PREFIX>-NNN`, assigned by `board.py`, never renumbered |
| `title` | yes | all | Plain outcome, e.g. "People can reset a forgotten password" |
| `summary` | yes | all | 1–2 sentences: what changes for the user and why it matters |
| `story` | yes | all | A short example of someone using it ("Priya forgets her password…") |
| `visual` | when useful | all | Markdown with an ASCII flow, screen sketch or before/after, in a fenced block |
| `description` | yes | all | Full detail in plain language: what's in, what's out, edge cases, open questions |
| `acceptance` | yes | all | "Done when…" bullets, each checkable, no jargon |
| `test_scenarios` | yes | all / dev | Automated tests, phrased as situation → expected result |
| `user_tests` | yes if the ticket changes something visible | user | Steps the user follows by hand, see 4.3 |
| `technical` | optional | dev | Files likely touched, API/schema notes, risks. Collapsed on the board |
| `plan_doc` | when from a plan | all | Path to the `docs/plans/` file this ticket came from |
| `phase`, `areas`, `priority`, `rank`, `status`, `depends_on`, `unlocks`, `estimate`, `labels` | as today | all | Same meaning as the Forge board |
| `handoff` | written by board.py | all | `[{date, status, note}]` log, shown on the board as a timeline |
| `user_checks` | written by board.py | all | Results of user tests: `{ "<index>": {result, date, note} }` |

Older Forge-style tickets without the new fields still load and render; `check` reports them
as warnings, not errors.

### 4.2 Writing rules (enforced by the plan skill, partly by `board.py check`)

- Title and summary say what the **user** gets, not what the code does.
- No unexplained jargon outside `technical`. If a term is needed, explain it in the same
  sentence.
- Each acceptance bullet can be answered yes/no by looking at the product or the tests.
- Every test scenario reads "When …, then …".
- Anything with an `areas` value listed in `meta.user_test_areas` (default `["frontend",
  "ui"]`) must have at least one `user_tests` entry marked `required`. `check` errors otherwise.

### 4.3 Draft tickets

A ticket can be saved as a **draft**: it is on the board (Draft column) so the idea isn't
lost, but it isn't finished and `/slate:work` never picks it. A draft needs only a title,
summary and phase. Moving it out of Draft runs every check and lists what's still missing.
Only other drafts may depend on a draft. Finish one with `/slate:plan <ID>` or `promote`.

### 4.4 User tests

```json
"user_tests": [
  {
    "title": "Reset with a known email",
    "setup": "Open the app at http://localhost:3000 (the ticket's handoff says how to start it).",
    "steps": ["Click 'Forgot password'", "Type priya@example.com", "Click 'Send link'"],
    "expect": "You see 'Check your email' and a reset email appears in the dev inbox.",
    "required": true
  }
]
```

### 4.5 How a ticket looks on the board (drawer order)

```
┌ ACME-014 · People can reset a forgotten password ───────── Phase 1 · P1 · 1d ┐
│ Summary      One or two plain sentences.                                     │
│ Story        Priya forgets her password…                                     │
│ Picture      [ASCII flow / screen sketch, monospace, scrolls sideways]       │
│ Done when    ☐ …  ☐ …                                                        │
│ Try it yourself   ▸ Reset with a known email    [Pass] [Fail] note…          │
│ Automated tests   ☐ When …, then …                                           │
│ Details      full description                                                │
│ ▸ Technical notes (collapsed)                                                │
│ Needs ACME-013 · Unlocks ACME-015 · Plan: docs/plans/2026-09-26-reset.md     │
│ History      26 Sep review: built X, verified Y …  (handoff timeline)        │
└──────────────────────────────────────────────────────────────────────────────┘
```

Pass/Fail clicks in the browser go to the local overlay like status changes do today; the
source of truth is `board.py usertest` (the work skill asks the user and records the answer).

## 5. The board (`index.html`) changes

Keep the Forge board as is (single file, no dependencies, board + implementation-order views,
filters, drawer, overlay, export). Change only:

1. Title, brand and fallback name from `meta.project`; nothing says "Forge".
2. `localStorage` keys from `meta.prefix` (`slate.<prefix>.overlay.v1`), so projects on the
   same origin don't share local state.
3. No id-format assumption; any `<PREFIX>-NNN`.
4. Drawer renders the new fields in the order of 4.5; `technical` collapsed; `handoff` shown
   as a timeline; `user_tests` with pass/fail.
5. Markdown renderer also handles tables, blockquotes and `###` headings; fenced blocks stay
   monospace and scroll sideways so ASCII pictures never wrap.
6. New default status columns **Draft** (saved, not ready to work) and **User testing** (see 7.3). Columns still come from
   `meta.statuses`.
7. **Preview:** if `kanban/preview.json` exists, its tickets show with a dashed border and
   a "preview" tag in the right columns and rank positions. Preview tickets are never exported or saved.
8. Card badge "needs you" when a ticket is in User testing.

## 6. The script (`kanban/board.py`)

Python 3 standard library only. Run from the repo root or `kanban/`. Every write validates
first and writes atomically (temp file + rename) with stable formatting (2-space JSON, key
order kept), so git diffs stay small. If validation fails, nothing is written and the errors
are printed.

### 6.1 Commands

| Command | Does |
|---|---|
| `init --project "Acme" --prefix ACME [--areas …] [--repo-url URL]` | Create `tickets.json` with meta (default statuses `draft backlog ready in_progress review user_testing merge_ready done`). Refuses if it exists. |
| `next` / `next --brief` | Resume `in_progress` / `review` / `user_testing` first, else the lowest-rank ready ticket. |
| `list [N]` | Next N ready tickets in rank order. |
| `show ID` | Full ticket, plain layout, including handoff and user-check results. |
| `status` | Progress per phase, counts per status, tickets waiting on the user. |
| `check` | Validate everything (6.2). Exit 1 on errors. |
| `version` | Print the board's Slate version, schema version and whether `tickets.json` matches. |
| `new --title "…" --summary "…" --phase P1 [--after ID] [--depends ID,…] …` | Create one ticket from flags; opens nothing, writes nothing invalid. Good for quick asks. |
| `add --file batch.json [--dry-run] [--after ID] [--as-draft]` | Add many tickets from a batch file (6.3); `--as-draft` saves them as drafts. `--dry-run` writes `kanban/preview.json` for the board preview and prints the result. |
| `batch-check --file batch.json` | Validate a batch file on its own (fields, writing rules, keys) before previewing. |
| `set ID[,ID…] STATUS [--handoff "…"] [--ignore-deps …] [--no-code …\|--no-pr …] [--as NAME] [--take-over …]` | Change status; handoff note required for the review, user_testing, merge_ready and done roles. Claims on in_progress; path rules; all or nothing for several ids. |
| `edit ID field=value …` / `edit ID --file patch.json` | Change fields. Cannot change `id`. |
| `rerank ID --after OTHER` | Move a ticket; renumbers only what must move; keeps ranks above deps. |
| `new … --draft` / `promote ID` | Save a ticket as a draft; promote it to backlog once complete (full checks run then). |
| `add-phase --id P3 --name "…" --goal "…" --demo "…"` | Add a phase. |
| `usertest ID INDEX pass\|fail [--note "…"]` | Record a user test result. |
| `link ID [--commit SHA\|HEAD …] [--pr URL] [--pr-state draft\|open\|merged\|closed]` | Record commits (sha, subject, branch, date from git) and the PR on a ticket. Idempotent. |
| `set-meta key=value` | Change allowed meta keys (`project`, `repo_url`, `areas`, `user_test_areas`). |
| `discard-preview` | Delete `kanban/preview.json`. |
| `upgrade --from <plugin assets dir>` | See 6.4. Replaces `index.html`, `board.py`, `README.md`; migrates `tickets.json` only by additive schema steps; updates versions. |

Added in v0.2 (full list with "use it when…" in `plugins/slate/reference/commands.md`, kept in
step with `board.py --help` by `tests/test_docs_consistency.py`):

| Command | Does |
|---|---|
| `export --json [filters] [--drafts] [--removed] [--statuses]`; filters on `list` / `status` | Full tickets for agents (never read tickets.json directly); archived tickets; the status setup. |
| `edit-phase`, `rename-phase`, `remove-phase [--move-to]`, `reorder-phases`, `add-phase --unscheduled` | Phase housekeeping; unscheduled (someday) phases are skipped by `next` / `list`. |
| `new --bug --fixes ID,… [--reopen]`, `edit … --rerank`, `edit ID1,ID2 …`, `key+=text` | Bug tickets, reranking after dependency changes, bulk edits, appending text. |
| `check-item` / `uncheck-item`, `usertest … reset`, `note`, `unlink`, `remove` / `restore` | Per-item ticks with evidence and every correction without a hand edit. |
| `add-status`, `rename-status`, `edit-status` (`label=`, `role=`, `from=`), `reorder-statuses`, `remove-status`, `set-meta workflow=strict\|free`, `set-meta priorities:=[…]` | States with roles, optional path rules, priorities. |
| `claim` / `release` (`--as`, `--take-over`), `unlock-write` | Who is on what; stale write lock removal. |
| `diff`, `sync`, `merge-driver`, `install-merge-driver`, `copy-to` / `export-file` | Branches, worktrees and merges. |
| `unlock` / `lock` | The supervised one-edit escape hatch (8.1). |
| `doctor [--json] [--brief] [--against]` | Project health with codes, kinds and fixes. |
| `serve [--ensure] [--port N] [--strict-port] [--host] [--open] [--status] [--stop] [--idle-exit H]` | The live board page (decision 16). |
| `flow [--json]`, `workflow --markdown` | Observed status transitions; SLATE.md's `## Workflow` section from the board. |

Added in v0.3 (decision 25):

| Command | Does |
|---|---|
| `cancel ID[,ID…] --reason "…"` | Move to Cancelled from any state; reason required; notes each dependent. All or nothing for several ids. New boards have 9 states (`cancelled` after `done`). |
| `uncancel ID --handoff "…" [--to STATUS] [--keep-dependents]` | Back to where it was (or `--to`); asks first when a dependent finished meanwhile. |
| `edit-status NAME flag=value …`, `add-status NAME --like STATE` | Set a state's behaviour flags; `--like` copies a state's role and flags. |

**The batch file is the only JSON Claude writes by hand**, and it lives outside `tickets.json`
(in the scratch area or `kanban/preview.json`). It never becomes ticket data except through
`board.py add`, which validates it.

### 6.2 Validation (runs on every write and in `check`)

Errors (block the write):

- JSON parses; `meta` has `project`, `prefix`, `statuses`.
- Ids unique and match `^<prefix>-\d{3,}$`.
- Every `depends_on` id exists; no dependency cycles.
- Ranks unique; every ticket ranks after all its dependencies.
- Every `phase` exists in `phases`; every `status` is in `meta.statuses`.
- Required fields present (4.1), with Forge-style legacy tickets exempted as warnings.
- No ticket `done` while any dependency is not `done`.
- No ticket `done` while a `required` user test has no `pass` result.
- Tickets in `meta.user_test_areas` have a required user test.

Warnings: missing `visual` on a multi-step flow, missing `technical`, legacy fields, very long
titles.

### 6.3 Batch file format for `add`

Claude writes a batch file with short keys instead of ids, so it never has to guess numbers:

```json
{
  "phases": [{ "id": "P1", "name": "Link arrives", "goal": "…", "demo": "…" }],
  "tickets": [
    { "key": "reset-request", "title": "…", "phase": "P1", "depends_on": [], … },
    { "key": "set-password",  "title": "…", "phase": "P2", "depends_on": ["reset-request", "ACME-009"], … }
  ]
}
```

`board.py` assigns the next free ids, resolves keys (and existing ids) in `depends_on`, places
ranks after dependencies (or after `--after`), fills `unlocks`, validates the whole board, and
writes. `--dry-run` shows the resulting ids and ranks and writes `preview.json` for the preview.

### 6.4 Versions and upgrading copied files

Because the board is copied into each project, every copy says which version it is:

| File | Where the version is | Example |
|---|---|---|
| `kanban/board.py` | first lines: `# Slate board v0.2.0 — do not edit, run /slate:upgrade` and `SLATE_VERSION = "0.2.0"` | `board.py version` prints it |
| `kanban/index.html` | `<meta name="slate-version" content="0.2.0">` + board footer "Slate v0.2.0" | visible to the user |
| `kanban/tickets.json` | `meta.slate_version`, `meta.schema_version` | written by board.py |
| `SLATE.md` | first line `<!-- slate v0.2.0 -->` | refreshed by upgrade |
| plugin | `plugins/slate/.claude-plugin/plugin.json` → `version` | the source of truth |

**Version check, step 0 of every skill:** read the plugin version and run `board.py version`.

```
 plugin 0.3.0 · project 0.2.0  →  "This project's board is Slate 0.2.0, the plugin is 0.3.0.
                                   Upgrade now? (/slate:upgrade)"  — ask, then continue either way
 plugin 0.2.0 · project 0.3.0  →  "A teammate upgraded this board; update your Slate plugin."
                                   Read-only commands still work; writes wait until updated
 same                          →  silent
```

**What `/slate:upgrade` does** (also offered by re-running `/slate:init`):

1. Show what changes: file list and the CHANGELOG entries between the two versions.
2. Replace `kanban/index.html`, `kanban/board.py`, `kanban/README.md` from the plugin. These
   are Slate-owned; local edits to them are not supported (the header says so).
3. Run `board.py upgrade`: apply schema migrations in order (additive only: new fields with
   defaults, new statuses appended; never deletes or renames data), bump versions, run
   `check`.
4. Refresh the version line and any new keys in `SLATE.md`, keeping every value the project
   set.
5. Show the git diff summary; the user commits it (or `/slate:work` commits it on its branch).

## 7. The skills

Every skill starts with the version check (6.4), then reads **`SLATE.md`** for project
specifics and falls back to `CLAUDE.md` / `AGENTS.md` and the docs for anything `SLATE.md`
doesn't cover (coding conventions, architecture). Every board read and write is a
`python3 kanban/board.py …` call.

*v0.2 additions for every skill:* the Python command comes from `SLATE.md` ("Python: `…`":
`python3`, `python` or `py -3`) and `allowed-tools` lists all three forms; every skill links
`<ROOT>/reference/commands.md`; skills never read `tickets.json` directly (`show` / `export` /
`list` / `status --json`); they speak in **roles**, looking up status names and labels with
`export --json --statuses`, so renamed and custom states work; `plan`, `work`, `status` and
`sync` run `board.py serve --ensure [--port <Board port>]` in step 0 unless `SLATE.md` says
`Board server: off`, show the link once and give the SSH hint `ssh -L <port>:localhost:<port>
host`; a board-of-record warning means stop and ask.

### 7.1 `/slate:init` (only when typed: `disable-model-invocation: true`)

1. Look through the repo: README, CLAUDE.md, AGENTS.md, docs, manifest files
   (`pyproject.toml`, `package.json`, `go.mod`, …), CI config, git remote and default branch.
2. Work out: project name, suggested prefix, lint/test/typecheck commands, how to start the
   app for a live test, docs map.
3. Ask only what it couldn't work out, one question at a time: prefix, areas, extra review
   checks (e.g. Forge's security list), stop-and-ask rules, plan style (`plain` or
   `technical` default view), whether to enable the plugin in `.claude/settings.json`,
   whether a project-level skill is needed for an extra command.
4. Copy `assets/board/*` to `kanban/`; `board.py init`; write `SLATE.md`.
5. `CLAUDE.md` / `AGENTS.md`:
   - **missing** → create a minimal one from the template: project one-liner, where the docs
     are, and "Planning and build loop: see SLATE.md".
   - **present** → leave it untouched. Offer once (yes/no) to add a single line
     "Planning and build loop: see SLATE.md", so agents that only read `CLAUDE.md` still find it.
6. Show what it wrote. Suggest `/slate:plan` next.

*v0.2:* init also detects the Python command (`python3` / `python` / `py -3`, 3.9+), reads
`repo_url` from the git remote (`set-meta repo_url=`), and asks about parallel work and the board
of record (`SLATE_BOARD_OF_RECORD`), a `BACKLOG` unscheduled phase, who merges PRs, the board
server (`auto`/`off`) and port, and how the team works — recommending custom states and
workflow rules (or keeping the defaults: default states, no rules) and showing the path as a
picture before applying. It runs `install-merge-driver`, adds `kanban/.slate-unlock*.json`,
`kanban/.slate-write.lock`, `kanban/.slate-serve.json`, `kanban/.slate-serve.log` to
`.gitignore`, explains unlock once, and writes `SLATE.md` with `Python:`, `Board server:`,
`Board port:`, a `## Workflow` section (from `workflow --markdown`) and `## Slate updates`.

**Re-running init** in a set-up project becomes an upgrade (6.4) plus a refresh of detected
values in `SLATE.md` (asks before changing any value you set). It never touches tickets.

**`SLATE.md`** (template), for example:

```markdown
<!-- slate v0.1.0 · written by /slate:init, safe to edit values -->
# Slate: how we plan and build in Acme

Board: `kanban/` · prefix `ACME` · open with `cd kanban && python3 -m http.server 8088`

## Commands
lint `npm run lint` · test `npm test` · types `npx tsc --noEmit`

## Live test
`npm run dev`, then open http://localhost:3000

## Extra review checks
- …

## Stop and ask before
- …

## Plan style
plain

## Docs map
| need | read |
|---|---|
| coding conventions | CLAUDE.md |
| architecture | docs/architecture.md |

## Rules
Work tickets with /slate:work · change tickets only through kanban/board.py ·
branch `slate/<id>-<slug>` · draft PRs only, never merge.
```

`SLATE.md` points to `CLAUDE.md` / `AGENTS.md` / docs instead of copying them, so nothing is
said twice.

**`SLATE.md` is living context.** Besides the settings above it has "What this project is",
"Decisions" and "Learned along the way". Every skill reads it first; `/slate:plan` adds
project-wide decisions from a brainstorm, and `/slate:work` adds one dated line when a ticket
taught something the next one needs (a decision, a gotcha, a corrected command). The pointer
line init offers for existing `CLAUDE.md` / `AGENTS.md` reads: "Planning, tickets and more
project context: read SLATE.md (kept up to date as work goes on)".

### 7.2 `/slate:plan [idea]` — brainstorm into tickets

**Conversation rules:**

1. Plain words first. Every idea is played back as an example of someone using it.
2. Show, don't list: each stage has a picture (ASCII in the terminal by default; offer a
   visual HTML page for big ideas).
3. Two views: plain by default, technical on request ("show me the technical view"), default
   set by `Plan style` in `SLATE.md`.
4. One question at a time, multiple choice where possible.
5. Nothing reaches the board unseen: phase picture → plain cards → board preview → write.

**Stages (the skill's checklist):**

```
 ① Story      what it is, who it's for, what success is, what's out   (questions, one at a time)
 ② Flow       how it works, as a picture; technical view on request
 ③ Phases     what you can demo after each phase (vertical slices)
 ④ Cards      plain ticket cards: summary, done-when, tests, try-it-yourself
 ⑤ Preview    board.py add --dry-run → preview.json → you look at the board
 ⑥ Write      ask: save as ready tickets / save as drafts / discard
              → board.py add | add --as-draft | discard-preview; save docs/plans/<date>-<topic>.md
```

Example of ② and ③ as the user sees them:

```
 User                    App                     Email
  │  Forgot password ──▶  │                         │
  │                       │── send reset link ────▶ │
  │  ◀──────── email with link (valid 30 min) ──────│
  │  click link, new pw ─▶│  check link, save pw    │
  │  ◀── logged in ───────│                         │

 Phase 1  "Link arrives"     → type email, reset email shows up in the dev inbox
 Phase 2  "Password changes" → click link, set password, log in with it
 Phase 3  "Safe"             → expired and reused links rejected, rate limit, audit log
```

Also handles small asks ("add a ticket for X"): skips ① to ③ when the idea is already clear,
still shows the card and the preview before writing.

Changes during preview ("move 016 before 015", "split 014") go through an edited batch file,
then `add --dry-run` again to refresh the preview.

*v0.2:* plan also handles bug tickets (`new --bug --fixes`), someday ideas (unscheduled
`BACKLOG` phase), notes, bulk edits, priorities (`set-meta priorities`), remove / restore (asks
first), phase commands, **custom states** ("add a QA column": `add-status --like`, rename,
relabel, reorder, remove — asks first, shows the columns as a picture) and **workflow rules**
(`set-meta workflow=strict|free`, `edit-status X from=…`, explained with a picture; `flow` when
asked what the team really does). After any change to states, rules or phases it regenerates
`SLATE.md`'s `## Workflow` with `board.py workflow --markdown`, with the user's OK.

### 7.3 `/slate:work [ID]` — the build loop

Same order as Forge's §4, generic:

```
 pick ─▶ in_progress ─▶ implement (tests first) ─▶ lint + full tests + live test
   ▲                                                         │
   │                                                         ▼
 next ◀── done ◀── user says pass ◀── user_testing ◀── review agent, fix findings
                    (only if the ticket has required user tests; else review ─▶ done)
```

1. **Pick:** `$ARGUMENTS`, or show `board.py next` and ask "Start <ID>?"; stop and explain if dependencies aren't done.
   `set ID in_progress`. Read the ticket, its plan doc, the docs map entries and the code.
2. **Implement** on branch `slate/<id>-<slug>` (pattern overridable in `SLATE.md`).
   Tests from `test_scenarios` first. Stay in scope; note adjacent work in the handoff.
3. **Test:** the lint and test commands from `SLATE.md`, full suite, then a live test
   when possible. Record what was run and seen.
4. **Review:** `set ID review`; dispatch a review agent with the generic brief (bugs, security
   basics, scope vs acceptance and test scenarios, blast radius) plus the project's extra
   checks from `SLATE.md`. Fix confirmed findings; re-test.
5. **User testing** (only when the ticket has required user tests): `set ID user_testing
   --handoff "…how to start the app…"`, then print each user test in plain steps and ask the
   user to try it. Record answers with `usertest`. A fail goes back to step 2 with the user's
   note. While waiting, Claude waits; it doesn't start other tickets.
6. **Update SLATE.md, commit, push, draft PR** when a remote exists; commit locally otherwise.
   Record each commit (`link --commit HEAD`) and the PR (`link --pr URL`) on the ticket. Never merge.
7. **Close:** `set ID done --handoff "built; decisions; verified; follow-ups"`, `check`,
   report (next ticket as a suggestion only) and **stop**; continue only if the user explicitly
   asked for more in this request.

*v0.2 changes to the loop:* after user tests pass and the commit (and PR, with a remote) are
linked, the ticket goes to `merge_ready` ("Waiting for merge") and work **stops**; `done` only
after the user says the PR is merged (`link --pr-state merged`) or agrees to `--no-pr`. Items are
ticked with `check-item` as each test passes. The ticket branch is created **before**
`set in_progress`, because that claims the ticket for the current branch; another agent's claim
is never touched (`--take-over` only with the user's OK). Path-rule refusals are followed via the
printed next step. A busy write lock means wait and retry; `unlock-write` only for a stale lock.
`note` records "waiting on …"; `unlink` / `usertest reset` fix mistakes; one PR for several
tickets uses bulk `link`. Unlock: the permission card in Manual / Accept edits / Auto; in Plan /
Bypass / Don't-ask the user types the code in their own terminal or tmux pane; one unlock = one
edit.

### 7.4 `/slate:review [ID]`

Step 4 of work on its own, for re-checks. Doesn't change status. Reads tickets with
`show --json` / `export --json` and names states by their labels.

### 7.5 `/slate:status`

Read-only: phase progress, in-flight tickets with the last handoff line, **tickets waiting for
the user to test** (with their steps), blocked tickets and why, uncommitted work, next ticket.
Under 200 words. Includes the version line when the board is behind or ahead of the plugin.
*v0.2:* also waiting-for-merge tickets with their PRs, claims ("on: branch"), state labels,
unscheduled and archived counts, the workflow mode, doctor's summary (setup → `/slate:upgrade`,
tickets → `/slate:sync`) and the live board URL.

### 7.6 `/slate:upgrade`

Runs 6.4: shows what changes, replaces the Slate-owned files, migrates `tickets.json`,
refreshes `SLATE.md`'s version line, shows the diff. Only when typed
(`disable-model-invocation: true`); other skills offer it, never run it silently.
*v0.2:* before changing anything it shows the "What's new" section of every
`upgrades/<version>.md` between the project's and the plugin's version; after the file upgrade it
runs each file's steps in order (merge driver, `.gitignore` lines, board server setting,
`repo_url`, BACKLOG, Python command, SLATE.md sections, and custom states / strict workflow
recommended from `board.py flow` evidence — applied only on a yes), adds a dated line to
`SLATE.md`'s `## Slate updates`, runs `doctor` until there are no setup problems, and routes
`tickets`-kind problems to `/slate:sync`.

### 7.7 `/slate:sync [branch | path]` (added in v0.2)

Sorts boards out across branches and worktrees; the user decides every change. `doctor` first
(kind `tickets`: `board-behind`, `board-errors`, `board-unreadable` are its job; `setup` problems
go to `/slate:upgrade`), then `diff` explained in plain words, `sync --dry-run`, a yes, `sync`.
After a git merge it walks through the merge driver's conflicts one at a time and applies each
answer with `edit` / `set` / `rerank`. It repairs a broken board with `check`'s fix lines (repair
writes), explains claims that differ across branches (later claim wins; two branches on one
ticket → ask), offers `copy-to` only when asked, regenerates `SLATE.md`'s `## Workflow` when a
sync brought state or rule changes, and uses `unlock` only as the last resort. Never commits.

## 8. Plugin hooks (`hooks/hooks.json`)

1. **SessionStart hint:** `[ -f kanban/board.py ] && python3 kanban/board.py next --brief ||
   true`, so each session starts with one line like "Slate 0.2.0: ACME-014 in review · 2
   waiting for you to test · next ready ACME-016 · board behind plugin, run /slate:upgrade".
   Silent in projects without `kanban/`.
2. **Write guard:** a `PreToolUse` hook on `Edit|Write|MultiEdit` that blocks any change to
   `kanban/tickets.json` with the message "Change tickets through kanban/board.py (new, add,
   edit, set, rerank)". This is what makes "only board.py writes tickets" true for Claude,
   not just a rule in a file.

### 8.1 Unlock: the supervised escape hatch (added in v0.2)

Sometimes `tickets.json` needs a direct fix that no `board.py` command covers (e.g. a broken
field after a bad merge). Instead of agents working around the guard, Slate has one audited path:

```
 Claude runs: board.py unlock --reason "fix broken field"   → writes a REQUEST only
        │
        ▼  guard PreToolUse hook answers "ask"
 Claude Code shows its own approval card (human in the loop, works over SSH):
   "Slate: allow unlocking kanban/tickets.json for ONE edit? Reason: …"  [Yes] [No]
        │ Yes
        ▼  guard PostToolUse hook turns the request into a one-time unlock
 Claude makes ONE direct edit → the guard consumes the unlock → next edit blocked again
```

- **Human in the loop is Claude Code's built-in permission card.** Slate builds no approval UI
  of its own.
- **Tools without hooks, or by preference:** the person runs `board.py unlock` in any real
  terminal (a second SSH session or tmux pane is fine) and types a random code it shows.
- **One unlock = one edit**, expiring after `--minutes` (default 5, max 30) if unused.
- An agent can't unlock by itself: running the command only creates a request, the unlock files
  can't be written directly (guard), and activation happens only after the card's Yes.
- Every request, approval, use, refusal and lock is logged in `meta.unlock_log`.
- Permission modes (the guard reads Claude Code's `permission_mode`): the **card** appears only
  where a person is there to click it — Manual, Accept edits, Auto. **Plan** refuses ("leave plan
  mode first"); **Bypass permissions**, **Don't-ask** and `-p` scripts refuse ("nobody to
  approve"): there the user runs `board.py unlock` in a terminal and types the code. The
  activation hook re-checks the mode. Only the plain command can activate an unlock.
- Agent tools: **Claude Code and GitHub Copilot CLI** (§8.2). In Copilot CLI the card shows in every
  interactive mode, even Autopilot with Allow all; a `copilot -p` run refuses "ask" ("unable to ask
  user"), so there the user types the code.
- The rejected desktop pop-up design is archived in
  `docs/archive/2026-09-26-unlock-popup-design.md`.

### 8.2 GitHub Copilot CLI (added in v0.4)

Copilot CLI runs the same `hooks.json` (PascalCase events, matchers, `${CLAUDE_PLUGIN_ROOT}`) and
sends Claude-style input (`tool_name`, `tool_input`, `cwd`, Claude tool names such as `Edit`,
`Bash`). Measured differences (Copilot CLI 1.0.94) and how the hooks handle each:

| Copilot CLI does | Slate does |
|---|---|
| Edit tool sends apply_patch text: `"tool_input": "*** Begin Patch\n*** Update File: …"` (one patch may touch several files) | The guard reads every `Update/Add/Delete File:` and `Move to:` path and checks each like a `file_path`. |
| Shows an exit-2 refusal to the model only as "hook exited with code 2" | With `COPILOT_CLI` set (or patch text, or Copilot's camelCase input) the guard refuses with exit 0 and JSON `permissionDecision: "deny"` + reason (flat and in `hookSpecificOutput`). Claude Code keeps exit 2 + stderr. |
| Sends no `permission_mode`; shows the "ask" card in every mode, even Autopilot + Allow all; `-p` refuses "ask" | Missing mode = ask (as before). Nothing else needed. |
| PostToolUse has `tool_result`, not `tool_response` | The activation hook doesn't read either; its note goes out flat too (`additionalContext`). |
| Ignores plain SessionStart stdout | `session_start.py` prints `{"additionalContext": "…"}` when `COPILOT_CLI` is set. |
| Sets `COPILOT_CLI=1` for hooks and the agent's shell | `board.py unlock` names Copilot's card instead of Claude Code's. |
| Runs hooks through PowerShell on Windows (`powershell` key) | Every hook has a `powershell` command → `hooks/run.cmd` (finds `py -3`, `python`, `python3`); a missing launcher exits 0, because Copilot treats a failing `preToolUse` hook as a deny. |
| Has a PowerShell tool on Windows | Matchers include `PowerShell`; the guard knows `Set-Content`, `Out-File`, `Copy-Item`, `[IO.File]::WriteAllText` and the like (Claude Code's PowerShell tool benefits too). |

Copilot only knows its own hook events; Claude-only events in a hooks file are ignored. Slate uses
three (SessionStart, PreToolUse, PostToolUse), which both tools have. Skills keep their plugin
prefix in Copilot (`/slate:plan`), so they don't clash with Copilot's own `/plan` and `/review`.

### 8.3 OpenCode V2 (added in v0.5)

OpenCode 2.x has no `hooks.json` and no Claude-style payload. A local plugin is discovered from
`.opencode/plugins/`; a `package.json` with `"type": "module"` and `"main": "index.js"` marks the
folder as ESM (no npm install, no `plugins` config entry). Only the OpenCode-only files live in
`plugins/slate/opencode/`; init/upgrade assemble the rest from the installed `plugins/slate` folder,
so a real install (which contains only `plugins/slate`) works. Measured with OpenCode 2.3.2:

| OpenCode V2 does | Slate does |
|---|---|
| Loads a default-export plugin object `{ id, setup }`; `ctx.location.directory` is the project | `index.js` finds the copied guard/skills relative to its own file. |
| `session.hook("context")` gets an event with a `system` array | Composes the same `next --brief --against <ROOT>` line Claude/Copilot get at session start into the existing system text as ONE part (several parts break some chat templates). Title generation uses the separate `session.hook("title")`, so it is never touched. |
| `permission.hook("evaluate")` gets `{ action, resources, effect, message }`; `action` is `edit`, `read`, `shell`, … and `resources` holds paths or shell commands | Calls `guard_tickets.py --opencode`, which answers `allow` / `deny` / `ask`; the reason becomes `event.message`, so a refusal is actionable in the TUI. Every `ask` is turned into a `deny`: a card reply cannot be proven human, so an unlock from the agent is always refused with the typed-code fallback. This also covers chained `&&` commands, which OpenCode splits into several resources. |
| `tool.hook("execute.after")` exists, but its reply cannot be tied to a human decision | **Not used.** No post-tool hook may activate an unlock: `opencode run --auto` replies `once` to every card by itself. Only `board.py`'s interactive typed-code path (run by the user in their own terminal) can create an unlock. |
| `skill.transform` editors expose `add`, and a command stub says `Use the slate-init skill` | Registers all seven `SKILL.md` files as `slate-<name>` (name and id match the stubs), rewriting `${CLAUDE_PLUGIN_ROOT}` to the copied folder. |
| Calls hooks on every tool call | The Python 3.9+ interpreter is found once at setup (`py -3` first on Windows), and the status line is cached for ~30 s instead of running `board.py next` each time. |
| Sets `OPENCODE=1` in the agent's shell, and a non-interactive `opencode run` auto-replies `once` to permission cards | `board.py unlock` says the card is not used and prints the reason plus the command for the user's own terminal; the plugin's refusal says the same. Skills and the template tell the agent to ask the user rather than run `unlock` itself. |


Stand-alone installs need no other host: `scripts/assemble_opencode.py --root <release>/plugins/slate`
writes the same folder for `--project` or `--global` (`$XDG_CONFIG_HOME/opencode` or
`~/.config/opencode`). After an upgrade, restart OpenCode or its background service — a stale
service hides plugin changes. Commit the project's `.opencode/plugins/slate/` so teammates get the
guard.

`--opencode` is an extra dialect in the same Python guard; Claude Code (exit 2 + stderr) and
Copilot CLI (`permissionDecision`, `COPILOT_CLI`) are untouched. One unlock = one edit and the
"change tickets through board.py" rule are shared by all three hosts. V1's function-returning
hooks and dual npm entry are deliberately not supported yet.

## 9. Error handling

- `board.py` never writes a board that fails validation; errors say which ticket and field.
- `tickets.json` edited by hand or replaced by a board export: the next `board.py` call runs
  `check` and refuses writes until it's fixed, printing what's wrong.
- `init` in a repo that already has `kanban/tickets.json` without Slate meta (for example
  Forge): stop and ask; migration is a separate step.
- Skills run outside a Slate project: say so and suggest `/slate:init`.
- Board older than plugin: offer `/slate:upgrade`, keep working. Board newer than plugin:
  read-only until the plugin is updated, so an old `board.py` never writes a newer schema.
- `SLATE.md` missing but `kanban/` present: skills fall back to `CLAUDE.md` / `AGENTS.md` and
  suggest re-running `/slate:init` to recreate it.

## 10. Testing Slate itself

- `pytest` for `board.py`: every command, every validation rule, batch key resolution, draft status rules, rank
  placement, atomic write, stable formatting, legacy ticket loading.
- Board: a fixture `tickets.json` covering every field, opened in a browser (Playwright) to
  check the drawer order, collapsed technical notes, user-test buttons, preview, Draft column, and
  per-prefix storage keys.
- Skills: run `/slate:init` and `/slate:plan` on two fixture repos (a Python one and a Node
  one) and check the files produced.
- Dogfood: Slate's own build is tracked on a Slate board in this repo.

## 11. Out of scope for v1

- Moving Forge onto Slate (later; needs a small migration of its `tickets.json` meta and
  CLAUDE.md §4 into `SLATE.md`).
- Codex / other agents (later, a folder per agent as Plannotator does; AGENTS.md already
  can point to `SLATE.md`). OpenCode **V1** remains out of scope after v0.5 (V2 only); a later
  release can add the dual `main`/`exports` npm entry pattern if there is demand. VS Code
  Copilot Chat is still unsupported.
- A hosted board; other trackers (GitHub Projects, Linear) — v0.6 adds Jira only (decision 27);
  the two-way local + Jira sync (`Board source: both`) is the next story.
