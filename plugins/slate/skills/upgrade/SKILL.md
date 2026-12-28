---
name: upgrade
description: Upgrade this project's Slate board to the installed plugin's version - show "What's new" for every version in between, replace kanban/index.html, board.py and README.md, migrate tickets.json additively, run each version's upgrade steps (merge driver, .gitignore, SLATE.md sections, board server, custom states and workflow rules recommended from how the team really works), record the upgrade in SLATE.md, run doctor until healthy, show the diff.
disable-model-invocation: true
allowed-tools: Bash(python3 kanban/board.py *), Bash(python kanban/board.py *), Bash(py -3 kanban/board.py *)
---

# /slate:upgrade — bring the copied board up to the plugin's version

Only run when the user typed `/slate:upgrade` (other skills offer it, never run it). Never
hand-edit or read `kanban/tickets.json` directly; `board.py` migrates it. Board commands are
`python3 kanban/board.py …`, or the Python command `SLATE.md` names ("Python: `…`"); every
command is in `<ROOT>/reference/commands.md`. Ask one question at a time and keep every value
the project already set.

```
 versions ─▶ What's new (every version in between) ─▶ ask ─▶ upgrade + migrate
    ─▶ upgrades/<v>.md steps, in order ─▶ SLATE.md (version line, sections, Slate updates)
    ─▶ doctor until healthy (tickets problems → /slate:sync) ─▶ summary + diff ─▶ STOP
```

## Step 0: versions

1. `ROOT` = `${CLAUDE_PLUGIN_ROOT}` (filled in by Claude Code or Copilot CLI). If it still reads literally,
   use this skill's base directory (printed when the skill loads) + `/../..`, made absolute.
2. If `kanban/board.py` is missing in the project (the current folder, not `ROOT`): "This repo isn't set up for Slate yet — run `/slate:init`."
   Stop.
3. `python3 kanban/board.py version --against "<ROOT>" --json` → note the project's board
   version (**OLD**) and the plugin version (**NEW**):
   - `same` → "Already on Slate <version>." Still run `python3 kanban/board.py doctor --against
     "<ROOT>"`; if it lists `setup` problems, offer to fix them (step 4). Otherwise stop.
   - `ahead` → the board is newer than the plugin (<board> vs <plugin>) — never downgrade;
     offer to update it for them: "Your Slate plugin is older than this board (a teammate upgraded). Update it now? I'll run `claude plugin marketplace update slate` and `claude plugin update slate@slate`." (In Copilot CLI: `copilot plugin marketplace update slate` and `copilot plugin update slate@slate`.) On yes, run both, then ask the user to run `/reload-plugins` (Copilot CLI: `/restart`, or restart it) and invoke this command again. On no, stop.
   - `behind` → continue.
4. `git status --short kanban/ SLATE.md`: if those files have uncommitted changes, say so and
   ask whether to continue (the upgrade replaces the Slate-owned files).

## Step 1: What's new — before changing anything

- List `<ROOT>/upgrades/` and pick every `<version>.md` with **OLD < version ≤ NEW**, compared
  as numbers (0.10.0 > 0.9.0), in ascending order (see `<ROOT>/upgrades/README.md`).
- Show the user each file's **"What's new"** section in plain words (what they can now do, one
  example command each). Keep it short; group by version when there are several.
- Say what the upgrade changes: `kanban/index.html`, `kanban/board.py`, `kanban/README.md`
  replaced (Slate-owned; local edits to them are not kept); `kanban/tickets.json` migrated by
  additive steps only (new fields with defaults, new statuses inserted; nothing deleted or
  renamed); `SLATE.md` gets its version line, any new sections and one "Slate updates" line —
  every value the project set is kept; git settings (`.gitattributes`, `.gitignore`, this
  clone's git config) as the steps say, each asked first.
- The full CHANGELOG ships with the plugin (`<ROOT>/CHANGELOG.md`); if it is somehow missing,
  point to https://github.com/Zidane786/slate/blob/main/plugins/slate/CHANGELOG.md.
- Ask: "Upgrade from <OLD> to <NEW> now?" Continue only on yes.

## Step 2: replace and migrate

```bash
python3 kanban/board.py upgrade --from "<ROOT>/assets/board"
python3 kanban/board.py version --against "<ROOT>"      # expect: same
python3 kanban/board.py check
```

`upgrade` copies the three files and runs the new `board.py migrate` (which also runs `check`).
On a Jira or Plane board (SLATE.md `Board source: jira` or `plane`) the commands are the same; a
missing login is the user's to fix (`jira login` or `plane login`, in a separate terminal window;
never ask for the token). On a Plane board `kanban/tickets.json` holds only the board's shape
(team list, columns, rules, phases): it is committed with the upgrade like the other files.
A team that wants to move its board into Plane: `/slate:init` step 4d (`plane check`, then
`plane connect --dry-run`, then `plane connect` on a yes).
If anything fails, show the output, and restore with `git checkout -- kanban/` only if the
user agrees. Never hand-edit `tickets.json` to make it pass: use the `fix:` lines `check` prints
(board.py accepts writes that remove errors and add none: "repair: N errors left"). If a hand
edit is still needed, explain why, then run exactly
`python3 kanban/board.py unlock --reason "<why>" --minutes 5` (no `cd … &&`, no pipes). In
Manual, Accept edits and Auto mode Claude Code shows its approval card and the user's Yes
activates it; in Plan, Bypass permissions and Don't-ask mode the guard refuses it, and the user
runs `unlock` in their own terminal (or tmux pane) and types the code it shows. One unlock =
one edit. If the user declines, stop. In GitHub Copilot CLI the card shows in every mode, even Autopilot with Allow all; a `copilot -p` run refuses it, and the user types the code in their own terminal. In OpenCode V2 the plugin refuses unlock commands from the agent, because a card reply cannot be told apart from an unattended `--auto` reply: ask the user to run the command in their own terminal (a second tmux pane works well) and type the code it shows.

## Step 2b: team settings, and the OpenCode plugin when the project uses it

Run `python3 kanban/board.py doctor --json`. If it reports `team-settings-missing`, add Slate to
the **project's** `.claude/settings.json` (in the repo — never the user's `~/.claude/settings.json`)
exactly as `/slate:init` does (read
`ROOT/skills/init/SKILL.md`, "Team settings"): merge the `extraKnownMarketplaces.slate` entry
(with `"autoUpdate": true`) and `"enabledPlugins": {"slate@slate": true}`, keep every other key,
and tell the user what you added. If doctor's notes include `team-settings-ignored`, don't touch
`.gitignore`; just tell the user people who clone the repo won't get Slate automatically until
`.claude/settings.json` is committed.

- [ ] **OpenCode files:** only when `Agent tools:` in SLATE.md lists `opencode`. A project with
      no `Agent tools:` line (set up before 0.6.0) that already has `.opencode/plugins/slate/`
      uses OpenCode: refresh it (the 0.6.0 upgrade step then writes the line). No line and no
      folder, or a line without `opencode` → skip this step and create nothing. Refresh the whole
      plugin folder from the installed plugin (the same copy `/slate:init` does), so skills,
      guard and board assets match this version. `ROOT` is the installed `plugins/slate` folder;
      the OpenCode-only files are in `ROOT/opencode`.
      <!-- opencode-copy:bash -->
      ```bash
      SLATE_ROOT="<ROOT>"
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
      If `opencode.jsonc` exists, keep its keys and make sure `instructions` contains
      `"SLATE.md"`; if it is missing, create it with the `$schema` and that one instruction.
      No `plugins` entry is needed: OpenCode loads `.opencode/plugins/` automatically. Commit
      the refreshed `.opencode/plugins/slate/` so teammates get the new guard.

## Step 3: run each version's upgrade steps

For every file picked in step 1, in ascending version order: read it and run its numbered
steps in order. Each step has a **Check** (skip the step when it says "not needed", so re-runs
are safe) and a **Do** (exact commands and the exact questions to ask). Use the project's
Python command in every command. Ask before anything that touches files the project owns.

Steps that recommend **workflow rules** use `python3 kanban/board.py flow` (the status moves
tickets really made, with counts): turn it into a plain recommendation with a picture of the
path, and apply rules only on a yes. If `flow` isn't in `python3 kanban/board.py --help` (an older board),
ask the questions in the step instead (does everything get reviewed? is there QA? do users test
by hand?) — or keep the defaults.

## Step 4: SLATE.md, then doctor until healthy

- [ ] Replace the first line with `<!-- slate v<NEW> · written by /slate:init, safe to edit values -->`.
- [ ] Compare with `<ROOT>/templates/SLATE.md`: add any section or setting line the template has
      that `SLATE.md` lacks (fill it the way `/slate:init` would, asking for anything unknown;
      the `upgrades/<v>.md` steps say how for their version). Change no existing value.
- [ ] `## Workflow`: if it is missing or `doctor` says `slate-md-workflow-stale`, ask, then
      replace (or add) the whole section with the output of
      `python3 kanban/board.py workflow --markdown` (it includes the heading; add nothing inside
      it — doctor compares it word for word). Lines the project had written there (who merges,
      notes) move to "Rules" or "Decisions" first.
- [ ] `## Slate updates`: add one dated line for this upgrade, naming the main new things
      from "What's new", e.g.
      `2026-09-26 · Slate 0.1.0 → 0.2.0: live board (serve), custom states, workflow rules, claims, remove/restore, notes, doctor, sync + merge driver, waiting-for-merge column, bug tickets`.
- [ ] `SLATE.md` missing → offer to recreate it with `/slate:init`.
- [ ] `python3 kanban/board.py doctor --against "<ROOT>"` and repeat until it reports no
      `setup` problems: for each, tell the user what its `fix:` line does and run it (ask first
      when it touches files the project owns). `write-lock-stale` → `unlock-write`;
      `unlock-active` → ask, then `lock`; `ask the user:` lines are questions.
- [ ] Problems of kind **`tickets`** (`board-behind`, `board-errors`, `board-unreadable`) are not
      part of the upgrade: list them and say "Run `/slate:sync` to sort the board out."

## Step 5: show the result, then stop

- Short summary: "Now on Slate <NEW>. New for you: …" (two or three lines from "What's new"),
  what was set up (merge driver, `.gitignore`, board server, states/rules if the user chose
  them), `doctor` result.
- Board server: unless `SLATE.md` says `Board server: off`, run
  `python3 kanban/board.py serve --ensure --port <Board port>` and give the URL once (over SSH:
  `ssh -L <port>:localhost:<port> <host>`).
- `git diff --stat` and a one-line summary per changed file.
- Tell the user to commit it (e.g. `Slate: upgrade board to v<NEW>`) and that each teammate's
  clone needs the merge driver once (`/slate:upgrade` or `/slate:init` in their clone). Do not
  commit yourself unless asked.
