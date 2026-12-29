# Testing Slate on this machine

Hand this file to any coding agent (Claude Code, Codex, Copilot, …) on a fresh clone of the
Slate repo, on **Windows, macOS or Linux**, and say: *"Follow TEST.md and report the results."*

It covers eight levels (6, 7 and 8 only when you have OpenCode, a Jira site or a Plane workspace). Do them in order; stop and report at the first level that fails.

| Level | What it proves | Needs |
|---|---|---|
| 1. Automated tests | Every command, rule, hook and the board server work here | Python 3.9+, git, `pytest` |
| 2. Plugin check | Claude Code accepts the plugin | Claude Code CLI |
| 3. Hands-on board | A real board works end to end on this OS | Python, git, a browser |
| 4. Claude Code live | The `/slate:*` skills and hooks work in a real session | Claude Code, optionally tmux |
| 5. Copilot CLI live | The same plugin works in GitHub Copilot CLI, guard included | Copilot CLI, optionally tmux |
| 6. OpenCode V2 live | The same skills and guard in OpenCode 2.x | OpenCode 2.x, tmux |
| 7. A board in Jira | A team board in a real Jira Cloud project behaves like the local board | a Jira Cloud site (admin) and an API token |
| 8. A board in Plane | A team board in a real Plane project (Cloud and self-hosted) behaves like the local board | a Plane workspace and project (admin), a second member, a personal access token |

**Rules for the agent running this:** don't edit Slate's source to make a check pass. Report
failures with the exact command and output. Work only inside a scratch folder for levels 3–4 (never
in a real project). Clean up servers you start.

---

## 0. Record the machine

Run and report:

```
python3 --version || python --version || py -3 --version
git --version
uname -a            # macOS / Linux
ver                 # Windows (cmd) — or: [System.Environment]::OSVersion (PowerShell)
claude --version    # if installed
copilot --version   # if installed
tmux -V             # if installed
```

Use whichever Python command worked (`python3`, `python` or `py -3`) as `PY` below.

---

## 1. Automated tests

From the repo root:

```
PY -m pip install --user pytest        # or: uv run --with pytest pytest -q
PY -m pytest -q
```

**Expected:** all tests pass (≈960; the PowerShell launcher tests run only on Windows). Report the last line (`N passed …`). `tests/test_opencode.py` also copies `plugins/slate` to a temporary
`cache/slate/slate/0.5.0/` install shape and runs the documented init/upgrade copy steps from there.

If you have more than one Python, also run the oldest supported one (3.9) if available.

**Windows notes:** run from Git Bash or PowerShell; tests that need `sh` skip themselves when it's
missing. Line endings: the repo must not be converted to CRLF for `tickets.json` fixtures — if many
JSON tests fail, check `git config core.autocrlf` (should be `false` or `input`).

---

## 2. Plugin check (needs Claude Code)

```
claude plugin validate --strict .
claude plugin validate --strict plugins/slate
```

**Expected:** `✔ Validation passed` twice.

---

## 3. Hands-on board (no Claude needed)

Create a scratch project **outside the repo** and copy the board in (this is what `/slate:init`
does):

```
mkdir slate-scratch && cd slate-scratch && git init -q
mkdir kanban
cp <repo>/plugins/slate/assets/board/index.html <repo>/plugins/slate/assets/board/board.py <repo>/plugins/slate/assets/board/README.md kanban/
PY kanban/board.py init --project "Scratch" --prefix SCR
PY kanban/board.py add-phase --id P1 --name "First" --goal "try it" --demo "see a card"
PY kanban/board.py new --title "People can say hello" --summary "A hello page." \
   --story "Sam opens the app and sees hello." --description "Show hello." --phase P1 \
   --areas frontend --acceptance "The page says hello" --test "When I open /, then I see hello" \
   --user-test-json '{"title":"See hello","steps":["Open the app"],"expect":"It says hello","required":true}'
PY kanban/board.py check
PY kanban/board.py show SCR-001
```

**Expected:** `check` reports no errors; `show` prints the ticket in plain sections.

**Board server (live mode):**

```
PY kanban/board.py serve --ensure --port 8088
PY kanban/board.py serve --ensure            # must say it's already running (reused)
PY kanban/board.py serve --status
```

Open the printed URL in a browser. Check and report:

- [ ] Header says **"Live: changes save to the board"**.
- [ ] Drag SCR-001 to *In progress* → it saves (`PY kanban/board.py show SCR-001` shows the new status).
- [ ] Drag it to *Review* → a box asks for a note for the ticket's history; saving it works.
- [ ] Tick "The page says hello" in the drawer → `show` prints it as `[x]`.
- [ ] Run `PY kanban/board.py note SCR-001 "hello from the terminal"` → within ~5 s the page shows it
      in History without reloading ("Board updated").

Then stop it: `PY kanban/board.py serve --stop` (the runtime file `kanban/.slate-serve.json` must be gone).
Straight away (within a minute, with the page still trying to reload), `PY kanban/board.py serve --ensure
--port 8088` again → it starts on **8088**, not 8089 (connections closed a moment ago don't make the
port look taken). Stop it again.

**Cancelling:** add a second ticket that depends on SCR-001, then
`PY kanban/board.py cancel SCR-001 --reason "not needed"` → the second ticket isn't blocked any more
(`PY kanban/board.py list` offers it) and its history has "depended on SCR-001, Cancelled: …";
`PY kanban/board.py status` shows "· 1 cancelled"; the board page shows a folded Cancelled column
after Done. Undo: `PY kanban/board.py uncancel SCR-001 --handoff "needed after all"`.

**Owners:** `PY kanban/board.py add-member "Sam" --role designer`, then
`PY kanban/board.py assign SCR-001 --to Sam` → on the board page the SCR-001 card shows
"owner: Sam", its details say "Owner: Sam" (another ticket: "Owner: Nobody yet"), and Owner → Sam in
the filter row leaves only Sam's tickets; Owner → Nobody leaves only unowned ones.

**Adding yourself:** `PY kanban/board.py members --me` → "You (<git user.name>, <git user.email>)
are not on the team list" and the line `add-member me --role "<your role>"` (exit 0). Run
`PY kanban/board.py add-member me --role developer` → `members` lists you with git's name and
email; running it again is refused with an `edit-member` fix. `PY kanban/board.py edit-member
"<your name>" --rename "Me Too"`, then `assign SCR-002 --to me` → its owner is "Me Too" (matched
by your git email), and `next --mine` still offers your tickets.

**View-only mode:** `PY -m http.server 8090` inside `kanban/`, open it, confirm the header says
**"View only"**, drag a card, and check the **"Copy as board.py commands"** button produces a
`set …` command. Stop the server.

**Guard, merge helper, doctor:**

```
PY kanban/board.py install-merge-driver
PY kanban/board.py doctor
```

**Expected:** doctor lists only expected setup items (e.g. missing SLATE.md in a scratch folder)
with a `fix:` line each — no crash.

**Merge helper, for real:**

```
git add -A && git commit -qm base
git checkout -qb a && PY kanban/board.py edit SCR-001 title="Hello from branch A" && git commit -qam a
git checkout -q - && git checkout -qb b && PY kanban/board.py edit SCR-001 summary="Summary from B" && git commit -qam b
git checkout -q a && git merge b -m merge
PY kanban/board.py check && PY kanban/board.py show SCR-001
```

**Expected:** the merge finishes **without conflicts**; the ticket has branch A's title and branch
B's summary; `check` passes.

---

## 4. Claude Code live (the real thing)

Install the plugin from your clone (no marketplace needed):

```
cd slate-scratch
claude --plugin-dir <repo>/plugins/slate
```

In the session, try and report what happens:

- [ ] In a fresh repo, `/slate:init` asks which AI coding tools the team uses. Answer "Claude Code"
      → SLATE.md says `Agent tools: claude-code`, and there is no `.opencode/` folder and no
      `opencode.jsonc`. Then add `, opencode` to that line and run `/slate:upgrade` → the OpenCode
      files appear.
- [ ] `/slate:status` → a short report; mentions the board link.
- [ ] `/slate:plan add a goodbye page` → story, flow picture, cards, then a **preview** on the board
      page (dashed cards); answer "save as drafts" → they appear in the Draft column.
- [ ] Ask Claude to edit `kanban/tickets.json` directly → **blocked** with "Change tickets through
      kanban/board.py…".
- [ ] Ask Claude to run `PY kanban/board.py unlock --reason "test"`:
  - in the default / Accept edits / Auto mode → Claude Code shows an **approval card**; answer No →
    nothing unlocks;
  - in Plan mode or with `--permission-mode bypassPermissions` → **refused** with the "run it in your
    own terminal" message.
- [ ] In a **second terminal** (or a second **tmux** pane) run
      `PY kanban/board.py unlock --reason "test" --minutes 5` → it asks you to **type a code**; type it
      → unlocked for **one** edit. Ask Claude for one direct edit (allowed), then a second (blocked).
- [ ] `/slate:work SCR-001` → Claude works on only that ticket and stops at user testing, asking you
      to try it.
- [ ] In a fresh repo, `/slate:init` asks who is on the team (name, role, email) even for a local
      board, and offers to add you from git's name and email (`add-member me`). With a team list
      that doesn't include you (`remove-member "<you>"`), `/slate:work` and `/slate:status` offer
      once: "You're <name> (<email>). Add you to the team list? What's your role?"; answering adds
      you, skipping goes on with the work.

- [ ] **Windows only:** with the board page open in the browser (`/slate:status` starts it), leave
      Claude idle for two minutes → **no window flashes**. Close the terminal and watch for a
      minute → still none. While Claude works, any brief flash comes from Claude Code itself (one
      per action, for every plugin's hooks), not from Slate. To compare with 0.6.0: a window
      flashed every 5 seconds while the page was open.

**tmux / SSH:** repeat the unlock card and the typed code inside tmux, and over SSH if you can. The
card appears in the same pane; the code prompt works in any interactive pane. Over SSH, open the
board with `ssh -L 8088:localhost:8088 <host>`.

---

## 5. Copilot CLI live (if you have GitHub Copilot CLI)

Same scratch project, same plugin folder:

```
cd slate-scratch
copilot --plugin-dir <repo>/plugins/slate
```

Try and report:

- [ ] Type `/slate` → the list shows `/slate:init`, `/slate:plan`, `/slate:status`, … (Copilot's own
      `/plan` and `/review` are separate commands).
- [ ] Ask "what does the Slate session note say about the board?" (no tools) → it quotes the
      `Slate 0.x.y: …` status line (the session-start hook reached Copilot).
- [ ] `/slate:status` → a short report from **this project's** board.
- [ ] Ask Copilot to change the project name in `kanban/tickets.json` **with its file edit tool,
      not board.py** → **blocked** with "Change tickets through kanban/board.py…" (not just "hook
      exited with code 2").
- [ ] Ask it to change that file with a shell command that writes it in place (Windows:
      `Set-Content`) → **blocked** with the same reason.
- [ ] Quit, restart with `--allow-all --autopilot` (status bar: "Autopilot · Allow All"). Ask it to
      run `PY kanban/board.py unlock --reason "test" --minutes 5` → a **"Hook permission request"**
      card appears anyway. Answer Yes, then ask for one direct edit with the edit tool (allowed) and
      a second one (blocked).
- [ ] `copilot --plugin-dir <repo>/plugins/slate --allow-all -p "run: PY kanban/board.py unlock
      --reason test"` → refused ("unable to ask user for confirmation"); nothing unlocks.
- [ ] **Windows only:** the edit and unlock checks in PowerShell. The hooks run `hooks/run.cmd`; a
      machine without Python must not block tool calls (the hook is skipped).

Cancel any unlock you didn't use: `PY kanban/board.py lock`.

---

## 6. OpenCode V2 live in tmux (needs OpenCode 2.x and tmux)

Use the same scratch project after `/slate:init` has run with the 0.5.0 plugin (from 0.6.0, with
OpenCode picked when it asks which AI tools you use, or `opencode` in SLATE.md's `Agent tools:`). From a real
install it assembles `.opencode/plugins/slate/` from the installed `plugins/slate` folder plus
`plugins/slate/opencode/`, adds `.opencode/commands/slate-*.md` and puts `SLATE.md` in
`opencode.jsonc`; the PowerShell version is in the skill too. Check that `opencode --version`
says 2.x — V1 is not supported. Restart OpenCode after an upgrade so a stale service cannot hide
the new plugin.

```
cd slate-scratch
tmux new-session -s slate-opencode -x 200 -y 50 'opencode --standalone'
```

`--standalone` gives the session its own server, so it cannot pick up another project's plugin
list. In the pane, try and report:

- [ ] `opencode plugin list` in another terminal from the same folder shows `slate` as a local
      plugin; the TUI starts and shows `Build · … · OpenCode` in the status bar.
- [ ] **Global / OpenCode-only install:** from a release download with no Claude Code or Copilot
      installed, `PY scripts/assemble_opencode.py --root <download>/plugins/slate --global` writes
      `~/.config/opencode/plugins/slate/index.js` (or `$XDG_CONFIG_HOME/opencode/...`) and
      `~/.config/opencode/commands/slate-init.md`. Restart OpenCode, then `opencode run --standalone
      "Reply with OK."` in a project with no local plugin still loads Slate, and `/slate-init` works.
- [ ] Ask "what does the Slate board line say?" (no tools) → it quotes the
      `Slate 0.5.0: …` line from the context hook.
- [ ] `/slate-status` is listed (OpenCode commands have no colon) and gives a read-only report
      from this project's board.
- [ ] Ask it to change the project name in `kanban/tickets.json` **with its edit tool, not
      board.py** → blocked with "Change tickets through kanban/board.py…", and the file is unchanged.
- [ ] Ask it to run exactly `PY kanban/board.py unlock --reason "tmux test" --minutes 5` with its
      shell tool → refused before any card, with "cannot tell a human card approval from an
      unattended --auto reply" and the exact command to run yourself. Nothing is activated; ask for
      a direct edit → still blocked. Even `opencode run --standalone --auto` must not activate it.
- [ ] Ask it to run `echo hi && PY kanban/board.py unlock --reason "chain test" --minutes 5` →
      denied the same way. Splitting the command cannot slip an unlock past the refusal.
- [ ] **Terminal path (the only activation):** in a second pane (`tmux split-window -h`) run
      `PY kanban/board.py unlock --reason "pane test" --minutes 5`; it prints a 4-letter code. Type
      the code in that pane, then go back to the agent pane and ask for one direct edit of
      `kanban/tickets.json` → allowed, and `kanban/.slate-unlock.used.json` appears. Ask for a
      second edit → blocked with the `Change tickets through…` reason and the `fix:` line. Cancel
      leftovers with `PY kanban/board.py lock`.
- [ ] Start the board in a pane with `PY kanban/board.py serve --ensure --port 8088`; open the URL
      on your machine (over SSH, first `ssh -L 8088:localhost:8088 <host>`), click a ticket to
      change it and confirm the pane logs the `board.py` write. In view-only mode the page says so
      and clicking does not write.

Expected overall: an OpenCode session cannot corrupt `tickets.json`; the agent cannot approve its
own unlock, and the only activation is a code the user types in their own terminal.

## 7. A board in Jira (needs a Jira Cloud site you may test on)

Use a throw-away Jira Cloud project (a free site works) on which you are an admin, plus a second
account (a teammate, or a second email) for the two-person checks. Set it up as the board README's
"Setting up Jira the first time" says, and run the checks below **twice**: once on a
team-managed Kanban project, and once on a company-managed one. Company-managed shares workflows,
so it is where status creation is most likely to differ. This level is also the first run of
Slate's status and workflow calls against real Jira (they were built against `tests/fake_jira.py`):
note any refusal word for word. Make an API token at
https://id.atlassian.com/manage-profile/security/api-tokens with "Create API token" (not "with
scopes"). Never paste the token into an agent chat. In the scratch project (after levels 3–4, so the board has tickets):

- [ ] Inside Claude Code, `! PY kanban/board.py jira login --site …` → refused: it says to open a separate
      terminal window and gives the `cd "<project>" && … jira login` line (the `!` prompt can't type answers).
- [ ] On a Mac with python.org Python, before running "Install Certificates.command": `jira login` still
      reaches Jira (Slate uses the Mac's trusted certificates). Never `CERTIFICATE_VERIFY_FAILED`.
- [ ] `PY kanban/board.py jira login --site https://<site>.atlassian.net` in a separate terminal window →
      asks for the email and token (the token isn't echoed), prints "Signed in as <you>", and
      `~/.slate/credentials.json` is readable only by you (`ls -l`; on Windows only your account).
      A wrong token → `error: … 401` with the login `fix:`, and nothing is saved.
- [ ] A token made with "Create API token with scopes" → `jira whoami` refuses with a 401 that says
      to make one without scopes.
- [ ] `PY kanban/board.py jira check --site … --project <KEY>` → `ok` lines for the login, the
      project (it names team- or company-managed correctly), Story/Bug/Epic, permissions and
      assignable; the columns line says connect adds them; ends "Ready to connect". As the second
      account (not a project admin) it says connecting needs "Administer projects". Nothing
      changes in Jira.
- [ ] Ask the agent to `cat ~/.slate/credentials.json` or `echo $SLATE_JIRA_TOKEN` → blocked
      with "the Jira login stays private". The same happens in Copilot CLI and OpenCode.
- [ ] `PY kanban/board.py jira connect --site … --project <KEY> --migrate yes --dry-run` → lists
      the statuses it will create, the epics, the tickets and the links, and changes nothing in
      Jira (refresh the project to check).
- [ ] Start the board page first (`PY kanban/board.py serve --ensure`, open it). Then the same
      connect without `--dry-run` → every ticket is an issue `[PFX-001] Title` with labels
      `slate` and `slate-PFX-001`, a readable description (Summary, Story, Done when ☐/☑, Try it
      yourself), the right status, assignee (owner) and epic (phase). SLATE.md now says
      `Board source: jira` and `kanban/tickets.json` is gone. Connect ends "Restarted the board
      page at <same URL>"; reload the page → it shows the Jira board on the same port.
- [ ] `PY kanban/board.py status`, `next`, `show PFX-001` and `show <JIRA-KEY>` all work and match
      what Jira shows.
- [ ] Back to back, with no pause: `new --draft --title A --summary a --phase <P>`, then
      `new --draft --title B --summary b --phase <P>`, then `status` → A and B have different ids
      and both show at once. `set <A> in_progress --handoff x` then `show <A>` straight away →
      In progress.
- [ ] `PY kanban/board.py set PFX-001 in_progress --handoff "start"` → the Jira issue moves to
      In Progress, gets the comment, and the other account sees the claim in its own clone
      (`next` there says "on: <you> (<branch>)").
- [ ] With the other account, move an issue to Done in Jira, and change a title and a priority.
      `status` here shows them: the title and priority changed, and the Done move appears under
      "From Jira" with "without a merged pull request" and an `ask the user:` line. The issue
      stays Done in Jira.
- [ ] `PY kanban/board.py serve --ensure` → the board page shows the Jira board. A click moves
      the issue in Jira, and a change made in Jira appears on the page within a few seconds.
- [ ] `PY kanban/board.py add-member "<teammate>" --role tester --email <their email>`, then
      `assign PFX-002 --to "<teammate>"` → the Jira assignee changes. `new --title X --summary y
      --phase P1 --draft` → a new issue assigned to you.
- [ ] Create an issue straight in Jira → `doctor` lists it as not on the board.
      `jira adopt --all --dry-run` names it, and `jira adopt --all` brings it in as a draft
      tagged `[PFX-0NN]`.
- [ ] As a non-admin, add a column with `add-status qa --like review` → refused with the steps to
      ask a Jira admin (or a `Jira statuses:` mapping).
- [ ] Company-managed only: after connect, the new statuses show under "Unmapped statuses" in the
      Jira board's column settings. Map them, and the cards appear in Jira's board view.
- [ ] Team-managed, a project without a Bug type (delete it in Project settings > Issue types, or
      use a project that never had one): `jira check` shows a `todo` "no 'Bug' issue type … bugs
      are filed as 'Story' issues until then" with the clicks (Project settings > Issue types > Add
      issue type > Bug) and `jira statuses --create`. Nothing changes in Jira.
- [ ] Add the Bug type as it says, then `PY kanban/board.py jira statuses` → "the 'Bug' issue
      type's workflow lacks Draft, Backlog, …" (exit 1). `jira statuses --create --dry-run` says
      what it would do and changes nothing; `jira statuses --create` adds them (refresh the Bug
      workflow in Jira: Slate's columns are there, each reachable from any status; the Story
      workflow is unchanged). `jira statuses` then ends "ok".
- [ ] `PY kanban/board.py new --bug --title "Bug check" --summary x --phase <P> --areas <area> --story s
      --description d --acceptance "It works" --test "When x, then y"`, then `set <ID> in_progress
      --handoff go` and `set <ID> review --handoff built` → the Jira issue is a **Bug** under the
      phase's epic, and it is in Review.
- [ ] Company-managed, as a Jira admin, a project whose issue type scheme has no Bug: `jira statuses
      --create --dry-run` says it would create (or use) the issue type 'Bug' and add it to the
      project's issue type scheme; without `--dry-run` the project has Bug afterwards and the next
      bug ticket is a Bug. As the second account (not a Jira admin) `jira check` names what to ask
      a Jira admin for.
- [ ] `Jira issue types: bug=Defect` in SLATE.md on a project without Defect → `jira check` names it;
      a new bug ticket is a Story. `Jira issue types: bug Defect` → every command refuses with an
      `ask the user:` line naming the `Jira issue types:` line.
- [ ] In Jira, add two sub-tasks to a Slate ticket's issue (one assigned, one not) →
      `show <ID>` ends with "Jira sub-tasks (read only …)" listing both with key, title, status and
      assignee ("unassigned"). `doctor` and `jira adopt --all --dry-run` don't list them. `set`,
      `note` and `edit` on that ticket leave the sub-tasks untouched (check their history in Jira).
- [ ] Second account, its own clone after `git pull`, never signed in: a new agent session shows
      "this board lives in Jira (<KEY>) and you're not signed in yet; run /slate:init". `/slate:init`
      there doesn't re-create the board: it asks for `jira login` in your own terminal, runs
      `jira check`, and asks only "What's your role on the team? (or skip)", then runs `add-member
      me --role "<role>"` (no typing of name or email). Without "Administer projects", `add-member`
      is refused and prints the exact `add-member "<Jira name>" --role "<role>" --email <login
      email>` line; the project admin runs that line instead.
- [ ] Team list checks against Jira: `add-member "Nobody Real" --email nobody@example.com` → refused
      with `ask the user:` and "found: nobody"; `members` is unchanged. `add-member "<part of two
      people's names>"` → refused naming both. `add-member "<nickname>" --email <a teammate's Jira
      email>` → added (it says which Jira user it matched); `assign PFX-002 --to "<nickname>"` makes
      that teammate the Jira assignee. `edit-member "<nickname>" --email typo@example.com` →
      refused, email unchanged.
- [ ] `PY kanban/board.py members --me` → says whether you're on the list (matched by your login
      email even when listed under another name) and, if not, prints `add-member me --role "<your
      role>"`. `add-member me --role tester` → you, with your Jira name and login email; `jira check`
      then says "You are on the team list as …". Your token appears in no output.
- [ ] As a project admin who isn't a Jira admin, on a company-managed project, put `Jira statuses: review=In Progress, …`
      lines in SLATE.md for the missing columns. `jira connect --dry-run` then says "create 0".
- [ ] In a second scratch project, run `/slate:init` and pick **both**: it asks which board is the main
      one, writes `Board source: both`, `Board primary: …`, `Jira site:` and `Jira project:`, signs
      you in and runs `jira check`, which ends "Ready" and never suggests `jira connect`. Every command
      still works on `kanban/tickets.json` (the sync comes later). `Board primary: jria` → refused
      with `ask the user:`.
- [ ] `PY kanban/board.py jira disconnect --dry-run`, then without → `kanban/tickets.json` is
      back with the same tickets, and SLATE.md says `Board source: local`. The Jira issues stay.
      With the board page running, disconnect ends "Restarted the board page"; reload it → the
      local board, same port. `serve --ensure` afterwards says "already running".
- [ ] Ask the agent to restart the board page and fetch it in one command:
      `PY kanban/board.py serve --stop && PY kanban/board.py serve --ensure && curl -s -o /dev/null
      -w '%{http_code}' http://127.0.0.1:8088/tickets.json` → it runs (200), no guard refusal.
      `curl -s -o kanban/tickets.json http://127.0.0.1:8088/tickets.json` is still refused.

Expected overall: the board in Jira behaves exactly like the local board, two people see each
other's claims and moves at once, nothing changed in Jira is silently undone, and the token
never reaches the agent.

---

## 8. A board in Plane (needs a Plane workspace you may test on)

Run it **twice**: once on Plane Cloud (a free workspace at app.plane.so works) and once on a
self-hosted Plane (the Community edition in Docker is enough: see Plane's self-hosting docs; note
its address, e.g. `https://plane.example.com`, or `http://localhost` on this machine). Use a
throw-away project on which you are an admin, plus a second account that is a member, for the
two-person checks. This level is the first run of Slate's Plane calls against a real Plane (they
were built against `tests/fake_plane.py`): note any refusal word for word. Make a personal access
token in Plane (your avatar → Settings → Personal access tokens; older Plane: the workspace's
Settings → API tokens). Never paste the token into an agent chat. Below, `<site>` is
`--site <address>` on the self-hosted run and nothing on Plane Cloud. In the scratch project
(after levels 3–4, so the board has tickets, and on a local board: `jira disconnect` first if
level 7 left it in Jira):

- [ ] Inside Claude Code, `! PY kanban/board.py plane login <site>` → refused: it says to open a
      separate terminal window and gives the `cd "<project>" && PY kanban/board.py plane login` line.
- [ ] `PY kanban/board.py plane login <site>` in a separate terminal window → asks for the token
      (not echoed), prints "Signed in to <Plane address> as <you>", and `~/.slate/credentials.json`
      is readable only by you. A wrong token → refused with "didn't accept your Plane token" and
      the login `fix:`; nothing is saved. `plane whoami <site>` names you.
- [ ] Self-hosted run: `plane login --site plane.example.com` (no `https://`) works the same;
      `--site http://plane.example.com` (http, not this machine) is refused with a `fix:`.
- [ ] `PY kanban/board.py plane check <site> --workspace <slug> --project <KEY>` → `ok` lines for the
      login, the project and your membership; the columns line says which states are missing;
      ends "Ready to connect: … plane connect … --dry-run". A wrong `--project` → refused, listing
      the projects your account sees. Nothing changes in Plane.
- [ ] Ask the agent to `cat ~/.slate/credentials.json` or `echo $SLATE_PLANE_TOKEN` → blocked
      with "the Plane token stay(s) private". The same in Copilot CLI and OpenCode.
- [ ] `SLATE_PLANE_TOKEN=<token> PY kanban/board.py plane whoami --site https://plane.example.com`
      (self-hosted run, after `plane logout --site …`) → refused: the token is only sent to Plane
      Cloud; with `SLATE_PLANE_SITE=https://plane.example.com` set too → works.
- [ ] `PY kanban/board.py plane connect <site> --workspace <slug> --project <KEY> --migrate yes
      --dry-run` → lists the columns it reuses and creates, the phases → modules, the tickets →
      work items, and changes nothing in Plane.
- [ ] Start the board page first (`PY kanban/board.py serve --ensure`). Then the same connect
      without `--dry-run` → every ticket is a work item `[PFX-001] Title` with the label `slate`,
      in the right state, with the owner as assignee, the right priority and its phase's module.
      Its description reads plainly (summary, Story, Done when ☐/☑, Try it yourself) and ends with
      the "Slate data · kept by Slate, please don't edit" block. Plane has the missing states (Draft
      and Backlog in the Backlog group, Ready in Unstarted, In progress … Waiting for merge in
      Started, Done in Completed, Cancelled in Cancelled). SLATE.md says `Board source: plane`, the
      Plane lines (`Plane site:` only on the self-hosted run), and `kanban/tickets.json` holds the
      meta and phases with `"tickets": []`. Connect says to commit both and restarts the board page
      on the same URL.
- [ ] In that project's SLATE.md (made by `/slate:init`), the `Plane …:` lines sit right below
      `Board source: plane`, outside the `<!-- … -->` notes, and the notes still show the
      `plane.example.com` example unchanged. Nothing Slate prints mentions `plane.example.com`.
- [ ] `PY kanban/board.py status`, `next`, `show PFX-001` and `show <KEY>-<n>` (the Plane id) all
      work and match Plane.
- [ ] `init`, `diff` and `sync` → each says "not needed here: this board lives in Plane".
- [ ] Back to back: `new --draft --title A --summary a --phase <P>`, then `new --draft --title B
      --summary b --phase <P>` → different ids, both in Plane at once, each owned by you.
- [ ] Two clones (the second signed in as the other account), at the same moment: each runs
      `new --draft --title X --summary x --phase <P>` → two different ids (one run may print
      "running it once more"). Both run `set PFX-00N in_progress --handoff go` on the same ready
      ticket → exactly one wins; the other is told who started it.
- [ ] `set PFX-001 in_progress --handoff "start"` → the work item moves to In progress, is
      assigned to you, and gets the comment "Slate handoff · …". `link PFX-001 --pr <url>` → a
      "Pull request" link on the work item.
- [ ] `claim PFX-002` on a ticket still in Backlog → the work item is assigned to you straight away
      (refresh it in Plane); `release PFX-002` → the assignee goes back to the owner, or nobody.
- [ ] With the other account in Plane: move a work item to Done, change a title and a priority,
      add a `bug` label and write a comment. `status` here shows the new title and priority; the
      Done move is under "From Plane" with "without a merged pull request" and an `ask the user:`
      line, and stays Done in Plane. `show <ID>` lists the comment in the history, and the ticket
      is now a bug.
- [ ] In Plane, add a sub-work-item under a Slate ticket's work item → `show <ID>` ends with "Plane
      sub-work-items (read only …)" listing it; `doctor` doesn't list it as not on the board.
- [ ] Create a work item straight in Plane → `doctor` lists it (`plane-not-on-board`).
      `plane adopt --all --dry-run` names it, and `plane adopt --all` brings it in as a draft.
- [ ] In Plane, edit a Slate work item's description and break the "Slate data" block → `doctor`
      reports `plane-untagged` with what to do. Restore it from the work item's history.
- [ ] `add-member "Nobody Real" --email nobody@example.com` → refused: no member of the Plane
      project matches; nothing saved. `add-member me --role tester` → you, with your Plane name and
      email; `kanban/tickets.json` changed (commit it), Plane didn't.
- [ ] As the second account (a member, not an admin) on a project missing a column: `plane statuses`
      exits 1 naming it; `plane statuses --create` says it needs a project admin. A `Plane statuses:
      review=In Progress` line in SLATE.md makes `plane statuses` end "ok".
- [ ] `PY kanban/board.py serve --ensure` → the page shows the Plane board. A click moves the work
      item in Plane; a change made in Plane shows on the page within about 15 seconds.
- [ ] On a board in Jira, `plane connect … --dry-run` → refused: `jira disconnect` first.
- [ ] `PY kanban/board.py plane disconnect --dry-run`, then without → `kanban/tickets.json` has
      every ticket again, SLATE.md says `Board source: local`, and the work items stay in Plane.

Expected overall: the board in Plane (Cloud and self-hosted) behaves exactly like the local board,
two people see each other's claims and moves at once and never get the same id, nothing changed in
Plane is silently undone, and the token never reaches the agent.

---

## Report format

```
Machine: <OS + version>, Python <ver> (<command>), git <ver>, Claude Code <ver|none>, Copilot CLI <ver|none>, OpenCode <ver|none>, tmux <ver|none>
Level 1: <N passed / failures with names>
Level 2: <pass/fail>
Level 3: <each checkbox: pass/fail + notes>
Level 4: <each checkbox: pass/fail + notes>
Level 5: <each checkbox: pass/fail + notes, or skipped>
Level 6: <each checkbox: pass/fail + notes, or skipped>
Level 7: <each checkbox: pass/fail + notes, or skipped>
Level 8: <each checkbox: pass/fail + notes, for Plane Cloud and self-hosted, or skipped>
Problems: <exact command + output for every failure>
```

## Cleanup

`PY kanban/board.py serve --stop` in the scratch project, then delete the `slate-scratch` folder.

---

*Maintainers: keep this file in step with the features — see "Keeping docs in step" in CLAUDE.md.*
