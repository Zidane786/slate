---
name: init
description: Set up Slate in this repo - copy the kanban board into kanban/, create tickets.json, write SLATE.md with this project's commands and rules, and create CLAUDE.md/AGENTS.md only if missing. Re-running it upgrades the board and refreshes SLATE.md.
argument-hint: "[project name]"
disable-model-invocation: true
allowed-tools: Bash(python3 kanban/board.py *), Bash(python kanban/board.py *), Bash(py -3 kanban/board.py *)
---

# /slate:init — set up Slate in this project

You are setting up Slate in the current repo (the working directory; call it the repo root).
Work from the repo root. Announce each step in one line. Never touch any ticket data, and
never edit or read `kanban/tickets.json` directly: board.py writes it. Every board command,
flag and "use it when" is in `<ROOT>/reference/commands.md`.

**Plugin root (`ROOT`):** `${CLAUDE_PLUGIN_ROOT}` (Claude Code and Copilot CLI fill this in for plugin skills).
If it still reads literally as `${CLAUDE_PLUGIN_ROOT}`, use this skill's base directory
(printed when the skill loads, `<root>/skills/init`) + `/../..`, resolved to an absolute path.
In OpenCode the plugin registers this skill and rewrites the placeholder to its own folder
(`.opencode/plugins/slate/`), where init also puts the board assets, templates, upgrades, CHANGELOG
and a copy of `plugin.json`, so `ROOT` means the same thing in every host.
Assets are in `ROOT/assets/board/`, templates in `ROOT/templates/`, the plugin version in
`ROOT/.claude-plugin/plugin.json` (`version`). The OpenCode-only files live in `<ROOT>/opencode/`.

## Step 0: what state is this repo in?

Check, in this order, and take the first branch that matches:

1. **`kanban/tickets.json` exists but has no Slate meta** (no `meta.slate_version`, or no
   `kanban/board.py`; for example a Forge board with `kanban/next.py`): **stop and ask.**
   Say: "This repo already has a kanban board that Slate didn't create. Moving it onto Slate
   is a separate migration step. I won't change it." Ask what they want to do and stop. Do not
   copy files, run `board.py init`, or write `SLATE.md` in this run.
2. **A board in Jira, and this person may not have joined yet** (`kanban/board.py` exists and
   `SLATE.md` says `Board source: jira`; there is no `kanban/tickets.json`, and that is right):
   never run `board.py init` or `jira connect` here. Do **Join a Jira board** (below), then
   continue with the version check of branch 3 (refresh mode) only if the user wants a refresh.
   **A board in Plane** (`SLATE.md` says `Board source: plane`; `kanban/tickets.json` holds only
   the board's shape, no tickets, and that is right): never run `board.py init` or `plane connect`
   here. Do **Join a Plane board** (below), then continue with branch 3's version check only if the
   user wants a refresh.
3. **Already set up** (`kanban/board.py` and `kanban/tickets.json` with `meta.slate_version`).
   If `SLATE.md` says `Board source: both`, first tell the user: "This board is kept in the repo and
   in Jira (<KEY>), and the main board is <Board primary>. You can work on the Slate board as it is;
   if you have Jira access, sign in too, so you're ready when the two-way sync arrives." On a yes do
   **Join a Jira board** steps 2–4 (sign in, `jira check`); on "no Jira access" go on without it.
   Never run `jira connect` on a both board. Then:
   this run is an **upgrade plus refresh**. Run
   `python3 kanban/board.py version --against "<ROOT>"`:
   - `behind` → follow the `/slate:upgrade` procedure (read `ROOT/skills/upgrade/SKILL.md` and
     do all its steps, including the "What's new" and upgrades/ steps), then continue at step 1 below in *refresh mode*.
   - `ahead` → a teammate upgraded the board: offer to update it for them: "Your Slate plugin is older than this board (a teammate upgraded). Update it now? I'll run `claude plugin marketplace update slate` and `claude plugin update slate@slate`." (In Copilot CLI: `copilot plugin marketplace update slate` and `copilot plugin update slate@slate`.) On yes, run both, then ask the user to run `/reload-plugins` (Copilot CLI: `/restart`, or restart it) and invoke this command again. On no, stop.
   - `same` → continue at step 1 in *refresh mode*.
   In refresh mode you re-detect values and compare them to `SLATE.md`; for every value that
   differs, show old vs new and ask before changing it. Never run `board.py init` again and
   never change tickets.
4. **Not set up** → continue at step 1.

### Join a Jira board (a teammate's first run)

The board already lives in Jira (`Jira site:` and `Jira project:` in SLATE.md). Say "This
project's board lives in Jira (<KEY> on <site>). Let's get you set up: about five minutes." Then,
one at a time, waiting for each:

1. `python3 kanban/board.py version --against "<ROOT>"`: `ahead` → offer the plugin update first
   (as in branch 3).
2. `python3 kanban/board.py jira whoami`. Signed in → skip to 4.
3. **Token and sign-in — the user does this, never you.** Say: "Make an API token at
   https://id.atlassian.com/manage-profile/security/api-tokens with **Create API token** (not
   'with scopes'), pick an expiry, copy it, then open a separate terminal window (Terminal, iTerm, a VS Code terminal or a new tmux pane; the agent's `!` prompt can't type answers), go to this project
   (`cd <project folder>`) and run `python3 kanban/board.py jira login`. It asks for your Jira email
   and the token. Don't paste
   the token here." Never ask for the token and never read `~/.slate/credentials.json`. No Jira
   account or no access to <KEY> yet → they ask a Jira admin to invite them; stop until then.
4. `python3 kanban/board.py jira check`. Explain each `todo` line in plain words and ask each
   `ask the user:` question. Permissions and "assignable" are fixed by a Jira admin in Jira; stop
   and say what to ask for. "This clone doesn't use it yet" can't happen here (SLATE.md already
   says `Board source: jira`).
5. **Team list:** if `jira check` notes they aren't on it: they are already signed in, so Slate
   knows their Jira name and login email; don't ask for either. Say the team list lets planning
   suggest them as an owner by role, and ask only "What's your role on the team? (or skip)". On
   an answer run `python3 kanban/board.py add-member me --role "<role>"` (it adds their Jira name
   and login email). Refused for "Administer projects" → show them the exact `add-member` line it
   prints for a project admin (or the one `jira check` printed), say which project admin to ask,
   and go on. Skip → go on.
6. Step 4b (the board server; no merge driver on a Jira board), then `python3 kanban/board.py
   status`, and finish with: "You're set up. `/slate:work` offers your tickets and unowned ones;
   `/slate:status` shows what teammates did in Jira. When your token expires, run
   `python3 kanban/board.py jira login` again, in a separate terminal window." Stop.

### Join a Plane board (a teammate's first run)

The tickets already live in Plane (`Plane workspace:` and `Plane project:` in SLATE.md, plus
`Plane site:` for a self-hosted Plane; no `Plane site:` line = Plane Cloud). Say "This project's
board lives in Plane (<KEY> in <workspace>, on <site or Plane Cloud>). Let's get you set up: about
five minutes." Then, one at a time, waiting for each:

1. `python3 kanban/board.py version --against "<ROOT>"`: `ahead` → offer the plugin update first
   (as in branch 3).
2. `python3 kanban/board.py plane whoami`. Signed in → skip to 4.
3. **Token and sign-in — the user does this, never you.** Say: "Make a personal access token in
   Plane (your avatar → Settings → Personal access tokens; on an older Plane, the workspace's
   Settings → API tokens) and copy it. Then open a separate terminal window (Terminal, iTerm, a VS
   Code terminal or a new tmux pane; the agent's `!` prompt can't type answers), go to this project
   (`cd <project folder>`) and run `python3 kanban/board.py plane login` (it reads SLATE.md's
   Plane address). It asks for the token without showing it. Don't paste the token here." Never ask
   for the token and never read `~/.slate/credentials.json`. Not a member of <KEY> yet → they ask a
   project admin to add them (Project settings, Members); stop until then.
4. `python3 kanban/board.py plane check`. Explain each `todo` line in plain words and ask each
   `ask the user:` question. Membership is fixed by a project admin in Plane; stop and say what to
   ask for.
5. **Team list:** if `plane check` notes they aren't on it: they are signed in, so Slate knows
   their Plane name and email; don't ask for either. Ask only "What's your role on the team? (or
   skip)". On an answer run `python3 kanban/board.py add-member me --role "<role>"`, and say the
   change is in `kanban/tickets.json` (the board's shape), to commit and push like code. Skip → go on.
6. Step 4b (the merge driver and the board server: `kanban/tickets.json` still goes through git),
   then `python3 kanban/board.py status`, and finish with: "You're set up. `/slate:work` offers
   your tickets and unowned ones; `/slate:status` shows what teammates did in Plane. If your token
   is ever deleted, make a new one and run `python3 kanban/board.py plane login` again, in a
   separate terminal window." Stop.

## Step 1: look through the repo (read-only)

Read what exists, skipping what doesn't:

- [ ] `README*`, `CLAUDE.md`, `AGENTS.md`, `docs/` (list it; read the top-level files)
- [ ] Manifests: `pyproject.toml`, `setup.cfg`, `package.json` (+ lockfile to know npm/pnpm/yarn/bun),
      `go.mod`, `Cargo.toml`, `Gemfile`, `pom.xml`/`build.gradle`, `Makefile`, `justfile`, `Taskfile.yml`
- [ ] CI config: `.github/workflows/*`, `.gitlab-ci.yml`, others — these show the real lint/test commands
- [ ] Git: `git remote -v` (and `git remote get-url origin`), default branch
      (`git symbolic-ref refs/remotes/origin/HEAD` or `git branch --show-current`), whether the
      tree is clean, `git worktree list` (several worktrees → parallel work)
- [ ] **Python command:** try, in order, `python3`, `python`, `py -3` with
      `<cmd> -c "import sys; print(sys.version_info >= (3, 9))"`; the first that prints `True`
      is the project's Python command. Use it in place of `python3` in every command below.
      None works → tell the user Slate needs Python 3.9+ and stop.
- [ ] Existing app entry points / dev server scripts (e.g. `npm run dev`, `uvicorn …`, `docker compose up`)

## Step 2: work out the values

| Value | How to infer | Example |
|---|---|---|
| project name | `$ARGUMENTS`, else manifest name, else README title, else folder name | Acme |
| prefix | 2–6 capital letters from the name, must match `^[A-Z][A-Z0-9]{1,9}$` | ACME |
| lint / test / typecheck | CI steps first, then manifest scripts | `npm run lint` · `npm test` · `npx tsc --noEmit` |
| live test | dev-server script + the URL/port it serves; or a CLI command to run | `npm run dev`, then open http://localhost:3000 |
| areas | top-level structure (e.g. `web/` → frontend, `api/` → backend, `infra/`) | backend, frontend, infra |
| docs map | files that explain conventions and architecture | coding conventions → CLAUDE.md |
| branch pattern | default `slate/<id>-<slug>` | |
| Python command | first of `python3` / `python` / `py -3` that runs 3.9+ | `python3` |
| repo_url | `git remote get-url origin`; SSH `git@host:group/repo.git` → `https://host/group/repo` (drop `.git`) | https://github.com/acme/app |
| parallel work | several `git worktree list` entries, CI with many branches, or the user says so | worktrees |
| board port | 8088 unless it is taken or the app uses it | 8088 |

If a command doesn't exist (e.g. no type checker), write `none`.

## Step 3: ask only what you couldn't work out

One question per message, multiple choice where possible, with your best guess (your
recommendation) as option (a). Skip any question whose answer you already know. In this order:

1. Prefix for ticket ids (propose one; e.g. "(a) ACME (b) AC (c) something else").
2. Areas (propose the list you inferred).
3. Commands you couldn't find (lint / test / typecheck / how to start the app).
4. **Python command** — only if more than one works or the one found isn't `python3`:
   "Slate will run the board with `<cmd>`. (a) OK (b) use another command".
5. Extra review checks for this project, beyond the generic ones (bugs, security basics, scope,
   blast radius). Examples: "no secrets in logs or prompts", "every schema change is an
   additive migration", "accessibility on every UI change". (a) none (b) the user lists them.
6. Stop-and-ask rules: things Claude must ask about before doing. Offer defaults:
   "changing scope · destructive or irreversible actions · new external dependencies ·
   anything needing a credential you don't have · spending real money".
7. Plan style: (a) `plain` — pictures and plain words first, technical view on request
   (b) `technical` — technical view shown by default.
8. **Parallel work:** "Do several people or agents work on this repo at the same time?
   (a) no, one at a time (b) yes, in separate branches (c) yes, in separate git worktrees".
   (b)/(c) → "Which board is the board of record? (a) `kanban/tickets.json` on
   `<default branch>` in the main checkout (b) another path". A path → tell them that setting
   `SLATE_BOARD_OF_RECORD=<absolute path to that tickets.json>` in each worktree's shell makes
   board.py warn when writing elsewhere (Slate doesn't set environment variables for them).
   Explain once: several agents can run board.py at the same time safely (they take turns via a
   write lock), each agent's ticket is **claimed** by its branch so others skip it, and
   `/slate:sync` brings boards together.

   **Where the board lives** (ask always; recommend (a) for one person, (b) or (c) for a team
   working at once, whichever the team already uses): "Where should the board live? (a) the Slate
   board — `kanban/tickets.json` in git (b) Jira — one shared board in a Jira project; everyone
   sees claims and moves at once, and the board page and every Slate command keep working
   (c) Plane — the same, in a Plane project, on Plane Cloud or your own Plane (the team list,
   columns and phases stay in the repo) (d) both — the Slate board plus Jira, kept in step both
   ways". (c): step 4d asks Cloud or own address, the workspace and the project. (d): say the
   two-way sync comes in a later Slate version; until then
   the board works like (a), and SLATE.md records the choice. Then ask "Which board is the main one? (a) Jira — commands read and write Jira first and look in
   the Slate board only for what Jira lacks; good when most people work in Jira (b) the Slate board
   — `kanban/tickets.json` first, Jira follows". Either way `kanban/tickets.json` stays committed in
   git, and people offline or without Jira access keep working on it; their changes reach Jira
   once the sync exists. Recommend
   (a) when most of the team lives in Jira. (b) or (d): ask for the Jira site
   (`https://<team>.atlassian.net`) and project key, then step 4c (for (d) only its items 0 and 1:
   the checklist, sign-in and `jira check`; never `jira connect`, which would make Jira the only
   board).

   **Team members** (ask always, for every new project; one person is a fine answer): "Who is
   on the team, and what does each do? Give each person's name, role and email (e.g. Priya —
   game developer — priya@example.com, Sam — designer). Planning uses the roles to suggest who
   owns each ticket. (a) add them now (b) later". Offer the person running init first: "Add you
   as <git user.name> (<git user.email>)? What's your role?" → `python3 kanban/board.py add-member
   me --role "<role>"` (git's name and email; on a Jira board their Jira name and login email; on
   a Plane board their Plane name and email).
   Each other person: `python3 kanban/board.py add-member "<name>" --role "<role>" [--email
   <email>]`. On a Jira board (after step 4c) the email, or the name without one, must find exactly
   one Jira user who can be assigned issues in the project; a refusal names who matched: ask the
   user for that person's Jira login email and run it again. On a Plane board (after step 4d) it
   must find exactly one member of the Plane project.
9. **Repository address** (only with a remote): "Link commits on the board to `<repo_url>`?
   (a) yes (b) another address (c) no".
10. **Someday ideas:** "Add an unscheduled `BACKLOG` phase for ideas that aren't planned yet?
    `next` and `/slate:work` skip it. (a) yes (b) no".
11. **Who merges pull requests?** "(a) you (b) a reviewer or maintainer (c) CI after approval".
    Slate never merges, whatever the answer; a ticket goes to Done only after that person's
    merge is reported.
12. **How the team works → states and rules.** Ask one at a time, then recommend:
    does every change get a code review? is there a separate QA / test step? do users try
    visible changes by hand? Recommend states and rules from the answers — or keep the
    defaults and no rules (the default: any move allowed). For example a QA step → add a "QA"
    column that behaves like Review; "every change goes through review and testing" → strict
    workflow. **Show the resulting path as a picture before applying**, then ask
    "(a) apply this (b) keep the defaults (c) change something":

    ```
    Backlog/Ready ─▶ In progress ─▶ Review ─▶ QA ─▶ User testing ─▶ Waiting for merge ─▶ Done
                                  (strict: no skipping forward; moving back needs a note)
    notes for the ticket's history required when moving into: Review, QA, User testing,
    Waiting for merge, Done
    ```

    For each state you add, ask "Should moving a ticket into <label> need a note for the
    ticket's history? (a) yes (b) no" (recommend what the state it is like does; default:
    required for Review, User testing, Waiting for merge and Done, optional otherwise), and
    offer to change a built-in state's setting if the team wants (`edit-status NAME
    note=required|optional`).

13. **Board server:** "Slate can keep the board page running for you, so clicks on it (ticks,
    Pass/Fail, moving cards) save to the board. (a) auto — start it when Slate commands run
    (b) off — I'll open it myself". Then the port: "(a) 8088 (b) another port" (propose another
    if the app uses 8088). Over SSH it is reached with `ssh -L <port>:localhost:<port> <host>`.
14. Does this project need its own extra command (a project-level skill), for example an
    end-to-end test that needs special setup? (a) no (default) (b) yes, describe it.
15. **Agent tools:** skip when the request already names them. "Which AI coding tools will people
    use with Slate in this project? (a) Claude Code (b) Claude Code and GitHub Copilot CLI
    (c) Claude Code, GitHub Copilot CLI and OpenCode V2 (d) another mix". Recommend the tool you
    are running in; inside OpenCode, OpenCode is always included. Claude Code and Copilot CLI
    need nothing extra in the repo. OpenCode V2 needs a copied plugin folder (`.opencode/`) and
    `opencode.jsonc`, so Slate adds those only when OpenCode is picked. SLATE.md records the
    answer as `Agent tools:` (`claude-code`, `copilot-cli`, `opencode`, comma separated). Tell
    the user a tool can be added later: put it on that line and run `/slate:upgrade`.

In refresh mode ask 8–13 and 15 only when `SLATE.md` doesn't answer them yet. For 15, a project
that already has `.opencode/plugins/slate/` uses OpenCode: recommend keeping it.

## Step 4: copy the board and create tickets.json (skip in refresh mode)

```bash
mkdir -p kanban
cp "<ROOT>/assets/board/index.html" "<ROOT>/assets/board/board.py" "<ROOT>/assets/board/README.md" kanban/
python3 kanban/board.py init --project "<name>" --prefix <PREFIX> --areas <a,b,c> [--repo-url <url>]
python3 kanban/board.py version --against "<ROOT>"      # expect: same
python3 kanban/board.py check
```

If `board.py init` refuses, show its message and stop. Never write `tickets.json` yourself.

Then set up OpenCode V2 support. Only when `Agent tools:` lists `opencode` (the user picked
OpenCode in step 3, or you are running inside OpenCode); otherwise skip to "Then apply the
answers" below and create no `.opencode/` folder. A real install only contains `plugins/slate`, so build the
plugin folder from `ROOT` (skills, guard, board assets, templates, reference, upgrades,
CHANGELOG and `plugin.json`) plus the OpenCode-only files in `ROOT/opencode`. Use the block for
your shell; both replace the whole folder so an upgrade cannot leave old files behind.

<!-- opencode-copy:bash -->
```bash
SLATE_ROOT="<ROOT>"                 # installed plugin folder, e.g. ~/.claude/plugins/cache/slate/slate/0.5.0
PROJECT="$PWD"
if [ ! -f "$SLATE_ROOT/opencode/index.js" ]; then
  echo "error: OpenCode files missing: $SLATE_ROOT/opencode/index.js" >&2
  echo "fix: reinstall Slate 0.5.0 from the release, or run these steps from the repository checkout" >&2
  exit 1
fi
TARGET="$PROJECT/.opencode/plugins/slate"
rm -rf "$TARGET"
mkdir -p "$TARGET/.claude-plugin" "$TARGET/hooks" "$PROJECT/.opencode/commands"
cp -R "$SLATE_ROOT/skills" "$SLATE_ROOT/assets" "$SLATE_ROOT/templates" \
      "$SLATE_ROOT/reference" "$SLATE_ROOT/upgrades" "$TARGET/"
cp "$SLATE_ROOT/hooks/guard_tickets.py" "$TARGET/hooks/"
cp "$SLATE_ROOT/.claude-plugin/plugin.json" "$TARGET/.claude-plugin/"
cp "$SLATE_ROOT/CHANGELOG.md" "$TARGET/"
cp -R "$SLATE_ROOT/opencode/." "$TARGET/"
rm -f "$PROJECT"/.opencode/commands/slate-*.md
cp "$SLATE_ROOT/opencode/commands/"*.md "$PROJECT/.opencode/commands/"
```

<!-- opencode-copy:powershell -->
```powershell
$SlateRoot = "<ROOT>"
$Project = (Get-Location).Path
$Index = Join-Path (Join-Path $SlateRoot 'opencode') 'index.js'
if (-not (Test-Path -LiteralPath $Index -PathType Leaf)) {
  Write-Error "error: OpenCode files missing: $Index"
  Write-Error "fix: reinstall Slate 0.5.0 from the release, or run these steps from the repository checkout"
  exit 1
}
$Target = Join-Path $Project '.opencode/plugins/slate'
if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Recurse -Force }
$null = New-Item -ItemType Directory -Force -Path (Join-Path $Target '.claude-plugin')
$null = New-Item -ItemType Directory -Force -Path (Join-Path $Target 'hooks')
$null = New-Item -ItemType Directory -Force -Path (Join-Path $Project '.opencode/commands')
foreach ($name in @('skills', 'assets', 'templates', 'reference', 'upgrades')) {
  Copy-Item -LiteralPath (Join-Path $SlateRoot $name) -Destination $Target -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $SlateRoot 'hooks/guard_tickets.py') -Destination (Join-Path $Target 'hooks') -Force
Copy-Item -LiteralPath (Join-Path $SlateRoot '.claude-plugin/plugin.json') -Destination (Join-Path $Target '.claude-plugin') -Force
Copy-Item -LiteralPath (Join-Path $SlateRoot 'CHANGELOG.md') -Destination $Target -Force
Get-ChildItem -LiteralPath (Join-Path $SlateRoot 'opencode') -Force | Copy-Item -Destination $Target -Recurse -Force
Get-ChildItem -LiteralPath (Join-Path $Project '.opencode/commands') -Filter 'slate-*.md' -ErrorAction SilentlyContinue | Remove-Item -Force
Copy-Item -Path (Join-Path (Join-Path $SlateRoot 'opencode') 'commands/*.md') -Destination (Join-Path $Project '.opencode/commands') -Force
```

OpenCode discovers `.opencode/plugins/` itself, so no `plugins` entry is needed in
`opencode.jsonc`. The copied `slate-*.md` command stubs give `/slate-init`, `/slate-plan`, and so
on; the plugin registers the skills as `slate-init`, `slate-plan`, … with `ROOT` rewritten to the
copied folder. Commit `.opencode/plugins/slate/`: teammates need it to get the guard. Do not edit
the copied files by hand — the next `/slate:upgrade` replaces them.

Then apply the answers from step 3 (in refresh mode too, for anything newly agreed):

```bash
python3 kanban/board.py set-meta repo_url=<url>                 # if not given to init
python3 kanban/board.py add-phase --id BACKLOG --name "Someday" --goal "Ideas worth keeping, not planned yet" --demo "Nothing to demo; move a ticket to a real phase to build it" --unscheduled
python3 kanban/board.py add-status qa --after review --like review --label "QA" --note required   # only the states agreed
python3 kanban/board.py edit-status review note=optional        # only if the team chose it
python3 kanban/board.py set-meta workflow=strict                # or edit-status <state> from=a,b per agreed rule
python3 kanban/board.py export --json --statuses                # show the result, as a picture
```

## Step 4b: git settings and the board server (also in refresh mode)

- [ ] **Merge driver** (only if git exists): `python3 kanban/board.py install-merge-driver`
      (add `--python "<cmd>"` when the Python command isn't `python3`; it detects it otherwise).
      It adds `kanban/tickets.json merge=slate` to `.gitattributes` and sets
      `merge.slate.driver` in this clone's git config, so git merges the board ticket by
      ticket instead of leaving conflict markers in JSON. Tell the user each teammate runs it
      once per clone (the `.gitattributes` line is committed; the git config is not;
      `/slate:init` or `/slate:upgrade` does it for them).
- [ ] **`.gitignore`**: make sure it has these lines (add only what's missing, under a
      `# Slate: local files (never commit)` comment; create the file if there is none; an older
      `kanban/.slate-unlock.json` / `kanban/.slate-unlock.used.json` pair can stay):

      ```
      kanban/.slate-unlock*.json
      kanban/.slate-write.lock
      kanban/.slate-serve.json
      kanban/.slate-serve.log
      ```

      They hold one-time unlocks for hand edits (request, active, used, pending log), the lock
      board.py holds while it writes, and the running board server's address and log; none of
      them belong in git.
- [ ] **OpenCode project config** (only when `Agent tools:` lists `opencode`). Create `opencode.jsonc` in the repo if missing; if it
      exists, merge (keep every key; add `"SLATE.md"` to `instructions` if it isn't there):
      ```jsonc
      {
        "$schema": "https://opencode.ai/config.json",
        "instructions": ["SLATE.md"]
      }
      ```
      This makes OpenCode read the project's Slate context. The plugin itself is loaded from
      `.opencode/plugins/slate/` automatically; do not add a `plugins` entry for it.
- [ ] **Board server** (unless the user chose off):
      `python3 kanban/board.py serve --ensure --port <port>` and show the URL it prints. If
      `serve` isn't in `python3 kanban/board.py --help` (an older board), skip it.
- [ ] **Check:** `python3 kanban/board.py doctor --against "<ROOT>"` should report no `setup`
      problems once SLATE.md is written (run it again after step 5).

## Step 4c: move the board into Jira (only when the user chose Jira in step 3)

Do this after step 5 has written SLATE.md (with `Board source: local` for now; `connect` changes it).

0. **Get Jira ready first — the user does this in Jira, once per team.** Show this checklist
   and ask "Is all of this in place? (a) yes (b) not yet — I'll do it and come back". Stop on
   (b): the board stays local until then, and nothing is lost.

   ```
   In Jira, before Slate connects
   [ ] 1. A Jira Cloud site: https://<team>.atlassian.net (the free plan works; Jira Server /
          Data Center isn't supported)
   [ ] 2. A Jira Software project (Kanban or Scrum template), so it has Story, Bug and Epic.
          Team-managed is easiest: its project admin can add Slate's columns.
          Company-managed: adding columns needs a Jira admin (or map them, step 4 below).
   [ ] 3. The person connecting is an admin of that project ("Administer projects"; Slate
          keeps the board's settings in a project property). Company-managed: adding the
          columns also needs a Jira admin, once (or map them, step 4 below).
   [ ] 4. Everyone who will use the board has a Jira account on the site, can see the project,
          and is "assignable" there (Browse, Create, Edit, Transition, Assign, Comment).
   [ ] 5. Each person makes their own API token:
          https://id.atlassian.com/manage-profile/security/api-tokens
          with "Create API token" (NOT "with scopes"), expiry 1-365 days
          (the token stays on their machine; never paste it into the chat)
   ```

   Ask which kind the project is: "(a) team-managed (b) company-managed (c) not sure". Not
   sure: in Jira, the project's sidebar shows "You're in a team-managed project" at the bottom
   for team-managed ones.

1. **Sign in — the user does this, never you.** Ask: "Please sign in to Jira from
   a separate terminal window (Terminal, iTerm, a VS Code terminal or a new tmux pane; the agent's `!` prompt can't type answers): `cd <project folder>`, then
   `python3 kanban/board.py jira login --site <site>`. It asks for your email and an
   API token (make one at https://id.atlassian.com/manage-profile/security/api-tokens with
   'Create API token', not 'with scopes')." Never ask for the token, never read
   `~/.slate/credentials.json` (the guard hook blocks it). Then
   `python3 kanban/board.py jira whoami --site <site>` to confirm.
   **Check Jira is ready:** `python3 kanban/board.py jira check --site <site> --project <KEY>`
   (read-only). Go through each `todo` line with the user: missing permissions, not assignable,
   columns only a Jira admin may add (offer the `Jira statuses:` mapping instead), or not a
   project admin (connecting needs one: ask who is). Continue only when it ends with "Ready to
   connect", or the user says to go on knowing what's missing.
2. **Move existing tickets?** Only if the board already has tickets: "Move the <N> tickets on
   the Slate board into Jira? (a) yes — every ticket, its history and ticks move (b) no — start
   the Jira board empty (kanban/tickets.json stays in git history)".
3. **Preview:** `python3 kanban/board.py jira connect --site <site> --project <KEY> --migrate
   yes|no --dry-run`. Show the user what it will create (statuses, epics for phases, issues)
   and that existing Jira issues come in as drafts. Ask "Connect now?".
4. On a yes: the same command without `--dry-run`. Refusals:
   - "already has a Slate board" → ask "Use the board that's already in <KEY>?"; on a yes add
     `--join`.
   - Jira admin rights needed (to create statuses) → show the steps it prints for an admin, or
     offer to map columns onto existing statuses with a `Jira statuses:` line in SLATE.md
     (e.g. `Jira statuses: review=In Review`), then run `connect` again.
5. `python3 kanban/board.py doctor` and `status`; regenerate `## Workflow` (step 5). SLATE.md
   (now `Board source: jira`) and the removal of `kanban/tickets.json` must be committed and pushed,
   so teammates' clones use the Jira board. Then show **what each teammate does, once per
   machine**:

   ```
   Each person, once
   [ ] Has a Jira account with access to <KEY> (a Jira admin invites them)
   [ ] git pull (brings SLATE.md with Board source: jira); Slate plugin at this version or newer
   [ ] Makes an API token: https://id.atlassian.com/manage-profile/security/api-tokens
   [ ] Signs in, in a separate terminal window: python3 kanban/board.py jira login
       (not at the agent's ! prompt, which can't type answers; never paste the token in a chat)
   [ ] Checks: python3 kanban/board.py jira check  (everything "ok")
   [ ] On the team list, so planning can suggest them as an owner by role: /slate:init asks
       only their role and runs add-member me (a project admin runs the add-member line it
       prints when they lack Administer projects)
   Easiest: they run /slate:init in their clone; it walks them through all of this.
   Later: token expired → jira login again · new machine → sign in again · leaving → jira logout
   ```
6. **After connecting, in Jira (company-managed projects only):** the new statuses appear on
   the Jira board under "Unmapped statuses" until a board admin drags each one into a column
   (Board settings → Columns). Until then those cards are hidden on Jira's own board. Slate's
   commands and board page work either way. Team-managed projects need nothing: each status
   is a column already.
7. **Team members:** offer `add-member me --role "<role>"` for the person connecting (their Jira
   name and login email), then `add-member "<name>" --role "<role>" --email <their Jira email>` for
   each other person. The email must find exactly one Jira user who can be assigned issues in the
   project (or, without an email, their full Jira name); a refusal names who matched, so ask the
   user which one and run it again. Nothing is saved until it matches.
8. **Keep the tags:** tell the user that the `[ID]` at the start of a Jira title and the
   `slate` / `slate-<ID>` labels are how Slate recognises its issues. Removing them is reported,
   and the next change to the ticket puts them back.

## Step 4d: move the board into Plane (only when the user chose Plane in step 3)

Do this after step 5 has written SLATE.md (with `Board source: local` for now; `connect` changes it).

0. **Get Plane ready first — the user does this in Plane, once per team.** Show this checklist
   and ask "Is all of this in place? (a) yes (b) not yet — I'll do it and come back". Stop on
   (b): the board stays local until then, and nothing is lost.

   ```
   In Plane, before Slate connects
   [ ] 1. A Plane workspace: Plane Cloud (app.plane.so) or your own Plane at its own address
          (e.g. https://plane.example.com). Its slug is the name in its web address
          (app.plane.so/<slug>/).
   [ ] 2. A project in it. Its identifier is the prefix of its work item ids (ACME in ACME-12).
   [ ] 3. The person connecting is an admin of that project, so Slate can add a state for each
          column (or map columns onto existing states, step 4 below).
   [ ] 4. Everyone who will use the board is a member of the project (Project settings, Members).
   [ ] 5. Each person makes their own personal access token: avatar → Settings → Personal
          access tokens (older Plane: the workspace's Settings → API tokens)
          (the token stays on their machine; never paste it into the chat)
   ```

   Ask, one at a time: "Is it Plane Cloud, or your own Plane? (a) Plane Cloud (b) our own Plane —
   what is its address, the one it opens at in the browser?", "What is the workspace's slug (the
   name after the address, as in app.plane.so/<slug>/)?" and "What is the project's identifier
   (ACME in ACME-12)?" (the project's name works too). Below, `<site flag>` is `--site
   <address>` for their own Plane and nothing for Plane Cloud. Once they have signed in to one
   Plane with `plane login --site`, later `plane` commands use it by default, so the flag can be
   left out after the login.

1. **Sign in — the user does this, never you.** Ask: "Please sign in to Plane from a separate
   terminal window (Terminal, iTerm, a VS Code terminal or a new tmux pane; the agent's `!` prompt
   can't type answers): `cd <project folder>`, then `python3 kanban/board.py plane login <site
   flag>`. It asks for your personal access token without showing it. Don't paste the token here."
   Never ask for the token, never read `~/.slate/credentials.json` (the guard hook blocks it). Then
   `python3 kanban/board.py plane whoami <site flag>` to confirm.
   **Check Plane is ready:** `python3 kanban/board.py plane check <site flag> --workspace <slug>
   --project <KEY>` (read-only). Go through each `todo` line with the user: not a member of the
   project, or columns missing that only a project admin may add (offer the `Plane statuses:`
   mapping instead). Continue only when it ends with "Ready to connect", or the user says to go
   on knowing what's missing.
2. **Move existing tickets?** Only if the board already has tickets: "Move the <N> tickets on
   the Slate board into Plane? (a) yes — every ticket, its history and ticks move (b) no — start
   the Plane board empty (the tickets stay in git history)".
3. **Preview:** `python3 kanban/board.py plane connect <site flag> --workspace <slug> --project
   <KEY> --migrate yes|no --dry-run`. Show the user what it will create (states, modules for
   phases, work items) and that work items already in the project come in as drafts. Ask
   "Connect now?".
4. On a yes: the same command without `--dry-run`. Refusals:
   - "already holds another Slate board's tickets" → ask whether <KEY> is the right project.
   - a project admin needed (to add states) → show what it prints, or offer to map columns onto
     existing states with a `Plane statuses:` line in SLATE.md (e.g. `Plane statuses: review=In
     Review`), then run `connect` again.
   - stopped half-way → fix what it names and run the same command again: it carries on.
5. `python3 kanban/board.py doctor` and `status`; regenerate `## Workflow` (step 5). SLATE.md
   (now `Board source: plane` and the Plane lines) and `kanban/tickets.json` (now only the
   board's shape: team list, columns, rules, phases) must be committed and pushed, so teammates'
   clones use the Plane board. Then show **what each teammate does, once per machine**:

   ```
   Each person, once
   [ ] Is a member of <KEY> in Plane (a project admin adds them)
   [ ] git pull (brings SLATE.md with Board source: plane); Slate plugin at this version or newer
   [ ] Makes a personal access token: avatar → Settings → Personal access tokens
   [ ] Signs in, in a separate terminal window: python3 kanban/board.py plane login
       (not at the agent's ! prompt, which can't type answers; never paste the token in a chat)
   [ ] Checks: python3 kanban/board.py plane check  (everything "ok")
   [ ] On the team list, so planning can suggest them as an owner by role: /slate:init asks
       only their role and runs add-member me (then they commit kanban/tickets.json)
   Easiest: they run /slate:init in their clone; it walks them through all of this.
   Later: token deleted → plane login again · new machine → sign in again · leaving → plane logout
   ```
6. **Team members:** offer `add-member me --role "<role>"` for the person connecting (their Plane
   name and email), then `add-member "<name>" --role "<role>" --email <their Plane email>` for each
   other person. The email must find exactly one member of the Plane project; a refusal names who
   matched, so ask the user which one and run it again. Commit `kanban/tickets.json` afterwards.
7. **Keep the data:** tell the user that the `[ID]` at the start of a work item's name and the
   "Slate data" block at the end of its description are how Slate keeps its tickets in Plane.
   Edit tickets with Slate or the board page, not the description in Plane: Slate rewrites it.

## Step 5: write SLATE.md

Copy `ROOT/templates/SLATE.md` to `SLATE.md` and replace every `{{…}}` placeholder:

- `{{PROJECT_CONTEXT}}`: 2–4 plain sentences — what the product is, who uses it, the key words a newcomer must know (from README/docs; point to them rather than copying)
- `{{PROJECT}}`, `{{PREFIX}}`, `{{LINT_CMD}}`, `{{TEST_CMD}}`, `{{TYPECHECK_CMD}}` (use `none` if absent)
- `{{LIVE_TEST}}`: how to start the app and what to open, or "not possible: <why>"
- `{{EXTRA_REVIEW_CHECKS}}`, `{{STOP_AND_ASK}}`: bullet lists (`- …`); `- none` if empty
- `{{PLAN_STYLE}}`: `plain` or `technical`
- `{{DOCS_MAP_ROWS}}`: one `| need | file |` row per doc; point to files, never copy their content
- `{{BRANCH_PATTERN}}`: `slate/<id>-<slug>` unless the user chose another
- `{{PYTHON_CMD}}`: the Python command (`python3`, `python` or `py -3`)
- `{{BOARD_SERVER}}`: `auto` or `off`; `{{BOARD_PORT}}`: the port (default `8088`)
- `{{AGENT_TOOLS}}`: the answer to step 3 question 15, e.g. `claude-code` or
  `claude-code, copilot-cli, opencode`
- `{{BOARD_SOURCE}}`: `local` (also when the user chose Jira or Plane: `jira connect` in step 4c
  or `plane connect` in step 4d changes it), or `both`. With `both`, add three lines right after it: `Board primary: jira` or
  `Board primary: local` (the user's answer), `Jira site: <site>` and `Jira project: <KEY>`.
- `{{WORKFLOW}}`: fill everything else first and save `SLATE.md` (the generator reads its
  `Python:` line), then run `python3 kanban/board.py workflow --markdown` and replace the
  **whole** `## Workflow` section — from its heading to the next `##` heading — with that output
  (it includes the heading). It describes every state (column title, role, meaning, allowed
  "from" states, whether moving into it needs a note for the ticket's history), the workflow mode, user tests, bugs, unscheduled phases, the board of record,
  the merge driver, the Python command and the unlock rule, all read from the board and this
  repo. **Add nothing inside it:** `doctor` compares it with the board word for word and reports
  `slate-md-workflow-stale` otherwise. Project notes go under "Rules" (next placeholder) or
  "Decisions". If `workflow` isn't in `--help` (an older board), write the section by hand from
  `export --json --statuses`.
- `{{RULES_NOTES}}`: one line each, from the interview: who merges PRs ("PRs are merged by
  <who>; Slate marks a ticket done only after they say it's merged"), how the team works in
  parallel (branches / worktrees; the board of record if not the default). `- none` lines are
  not needed: drop the placeholder line if there is nothing to say.
- `{{SLATE_UPDATES}}`: one line `<today> · Slate <plugin version> set up by /slate:init`

Keep the first line exactly `<!-- slate v<plugin version> · written by /slate:init, safe to edit values -->`.
In refresh mode, edit only the values the user agreed to change and any sections the template
has that `SLATE.md` lacks; keep everything else as the project wrote it.

## Step 6: CLAUDE.md, AGENTS.md, settings, project skill

- [ ] **CLAUDE.md missing** → create it from `ROOT/templates/CLAUDE.md` (`{{PROJECT}}`,
      `{{ONE_LINER}}` = one sentence on what the project is, `{{DOCS_POINTER}}` = where the docs are).
- [ ] **CLAUDE.md present** → do not edit it. Ask once: "Add one line to CLAUDE.md —
      'Planning, tickets and more project context: read SLATE.md (kept up to date as work goes on)' — so agents that only read CLAUDE.md find it?
      (yes/no)". Append only that line, only on yes. Skip the question if the line is already there.
- [ ] Same two rules for **AGENTS.md** with `ROOT/templates/AGENTS.md`.
- [ ] **Team settings (always; no question).** So everyone who clones the repo gets Slate, make
      sure the **project's** `.claude/settings.json` (in the repo, committed) contains the entry
      below. **Always the project settings file — never the user's `~/.claude/settings.json`**
      (Slate never edits user settings). Create the file if
      missing; if it exists, merge (keep every existing key; merge objects, never replace them;
      leave it alone if the entry is already there). Tell the user what you added.

  ```json
  {
    "extraKnownMarketplaces": {
      "slate": {
        "source": { "source": "github", "repo": "Zidane786/slate" },
        "autoUpdate": true
      }
    },
    "enabledPlugins": {
      "slate@slate": true
    }
  }
  ```

  When someone clones the repo and accepts Claude Code's folder-trust prompt, Claude Code adds
  the Slate marketplace in the background and loads the plugin (Slate's marketplace entry is a
  relative path, so no install command is needed); the first time they see "Plugins changed.
  Run /reload-plugins to activate." `autoUpdate` keeps Slate updated. (`claude -p` and cloud
  sessions never show the trust prompt; there, install with `claude plugin install slate@slate`.)
  GitHub Copilot CLI doesn't read `.claude/settings.json`: Copilot users install once with
  `copilot plugin marketplace add Zidane786/slate` and `copilot plugin install slate@slate`.

  **If `.claude/settings.json` is ignored by git** (`git check-ignore -q .claude/settings.json`
  succeeds): still write the entry, but **don't edit `.gitignore`**. Tell the user: "Your
  `.gitignore` excludes `.claude/settings.json`, so people who clone this repo won't get Slate
  automatically. If you want them to, commit that file (remove it from `.gitignore`)."
- [ ] **Project skill (only if the user said yes in step 3.14).** Create
      `.claude/skills/<name>/SKILL.md` with frontmatter `name` and `description` and the exact
      steps of that one extra command, and add it to `SLATE.md` under "Commands". Nothing else.

## Step 7: show what you did

- List every file created or changed (`git status --short`, including `.gitattributes` and
  `.gitignore`), and show `SLATE.md`.
- Tell the user how to open the board: the live URL from step 4b (`Board server: auto`), or
  `python3 kanban/board.py serve --port <port>` in a terminal. Live mode saves clicks (ticks,
  Pass/Fail, moving cards, notes) to the board through board.py; a plain
  `cd kanban && python3 -m http.server 8088` or opening `kanban/index.html` gives a **view-only**
  board whose clicks stay in that browser (its "Copy as board.py commands" button turns them into
  commands). Over SSH: `ssh -L <port>:localhost:<port> <host>`, then open the URL on your machine.
- **Explain unlock once**, in plain words: "Slate blocks direct edits to `tickets.json`. If one
  is ever truly needed, Claude asks for a one-time unlock: in Manual, Accept edits or Auto mode
  Claude Code shows its approval card and your Yes allows exactly one edit; in Plan, Bypass
  permissions or Don't-ask mode you run `python3 kanban/board.py unlock --reason "…"` in your own
  terminal (or a tmux pane) and type the code it shows." In GitHub Copilot CLI the card shows in every mode, even Autopilot with Allow all; a `copilot -p` run refuses it, and the user types the code in their own terminal. In OpenCode V2 the plugin refuses unlock commands from the agent, because a card reply cannot be told apart from an unattended `--auto` reply: you run the command in your own terminal (or a tmux pane) and type the code it shows.
- Suggest committing these files, then `/slate:plan "<an idea>"` as the next step.

## If a hand edit of tickets.json is ever needed

Never write `kanban/tickets.json` yourself. First try the `fix:` lines `check` prints: board.py
accepts a write on a broken board when it removes errors and adds none ("repair: N errors left").
If a hand edit is still needed (for example git conflict markers from a merge without the Slate
merge driver), explain why to the user, then run exactly
`python3 kanban/board.py unlock --reason "<why>" --minutes 5` (no `cd … &&`, no pipes: only the
plain command can activate an unlock). Claude Code shows its approval card in Manual, Accept edits and Auto mode; in Plan, Bypass and Don't-ask mode the guard refuses it, and the user runs `unlock` in their own terminal and types the code it shows. One unlock = one edit. If the user declines, stop.
In GitHub Copilot CLI the card shows in every mode, even Autopilot with Allow all; a `copilot -p` run refuses it, and the user types the code in their own terminal. In OpenCode V2 the plugin refuses the command from the agent, so ask the user to run it in their own terminal (a second tmux pane works well) and type the code it shows.

## Checklist before you finish

- [ ] No existing `CLAUDE.md` / `AGENTS.md` changed except the one agreed line
- [ ] `python3 kanban/board.py check` passes and `version --against` says `same`
- [ ] `SLATE.md` has no `{{` left and starts with the version line
- [ ] No ticket was created, edited or deleted
- [ ] Merge driver installed (git repos) and `.gitignore` has `kanban/.slate-unlock*.json`,
      `kanban/.slate-write.lock`, `kanban/.slate-serve.json`, `kanban/.slate-serve.log`
- [ ] With `opencode` in `Agent tools:`: `.opencode/plugins/slate/` holds `index.js`, the guard,
      skills and board assets; `.opencode/commands/slate-*.md` exists; `opencode.jsonc` has
      `instructions: ["SLATE.md"]`. Without it: no `.opencode/` folder and no `opencode.jsonc`
      were created.
- [ ] `SLATE.md` has `Python:`, `Board server:`, `Board port:`, a filled `## Workflow` and a
      `## Slate updates` line; `python3 kanban/board.py doctor --against "<ROOT>"` shows no
      `setup` problems
- [ ] States and rules changed only as the user agreed, after seeing the picture
