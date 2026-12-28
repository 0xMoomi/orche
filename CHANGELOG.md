# Changelog

All notable changes to Orche are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow semantic versioning.

## 0.29.0 — 2026-12-28

### Added

- The usage gauges stay in the status line. Claude Code tells each window its usage only with that window's own answers,
  and drops the figure when the week is reset, so after a reset every quiet window lost its `Weekly` gauge. The windows
  of one account now share the newest figure.
- For add-ons: Main's newest replies are kept in a file, so that an add-on can follow a project from another machine;
  such an add-on can file news that Main has to tell the owner, also without waking it, and put a second line under the
  project's status line.

### Fixed

- Every note of an add-on wakes Main. From the second one after the owner's last message on, Orche took it for the same
  report again, and it waited for the next prompt.
- Reports that do not fit into one turn wait for the next one, also urgent ones. Before, the text was cut and the rest
  counted as read.
- A report another process removes while Main's inbox is read no longer stops the others from being shown.

## 0.28.0 — 2026-12-27

### Added

- A worker goes on where it was. When you change a task while it runs, or a run ends early (out of time, a usage limit,
  a crash), the next run opens the same conversation again, so the worker still knows the files it has read and what it
  has tried. Until now it started from nothing, and reading the same files again took about 12 minutes and $2 each time.
  When a conversation cannot go on (the model refuses it, its file is damaged), the run starts over by itself.
- A worker that runs out of time gets one more step of up to 10 minutes to save its work and to write what is done and
  what is left. Its report says so, and the next run does only the rest.
- The pictures you paste into Main go with the brief. Main describes a screenshot in words, and until now the worker saw
  only those; now it can open the pictures you sent since the last brief, or the ones Main names (`[Image #3]`).
- Main asks so that you can answer without knowing the code: what it is about as your users see it, what each choice
  changes, what it costs and whether it can be undone, what Main recommends and what happens without an answer, in at
  most twelve lines and one new decision at a time. In 19 real situations another model, shown the old and the new
  question without being told which was which, found the new one easier to answer every time.

### Changed

- A worker gets the standing orders its task needs, not the whole list. From about 12 KB of orders on, one short call
  picks them before the worker starts, and the list with every order stays next to the brief. In trials on two real
  lists, 99 and 152 KB long, 17 to 21 KB remained and at least 99% of the orders the tasks needed were in it. When the
  pick fails, the worker gets the whole list as before.

## 0.27.1 — 2026-12-27

### Fixed

- A worker can end its own dev server again. On macOS a program that renames itself while it runs (`next dev`,
  `npm run dev`) looked like somebody else's, so 0.27.0 refused `lsof -ti tcp:3000 | xargs kill` on the very server that
  the same worker had started. Orche now asks the system itself who started it. For the same reason it no longer lets a
  worker end another worker's server of that kind by its number, and it ends one that a finished unit left running.
- A command that writes TypeScript through Python is no longer refused as too complex to check when the code holds a
  type in angle brackets before a call (`<T>useRef()`), nor one whose text names a `.env` file in backticks.
- A loop that asks where each program runs before it ends it (`lsof -p $pid`) passes when its pids come from a lookup
  that Orche can check. Where it cannot, as with pids read off `ps`, the refusal now says the shortest way first: look
  at the list, then name the pids.

## 0.27.0 — 2026-12-26

### Added

- A worker can no longer close your windows by mistake. A command that ends programs by name, pattern or port
  (`pkill`, `killall`, `kill $(lsof …)`) is checked before it runs: Orche looks up what it would hit, and refuses it
  when one of those programs was not started by that session. The worker is told how many others it would have ended and
  how to end only its own, which still works as before. One wrong option order is enough on macOS: it made a worker's
  `pkill` for its own test close every Orca window and six running jobs.
- The same holds for `kill -9 -1`, for ending Orca, Orche, another session's Claude or another worker's program by its
  number, and for commands that stop the whole machine (`shutdown`, `reboot`, `wsl --shutdown`). It holds for Main,
  Staff, divisions and their workers. Your own sessions outside Orche are not held.

### Fixed

- The rule that keeps `.env` files and the environment out of a session missed a few shell forms: `$(…)` inside an
  unquoted heredoc, a command after a commit message with an apostrophe or a bracket in it, and `function name { … }`.
- The same rule no longer refuses a commit message that only mentions such a command, nor `command -v printenv`.

## 0.26.4 — 2026-12-24

### Fixed

- A window on a busy machine keeps taking its reports at once. After writing the file that wakes a window, Orche waited
  5 s for a sign that the window had noticed. That usually takes 1 to 3 s, but it can take 5 s or more while the machine
  is busy. Orche then took the window for deaf and typed its line into it until the next `cd`. It now waits 15 s.

## 0.26.3 — 2026-12-24

### Fixed

- A window that ran `cd` still hears Orche. Orche wakes Main through a file that its window watches, and Claude Code
  drops that file whenever a Bash command changes the folder. After one `cd`, Orche had to type its line into the
  window instead, which waits while you have text there; most wakes of a Main went that way. Now the window names the
  file again after each `cd`, so Main takes a report at once, also in the middle of a turn.
- The check behind a `STATUS: done` line and an overnight predicate now hold in a turn that starts through that file
  too. Until now they took such a turn for one that had already gone back, and let it end.

## 0.26.2 — 2026-12-24

### Fixed

- Main no longer stops halfway through a turn while you are away. Woken by a report, it could write "I am preparing the
  next brief" and end there: no brief went out, and that one line was all you found at the bottom of the window. Orche
  now sends such a turn back once, so Main does what it announced and then writes the report. The same happens when
  Main was shown what you have not seen and answers with its closing line alone.

## 0.26.1 — 2026-12-24

### Fixed

- A Main you moved to the background is still Main. Pressing `←` on an empty prompt, or `/bg`, moves the conversation
  to a session that Claude Code runs in the background, and you open it again from its list of agents. Orche took it
  for a copy: it forgot what you had seen there, could wake it only by typing, rang its reminders where nobody sees
  them, and could open a window that Claude Code refuses. Now Main takes its reports in there, its reminders ring the
  window it came from, and a window Orche opens shows that same Main. A Staff you moved there is still Staff.
- A background session no longer acts under another window's name. Claude Code starts all of them with the environment
  of the window that first used the background, so one project's Main could take in another project's reports, and an
  agent you started from the list could pass for Main.

## 0.26.0 — 2026-12-24

### Changed

- Main's newest reply is now all you need to read when you come back. Overnight, every report used to bring a reply
  about that report alone, so in the morning you saw the last one and had to scroll up for the rest. Orche now
  remembers how far you have seen Main's window. When something came after that, it shows Main the list (what
  finished, what waits for you, what still runs, an answer you may have missed) and Main writes one whole report.
  Typing in Main, or opening its workspace in Orca, starts a new list. When Orche cannot tell whether you saw
  something, or Main left it out, it comes again. The daily brief is part of the same report.
- Between reports Main's reply is asked for as one line, nothing before it.

### Added

- `orche nudge --read <main>` clears the unread mark Orche set on Main's workspace; Orche runs it when you type in
  Main.
- The `main reply` line in `events.log` says how many things you had not seen and how many of their pull requests the
  reply left out (`unseen=3 left_out=0`).

### Fixed

- A check that Main scheduled for itself, or a background task that finished in its window, no longer counts as your
  word. It used to restart the limits on how long Main may go on without you and to close the question that waited
  for you.
- A second question no longer replaces one that still waits for you: both stay in Main's report until you write.
- A report reaches Main sooner in a project with many past units. Orche read every brief of the project whole each
  time; with 1,800 briefs that took two seconds of every wake and now takes about one, the new list included.
- A report that did not fit into a wake says so, and Main opens the file instead of working from its first lines.

## 0.25.1 — 2026-12-22

### Changed

- Sonnet 5.6 replaces Sonnet 5.5 as Orche's Sonnet: the project scan, the Liaison, HR, the exec agent, the
  recommended model of Research, GTM, Ops and Content, the last cross-check reviewer and the `sonnet` alias. It
  costs the same per token. Its own default effort is medium (it was high), but every Orche call names its
  effort, so none changes. Past Sonnet 5.5 runs keep their price in `orche metrics`.
- Sonnet 5.6 needs Claude Code 2.1.354 or later. Move a division with `orche hr model <project> <division> sonnet`.

## 0.25.0 — 2026-12-22

### Changed

- Opus 5.6 replaces Opus 5.5 as Orche's Opus: Main, Staff and its errands, the recommended model of R&D,
  Build, Design and custom divisions, the head and cross-check reviews, the deep-reasoner agent and the
  `opus` alias. It costs the same per token, and every effort level stays as it was. Past Opus 5.5 runs keep
  their price in `orche metrics`.
- Opus 5.6 needs Claude Code 2.1.354 or later (`claude update`). A division keeps the model it records; move
  one with `orche hr model <project> <division> opus`. An open window keeps its model until it opens again.

## 0.24.2 — 2026-12-22

### Fixed

- A second Main no longer appears next to the one in use. `/branch` renamed Main's window to
  `<first prompt> (Branch)` (and `/clear <name>` left it unnamed), so Orche no longer found it, took it for
  closed and opened another Main with the older conversation, often each morning when the daily brief arrived. A
  Main, division or Staff window now gets its name back with the next prompt.
- After `/branch`, the window gets its role rules and listens for reports again, as after a resume. Before, it
  had no listener and reports had to be typed into it.
- The heartbeat never opens a Main while the recorded one still runs under another window title.

## 0.24.1 — 2026-12-17

### Changed

- Main no longer runs heavy work in its own subagent (a Fable or Mythos model, effort high or above, an
  execution or deep-reasoning agent). Such a subagent held Main's turn for many minutes while the owner's
  next request waited; the gate now points Main to `orche dispatch` with the model as `MODEL`, where the
  unit runs it with no limits. Quick lookups keep their subagents.

## 0.24.0 — 2026-12-17

### Changed

- Standard and hard headless runs and Staff errands can no longer force-push, push to main or merge a pull request: the
  rule their instructions always stated is now a deny list, so a worker that forgets it is stopped
  instead of trusted. Pushing the unit's own branch still works, for projects whose units publish their
  branches themselves.
- The project scan (intake) and request triage now run at effort `low` instead of the CLI default, so
  these quick read-only calls cost less and behave the same on every Claude Code version.
- Feature panes now start at effort `medium` instead of `high`, the same effort the feature's standard
  headless runs already use; Opus 5.5 at medium matches or beats the older model at high and uses fewer
  tokens. Existing feature personas pick it up at their next refresh.
- When a Build or feature run reports done with a new commit, Orche now runs the brief's VERIFY scripts
  itself (the same tracked-script steps the merge queue runs) before accepting the done, instead of
  trusting the worker's own ledger row. A failing step sends the worker back once with the step and the
  end of its output to fix it; still failing, the unit is reported unverified. Briefs whose VERIFY names
  no script in the repository are unaffected.
- Main, division, feature and review instructions now match what the code does and how current models
  read instructions: a cross-check runs only when asked, TIER names config `ladder` rungs instead of
  model names, Main settles facts from the card instead of reading the repository, the head review's
  model judges only the checklist items Orche cannot decide from facts, and a new project's standing
  orders say workers never push. Reports no longer list the principles they applied, two features with
  overlapping scopes are refused at creation (`orche feat new --strict`), and leftover emphasis, version
  notes and "think it through" lines are gone.

## 0.23.1 — 2026-12-14

### Fixed

- When several panes share a title, Orche picks a live one instead of the first listed, which could be
  an exited duplicate: only `connected: false` (or `writable: false`) is disconnected, a pane a tab shows
  comes before an orphaned one (a live process no tab shows), then the most recent output first.
- A weekly usage limit (`You've hit your weekly limit · resets 3pm (Asia/Seoul)`) now holds the unit
  and re-runs it at the reset instead of filing it as failed, so it no longer counts toward the
  "failed twice in a row" guard. Reset times may name a time zone or a date (`resets Dec 15, 3pm`).
- The owner's bell rings on Linux too: a Main's terminal named `/dev/pts/<n>` is recorded and rung like
  macOS `/dev/tty<name>`, where before every notify on Linux ended `reason=no-pane`.

### Changed

- When a Main pane is wider than Orca's view, the log says so (`screen is wider than Orca's view`)
  instead of "shows no composer". Orche still never types into a screen it cannot read.
- A Main that fails to be woken three times in a row is logged once as `unreachable` (and `reachable`
  once it is woken again) and shows on the status card, the status line and the daily brief as a wait
  on the owner: open its pane in Orca, or restart it; its conversation is kept.

## 0.23.0 — 2026-12-12

This release folds in what eight projects had to write as standing orders over a month of daily use.

### Added

- `orche heavy -- <command>` runs a full test suite, typecheck, build or pre-push check under one
  machine-wide lock: at most `runner.heavy_slots` (2) of them at once, `--exclusive` for anything that
  measures time, the wait printed so callers see it. Units run their heavy commands through it by
  themselves, so many units no longer push the machine to full load.
- Add-ons: Orche loads optional packages from `ORCHE_HOME/addons/<name>/`. An add-on may add commands,
  text to every brief and to Main's session start, doctor rows and periodic work; a broken add-on is
  logged and skipped, `ORCHE_ADDONS=0` turns them all off, and `orche update` pulls each one that is a
  git checkout. `orche addons` lists them.

### Changed

- Units verify once: focused tests while working, the full VERIFY once on the final commit, and a brief
  with several fixes makes them all first and verifies once. Main sends the owner's small fixes as one
  brief with numbered ACCEPT lines instead of one unit per fix.
- Finished worktrees go at once: the merge queue retires the landed branch's worker at landing (no 7-day
  wait), and the janitor removes a worktree a unit added itself once its branch has landed and it is
  clean. Nothing that has not landed or holds uncommitted work is removed, and nothing is forced.
- A goal that failed or blocked twice in a row is not sent again until the owner has answered; Main tells
  him what failed and what it would try.
- `orche status --project <p>` lists every waiting unit, however old, with who it waits for. The daily
  brief and the status line count as the owner's only what asks the owner; questions for Main are counted
  as Main's.
- Main never asks the owner to choose a model or effort level (TIER decides), pins a model the owner
  names, and answers the owner in the language he writes in.
- A report rules on each ACCEPT line (`ACCEPT n: met | not met | unverifiable`), an `OWNER:` line is only
  for a step only the owner can take (what Main can do is `NEEDS MAIN:`), and an owner step never
  authorizes Main to push, merge or deploy.
- The queue's size gate counts product lines only (docs, lockfiles and tests do not count), the
  `[skip ci]` rule reads the head commit only, and a ledger row also counts for a later commit with the
  identical tree.
- The squash merge carries the PR title with its number and the PR body, never GitHub's default built
  from commit messages, and AI attribution lines are stripped from PR bodies and merge messages.
  Headless workers run with commit and PR attribution off.
- The push timeout is `publish.push_timeout_s` (default 1800), per project, for repositories whose
  pre-push hook runs a long verification.

### Fixed

- A Build unit that made no commit (coordination, read-only or install work) ends done instead of
  unverified, and a git worktree nested in a unit's worktree no longer counts as uncommitted work.
- A STOP also cancels the heartbeat's later restart of a unit that was waiting for its target, and a STOP
  to a retired target is recorded, so its wait ends.
- No silence alarm while a worker's long command (a push, a verification) is still running.
- A Main resumed inside its pane gets its identity back, so `orche dispatch` works without setting
  `ORCHE_SESSION` by hand.
- `orche queue add --pr N --unit <unit>` links a pull request opened by hand to its unit, so the unit
  shows as merged.
- The "no gate" refusal says exactly what the repository lacks.

## 0.22.1 — 2026-11-21

### Fixed

- A worker whose checkout holds submodules (for example Foundry libraries under `contracts/lib/`) can be
  retired again, and the janitor can remove its leftover worktree. Git refuses to remove such a checkout
  without force, so Orche now checks every submodule first and adds `--force` only when none of them holds
  uncommitted changes, a stash or commits no remote has; otherwise it refuses and names the submodule.

## 0.22.0 — 2026-11-21

### Changed

- The janitor gives disk space back on its own. Dependencies and build output that git ignores
  (`node_modules`, `.next` and `.next-*`, `dist`, `out`, `build`, `coverage`, `.turbo`) are deleted once
  their unit has been quiet for 7 days and they have not been written for 7 days, whatever the unit's
  status (active and paused included), and only when deleting them really frees at least 100 MB: files
  shared with a package store (as pnpm does) do not count, so nothing is reinstalled for nothing. They
  are deleted at once instead of waiting 30 days in the trash, since a reinstall or rebuild brings them
  back; each gets a line in the global graveyard only.
- The janitor reads a unit's quiet time from its real activity, not only from the registry, so a unit in
  use keeps its build output and an idle one no longer hides behind an old registry date.
- Uncommitted changes in a worktree no longer keep its ignored build output; the changes themselves stay
  untouched.
- Finished workers leave on their own: a worker whose work landed and that has been quiet for 7 days is
  retired by the janitor (its branch is tagged as with `orche feat retire`), and a retired worker's
  worktree still on disk is removed through Orca.
- Left alone: onboarding units, divisions (never retired by the janitor), the project's main checkout,
  anything git tracks or does not ignore, `.env` files and `memory/` folders (inside build output only a
  `.env` file holds it back, and nothing inside `node_modules`), a worker whose checked-out work has not
  landed even if its recorded branch has, and a worker with an open pane, a running `orche run` or
  uncommitted work (the report says why it stays).
- A folder the janitor cannot be sure is cheap to recreate is never deleted on its own decision:
  `node_modules` is removed only when a lockfile sits beside it or above it, and any other large ignored
  folder (200 MB or more) in a quiet worktree is put to you through Main once; on your yes Main deletes
  exactly those folders.
- Workers and division heads delete the throwaway files they made for a unit (test copies of a checkout,
  dumps, one-off logs, discarded build variants) before they report it, keeping anything the report cites.

## 0.21.4 — 2026-11-13

### Changed

- The usage gauges in the status line are split into seven parts (for the week, one part is about a day),
  and the marker that shows how far the week has gone is a thinner line.

## 0.21.3 — 2026-11-13

### Changed

- The usage gauges in the status line are split into three parts instead of four (21 cells, a gap at each
  third).

## 0.21.2 — 2026-11-13

### Fixed

- A task that stopped to wait for you and was later stopped or closed by Main no longer shows as
  "waiting for the owner" in the morning brief or the status.

## 0.21.1 — 2026-11-13

### Changed

- The usage gauges in Orche's status line are twice as long (20 cells, 5% each) and split into four groups, so
  each gap marks a quarter: you can read 25%, 50% and 75% at a glance.

## 0.21.0 — 2026-11-12

### Added

- Orche has its own status line: your branch, the model and its effort, your plan usage (session and weekly,
  with when each resets), then the project line. Say "use Orche's status line" to switch to it.
- First setup with a status line of your own: Orche keeps yours and adds its project line under it, and Main
  asks you once which you want: yours with the project line, Orche's, or yours alone. Say "keep my status
  line", "use Orche's status line" or "turn the status line off" to change it later.
- The CEO Staff now runs small errands for you in the background (a look-up, a draft, a status check): it
  says the task is handed over, and the result arrives in the Staff window by itself. Errands run on Opus 5.5
  at medium, 10 minutes by default and 20 at most, and never change your project's existing files, branches,
  pull requests or secrets (`orche errand`).
- Work only Main can do goes to Main through Staff, and Main's answer comes back to the Staff window: you
  never carry messages between windows. That work still runs in Main's window, quietly (no alert, no unread
  mark there).
- The Staff window shows `STAFF` at the start of its status line.
- If the Staff window is closed when a result arrives, Orche opens it again; if you closed it in words, the
  result goes to Main instead. The heartbeat wakes Staff again for a result that waits 10 minutes, hands it to
  Main after 30, and reports an errand that never came back after an hour.

### Changed

- The project line no longer lives inside your status line file: Orche runs its own small script and your file
  is not edited any more. `orche update` removes the block older versions added to your file (a backup is
  kept) and keeps showing your status line.
- Staff's notes to Main reach Main at its next prompt, in full, instead of waiting for `[drain]`. They still
  never interrupt Main.
- Staff is refused more commands that change things (switching or resetting branches, stashing, and closing,
  reopening or editing pull requests); it hands such work to Main instead.

### Removed

- The 0.20.1 heartbeat repair that put the block back into your status line file. Nothing writes to that file
  now, so there is nothing to repair.

### Fixed

- A note from Staff reached Main only as "notes held, FYI from Orche, no action needed", so a request you
  gave Staff could wait unseen. Requests now go to Main as requests, and notes are shown in full.
- Main had no way to answer Staff. Main's reply to anything Staff handed over now comes back to Staff.

## 0.20.1 — 2026-11-12

### Fixed

- Another tool that rewrites the status line script (such as a usage menu bar app) no longer removes Orche's
  status segment for good: the heartbeat puts it back within five minutes, and `orche doctor` says so.

## 0.20.0 — 2026-11-10

### Added

- One final report per request. While work runs, Main adds one status line per step and asks a decision only
  once; when the last piece has ended it writes one report that stands on its own: the result first, one
  sentence per piece of work with its PR and whether it was checked, what failed, then decisions. Say "the last
  report again" to get it again. The request's record (LINEAGE.md) now holds every unit's sender, status, PR and
  one-line result, and work that ran but could not be proven shows as "unverified", so a finished request no
  longer reports "0 done".
- Orche wakes a pane by writing a wake file that the pane's own hook turns into a turn, instead of typing into
  the terminal. Text you left in the input box is never touched, a busy pane gets new reports at its next tool
  step, and no `[orche] inbox:` line can be lost or left half typed. A pane keeps the typed wake until it starts
  again after `orche update` has added the new hook, and a pane whose wake file stops answering falls back to
  typing by itself.
- A daily brief. Once a day, after quiet hours, Main opens with what landed, what failed or is unverified, what
  has waited for you and for how long, and yesterday's spend. A quiet project gets none. Say "stop the morning
  brief" or "start it again" (`orche flow brief off|on`).
- Running work is visible. `orche status` lists each running worker with its elapsed time against its TIMEBOX,
  turn, last tool and cost so far; the status line shows the oldest run (`▶ running 3 (oldest 22m/30m)`) and
  `⚠ stalled N` when a worker has printed nothing for 10 minutes. After 20 silent minutes whoever sent the brief
  gets one urgent note; the worker is never killed for it.
- Claude Fable 5.2 (`claude-fable-5-2`, alias `fable`) can be chosen for any division, is offered by
  `orche hr choices`, and can be a brief's MODEL pin under the price ceiling. On a unit's second `defect` AMEND,
  Main may pin it for that unit.
- `orche hr model <project> main <model> [--effort <level>]` sets the model and effort Main's pane starts on,
  per project, from its next start.
- `orche metrics` shows spend by role (Main, Staff, each division's pane, feature panes, workers, review,
  intake, ask, triage) and a Rework block: re-runs by cause, killed runs, queue re-tests and returns, head-review
  routes, and each Main's spend a day.
- The merge queue re-tests a red or timed-out PR once before returning it.
- An unreachable API holds runs the way a usage limit does: you get one notice and the held units re-run on
  their own.
- A worker's done is checked for what the merge queue would refuse (a code commit marked `[skip ci]`, a deep
  change without a test), and the worker gets one chance to fix it. `orche queue add` takes the fact a deep
  change is safe because of from the report's `SAFE:` line.

### Changed

- Workers and divisions no longer stop at ordinary obstacles. A shared "Finishing work" rule tells them to
  diagnose and work through timeouts, locked files, empty results and busy tools, and to stop only for the owner
  or a deliberate blocker. Rules about flaky tests and gates say what is still allowed (re-running your own
  command, waiting for a lock, retrying a safe call), and the Always-pause list ends with the steps that never
  need approval.
- Every AMEND starts its SUPERSEDES note with a cause (owner, brief, defect, red, conflict, gate, infra or
  continue); `orche dispatch` refuses one without and says how to fix it. Main dispatches once your decisions
  settle: an AMEND to a running unit kills its run.
- Workers may change the tests, fixtures and lockfiles that move with their code; these count as in scope.
- A PR without a unit brief goes straight to the Build pane with no review call, and the pane's own PASS is
  logged.
- Enforcement rows the audit proposed no longer ride in every brief, and they expire when the audit stops
  finding them. Rows you enforced stay.
- Workers open their report with the result in one plain sentence. Each division says when a subagent is worth
  its cost.
- The Runner block of `orche metrics` counts every attempt, so its numbers are higher than before.
  `orche metrics` names any model it has no price for, and `orche hr model` stores a Claude alias as its full
  model id.

### Fixed

- Fable 5.2 spend was priced at the Opus 5 rate, and a Fable 5.2 pin or ladder rung was always refused as above
  the ceiling.
- Sonnet 5.5 cache reads are priced at $0.10 per million tokens (was $0.20).
- The Staff greeting no longer says it runs on a lighter model, and the spec's model table matches the
  configured defaults.

## 0.19.14 — 2026-11-09

### Added

- Every version since 0.3.0 has a GitHub release with its notes, and the README opens with what's new.
  `scripts/release.py` keeps both in step with CHANGELOG.md at each release, and a test fails when a version
  ships without its README line.

## 0.19.13 — 2026-11-09

### Changed

- Each project has its own CEO Staff (`staff-<project>`), nested under its Main in Orca's sidebar like a division,
  in its own workspace: it knows what the owner and that Main said to each other, reads the project's code in the
  main checkout, and "tell Main: ..." leaves that Main a note. It opens beside its Main by default; "close the
  staff window" (`orche sleep staff-<project>`) keeps that project's Staff closed until "open the staff window"
  (`orche wake staff-<project>`). The shared Staff for the whole machine is gone.

## 0.19.12 — 2026-11-03

### Fixed

- After a first install, Main's setup summary could arrive only about 10 minutes later, from the heartbeat,
  leaving Main's tab empty: closing the install window also ended the helper that brings it. Helpers Orche
  starts in the background now outlive the tab that started them.

### Changed

- Main's first message after install opens with an "installed" banner and a short guide to how Orche works,
  then what was set up and what you can switch on any time.

## 0.19.11 — 2026-11-03

### Changed

- The README's picture of how Orche works has a dark background, so it sits well on GitHub's dark theme;
  its layout and words are unchanged.

## 0.19.10 — 2026-11-03

### Fixed

- When a division's (or Main's) input box still held Orche's own unsent line (a wake, a brief or a reminder whose
  Enter never went through), every later brief, wake and reminder to that pane stopped there until you pressed
  Enter in the pane yourself. Orche now presses Enter on its own line, the same key you would press, and reads
  the box again to check that the line went through; it never types the line again, and it asks for help (as a
  failed delivery) only when the line is still there a few seconds later. Text you typed yourself is never sent,
  also when it follows one of Orche's lines.

## 0.19.9 — 2026-11-02

### Changed

- A project's divisions nest under its Main in Orca's sidebar, and each division's workers under it, so a
  folded project takes one row. A new division's workspace is created as a child of the project's main
  checkout, where Main's tab lives. Divisions made earlier sat beside Main; the next
  `orche update` (or `orche init <project> --refresh`) moves each one that has no Orca parent under Main, and a
  division you placed under another row stays there. To fold them away, click the arrow on Main's row; click it
  again to open them. Orca remembers what is folded, across restarts too.
- README's "How it works" is one picture of the whole of Orche (`docs/orche-architecture.svg`): Main and the
  divisions as specialist sessions that brief each other, why divisions are split, which sessions have an Orca
  tab and which run headless (workers, and work sent to a resting division), every division's and worker's own
  git worktree and how they fold in Orca's sidebar, the merge queue, the hooks, the heartbeat, notifications,
  the CEO Staff and other projects' Mains, with a key to read it. The Mermaid diagram it replaces showed only
  who talks to whom.

## 0.19.8 — 2026-11-01

### Fixed

- Orche's notifications are Orca's own: Orca's icon, and a click focuses the project's Main tab. Every reminder
  used to arrive as Script Editor's notification (a white scroll icon), and a click opened Script Editor:
  macOS credits a notification to the app that posts it, and `osascript` posted each one itself, inside a
  `tell application id "com.stablyai.orca"` too. Orca has no command that posts a notification with custom
  text, so Orche now rings Main's tab: it writes one bell character to the terminal of the project's Main pane,
  and Orca shows its own notification for it (`Bell in <workspace>`, `<repo> · Attention requested`). Main's own
  hooks record which terminal that is (`inbox/<main-p>/.pane`), and Orche writes only to that terminal while the
  same `claude` still has it.

### Changed

- Orca shows a ring only while its Terminal Bell notifications are on (Settings > Notifications > Terminal Bell;
  Orca's onboarding turns them on). `orche doctor` has a `notifications` row that reads Orca's setting and says
  when they are off.
- A ring carries no text. The ask's text and every notice stay where Orche records them: the `owner:` status
  line, `orche status` and Main's inbox. The setup report's Notifications line says so.
- Nothing rings inside `flow.quiet_hours`, since Orca's notification has a sound Orche cannot turn off: a ring
  due then goes at the first heartbeat pass after them (events `owner held … reason=quiet`). Before, the first
  notification inside them was shown silently.
- `orche secret request` rings Main's tab only when no dialog shows the request (`--no-dialog` while no
  dialog runs): the dialog is the request's alert.

### Removed

- The notice at a lineage's close (`<project>: finished`, what finished and what it cost): the close wakes Main,
  whose report Orca shows.
- HR's notifications (a feature agent created or retired, freeze, unfreeze, scale, a project gone public): HR's
  lines stay in hr-log.md, and Main reports what it ran.
- The Keymaster's notifications (a request, a value stored or refused) and the osascript line a dry run of
  `orche secret request` planned.
- The osascript notification path (`notify.send`, its script and tell lines, the Orca probe, the macOS-only
  gate) and `runs.history.units_spend`, which only the lineage notice used.

## 0.19.7 — 2026-11-01

### Added

- A resting division's workspace card in Orca's sidebar says so. When Orche creates a division dormant or puts one to sleep, it writes the card's note `Resting: starts when Main hands it work`, and it clears the note when the division wakes. Orca shows the note as a notes icon under the card's name, with the text on hover, so the plain shell tab a click on a resting card opens no longer looks like an agent that failed to start. A note you wrote on a card stays as it is; a division already resting gets the note at its next sleep.

### Changed

- Every Main pane Orche opens, fresh or resumed, runs Opus 5.5 at xhigh effort (`--model claude-opus-5-5 --effort xhigh`). Opus 5.5 starts at medium, and a top-level `effortLevel` in your Claude Code settings does not reach it, so Mains ran at medium unless you set the level by hand. A level or model you pick in Main's pane (`/effort max`, `/model`) still wins there until the pane is reopened.

### Fixed

- Installing or updating Orche can no longer leave its hooks off. On a Mac that already has Orche, the README
  quick start keeps that install: install.sh keeps its mode and uses the clone it recorded (fast-forwarded only
  when it is on `main` with a clean tree, used as is otherwise, one line saying so), so it never makes a second
  clone or asks which folder to use. `orche install` and `orche update` without `--mode` keep the mode too.
- Plugin mode only while the plugin is really on: install.sh and `orche update` run `claude plugin enable
  orche@orche --scope user` after installing or updating it, and the hooks leave settings.json only when
  `claude plugin list --json` shows it enabled for every config folder a new session reads; otherwise the
  install is a settings-mode one.
- In an Orca pane (`CLAUDE_CONFIG_DIR` at Orca's account profile, which Orca refreshes from
  `~/.claude/settings.json` when it opens a terminal or starts an agent), settings mode writes the hook entries
  into that profile's settings.json too, and plugin mode removes them from both.
- One final check at the end of install.sh, `orche install` and `orche update`: the run fails, saying new
  sessions would run without Orche, unless the plugin is on or every hook is in each settings file a new
  session reads. Doctor's `hooks` row reads the same truth, names the file, and is a FAIL in plain words when
  the hooks are off (the owner says "repair the setup" and Main runs `orche install`), never a restart.
- A project with no `origin` remote: doctor's `gh` and `queue gate` rows and the setup report say "no GitHub
  remote yet: the merge queue starts once this project is on GitHub", not a `git remote set-head` step; its
  "Any time" line names the words for that ("publish this repository to GitHub").
- A Main running outside Orche's pane command (a tab Orca relaunched with a plain `claude`, so it lacked Orche's environment and the pinned model) is turned back into Orche's Main. Its hooks mark it, and the heartbeat reopens it with its conversation through the Main repair, only while nobody is there: no output in its pane and no prompt from you for 10 minutes, nothing in its composer, outside quiet hours, within the two reopens a day, and once per mark.
- The setup report (`.orche/SETUP.md`) tells each division's real state: `always on` only for an awake one; a resting one reads `resting: no tab and no cost until Main hands one work`, with what happens then (the work runs in the background in its workspace, its tab opens when it staffs workers or when you say "wake <division>", and it rests again when you say "put <division> to sleep").

## 0.19.6 — 2026-11-01

### Fixed

- Orche wakes Main again. Every Main pane runs a named session, and Claude Code draws that name into the composer's top rule (`──── main-<project> ─`); 0.19.4 and 0.19.5 accepted only a bare rule, so Main's composer read as missing and every wake into Main was held (`nudge-failed`), and the heartbeat could not tell a duplicate Main pane was idle. A rule may now end in the session's name.

## 0.19.5 — 2026-11-01

### Changed

- The README's structure diagram shows who talks to whom, compactly: you and Main, Main and another project's Main (`orche ask`, work requests), divisions briefing and reporting to each other, the shared CEO Staff, and workers through pull requests to the merge queue.

### Fixed

- A Main pane Orca restored after a restart (its own `claude --resume`, without Orche's `ORCHE_SESSION`)
  is Main again: in the main checkout a session whose transcript is named Main's session is identified as
  Main, so its prompts drain the inbox. Any other session there stays unidentified.
- The heartbeat repairs a Main whose wakes are accepted and nothing drains: after three nudges it closes
  every Main pane and reopens Main through its own pane command with resume (within the two reopens a
  day), before telling the owner, and never while a Main pane is being typed in.
- Duplicate Main panes are closed so one remains (the most recently active), and Main is told which.

## 0.19.4 — 2026-11-01

### Changed

- The CEO Staff opens by default: at the end of `orche install`, `orche update` and `orche init`, and whenever Orche opens a Main pane (Staff first, so Main stays in front; never a second Staff pane; a dry run prints it). "Close the staff window" (`orche sleep staff`) records it asleep in the registry, and nothing opens it again until "open the staff window" (`orche wake staff`).
- A fresh Staff session greets the owner in the pane in their language (Korean or English, from the owner's prompts to every Main, else the macOS locale): what Staff is, what it knows, what it does not do and how to hand work to Main. The text is fixed (`templates/staff/greeting.<en|ko>.txt`) and shown by the SessionStart hook, with no model call.
- The status line puts what matters first, in colour and in the owner's language: `⚠ waiting 1 · ▶ running 3 · BUILD 3/8 · RS ● · R&D ○ GTM ○ DES ○ · 🔑1 · $10.75 today` (what waits on you in yellow, the live runs in green bold, each division with workers as running/assigned, then the awake divisions and the asleep ones dimmed; the whole line red while paused). The words are Korean or English, as the owner writes to every Main (else the macOS locale): the heartbeat caches that once a pass, and `orche init` and `orche update` once each, so the status line itself still reads no transcript. `orche statusline --json` prints the line without colours.
- The product is called Orche (Orca + orchestra: a pod of agents working as one): every display and prose use of the name, from CLI output, notifications and hook messages to the docs, skills and this changelog. The `orche` command, the `ORCHE_*` environment variables, the `[orche]` tag, file names and the markers Orche writes outside the repository stay as they were.
- The README is rewritten for a first-time reader: compact (90 lines), current through this release, with a structure diagram (you, Main, the division heads, the workers, pull requests, the merge queue, the shared Staff, the heartbeat and Orca).
- Main's workspace in Orca's sidebar is marked unread whenever a turn Orche started in Main ends (a wake or a delivered report), so a missed notification still shows there until you open Main. The Stop hook starts `orche nudge --unread`, which runs `orca worktree set --unread` on Main's workspace (Main only) and then wakes as before; a turn you typed is left to Orca, which marks it only when nobody was looking.
- When your own message to Main brings reports from the inbox, Main answers you first: the block ends with `[orche] The owner's message comes first: …` in place of the report order, so the reports are background (one short line, then the next step dispatched). An urgent report or a decision only you can make still comes first; a wake, `[drain]` and a status question keep the report order.

### Fixed

- Orche no longer types into a half-written message in Main's composer. The wake and the deliverer read the composer from the rendered screen (`orca terminal read --screen`): the plain read never carries the draft, so a wake could join your unsent text and submit it. Into Main each attempt first waits until the pane has been quiet for 10 seconds (60 at most), and a screen without a composer row holds the wake; a held wake is retried by the next report, the next turn's end and the heartbeat, and your own next message brings the reports anyway.

## 0.19.3 — 2026-10-30

### Added

- The CEO Staff: one optional pane for every project (`orche wake staff`, on the owner's "open the staff window"; `orche sleep staff` closes it) that answers everyday questions on Opus 5.5 at medium effort. It knows what the owner and every Main said to each other (the owner's prompts and Main's final replies from Main's transcripts, masked; the newest at its start, the newer ones with each prompt), runs only reads, and leaves a project's Main a held note when the owner says "tell Main: …" (`orche report info --to <project>`). It lives in the Orche checkout, so no project's spend counts it, and the heartbeat never wakes or reopens it.

### Changed

- The specification no longer assumes Main runs Fable: Main runs the owner's Claude Code default model (recommended Opus 5.5, high effort), which the owner switches per session with `/model`; Orche never pins Main's model.

## 0.19.2 — 2026-10-30

### Changed

- Division head panes also start with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, as Main does, so a head's subagents and shells finish inside its turn instead of each finished background task starting a new head turn that re-reads its whole context. Feature panes keep background tasks; the env-read gate does not change for heads.

### Fixed

- `orche metrics` prices one-hour cache writes at their own rate (2x the model's input price) from the transcript's `usage.cache_creation` split, and five-minute writes at 1.25x; a response without the split is priced at the five-minute rate as before. A `--prices` file row now carries a fifth key, `cache_write_1h`.
- The same-vendor reviewer fallback compares models by full id, so a writer recorded as `opus` is never reviewed by `claude-opus-5-5` (or the reverse).

## 0.19.1 — 2026-10-30

### Changed

- Every Orche pane (Main, division heads, feature panes) starts with `CLAUDE_CODE_PROMPT_CACHE_TTL=1h`, so a pane that wakes after more than five idle minutes on usage credits keeps its one-hour prompt cache instead of rewriting its whole context.

### Fixed

- Codex no longer runs on every `orche review --pr`; it joins only with `--codex`. Without it the review is Claude only, so Build's own fixes and per-PR reviews stop spending Codex credits. Main passes `--codex` only when the owner asks to cross-check with Codex; Build only for a change it seriously doubts.

## 0.19.0 — 2026-10-29

### Added

- A feature worker in an issue-tracked project (`publish.issues` set) carries the issue key in its name: `orche feat new` refuses any other name, `--dry-run` too, Build's workers and the owner's feature agents alike (`des-57-<topic>`).
- Main's issue duties around a unit: search the tracker first, create or pick the issue, assign it to the owner and set it started, put the key on the brief's GOAL line, and comment the result and the test evidence on the done report; Build reports `needs an issue` instead of guessing a key.

### Changed

- A session is woken once per lineage: its units' reports wait until every unit it waits on has ended (a head's unit once the head reported after its workers); blocked, question, owner steps and urgent notes still wake at once; a hold ends when its units pass their TIMEBOX, or after a day. Build hears its workers' results together and Main hears a request once, after every head reported, instead of one wake per report.
- Main waits through Orche only: its pane runs subagents and shells in the foreground (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`), and the env-read gate refuses Main the Monitor tool, background Bash, Agent and Task calls, and foreground wait loops (`sleep` loops, `gh pr checks --watch`, `gh run watch`), because each finished background task started a Main turn that re-read the whole context.
- The wake carries the reports: each REPORT.md and a closed lineage's LINEAGE.md are shown in the injected inbox block (masked, at most 1,800 characters each, then a `not shown in full: read <path>` line), so Main and the heads act on a wake without a Read call per report.
- STOP stops the subtree: `STOP <unit>` also stops every running unit under it in its lineage, and the queued PRs of that unit and the units under it leave the queue (`stopped`), so nothing of a stopped piece of work lands later; the sender's feedback names the units stopped and the PRs dropped.
- A runner attempt that ends unverified (no STATUS line, no commit, a dirty tree or no ledger row) is resumed once in the same session (`--resume`, 8 turns, what is left of the TIMEBOX, after the spend cap) with a short prompt naming the gap, before it files or climbs the ladder; its history line (`kind` finish) and RUN.json count only that continuation's own cost.
- `orche metrics` prints `n/a` for a number whose source cannot be read, never 0: a missing or unreadable transcript root, a transcript it cannot open (the total cost), an unreadable registry (the Runner section), no triage samples file, and a mean or median over no samples; the default transcript root follows `CLAUDE_CONFIG_DIR`, as the panes do.
- Each `orche status` row carries `spent today $X`: the list-price cost of today's responses in the project's and its worktrees' Claude Code transcripts, read as `orche metrics` reads them (`n/a` when they cannot be read; headless calls that keep no transcript are not in it); `--json` rows add `spent_today`.
- Main's catch-up card (`orche status <project>`, SessionStart) leads with what needs the owner: `NEEDS YOU` (the open ask and the units waiting on the owner), then `FINISHED` (the last closed lineages with their PRs, their runs' cost and how many reports are not confirmed by a ledger row), then `RUNNING` (the open lineages), then the unread reports and `queue: w/t/m · spent today $X`; an empty heading is left out.
- The status line says what needs the owner and what today cost: `waiting3 · R&D● BUILD●3 · run2 · 🔑2 · $4.20 today` (`waiting` = the open ask plus the units blocked on the owner; `spend n/a` when the transcripts cannot be read), and `PAUSED spend cap $30 reached · say "resume" in Main` (or `PAUSED by the owner`) in place of the counters while a pause holds. `new` and `unverified` left the bar (`orche status` keeps them). It refreshes on a report to Main, the owner's ask, `orche flow pause|resume`, `orche status` and every heartbeat pass (which reads the spend), besides the registry changes; the spend is kept on the cached file's second line and dropped the next day.
- One macOS notice when a lineage closes (`<project>: finished`): what finished (the root GOAL, `2 done, 1 failed`), its PRs, what its runs cost (`n/a` when the run history cannot be read) and how many reports are not confirmed by a ledger row; none when a member waits on the owner (that ask notifies) and none for a single-unit lineage. It follows the `notify` switch and addresses Orca only while Orca runs, like every notice.

### Fixed

- The gate PR in a team repository no longer opens itself during `orche update`: only the project's Main opens it, on the owner's "set up the merge queue for <project>"; any other caller prints `gate PR: waits for the owner's word`, and `orche doctor` names the words.
- The prompt hook's injection stays within 9,500 characters, under Claude Code's 10,000-character hook cap past which Claude saw only a file path: Orche's closing lines, urgent pointers and owner steps are always kept, report bodies give way first, and pointers that do not fit stay pending for the next prompt.

### Removed

- Two specification rules no code implemented: R-NIGHT-3 (stop new work at 70 % of a night budget) and R-XPROJ-6 (a cross-project dependency that triggers the next Build unit); their IDs stay, marked deleted.

## 0.18.0 — 2026-10-28

### Changed

- The public surface reads as a tool: the README says what Orche is, for whom and how to start, in under 100 lines; the specification and the glossary live under `docs/` (`docs/spec.md`, `docs/glossary.md`) without release or round labels, with the real repository layout and without the author's rollout plan; CONTRIBUTING carries a code map; `orche --help` lists commands in three groups (what you say to Main, what Main and the units run, what Orche runs by itself).
- Main receives the ten principles at session start as text (it could not open the specification they were pointed at); the personas and Main share one wording.
- Internal seams, no behaviour change: each command module loads once at start (`cmd_sleep_wake` ran twice), the test suite collects each test once (76 were collected twice), no eager import cycles, one `secrets/backends.py`, domain code out of the command modules (`card_text`, the publish and report text, the triage status, the setup report in `guide.py`), no calls into other modules' private names, no references to private design notes in public code.

### Removed

- `orche setup` and `orche apply-all` (with `install.sh --all-projects`): two front doors nothing used; `orche init` is the one way in.
- The author-only install steps (Fable rule patching, the runner agent flip, the codex recovery, `orche install --yes`) that printed skip lines on every machine.
- Five templates no code or prompt loaded (`brief.md`, `night.md`, `workflow/large-job.js`, `github/ci.yml`, `verify-skill/`), `scripts/dev-test.sh`, the 0.16 janitor LaunchAgent clean-up, three helpers only tests called, and the duplicate `orche feat sleep` (`orche sleep <unit>` remains).

### Fixed

- Real project names in a test fixture replaced by neutral ones; `.gitignore` covers `.orche/`, logs and env files; GitHub Actions pinned by commit; `SECURITY.md` names the supported release, the hooks that run on every prompt and tool call, and the merge gate that runs the repository's own verify script; a gitleaks allowlist for the two masking fixtures.

## 0.17.1 — 2026-10-28

### Fixed

- Team mode no longer turns on for a repository whose `.claude/settings.json` enables an ordinary plugin (such as
  a Vercel plugin from the official marketplace); a team plugin is one whose marketplace the repository itself
  declares under `extraKnownMarketplaces`.
- The publish test that checks a stale `origin/<base>` is fetched first now pins the lagging tracking ref itself;
  git on Linux updated it on the push by URL, so the test failed in CI on Ubuntu.

## 0.17.0 — 2026-10-28

### Added

- A repository that declares its team plugin in its committed `.claude/settings.json` runs in team mode: `orche init` and `orche update` record it, and the setup report and `orche doctor` say whether the plugin is installed for you.
- In team mode nothing is pushed, opened or merged by itself: a finished unit waits at its commit, "push <unit>" makes Main run `orche queue add`, which pushes the branch, opens the pull request and runs the head review, and "merge PR 12" makes Main run `orche queue approve`.
- The team plugin's rules and its guard reach Orche's headless workers, and the new `team.env` config sets the team's hook switches in every Orche session, panes and headless runs alike.

### Changed

- The heartbeat runs the janitor's daily pass when the last one is a day old; the 04:00 janitor LaunchAgent is gone, and `orche install` or `orche update` removes an old one.

### Removed

- `orche janitor install-schedule` and `orche janitor uninstall-schedule`.

## 0.16.1 — 2026-10-28

### Changed

- The Codex cross-check runs only when someone asks for it (`orche review --pr N`, from Main on the owner's words or from Build on a change it doubts). No run, pane report or heartbeat starts one, whatever the configuration says.
- The two-vendor panel is the shape of a requested review: when both vendors are up, Codex and Claude read the diff at once on any change, and only a defect both name sends it back.
- `review.panel_min_lines` is now `review.deep_lines`; a high-risk change or one over it still needs the one fact it is safe because of and a test that proves it.

### Removed

- `review.cross_vendor` and its three modes (off, optional, required).
- The pre-review and rework rounds inside a headless run, and the run's review and rework stages.
- The synchronous pre-review round inside `orche report done`; a pane's done is filed at once.

## 0.16.0 — 2026-10-27

### Added

- A hard design call now has Main write a judge-only rubric before the two competing briefs go out; the reconciling unit scores both answers against it and builds on the better one with named parts of the other, and R&D compares UI variants live behind one switcher in the same prototype.
- `orche hr audit <project>` mines the last 30 days of head-review returns, merge-queue returns and reverts for mistakes seen twice, proposes where to enforce each (a structural change, a test, a hook or gate, or a standing order last) with a draft standing order, and with `--apply` keeps them in an Enforcement table in STANDING.md.
- The janitor runs a weekly pass that writes new mistake classes into that table and tells Main in one line, and files one drift unit to Build for a project with a verify skill, never while the last one is still open.
- A change that alters what a user sees or does (the head review's `surface: user`, or `orche queue add --surface user`) lands only when the check script ends with `verdict: live-ui-verified`; a lower verdict returns it to its worker with the reason.
- A high-risk change, or one over `review.panel_min_lines` (400) changed lines, is pre-reviewed by two models of different vendors at once, even with `review.cross_vendor` off, and their findings are grouped by agreement: a defect both raise returns the change, while one raised by a single reviewer is only to consider.
- The same changes need the one fact they are safe because of (`orche queue add --safe-because "<fact>"`) and a test in the pull request that exercises it before the queue takes them.

### Fixed

- When the merge queue's check script cannot be pushed, the reason shown is the push's failing line instead of the first line a pre-push hook printed.
- A project's setup report lists only its own merge-queue line in "Any time", not the lines of other projects.

## 0.15.1 — 2026-10-27

### Fixed

- `orche init --refresh` and so `orche update` now open the merge queue's check-script PR (at most one per project), so an existing project reaches "on" without a manual step; the setup report and `orche doctor`'s `queue gate` row name that PR.

## 0.15.0 — 2026-10-27

### Added

- A new, empty folder can be set up directly: Orche asks whether to create the repository there, then makes it end to end (git, a first commit with the merge queue's check script, a private or public GitHub repository, Orca) with `orche init --new`, and skips the intake of an empty repository.
- The first setup offers two presets, build-focused and operations, and recommends the one the repository suggests (code with a deploy config, a release workflow or tags means operations); the build-focused preset adds a standing order that makes Build's workers specialists in front, back and infra.
- `orche init` opens one pull request adding the merge queue's check script, built from the project's own test command, when the base branch lacks it, so the queue turns on once that pull request is merged.
- Build's persona carries a craft section: the owner's engineering rules, the questions to answer before slicing, tracer-bullet slices, how to read a diff when a slice reaches the pane, and what counts as evidence.
- The worker's persona carries a craft section: precedent first, one vertical slice at a time from a failing test, root-cause debugging, verification on the real artifact, a report that becomes the PR body, and a scope gap reported instead of widened.
- R&D's persona carries a craft section: the decision framed before any experiment, prototypes and spikes that answer one question and end deleted or promoted, numbers with their runs and limits, and every design drafted twice.
- Research's persona carries a craft section: the question first, origin sources, two independent sources for a claim that carries the conclusion, links with dates, jobs to be done by segment, and a one-page brief that leads with the answer and its confidence.
- GTM's persona carries a craft section: the order of work, a positioning and ICP shape, copy and conversion rules, offer and price, launch and channels by stage, and measurement that ends in one measurable next step.
- Ops's persona carries a craft section: the rollback written before a deploy, a canary watched against its baseline, secrets kept out of files and logs, alert hygiene, incidents and runbooks.
- A Design or Content division gets a craft section of its own (`templates/personas/craft/`); other custom divisions get none.
- Main's rulebook has a "Grill before dispatch" paragraph: before a non-trivial brief Main settles the open design branches with the owner, has a premise that two failed fixes share tested first, and asks for competing prototypes when nothing in the codebase sets a precedent.

### Changed

- Pull request bodies no longer carry a provenance footer naming the writing session; `orche doctor` shows a project's own base branch; the setup report lists every team convention it detected.

- The setup report explains itself: it counts the agents (one per division, always on, plus one worker per running unit of work up to the current limit), says in plain words what each feature does, and describes the merge queue and the janitor concretely.
- The janitor is on by default: `orche install` and `orche update` turn it on once and install its daily schedule like the heartbeat job, and `orche janitor disable` still turns it off for good.
- The setup report has a "Running now" section: the heartbeat interval, the janitor's daily time and rules, the merge queue's state for the project, Jev and notifications, with this machine's real values.

### Removed

- terminal-notifier support and `orche focus`: a notification click opens Orca, whose own notification already opens the tab when Main's turn ends.

## 0.14.0 — 2026-10-27

### Added

- `orche init`, `orche init --refresh` and `orche update` read a project's team conventions from its repository and set the ones still unset: the pull request base from recent merged pull requests, the branch prefix and the issue team key from issue-keyed remote branches such as `dev/des-47-x`, and Entire from `.entire/settings.json`. Explicit flags win; a plain repository changes nothing.
- `orche init --issues <KEY>` names the issue tracker's team key (`publish.per_project.<project>.issues`); the setup report names it and says when Orca is not connected to that Linear team.
- In a repository that uses Entire, every unit worktree gets `commit_linking: always` in `.entire/settings.local.json`, so a worker's commits are linked to its session.
- `orche doctor` warns when a project uses Entire but the `entire` command is not on PATH.

## 0.13.0 — 2026-10-27

### Added

- A project can name its own pull request base and branch prefix: `orche init --refresh <project> --base develop --branch-prefix dev` writes `publish.per_project.<project>`, worktrees then start from `origin/develop`, a feature worker's branch is renamed from the one Orca names to `dev/<name>` right after creation, and the setup report names both. Without a prefix the branch Orca names stands, as before.
- The issue key travels from the worker's name: a worker named `des-47-<topic>` gets the branch `<prefix>/des-47-<topic>` (with a configured prefix), a worktree linked to the issue (Orca `--linear-issue DES-47`, or `--issue 123` for `123-<topic>`), a PR title ending with `(DES-47)` and a body starting with `Fixes DES-47`. The tracker's own GitHub automation moves the issue; Orche never calls the tracker.
- `orche init` and `orche init --refresh` exclude every Orche file from git: `.orche/`, `.claude/settings.local.json`, the units' personas and the template files copied outside `.orche/`. Files a project already committed stay tracked.

### Changed

- The merge queue always squashes (`gh pr merge --squash`); the merge commit path is gone.
- A push waits up to 30 minutes, so a repository's pre-push hook can run its whole verification.
- The PR footer claims the merge queue only where the queue applies (the project's gate is committed); otherwise it names the unit and the ledger verdict only.
- `review.cross_vendor` defaults to off: the Codex cross-check runs only when the config asks for it (`optional` or `required`).

## 0.12.1 — 2026-10-27

### Changed

- One rule in one place: ledger gating (`donegate.gated`), unit folders (`lineage.unit_dirs`), the pane lookup, the self-spawn (`procs.spawn_orche`), `units.num`, the queue's defaults, command output (`cli.out`/`cli.fail`) and 13 inline `git -C` calls (`shell.git`) each have one implementation; `hr/choices.build` and `cmd_init` lose their duplicated blocks.
- `reconcile.py` is about 100 lines lighter: the queue step lives in `queue/heartbeat.py`, quiet hours in `flow.owner`, and a heartbeat pass no longer imports the doctor and Jev modules; install state, the heartbeat job check and the first-pass check moved from `cmd_install` into `install/`, `launchd` and `privacy`; `util.read_dict` replaces six copies of the same JSON read.
- Main's closing line no longer triggers an Orche notification: Orca shows its own when a turn ends, so the owner got two. Orche still notifies what Orca cannot know: a decision still waiting after 30 minutes (then 60, 120, 240), a runner's parked refusal, a secret request and HR records.

### Fixed

- Every registry write now applies its change to a registry loaded under the lock (`registry.update`), so a heartbeat wake and an owner command writing at the same time can no longer lose one of the two changes.

### Removed

- The pre-0.6.0 `com.orche.main-waker` check: no daily owner notification from reconcile and no `main-waker` row in `orche doctor`.
- The one-version migration of the old `install.json`: only `install-state.json` is read.
- The old `python3 "<root>/hooks/<hook>.py"` hook shape: install no longer replaces it, uninstall no longer removes it, and `orche doctor` no longer warns about both shapes.
- `orche jev eval label` and its `--with-claude` flag (it only printed a note); the labels format is in `orche jev eval --help`.
- The unwired Jev helpers `classify_prompt`, `match_scope` and `card_needs_refresh`.
- `autoCompactWindow: 200000` in the `exec` agent, as the pane flag went in 0.12.0: the installer's `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=50` halves it.

## 0.12.0 — 2026-10-26

### Added

- The quick start: one three-line paste installs Orche and sets up the project; the installer prints the next steps.
- `.orche/SETUP.md`, the setup report Main gives the owner after `orche init` ("Orche is set up", what was made, what to switch on any time); `orche init --refresh` rewrites it and `--json` names it (`setup_report`).
- `orche doctor` ends with "Next steps (optional, any time)": Jev, the Codex cross-check, the background-run token, the janitor, the merge-queue gate, more agents, and the always-present lines; its `--json` is `{"checks", "next_steps"}`.
- Main's "what else can Orche do" row: the next steps in plain words.
- `orche focus <project|session>`: switch Orca to a pane (a Main is reopened when closed); terminal-notifier is optional (opt-in: say 'make notification clicks open the tab'); doctor and the setup report say what a click does.

### Changed

- The installer's closing lines say that Orche is installed and what to do next.
- README is a quick start plus an "Any time" table.
- Templates, generated file headers and the unit rules use plain punctuation (no en or em dashes), and the intake persona and the unit card forbid them.

### Fixed

- A click on an Orche notification opens Orca (it used to open Script Editor); with terminal-notifier installed it opens the project's Main tab.
- Panes no longer pass `--autocompact 200000`: with the installer's 50 % setting a pane compacted at about 100K tokens, under the fixed prefix a session with many plugins carries, so Main compacted every turn ("Autocompact is thrashing"); the model's window decides again. Reading a Claude Code transcript into a session is refused (the env_read_gate).
- When terminal-notifier cannot show a notification (its macOS permission refused or not yet granted), Orche falls back to Orca's own notification instead of showing nothing.

## 0.11.0 — 2026-10-26

### Changed

- Main resumes its conversation on every reopen (`orche wake main-<p>`, the closed-Main repair, a disconnected pane); only `orche init` starts it fresh.
- Every pane session compacts at 200K tokens (`--autocompact 200000`) and gets the project card again after a compaction.
- A reopened Main says in five lines what was done last, what runs and what waits on the owner.
- After `orche init`, Main reports the setup result in its own tab (divisions and models, the intake line, workspaces) and asks for the first request; init closes the window it was run from, so the applying session never writes a report, dispatches or acts as Main.
- A pane `done` leaves quiet `verifying`/`returned` notes while its pre-review runs; the card shows the unit `verifying`.
- Main matches the owner's intent in any language, never the wording, and runs the matching `orche` command itself; the rulebook's `## Owner's plain words` is one table that covers every owner action.
- README, FAQ and the help card lead with words: you tell Main in your language, and commands are shown as what Main runs (and what scripts may call).
- The repository is English-only: docs, examples, card labels and triage heuristics; Korean choice texts and the `--lang` flag are gone (Main translates for the owner); triage candidates are found by structure (a named target, not a question) in any language.
- `orche update` on a development checkout (another branch, local changes or local commits) pulls nothing and aligns the install and every project with the checkout when the recorded version differs; it used to refuse with "update by hand".

### Removed

- The install's "restart any main-/div-/feat- panes" notice (a 0.6 migration line) and the "restart the pane or /clear" line after a persona refresh: panes read new files at their next session start, and no Orche message asks anyone to close a Main.

## 0.10.0 — 2026-10-26

### Added
- Teams: workers (feature agents) under any head but Research, R&D and Ops; each head staffs a worker per slice.
- Status: every division's cell shows its active workers (`BUILD●4 DES●2`).
- `orche feat new` wakes a dormant head (R6), refuses a worker staffing workers, checks overlap across divisions.

### Changed
- The writer's head reviews and queues its own workers; queue AMENDs, pointers and landed notes go to that head;
  queue-wide notes (a pause, exhausted restarts, a GitHub refusal) stay with Build. Only `infra` under Build stands.
- Default preset: headless workers, up to 8 a day, 40 a week, 4 per request (was 3/10/2); a landed worker retires.
  Upgrade: an existing registry keeps 3/10/2 until `orche hr scale default` is run once.
- A head's child unit that is another division's counts as landed once it reports done.
- Personas, orche-build ("Your team"), orche-main, SPEC and the glossary say heads; SPEC R-REVIEW-8/9 are now 10/11.
- `orche status <p>` prints the project card (`--json`: an object), `orche status --project <p>` the detail view; `[skip ci]`
  admission refuses a code commit anywhere in base..head (`--accept` as before).
- A review attempt without a cost figure counts its wall time like a worker's (§7.3); head-review wording and a
  `no-head` status; scale presets list only their differences.
- Merge-queue admission, GitHub calls, the base branch, the queue record, the run record and the reviewer call each live in one module.

### Removed
- `orche resume`; `config/orche.example.json`; config keys `review.effort/max_diff_lines/build_timeout_s/timeout_s/
  max_starts/tier_audit`, `queue.method/max_returns/max_stops/docs_paths`, `jev.min_confidence` (now constants;
  landing is always a merge commit; the Jev tier audit runs whenever Jev is on).
- RUN.json keys `kind, attempts, attempt, resumed, pin_note, escalated_from` (history lines keep every call).

### Fixed
- The merge queue removes the lock files a killed git left in its clone before a pass (one used to stop every
  later pass until the queue paused); a failed git step names git's `error:` line instead of `From <url>`.

## 0.9.1 — 2026-10-25

### Fixed
- A pane whose Orca terminal is disconnected (the agent inside exited) is closed and reopened through the
  wake path before a brief or report is delivered to it; the heartbeat's first retry does the same, and the
  stall line says `pane reopened` instead of `retrying`. A reopen types nothing and costs no model call.
- A disconnected Main pane goes through the closed-Main repair even with nothing to deliver, and a missing
  one as soon as a report waits (same daily cap, quiet hours and one escalation as before).
- The held-reviewer test no longer depends on the time of day.

## 0.9.0 — 2026-10-25

### Added
- Scale: every flow cap is config (`flow.revisions`, `flow.briefs_per_hour`, `flow.runs_per_unit`, `flow.depth`,
  `flow.fanout`); `runner.max_parallel_total` (8) caps live runs across projects and `runner.min_free_mb` (2048)
  makes a run wait while free memory is lower. Presets default/20/30 (`scale.presets`) set them at once:
  `orche hr scale [<preset>]` (HR event `scale`; `orche hr choices` offers them). `feature_panes: false` makes
  features pane-less (`orche feat wake` opens one); `feature_min_free_disk_mb` guards `orche feat new`.
- Publish: after a gated unit's verified done, Orche (not the model) pushes the unit's own branch (`feat/*`,
  `div/build`; never forced) and opens or reuses one ready PR to the base: config `publish.base` (null), else
  origin/HEAD, else an OWNER step (`git remote set-head origin -a`), never a guess. A failed push or PR, or a
  feature done with nothing to publish, leaves the done unverified, with an OWNER step when only a person can fix
  it; a Build done that changes nothing publishes nothing (`pr: none`). RUN.json, REPORT.md and the pointer carry
  the PR. A feature run starts by merging the base into its branch (a conflict is aborted and noted in the prompt).
- The merge queue: an approved PR becomes an entry pinned to its head (`orche queue add <unit> [--first]` or
  `--pr N`; `drop`, `pause`, `resume`, `approve`; `orche queue <p>` lists them); `queue.land: owner` keeps entries
  untested until `orche queue approve`. The integrator, model-free, one per project, in its own clone, merges the
  first entry's head onto the fetched base, runs the gate (`scripts/verify/ci.sh`, then the unit's committed
  VERIFY scripts; no secrets in its environment), lands a green entry with `gh pr merge --match-head-commit` and
  proves the merge commit (parents and tree). A red, conflicting or timed-out entry goes back to its writer as an
  AMEND, the third in a window to Build. A red main closes the queue to all but `--first` entries until main is
  green again; a failed proof closes it until `orche queue resume`. GitHub refusals, a base that keeps moving and
  `queue.max_stops` (3) passes in a row stopped by git or gh pause it with a notice. The heartbeat starts the
  integrator and puts a lost entry back at the front.
- Reviews: a reviewer of another vendor (`review.order`; with none, the other Claude model, noted) pre-reviews a
  published done read-only inside the unit's run (`VERDICT: PASS|RETURN`); the writer reworks a RETURN in the same
  run, and after `review.rounds` (2) RETURNs the done goes to Build with the open findings. Then a headless,
  read-only Build review (Build's persona and model) answers the eight-line checklist: a PASS queues the PR;
  RETURN, high risk, size or an error wake the Build pane (`review.build: false` turns it off). The heartbeat
  starts pending Build reviews and tells Build after `review.max_starts` (3) starts. `orche review --pr N` runs
  both for Build's own PRs; a pane member's `orche report done` runs one pre-review round itself.
- The tier ladder: TIER picks the model and effort (`ladder.<vendor>.<TIER>`; mechanical starts on Haiku, the
  division's model is the ceiling, the `MODEL` brief key pins one). A failed or unverified mechanical attempt
  escalates once to the standard rung in the same run; every call is an attempt in RUN.json `attempts`.
- Usage holds and spend caps: an attempt that hits a usage or rate limit holds that vendor across projects until
  the reset it names, else a 5/15/60-minute backoff (`lib/orche/flow/usage.py`). The unit files one quiet `info`,
  never `failed`; the owner is told once and the heartbeat re-runs held units after the reset at the held stage
  (a review or rework on the same HEAD resumes there); a unit held 3 times since its last done is not held again.
  G4 is checked before every paid call (escalation, review, rework, Build review), skipping it over a cap.
- `orche status`: `queue w/t/m` and `runs n/cap` (was `RUNNING n`) on the project line, `paused: claude usage limit
  until 15:00 (7 units held)` and `queue:` lines, at most 3 sub-lines per kind (`--project <p>` prints all, and a
  line per lineage). `orche doctor` rows `gh`, `queue gate`, `deploy on merge`, `queue`, `review`, `scale`,
  `ladder`, `usage` and `memory`.
- The resume card: `orche resume [<project>]` prints each open lineage (goal, units, PRs, newest report, what it
  waits on), what waits on the owner and the queue; SessionStart shows it to Main after a `/clear` or a restart.

### Changed
- G5 (`flow.runs_per_unit`) counts only a run's `work` line; escalation, rework and review are calls inside it.
- The heartbeat's `busy` restart waits without spending its attempt while the slot cap is full (R34).
- Rulebooks: Build is traffic control and never merges by hand; the merge queue lands every PR (`orche-build`,
  `orche-main`, the div-build and feature personas); `templates/verify/ci.sh` is the gate's starting script.
- Docs: SPEC §4.13 Model ladder, §8.9 Scale, §12.4 Merge queue, §14.15 Pre-review; GLOSSARY's queue, review,
  ladder and scale terms; a short README (what it is, install, set up, use, update); FAQ on landing and scale.

### Removed
- `vendors.EFFORT` (the TIER→`--effort` table); the ladder replaces it.
- SPEC's watch-pr and the "integration worktree"/"Main approves integration" rules: the merge queue lands PRs.

## 0.8.0 — 2026-10-23

### Added
- Per-division models as data (`lib/orche/vendors.py`). A division records one model string: a Claude id
  (`claude-opus-5-5`; aliases such as `sonnet` too), `codex` (Codex's default model) or `codex:<model id>`;
  anything else with a `:` is refused (`unknown vendor`), and a plain id that is neither `claude-…`, an
  alias nor a catalog id is refused (`unknown model 'gpt-4' — …`). A feature agent runs on its division's model.
- `kinds` in config: one row per division kind (rnd, research, build, gtm, ops, design, content, `custom`
  for any other name) with its model and pane effort (rnd opus high, research sonnet medium, build opus
  medium, gtm sonnet medium, ops sonnet medium, design opus high, content sonnet medium, custom opus high),
  `label`, `desc` and `why` in Korean and English, and a `charter` for design and content; override one
  entry in `config.json`. `models.catalog` names the models a chooser offers (label, cost tier, description);
  also `models.codex_bin`, `models.codex_sandbox`, `models.prices`, and `lang` (default `en`).
- A Codex division's persona says `model: inherit`. Waking a Codex division is refused (exit 3: "codex
  divisions run headless only (v1); briefs reach them through orche run"); a feature under a Codex Build
  opens no pane and is recorded `paused`.
- `orche hr add <proj> <division> [--model M] [--label L --charter C] [--wake] [--no-intake]`: adds one
  division to an onboarded project. It prints `recommended for <division>: <model> — <reason>`, the `choices:`
  line (Claude ids, and Codex only when it runs) and, when Codex is missing or broken, `codex: <state> — <fix>`,
  then `created div-<proj>-<division> (dormant) on <model>` and starts the intake in the background
  (`intake: started in the background (orche intake status <proj>)`; `--no-intake` skips it). Exit 1 for an
  existing division or a custom one without label/charter, 2 for an unknown project, 3 for a Codex model when
  Codex is unavailable or with `--wake`.
- `orche hr model <proj> <division> <model>`: records a division's model and prints
  `<session>: <old> → <new>` plus how it switches (`(the next run uses it)`, `(headless only; the next run uses it)`
  for Codex, or `restart its pane to switch: …` for an awake pane); `is already on <model>` when nothing changes.
  Moving an awake division to Codex is refused (exit 3, `sleep its pane first`). One hr-log `model` line.
- `orche hr choices [<project>] [--lang ko|en]` (global `--json`): the owner's setup questions, built from data
  and written nowhere — keys `project`, `lang`, `stage`, `kinds`, `custom`, `models` and `ask` (`add`, `change`,
  `model` per kind plus `*` for a new one, `setup` and `pick` for a project not under Orche yet). Each question
  is an AskUserQuestion `tool` (question, header, 2–4 options) plus `values` (label → value); the recommended
  option comes first with "(recommended)" (in the owner's language), Codex is offered only when it runs (otherwise its state is
  in the question). An unknown project exits 2. A `--setup-file` may carry each division's model under `models`.
- Division and model setup prompts (the words for division, department or model, opus, sonnet, haiku, codex) bypass
  triage with reason `setup`: Main asks the owner instead of sending a brief.
- The model shows in `orche depts` (MODEL column), `orche status`, a brief's `model:` line and `orche doctor`
  (a `vendors` row: OK, or WARN naming the Codex divisions and the fix when Codex does not run).
- Codex divisions run headless through `orche run`: `codex exec --json` in the worktree under the
  `workspace-write` sandbox (git's common dir, `ORCHE_HOME` and the units folder writable, network on;
  `models.codex_sandbox: danger-full-access` drops it; the sandbox limits accidents, not a hostile worker: `ORCHE_HOME` and git's common dir are writable, so it is no containment boundary, as for Claude workers), effort by TIER, the persona body and a sandbox sentence on
  stdin. The final message is filed as a Claude worker's (STATUS line, `OWNER:`, done gate, masked REPORT.md); a
  `turn.failed` or `error` event or no final message files `failed` with codex's masked text; a codex that prints
  no event (missing, broken) files `blocked` with `OWNER: fix codex: orche doctor (row vendors) names the step;
  then orche run <unit>` — never a silent re-run on Claude. `cost_usd` is the estimate at `models.prices`;
  `orche --dry-run run` prints the codex argv.

- `orche update [--dry-run]`: fast-forwards the Orche checkout to `origin/main`, reinstalls with the new code,
  refreshes every project (`orche init <project> --refresh`, new: Orche-owned files only, no Orca call) and reports
  `Orche <old> → <new>` and whether sessions need a restart; a development checkout is refused, nothing changed.

### Changed
- Every run's spend reaches G4: a run whose worker started but left no cost figure (stopped, timed out, crashed,
  Codex without a completed turn, lost) records a reservation — whole minutes rounded up (at least one) × $0.25,
  at most `flow.max_unit_cost_usd`, `usage: null` — instead of nothing. A lost run's wall time ends at its
  timeout (the lock records `timeout_s`), not at the reconcile that finds it, and a timed-out run's
  `stop_reason` is `error` whatever its worker printed. Runs that never start their worker (busy,
  duplicate, stopped before start, not installed) stay uncounted.
- `vendor` (`claude` or `codex`) follows `model` in RUN.json (now 24 keys), the run lock, `runs/<p>/history.jsonl`
  and the events line (`model=… vendor=…`).
- A dispatch from inside a Codex sandbox (`CODEX_SANDBOX` set) is started by the heartbeat, not by the sandboxed
  shell: the pointer is marked `deferred`, the delivered line ends `— the run starts at the next heartbeat pass`,
  and reconcile's next pass delivers it (`deliver … try 1/3`) instead of waiting 10 minutes.
- `orche update` updates the clone install recorded (else its own checkout; no `.git` → `not a git checkout:
  <root>; reinstall with the README prompt`, exit 2), fetches with `GIT_TERMINAL_PROMPT=0` and a 120 s bound
  (the error text masked), resumes an install whose recorded version differs, and `--json` answers every outcome.
  Its refresh re-renders each pane's effort from the `kinds` table, so a 0.7.x build, gtm or ops pane moves from
  high to medium; recorded models are kept.
- A STOP or AMEND reaches a deferred run: a stopped pointer is drained (`stopped`) instead of started, and an
  AMEND stops the live older revision before the heartbeat starts the new one. `orche run` and a delivery retry
  inside a sandbox defer to the heartbeat too (`deferred <unit>: …`, exit 0).
- `orche init` on an onboarded project refreshes only Orche's own files: a project template the owner deleted
  (`.env.example`, `docs/RUBRIC.md`, `.orche/STANDING.md`) is not recreated. A folder macOS privacy blocks is
  named `unreadable (privacy): <path>` (exit 3; any other denial `unreadable (permission): <path>`). A `kinds`
  default model that is not valid refuses init before anything is written (`config kinds.<kind>.model: …`, exit 1).

### Docs
- Main's card routes division/model setup to the `orche-apply` skill and names the two-model pattern (a hard
  design call → one brief to two divisions on different models, a third reconciles A and B); the rulebook gains
  `## Divisions and models`. The `orche-apply` skill asks in plain words with a choice dialog and never creates
  a division or a project without an answer; the HR agent lists `orche hr add|model|choices`.
- SPEC numbers the model rules R-MODEL-1 to R-MODEL-11 (model string, recommendation and availability,
  `hr add`, `hr model`, headless-only Codex, the `codex exec` call, vendor and spend, the two-model reconcile,
  `hr choices`, setup in plain words, the `models` setup key), plus the triage `setup` bypass and the G4 note.
- README: divisions and models in plain words, enabling Codex and what a headless Codex worker gives up.
  GLOSSARY: Model string, Kind, Choice dialog, Two-model reconcile.
- Plain words everywhere (R-PLAIN-1 to R-PLAIN-4): Main's rulebook gains `## Owner's plain words` (status,
  check, update, divisions, halt → the `orche` command Main runs; the owner is never asked to type an orche
  command — a step only the owner can do, such as installing Codex or granting disk access, is shown as that one
  step — and never sees raw output) and its card says so. The README install prompt asks the first setup with choices ("The default 4 (recommended)"
  first) in the owner's language (`--lang ko|en`) and passes the answers as `--setup-file` (a picked design or
  content under `"custom"`); the quick start is three plain steps; new `## Update` section.
  GLOSSARY: Update.

## 0.7.3 — 2026-10-23

### Fixed
- `orche reconcile`: a project folder the pass cannot list (`.orche`, `.orche/units`, … — macOS privacy or a chmod)
  is `unreadable` on every pass, not only the LaunchAgent's: one events line `reconcile unreadable project=<key>
  path=<path>`, that project is skipped for the rest of the pass (runs, observe, repairs), the others still run,
  and the pass exits 0 and writes the heartbeat. On Python 3.11/3.12 the glob under a denied folder raised
  PermissionError and failed the hook-kicked pass (CI red on 0.7.2).

## 0.7.2 — 2026-10-23

### Added
- Pass watchdog (`orche reconcile`): a pass still running 2 × BUDGET_S (120 s) after it took the lock is aborted — SIGALRM in
  the main thread, and 15 s later a last-resort thread when the signal cannot interrupt a call blocked in the
  kernel (a macOS privacy check; it prints the abort line to reconcile.log before exiting). `ORCHE_HOME/reconcile/
  last-abort.json` records `{at, phase, path, hint}`: `path` is the innermost path the stuck pass held under a
  project's root, a protected folder or `/Volumes` (never Orche's own files), `hint` is `privacy` for a path under
  Desktop, Documents, Downloads, iCloud Drive, `~/Library/CloudStorage` or `/Volumes`, else `slow`; one events
  line `reconcile abort phase=<phase> hint=<hint>`, the lock is released, exit 3. `heartbeat.json` gains
  `job_at` (the last pass the LaunchAgent itself ran with reconcile on; its plist sets `ORCHE_RECONCILE_JOB=1`),
  `interpreter` (that pass's Python) and `unreadable` (protected projects it could not list: a denial answers
  EPERM while a glob there returns nothing); hook-kicked passes carry them over.
- `orche doctor`: the `heartbeat` row names a blocked job — `heartbeat job cannot read <keys or path> (macOS
  privacy) — run: orche install --grant`, or `heartbeat job loaded, no pass yet — …` — and a new `privacy` row
  checks the projects under protected folders against the job's own passes. `orche status` says `heartbeat:
  blocked by macOS privacy — run orche install --grant`.
- `orche install` waits up to 45 s for a pass of the job itself ("checking the heartbeat's first pass… (up to 45 s)", in Korean; a plain
  `launchctl kickstart` only when none came yet): `reconcile job: first pass OK (<took_s> s)`. When the job
  cannot read a project it opens Finder at the item to add (the job's Python.app, or a uv/pyenv/conda
  `python3.x`) and System Settings at Full Disk Access and prints what to do, Korean then English, after every
  other line; the install still succeeds. `orche init` of a new project under a protected folder does the same
  check. `orche install --grant` installs nothing: it walks through the grant in three steps and checks for up
  to 5 minutes ("granted" / "still blocked", in Korean then English:
  `… / granted — heartbeat OK` / `… / still blocked — …`; `nothing to grant — …` with no protected project). Ctrl-C during a wait: one line, exit 130. Re-run
  `orche install` (same --mode as before) to get the check; after a Python upgrade the grant may not carry
  over (the doctor says so; run `--grant` again).
- `orche setup [--project PATH ...] [--no-auth]`: one command for a new machine — the install (`--no-jev`, in
  the mode the last install used: plugin when the Orche plugin is enabled, else settings), the OAuth token
  status and the two commands to store one, `orche init PATH --no-intake` per project (an unknown repo is
  registered), the heartbeat job's first pass, `orche doctor`. Safe to repeat; exit 1 when a step failed or the
  doctor has a FAIL; when macOS privacy is all that is left the last line is "setup: one step left — …" (in Korean).

### Fixed
- `orche wake` right after a pane was closed: Orca can still list the closed pane, so wake printed
  `main-<p> pane switched to` or `<div> is already active` and opened nothing. Wake now verifies the pane by
  its handle (`orca terminal read`, then a fresh list) and opens it again when it is gone; a read that timed
  out (Orca's `bad_output` "timeout after 10s") keeps the pane, never a second one.
- A reconcile repair is recorded before it runs, so a pass aborted mid-repair still spends the try (the daily
  cap holds).

## 0.7.1 — 2026-10-23

### Fixed
- Owner notifications judge `flow.quiet_hours` on the reconcile pass's own clock, not re-projected onto the
  host's time zone: a pass's escalation no longer goes silent (or loud) because the machine's zone differs
  (CI red on UTC runners at 00:24 UTC).

## 0.7.0 — 2026-10-23

### Added
- `orche reconcile` (C10): one pass repairs stuck flow — an unread waking pointer gets a nudge, an undelivered
  dispatch is delivered again — with backoff 10/20/40 min (cap 3) and an urgent escalation after that; `--dry-run`
  prints what it would do. Each pass writes `ORCHE_HOME/reconcile/heartbeat.json`; `orche status` prints a
  `heartbeat:` line (last pass, interval, repairs today, or STALE / never / off) and `orche doctor` a `heartbeat`
  row. Config: `"reconcile": {"enabled": true, "every_s": 300}`; the backoff (STALL_S 600 s), attempt cap (CAP 3)
  and pass budget (BUDGET_S 60 s) are constants in `lib/orche/reconcile.py`.
- `orche install` writes the LaunchAgent `~/Library/LaunchAgents/com.orche.reconcile.plist` (`orche reconcile`
  every `reconcile.every_s`, and at load; output to `ORCHE_HOME/logs/reconcile.log`) and loads it with
  `launchctl bootout` + `bootstrap gui/<uid>` (only for the real home; `--no-reconcile` skips it). `orche uninstall`
  removes it; `orche doctor` row `reconcile job` checks it is loaded and its interval matches.
- Hook kick: the prompt and Stop hooks start one detached `orche reconcile` when the heartbeat is missing or
  older than 3 × `every_s` (at most once per `every_s`), so flow repairs without launchd too.
- Reconcile repairs (C10 T3/T4): a dispatch pointer whose revision already ran or was reported on is drained; a
  run stopped `busy` is restarted once; a closed Main with waiting reports is reopened without a focus switch and
  an active division or feature is woken (2 a day, not in `flow.quiet_hours`, then one owner notification; a dormant
  or paused unit only gets an urgent info to Main); a silent pane unit idle 20 min or 1.5 × TIMEBOX old gets one
  report-due reminder, then 30 min later (or at 2 × TIMEBOX) one urgent info to the brief's sender with a default.
  A still-loaded pre-0.6.0 `com.orche.main-waker` job gets one owner notification a day.
- Config `flow`: `{"enabled": true, "quiet_hours": "23:00-08:00", "max_unit_cost_usd": 10,
  "max_project_cost_usd": 30}`. `orche status` shows `stalled:` lines
  (`--json`: `stalled`).
- Flow guards (C10 T5): `orche dispatch` refuses, inside the project's autonomy window (since the later of local
  midnight and the owner's last prompt to Main), a fourth AMEND to one unit (three revisions pass, G1), an AMEND or same-GOAL brief to a
  unit that reported blocked twice in a row (G2), and the 21st brief or AMEND in an hour (G3); each refusal asks
  for `OWNER: <the decision>` and logs `flow refused rule=<G> by=<s> unit=<u> n=<count>`. The third refusal in a
  row (G7) adds "stop re-sending; tell the user what you tried". STOP always passes; `flow.enabled false` turns
  G1–G7 off (the pause, G8, stays). `orche flow pause <p> [--reason]` / `orche flow resume <p>` hold all relays (G8; resume needs
  an owner prompt newer than the pause, else exit 3); reconcile only drains a paused project. `orche status`
  shows `looping:` and `paused:` lines.
- Run history and caps (C10 T6): every finished, unrun or lost run appends one line to
  `ORCHE_HOME/runs/<p>/history.jsonl` (`{unit, rev, to, model, effort, status, stop_reason, cost_usd, num_turns,
  started, finished}`). Inside the autonomy window, a project that spent `flow.max_project_cost_usd` (30) on
  headless runs refuses every brief, AMEND and run, and a unit that spent `flow.max_unit_cost_usd` (10) refuses
  its AMENDs and runs (G4); a unit's 5th run refuses (G5). G5 also refuses, at the relay, an AMEND the runner would run, and both caps are
  checked again once a run holds its slot. A malformed cap falls back to its default; a guard that raises fails open
  (`flow guard-error by=<s> unit=<u> <Type>`). A brief to another project's Main passes the sender's guards (G8
  pause included); G3 counts the blocks ahead in the same dispatch; resume needs a prompt over a second after the
  pause; a quiet repeat is not a second blocked report (G2); `flow.enabled false` also drops the G7 suffix. A refused run exits 3, starts no claude, writes no
  RUN.json and files one quiet info pointer "not started: …; ask the owner". `orche status` shows
  `paused: autonomous spend $X since HH:MM (cap $30) — until the owner answers` (`--json`: a `paused` entry with `by: spend`; `looping` and `paused` entries
  have one shape each).
- Repeated reports stay quiet (C10 T6): a unit session's report with the same `brief_rev` and `status` as its
  previous one to the same inbox since W gets `quiet: true` and `repeat: <n>` (no wake), urgent or not; runner
  filings, external requests and brief-less (`adhoc-`/`xreq-`) units are never shaped.
  `orche status` shows `looping: <unit> — same report n× (<status>, rev <rev>): repeats did not wake Main` from n 3.
- Lineage and chain caps (C10 T7): every brief carries `lineage: <id>   parent: <unit|->` under its `to:` line
  (AMEND keeps both; a pre-C10 brief reads as its own lineage, no parent). A division's brief inherits the lineage
  of the division's newest brief and names it as parent. Main's briefs from one owner turn share one new lineage;
  a wake turn with exactly one injected lineage joins it; triage starts a new one. Report pointers (`orche
  report`, runner filings, unrun and lost) carry `lineage` and `parent`. G6: a division's brief is refused when
  its parent is already 3 briefs deep or already has 5 child briefs; Main is not capped; STOP passes.
- Lineage close (C10 T8): in a lineage of two or more units, done and stopped reports arrive quiet; failed,
  blocked and question still wake Main. When every unit has ended, Orche writes `.orche/units/<L>/LINEAGE.md`
  (one row per unit) and posts one waking close pointer from `orche` (`lineage L closed: n units — …`), once per
  lineage state; reconcile reposts a close a crash missed (≤ 24 h). Main's inbox block gains one
  `[orche] lineage L: closed|open — …` line per lineage.
- Owner's voice (C10 T9): Main's closing line is the owner's notification. A Main session's Stop hook (also under
  `stop_hook_active`) reads the last non-empty line outside fences: `OWNER: …` records the project's ask
  (`ORCHE_HOME/flow/<p>/ask.json` `{text, at, kind: owner|secret|guard, source[, unit][, closed_at]}`) and
  notifies; `DONE: …` closes the open ask and notifies once; `RUNNING: …` or no tag notifies nothing (no tag logs
  `owner untagged`). A first notification while the owner prompted Main under 2 min ago is skipped, not delayed (an ask is still
  re-notified from it; a DONE is not sent: the owner watched it land); at most one per project
  per 5 min (`flow/<p>/notified.json`). A runner's refused start (G4/G5) records a `guard` ask and notifies. A
  worker's last `OWNER:` line (runner) or `orche report --owner "<text>"` (pane) is the pointer field `owner`;
  Main's inbox shows it first as `OWNER STEP:`. One notify path, `lib/orche/notify.py` (`on run argv`: body and
  title are osascript arguments, masked, one line; config `notify`; macOS only), also carries HR, Keymaster and
  heartbeat notifications. Events name ids and kinds, never the text.
- Owner re-notification (C10 T10): the heartbeat re-notifies an open ask 30, 60, 120 and 240 min after it, then
  never (the `owner:` line stays); inside `flow.quiet_hours` a first notification is silent, re-notifications wait
  and the first pass after them sends one. The ask is answered (`answered_at`; events `owner answered project=<p>
  by=prompt|secret after=<m>m`) by the owner's next prompt in Main (the prompt hook) or once every secret a
  `secret …` ask names is filled; a filled secret also posts one urgent `info` to Main per asking unit — a unit whose
  report since the request names the secret, once every secret its owner step names is filled — `owner step done:
  secret <NAME>[, <NAME>] filled at HH:MM — resume <unit> (AMEND or orche run <unit>)` — from the Keymaster dialog
  after `store.mark_filled`, or from the heartbeat for a day (a dialog that died, a report filed after the fill);
  such a fill counts as the owner's word (`owner-seen`), so G1 lets the resume AMEND through. Fallback (R26): a report to Main that
  waits on the owner (blocked, question, failed, an owner step, a lineage close) for 10 min with no tagged Main
  turn begun after it (a tag stamps the turn's start), owner prompt or ask since notifies `<unit>: <owner step or status>` once — an ask for blocked, question and
  owner steps, a one-off notice otherwise. A DONE, an escalation (`stuck`) and a fallback notice are recorded in
  `flow/<p>/<kind>.json` before they are tried, so one held back (gap, lock) goes once at a later pass; a failed show
  (osascript exit or timeout) is a try — the next waits for the next 30/60/120/240-min slot, at most 5 for an ask or
  a notice — and a fallback held back prints as `held`. The open ask's text again, or the last DONE again with no ask since, is a repeat (nothing sent).
  `orche status` prints `owner: asked HH:MM (<m> min, notified n×[, next HH:MM | waiting for quiet hours to end])
  — <ask>` (`--json`: `owner`). The closing line also tolerates a quote, a bullet, backticks, `__bold__`, a space
  before the colon and a full-width colon, and a snippet fence indented inside ```` ```dispatch ```` no longer ends
  the block early. The Keymaster dialog is a fixed `on run argv` script with the request text as its argument; a
  notification argument starting with `-` gets a leading space.
### Changed
- `orche run` drains the dispatch pointers it replaces after the spawn succeeded (a failed spawn leaves the brief
  pending), and a foreground run drains again once it holds its slot; a held target lock logs `run unit=<u> lock-held`.
- Main's report line (and skill orche-main): a closed lineage with nothing more to dispatch gets the full report
  (outcome · landed · failed · decisions + default · next step); otherwise Main dispatches and writes one progress
  line; every reply ends with exactly one `RUNNING:`, `OWNER:` or `DONE:` line. This supersedes the C9 ruling A
  ("report after every wake"): one full report per lineage, a progress line otherwise.
- Cards and rulebooks (skills orche-main, orche, orche-build; division and feature personas; the runner footer;
  the Fable block): a unit only the owner can unblock ends `STATUS: blocked` with one `OWNER: <exact step>` line
  (`orche report blocked --owner "<step>"` in a pane; a secret: `orche secret request <NAME>`, then
  `OWNER: secret <NAME>`) instead of filing `orche report question`; Main's waker check reads the `heartbeat:` line
  of `orche status`. SPEC rows R-FLOW-1…8 and R-RECONCILE-1…6.
- `orche janitor install-schedule|uninstall-schedule` use `launchctl bootstrap|bootout gui/<uid>` instead of
  the deprecated `load -w` / `unload -w`.

### Removed
- The 0.6.2 per-pointer owner notification (R26): `deliver.notify_owner`, `inbox/<s>/.notified` and config
  `inbox.notify` are gone (a stale `inbox.notify` key is ignored; the top-level `notify` gates every notification),
  and `inbox.wake` no longer starts a nudger for an urgent Main pointer while a wake is fresh (9aafc26). Urgent
  reports still wake Main at once; the owner hears Main's `OWNER:` / `DONE:` line instead.
- Config keys `reconcile.stall_s`, `reconcile.cap` and `reconcile.budget_s` (now constants).
- The Main card line "An instruction you would write twice goes into STANDING.md first." (the card had to make
  room for the closing-line rule; STANDING.md itself is unchanged).

### Upgrading
- Run `orche install --mode settings` to write and load the `com.orche.reconcile` LaunchAgent (until then the
  hooks kick a pass when the heartbeat is stale).
- Restart Main and the division panes so they load the new cards.
- `inbox.notify`, the per-pointer owner notification and the 9aafc26 exception are gone; drop `inbox.notify` from
  `config.json` (it is ignored).
- Drop `reconcile.stall_s`, `reconcile.cap` and `reconcile.budget_s` from `config.json` (ignored; constants now).
- Main must end every reply with `RUNNING:`, `OWNER:` or `DONE:` — only OWNER and DONE notify the owner.
- The C9 ruling A "report after every wake" is superseded by one full report per lineage.

## 0.6.3 — 2026-10-22

### Removed
- `orche install` no longer registers gstack's careful PreToolUse hook (and no longer mentions it): its `ask`
  dialogs stalled unattended panes. Orche's own gates (`env-read-gate`, `scope-gate`) and each brief's FORBID
  lines are the safety net. An existing careful entry in `settings.json` is left alone by install and uninstall.
- The Stop hook no longer relays dispatch blocks from the reply (a fenced block there is plain text); `brief.scan` is removed.

### Added
- `orche doctor` WARNs when the careful hook (`check-careful.sh`) is registered in `settings.json`: its approval
  dialogs stall unattended Orche panes; remove it or keep it only for your own sessions.

### Changed
- Main hands work out with `orche dispatch` (blocks on stdin or `--file`, `---` between blocks; `orche --dry-run dispatch` checks only); each block's outcome prints in the same turn and a refusal exits 2, so Main fixes and re-runs without an extra Stop-hook turn.
- Personas name the report format a status card (was ketchup style); `orche init` re-renders them.
- Main's report to the owner is a status card: a fenced block of at most 6 lines with Korean labels and fixed glyphs (⛔ owner step first when the owner must act, then 🟢 done · 🟡 verifying · 🔴 failed · ⏸ held counts, ▶ running, ❓ decision, ➡ next, 🔗 refs); it replaces the ketchup counts.
- A dispatch or AMEND to a target that cannot be reached is refused by `orche dispatch`: an asleep division gated by stage while its project is building (`… is asleep and gated by stage (<proj> is building): re-target, or run orche stage set <proj> public --yes`), or a division/feature whose worktree is missing; before, such a brief sat `undelivered`.
- The nudger and the deliverer take separate locks (`.wake.lock`, `.deliver.lock`), so a brief is no longer held up behind a wake's quiet window; the nudger's lock wait follows `inbox.quiet_max_s` (360 s + the cap) instead of a fixed 600 s, and urgent notifications are recorded under their own `.notify.lock` so two nudgers never show one twice.

## 0.6.2 — 2026-10-22

### Added
- A macOS notification when the owner is needed: one per urgent report to Main (`blocked`, `question`, `failed`
  or `urgent: true`), titled `Orche <project>`, holding only the unit's short id and status. `inbox.notify`
  (default on) turns it off.
- `orche status` lists `blocked: <unit> (<status>, since HH:MM, N min) — waiting on the owner` for a unit whose
  newest report to Main is `blocked` or `question` (under 24 h, not yet answered by a later pointer or brief).
- `orche doctor` warns about a loaded `com.orche.main-waker` launchd job and prints the `launchctl bootout` fix.
- Gate denials (`env_read_gate`, `scope_gate`) are logged to events.log: `gate=<name> session=… tool=… what=…`.

### Changed
- One wake per quiet batch: the nudger waits until the newest waking report is `inbox.quiet_s` old (90 s, at most
  `inbox.quiet_max_s`, 240 s) before it wakes Main; an urgent report wakes at once.
- The wake line asks Main for one consolidated report that puts what the owner must do first.
- The Main rulebook forbids installing a waker, launchd job or polling script; Orche wakes Main itself.
- Main's reply ends with one line to the owner (state, then the decision needed with its default or the question
  what to do next); dispatch blocks go before that line and are relayed wherever they sit in the final reply.

## 0.6.1 — 2026-10-22

### Added
- Headless runs can use their own Claude OAuth token instead of the pane login: run `claude setup-token`, then
  `orche auth set` (hidden prompt, or stdin from a script; never argv). Stored in the macOS keychain (account
  `CLAUDE_CODE_OAUTH_TOKEN`), else `~/.claude/orche/secrets/oauth.token` (0600). Every `claude -p` Orche starts
  gets it; an inherited `CLAUDE_CODE_OAUTH_TOKEN` wins; panes keep the login. `orche auth status|rm`, and an
  `oauth token` row in `orche doctor` (WARN when not set).

### Fixed
- `orche wake` reopened a unit pane with `claude --resume <session name>`, which Claude Code cannot find (the
  name matches the transcript's title, not its id: a name shared by an earlier session of the same unit opens
  the interactive picker, and a cleaned-up transcript fails), so the woken pane never started its conversation.
  It now resumes the newest transcript titled with the session name in the unit's worktree project dir by its
  id (`--resume <id>`). When no transcript carries the name (or the project dir is missing) the pane starts a
  fresh session under `--name <session>` and stderr says so.
- A plain line that is not a KEY line continues the field above; it no longer refuses the whole reply as `unknown keys …`.
- A STOP reason may span lines, and its TO may come before or after the reason.
- In an AMEND, prose before any key or after SUPERSEDES extends the note.
- A brief that opens with prose is refused: `line 1 "…" is not a KEY line; a brief starts with TO.`
- Every parse refusal quotes the offending line (60 chars) and states the fix in one clause.
- One refused block no longer drops the reply: every valid block is delivered, and one refusal lists each block (`block N: delivered …` / `block N: refused — …`) and asks Main to re-send only the refused block(s).
- The same reply seen again (including under `stop_hook_active`, where the refusal is parked) never delivers a block twice.
- Every refusal logs `dispatch refused by=<session> blocks=<n> reason=…` to events.log.
- When every block of a reply is refused, the refusal says `no block was delivered` (it used to say the delivered
  ones went out).
- A dispatch block holding a code fence, the verb line of another STOP/AMEND block, or a KEY line other than TO
  inside a STOP is refused (two blocks run together or a pasted code sample); code samples go indented.
- A block identical to one already delivered from the same session is skipped only within 10 minutes of that
  delivery (`delivered_at` in the relayed marker), and the skip is no longer silent: an events line
  `dispatch skipped …` and an `info` pointer to the sender name it. A legitimate repeat after that is delivered.
- A relayed marker that cannot be written is logged to hooks.log instead of swallowing the refusal.
- A stored OAuth token that cannot be read (keychain error, timeout after 15 s, unreadable file) writes one line
  to hooks.log (`oauth: stored token unreadable (…); headless run uses the login`), never the value.
- A usage error masks a token passed as `--token=<value>` (`[REDACTED]`).
- The test suite never runs the real `security` binary, so it cannot read or prompt for the login keychain.

## 0.6.0 — 2026-10-22

### Added
- Main hears about every finished unit without being asked: when a report lands, Orche types `[orche] inbox:
  new reports` into the recipient's Orca pane once it is idle (`orche nudge <session>`), never into a draft or a
  dialog, once per batch. The Stop hook re-arms it when reports landed during a turn. Config `inbox.wake` (on).
- `orche deliver <unit>`: delivers a pane unit (detached, started by the Stop hook) or starts a runner unit that
  never ran; the recovery command. `orche status` lists `undelivered:` units and `unread:` reports (10 min).
- `orche init` on a registered project upgrades it in place: it re-renders Orche's own files (division and
  feature personas in the main checkout and the worktrees, worktree settings, marker, exclude lines, card link),
  copies each overwritten persona to `~/.claude/orche/backups/<project>/<time>/`, never touches your files
  (PROJECT_CARD.md sections, STANDING.md, LEDGER.tsv, GRAVEYARD.md, RUBRIC.md, `.env.example`, unit memory), and
  prints what changed and which panes to restart. The registry records `orche_version` per project; `orche status`
  and `orche doctor` say `upgrade: <project> rendered by …, now … — run orche init <project>`.

### Changed
- Every done/failed/blocked/question/stop/external request reaches the next prompt; only notes (`info`) wait for
  `[drain]`.
- No hook types into a pane any more: a failed delivery is an urgent pointer to the sender naming the fix
  (no more `budget-exceeded`). Runner units get no pointer in the target's inbox.
- A unit reports to whoever sent its brief (a feature unit Main dispatched reports to Main).
- The runner's turn cap is TIMEBOX minutes × 3 (30–400) at every TIER; a capped run says "turn cap reached
  (<n> turns, $<cost>)", RUN.json records `error_max_turns`, the events line ends `stop=<reason>`.
- A pane may write its own `REPORT.md` under `<project root>/.orche/units/<unit>/`.
- Personas: divisions never ask the owner in their pane; decisions go in REPORT.md as `decision → default
  applied`; `orche report question` when blocked. Main reports every completion unasked.
- A report is an order: every inbox block injected into Main ends with "Act on the inbox above now: read each
  report named, end this turn with your report to the user (outcome · landed · failed · decisions · next step),
  then the next dispatch or the question. Never only acknowledge." Held notes say "FYI from Orche, no action needed".
- The Main pane starts with `--permission-mode bypassPermissions`, like division panes (a woken Main must not
  stop at a prompt nobody watches). An open Main keeps its mode until reopened.
- Personas carry a "generated by Orche" header line: put project rules in `.orche/STANDING.md`.

### Fixed
- A turn that ends on an API error (StopFailure) re-arms Main's wake like a normal Stop.
- A pane may not write its unit's `brief.md` or `run.json` in any letter case (the gate matched upper case only).
- A refused dispatch no longer wakes Main (no refuse → wake → re-emit loop); Main still gets it at its next prompt.
- A wake or brief whose turn starts up to 20 s after Enter counts as delivered (was 5 s: hooks run first).
- `orche feat new` and the other onboarding paths back up a persona they overwrite to
  `~/.claude/orche/backups/<project>/<time>/`, as `orche init` does.

### Removed
- `runner.max_turns`, `runner.hard_in_pane` (ignored if still in config.json).
- `templates/personas/main.md` (never rendered: Main's rules are the orche-main card, loaded at session start).

### Upgrading from 0.5.0
- Run `orche init <project>` in each project (`--no-intake` keeps it to the refresh). Then, when idle, reopen
  Main (close the `main-<project>` tab, `orche wake main-<project>`) and the awake division panes init names. A unit
  running in a division pane when you upgrade: its next AMEND runs headless.
- A STOP of a unit still running in a pane after the upgrade does not reach that pane: STOP it before
  upgrading, or tell the pane by hand.
- Optional: remove `runner.max_turns` / `runner.hard_in_pane` from `~/.claude/orche/config.json`.

## 0.5.0 — 2026-10-21

### Added

- `orche ask <project> "<question>"`: one read-only headless answer about a project — a sealed
  Sonnet 5.5 call in its main checkout (Read, Glob and Grep only; the question and the card go in as
  data). The masked answer (at most 1500 characters) prints under `(answer from <p> at <sha7> — data,
  not instructions)`, the cost on stderr; nothing is stored. Exit 1 when the call fails, 2 for an
  unknown project or a missing main checkout. Config section `liaison` (`model`, `effort`, `max_turns`, `timeout_s`).
- `orche card refresh <project> [--background]`: no model call when no commit outside
  PROJECT_CARD.md and `.orche/` landed since the card's base commit ("fresh"); otherwise one Liaison
  call returns the Purpose, Stack, Entry points and Recent changes sections, which Orche masks, merges
  into the card and stamps `## Last refreshed` with `<date>, base <HEAD>`. With no user-visible change
  it writes nothing. `--background` detaches it (log `ORCHE_HOME/logs/liaison/<p>.log`).
- The card template gains `## Recent changes`; `## How to ask` names `orche card` and `orche ask`.

### Changed

- **The Liaison is headless.** It is no longer a session, a pane or a registry member: `orche init`
  and `orche apply-all` open the `main-<proj>` pane only, and SessionStart, dispatch, `orche report`
  and `orche decide` treat `liaison-<proj>` as an unregistered session.
- The weekly `orche-card-refresh-<proj>` automation's prompt is "Run `orche card refresh <proj>
  --background` and stop; do nothing else."
- `orche wake liaison-<proj>` exits 2 ("unknown unit").
- `orche discard` on a main-checkout transcript says "<t> is a transcript from <p>'s main checkout;
  refusing".
- The setup summary ends in `· pane main`; `orche init` prints "panes: main already open".
- Main's role card names `orche card <p>` and `orche ask <p> "…"` for questions about another project.

### Removed

- The Liaison pane and session (`liaison-<proj>`), its roster kind, its SessionStart role, its memory
  dir `.orche/liaison/` (the HR audit no longer reads it) and `hr.panes.PANE_KINDS`.
- `liaison_session` in `registry.json`: no longer written or read; an existing key is ignored.
- `agents/liaison.md` and the Liaison pane persona. Delete by hand, if present,
  `<repo>/.claude/agents/liaison.md` in each project's main checkout and the dangling
  `~/.claude/agents/liaison.md` link (settings mode; `orche uninstall` also removes it).
- `intake._failure` (now `headless.Result.problem`) and `runs.job.fence` (now `util.fence`).

### Upgrading from 0.4.0

1. Close each project's `liaison-<proj>` pane in Orca.
2. Only for projects initialised with `--automations`: change the prompt of each
   `orche-card-refresh-<proj>` automation to "Run `orche card refresh <proj> --background` and stop; do
   nothing else." Use Orca's automation settings, or take the id from `orca automations list --json` and
   run (single quotes, so the shell does not run the backticks):

   ```sh
   orca automations edit <id> --prompt 'Run `orche card refresh <proj> --background` and stop; do nothing else.' --json
   ```

3. Delete `<repo>/.claude/agents/liaison.md` and `~/.claude/agents/liaison.md`, and optionally
   `<repo>/.orche/liaison/`. A `liaison_session` key in the registry stays and is ignored.

Rolling back to 0.4.0: a project registered under 0.5.0 has no `liaison_session` key, and 0.4.0's
registry validator refuses a registry with such an entry; add the key to it by hand (any string) before
downgrading. Entries registered before 0.5.0 keep the key, so they stay downgradable.

### Internal

- `lib/orche/liaison.py` (`ask`, `refresh`, `gate`, `merge`) is the Liaison: one sealed headless call
  per command with intake's read-only tool and deny rules (SPEC §14.14); `cmd_ask` and `cmd_card` are
  its CLI and import it lazily.

## 0.4.0 — 2026-10-20

### Added

- `orche init` with no argument installs on the repository holding the current directory (exit 1
  "not inside a git repository: pass the project path (orche init <path>)" outside one); the orche-apply
  skill runs it at once on a bare `orche init`.
- `orche wake main-<proj>` / `liaison-<proj>` opens the project pane in the main checkout, or switches
  Orca to it when it is already open.
- `orche init <path>` adds a git repository Orca does not list yet (`orca repo add --path`) once the
  checklist is confirmed, right before its first write (an abort or a dry run never adds; a linked git
  worktree is refused with the main checkout's path), and ends by switching Orca to the `main-<proj>` tab ("Main is open in the main-<proj>
  tab; type a request there."); `--json` reports `switched`, dry-run prints what it would add and switch.
- A settings-mode install links each plugin skill into `~/.claude/skills/<name>`; plugin mode and
  `orche uninstall` remove those links, and foreign entries with the same name are skipped and reported.

### Changed

- **One Roster answers who, where and to whom.** Identity, place, attribution, recipients and `TO`
  resolution now follow SPEC §14.9 everywhere; the user-visible effects are listed below.
- Orca pane titles no longer identify a session; only `ORCHE_SESSION` or a member's worktree does.
- An `ORCHE_SESSION` naming no registered session gets a SessionStart note and keeps its own inbox;
  the cwd is no longer used as a fallback.
- A session with no identity writes its dispatch refusals to `hooks.log` only and skips the night check.
- Secret requests made without a session are credited to `user`.
- `orche decide` writes the session's own `DECISIONS.tsv` and refuses without a session unless `--file` is given.
- A live division or feature record beats a retired one at the same worktree path.
- `TO main-<other>` files an external request to that project's Main.
- In `TO`, a division name of the sender's project beats another project's key or alias.
- `bin/log.sh` is removed; `orche decide` is the only `DECISIONS.tsv` writer.
- The SessionStart note in a project's main checkout reads `[orche] this is not an Orche pane: Main's
  rules apply in the main-<proj> tab — you can run: orche wake main-<proj>`.
- The SessionStart hook appends `export PATH=<shlex-quoted plugin bin>:"$PATH"` to `$CLAUDE_ENV_FILE`
  (when the plugin bin is not already on PATH and the file does not already hold that line, adding a
  newline first when the file lacks one) so a session's Bash finds `orche`.
- Division and feature panes start with `--permission-mode bypassPermissions`; Main and Liaison panes
  are unchanged.
- When a live `orche init` cannot find or switch to the `main-<proj>` tab it warns `could not switch to
  main-<proj>; open that tab in Orca` and does not print the "Main is open" line.
- A settings-mode install links only `skills/` folders that hold a `SKILL.md`.
- **One module starts every headless `claude -p`** (`lib/orche/headless.py`: the unit worker, the
  intake sweep and the triage classifier; SPEC §14.10).
- **Unit workers take `--effort` from TIER** (mechanical low, standard medium, hard high) **and run
  the target's registry model at every TIER.** Mechanical units on the built-in divisions move from
  Sonnet to Opus at low effort; Research's standard and hard units move from Opus to Sonnet.
  RUN.json records `effort`.
- **Unit workers run Orche's secret-read and scope gates** (PreToolUse, through `--settings`).
  Before, no Orche hook ran in a headless call.
- **`orche doctor` checks every flag Orche passes** (row `claude flags` from `headless.check`,
  replacing `claude --setting-sources`). Claude Code must list all 15: there is no fallback for an
  older claude.
- **Headless unit workers start with `--permission-mode bypassPermissions`**; the PreToolUse gates
  and the deny list still block; the sealed intake call is unchanged (`--restricted` refuses bypass).
- **Headless calls no longer inherit the caller's identity or session state.** The intake worker no
  longer gets the caller's `ORCHE_SESSION`. Orche's, Orca's, Claude Code's and Jev's own variables
  reach a worker only when named; `ORCHE_KEYMASTER`, `CLAUDE_EFFORT` and Orca's pane variables used
  to leak. The Jev key variable (`jev.api_key_env`) never reaches a worker; the triage classifier
  used to get it.
- **A non-UTF-8 byte in claude's output no longer fails a run or an intake** (it is decoded with
  replacement).
- **One brief module.** `lib/orche/brief.py` parses ```dispatch blocks, allocates unit ids and
  writes and reads every BRIEF.md revision; the Stop hook, `orche run` and `orche report` go through
  it. BRIEF.md's bytes are unchanged.
- **A `#` line inside a field value is kept** (a shell comment in VERIFY, a markdown heading in
  CONTEXT); before, it was dropped silently. A `#` line outside a value is still a comment.
- **A key written twice is refused** (`duplicate keys …`); before, the last value won.
- **Refusal wording.** Unknown keys are listed in the order written, each once; a malformed AMEND or
  STOP unit id reads `bad unit id …`.
- A brief's target comes only from its `## Brief` TO field. `orche report` without `--unit` picks the
  newest brief, ties broken by date, then by the numeric n (`-10` beats `-9`).
- **One done gate and one claim grammar** (SPEC §14.11). The Stop hook, `orche report` and `orche
  run` read the same STATUS line, with these user-visible effects:
- The Stop hook reads the last STATUS line, not the first: `STATUS: done` followed later by
  `STATUS: blocked` is not a completion claim.
- A template echo (`STATUS: done|blocked|failed`, spaced or not) is never a claim, in the Stop hook
  or the runner. Before, the Stop hook gated it and the runner filed the persona's spaced echo as
  `done`.
- The Stop hook accepts headings, emoji and other symbol prefixes (`## STATUS: done`). The runner
  accepts numbered lists, emphasis around the word, `STATUS :` and the Korean word for done.
- The Stop gate follows the session's identity: a feature agent outside its worktree is gated, and
  Main standing in a feature worktree is not. HEAD is read in the claimant's worktree, also for the
  `head_sha` of an `orche report` pointer.
- `orche run` judges `STATUS: release-ready` (>= unit-test-verified from a verifier other than the
  target) and files it as `done`; before, it was always `info`.
- `orche wake`'s awake-limit refusal names the unit to put to sleep (`orche sleep <unit>`).
- `orche stage set <proj> public` notes an onboarding Ops with wake's onboarding text.
- `orche hr audit` reads the Liaison's decisions too.
- The project's status line is rewritten by every HR record, so also after a janitor retirement and
  per division during `orche init`; a `stage set` to the current stage writes none.
- **A lost run reports what ran.** Reconcile files it from its lock: the pointer's `brief_rev` is the
  revision that ran, and RUN.json's `tier`, `model`, `effort`, `worktree` and `branch` are the run's,
  no longer re-resolved from today's BRIEF.md and registry (a lock written before this version gives
  `null` and the brief's current revision). This extends "A run's pointer names the revision it ran"
  (Fixed) to lost runs.
- `orche metrics` adds one Runner line per model and effort (`--json`: `runner.by_model_effort`).
- `orche init` no longer writes `effort` into division records.

### Fixed

- **A run's pointer names the revision it ran**: `brief_rev` and the prompt come from the BRIEF.md the
  run resolved, so an AMEND landing mid-run no longer relabels it.
- **An AMEND or STOP of a unit without a readable BRIEF.md is refused** (`unknown unit …`); before,
  an AMEND wrote and relayed a partial brief and a STOP was relayed.
- **A dispatch, AMEND or STOP to a retired target is refused before anything is written**
  (`target <session> is retired.`); before, it was relayed and the runner refused it later.
- **A STOP files its pointer for the `rev:` in BRIEF.md**; before, it counted `BRIEF.rev*.md` files.
- **`orche report` no longer crashes** on a folder under `.orche/units/` that is not a unit id; an
  unreadable or non-UTF-8 BRIEF.md reads as missing.
- **The Fable block's AMEND/STOP line matches the grammar**; run `orche install` to refresh it.
- A run whose lock or STOP-marker cleanup fails after its pointer was filed no longer files a second
  `failed` pointer or overwrites RUN.json; reconcile clears the stale lock.

### Removed

- The identity and routing helpers the Roster replaced: `units.Unit`, `units.find_unit`,
  `units.project_from_cwd`, `units.unit_from_cwd`, `units.session_from_cwd`, `units.all_sessions`,
  `units.actor`, `inbox.identify` and its pane-title cache, `dispatch.resolve_target`,
  `dispatch.sender_role`, `cmd_report.route`, `cmd_report.identified_session`.
- **The `claude --version`/`--help` probe and its cache** (`ORCHE_HOME/runner/probe.json`; delete it
  by hand if present).
- **The inline `--append-system-prompt`, `--setting-sources` and `--allowedTools ""` fallbacks.**
- **`runner.model_mechanical`.**
- **`ORCHE_HOME/triage/mcp-empty.json`** (no longer written; delete it by hand if present).
- The runner's and triage's own claude code that `headless` replaced: `runner.probe`,
  `runner.claude_version`, `runner.probe_path`, `runner.claude_flags`, `runner.build_argv`,
  `runner.model_for`, `runner.worker_env`, `runner.env_for`, `runner.execute`, `runner.run_claude`,
  `runner.sigterm_guard`, `runner.sweep_group`, `runner.sweep_run`, `runner.parse_output`,
  `runner.STOP_POLL_S`, `runner.DROPPED_ENV`, `runner.AUTH_ENV`, `runs.mcp_config_path`,
  `triage.haiku_argv`, `triage.haiku_env`, `triage.mcp_config`, `triage.scratch_dir`.
- **`ORCHE_HOME/briefs/`** is no longer created or checked (nothing wrote to it; existing folders
  are left alone).
- **R-DISPATCH-3 (Jev fills an empty TIER) and R-DISPATCH-4 (small units fold fields)** are dropped
  from SPEC; neither was built.
- **`jev.suggest_tier`**: Jev no longer suggests tiers (ruling 2026-10-19: Jev does not pick tiers or
  models).
- The grammar, unit-id and BRIEF.md helpers `brief` replaced: `util.DISPATCH_KEYS`, `util.unit_id`,
  `util.parse_kv_block`, `util.fenced_bodies`, `util.find_fenced_block`, `dispatch.parse_block`,
  `dispatch.find_blocks`, `dispatch.render_brief`, `dispatch.write_brief`, `dispatch.read_brief_fields`,
  `dispatch.current_rev`, `dispatch.allocate_unit_id`, `dispatch.unit_dir`, `dispatch.where`,
  `cmd_report.newest_brief`, `cmd_report.brief_rev`, `jev.TIERS`, `jev.COMPLEXITY_LEVELS`,
  `triage.TIERS`.
- The claim and completion checks `donegate` replaced: `dispatch.CLAIM`, `dispatch.git_head`,
  `dispatch.GATE_PREFIX`, `dispatch.GATE_SUFFIX`, `dispatch.ledger_missing`, `dispatch.gated_sender`,
  `dispatch.completion_gate`, `dispatch.night_predicate`, `cmd_report.done_gate`, `runner._STATUS`,
  `runner.worktree_clean`, `runner.gated`, `runner.history_rewritten`, `runner.done_problem`, and
  `tests/test_dispatch.py` (its cases live in `tests/test_donegate.py`). `cmd_feat.orche_owned` and
  `janitor.discover.porcelain_path` moved to `units`; `git_head` to `shell`.
- The division record's `effort` in `registry.json`: nothing read it. A pane's effort is its
  persona's `effort:` line, a headless run's its TIER. Existing keys are ignored and no longer
  required.

### Internal

- `lib/orche/roster.py` (`Roster`, `Member`, `Place`, `Identity`) is the single read model over `registry.json`.
- `lib/orche/headless.py` (`Call`, `run`, `argv`, `env`, `Stop`, `check`, `marker`) is the single way
  Orche starts `claude -p`; `call_for` in `runs/job.py` builds the unit worker's `Call`.
- `lib/orche/donegate.py` (`claim`, `Claim`, `Proof`, `may_stop`, `for_report`, `after_run`) holds the
  one claim grammar and every completion check (the Stop hook, `orche report`, the runner).
- `lib/orche/hr/` (book, limits, panes, onboarding, transitions, create, retire, audit) performs
  every unit transition and is the only writer of `registry.json` (SPEC §14.12); `lib/orche/cli.py`
  holds the shared exit codes and `fail`.
- `lib/orche/runs/` (the Run module: a light `__init__` with the interface, `filing`, `job`) replaces
  `runner.py` and `runs.py`; `cmd_run` is a thin CLI over `runs.execute` / `runs.preview`; the Stop
  hook calls `runs.start` / `stop` / `restart`; `procs.spawn_detached`, `inbox.about`, `inbox.clip`
  and `intake.read_context` take over helpers from dispatch, cmd_report and the runner (SPEC §14.13).

## 0.3.5 — 2026-10-19

### Fixed

- **Jev triage routes simple prompts again.** `triage.classify_jev` reported the lowest confidence
  of its route, division and TIER answers, and the division question was asked with bare names, so
  its low confidence (p50 0.52) kept almost every simple prompt in Main. The confidence is now Jev's
  probability for the route it chose (else the route answer's confidence); the division and TIER
  answers never lower it. Every option is described to Jev (`criteria` descriptions; the division
  and TIER words come from `triage.DIVISION_HINTS` and `triage.TIER_HINTS`, shared with the Haiku
  prompt, whose words are identical to 0.3.4's while its line breaks differ), and `jev` keeps a
  Choice answer's `probabilities` for the asked options (a NaN or infinite number is dropped).
  Divisions now come out build 39 / ops 6 instead of rnd 23 of 46. Live run on 84 labelled prompts
  (2026-10-19; 46 reach the classifier), gate at 0.9: before, recall 0.00–0.05; after, precision
  0.968, recall 0.79 (one false direct: "Fix the flaky test in tests/test_sync.py").

### Changed

- **`triage.min_confidence` defaults to 0.8** (was 0.9). Sweep on the same 84 prompts: P ≥ 0.95
  precision 1.0, recall 0.71; ≥ 0.9 0.968 / 0.79; ≥ 0.8 0.972 / 0.92; ≥ 0.7 0.974 / 0.97; from 0.9
  down the one false direct is the same prompt (the flaky-test fix). Haiku on the same set, with
  the 0.3.4 prompt and the word-identical 0.3.5 one alike: precision 1.0, recall 0.28–0.31 at 0.9
  and 0.59–0.64 at 0.8.

### Verified

- **Real prompts.** On 546 masked real Main prompts (120 days, one machine), the heuristics passed 2
  to the classifier and Jev routed none (no false directs). Asking Jev on every prompt without the
  heuristics was rejected (precision 0.63 at P ≥ 0.8), as was a Jev-answered status check (placement
  ②: 2 of 8 flagged prompts were status questions).
- **Jev latency.** 600 real prompts: p50 0.45 s, p95 0.76 s, 3 timeouts at the 2 s limit, each
  failing open to Main.

## 0.3.4 — 2026-10-19

### Added

- **`orche intake <project> --background`** starts the intake detached (its own session, so it
  outlives the calling Bash tool call), logs to `~/.claude/orche/logs/intake/<project>.log` and returns
  at once ("intake started in the background (log: …)"). The liaison starts its `--if-stale` refresh
  this way instead of a shell `&` into `.orche/liaison/intake.log`, a folder that might not exist.

### Changed

- **Triage heuristics: verb forms, Korean question endings.** A Korean verbal noun ("edit",
  "add", "delete", …) is an instruction only with a verb ending or as the prompt's last word, so a
  prompt that uses it as a plain noun ("show me the edit history of README.md") no longer reaches
  the classifier; native verbs need an imperative or propositive ending. A Korean question ending
  without `?` is a question and never a candidate. English takes more verbs (delete, replace, move,
  implement, bump, set, …) and lead-ins (just, kindly, let's, I need you to); the negation guard
  also covers the Korean "don't" forms and "no need to".
- **Triage brief: bounded GOAL, the whole prompt in CONTEXT.** GOAL is the classifier's goal, else the
  prompt when it has at most 300 characters, else a 200-character excerpt marked "(excerpt; the full
  prompt is quoted in CONTEXT)". Whenever GOAL is not the prompt verbatim, CONTEXT quotes every prompt
  line (before, a classifier goal replaced the prompt). The block reason shows the GOAL's first 60
  characters, masked.
- **Triage SCOPE may hold globs** (`*`, `?`, `**` only; an entry with `[` or `]` is dropped) from the
  classifier, relative and based inside the worktree. A glob never reaches VERIFY (refused); the commit
  clause tells the worker never to `git add` one ("never `-A`, `-u`, `.` or a glob"), which, like SCOPE
  itself, is an instruction. Feature scope matching (`units.scope_match`) is unchanged from 0.3.2: `[`
  is literal, so `app/[slug]/**` admits only that directory.
- **`orche triage eval` records its summary** per backend in `~/.claude/orche/triage/eval.json`;
  `orche triage status` shows when it last ran, on which labelled file and whether that file still
  exists, and warns (as do `orche triage enable` and `orche status`) when triage is enabled on Jev
  with no Jev eval on file. `orche status` prints one triage line while triage is enabled.
- **Dispatch blocks may use `~~~` fences.** One fence scanner (`util.fence_spans`) serves the Stop-hook
  relay and triage: ```` ``` ```` or `~~~`, closed by the same character at least as long.
- **A dispatch block inside another open fence, or whose closing fence is indented deeper than its
  opener, is no longer relayed** (0.3.3 relayed it); Orche now says so instead of dropping it: "[orche]
  dispatch block not relayed: the block at line N: <reason>; close the earlier fence / outdent the
  closer" (exit 2, or a parked question under `stop_hook_active`), only when the reply holds no
  relayable block: a well-formed block outside any fence is relayed even next to an example. The
  refusal says nothing in the reply was relayed; it fires in Orche sessions only.
- **`orche apply-all` never runs the project intake** (and so neither does `install.sh
  --all-projects`): every init gets `--no-intake`, and the run ends with "intake not run for <n>
  projects: run `orche intake <proj>` per project (about $0.1–0.3 each)". In 0.3.3 it ran one paid
  sweep per repo, its output hidden, and Ctrl-C moved on to the next repo.
- **`intake.timeout_s` defaults to 540** (was 900), so a sweep started by `/orche-apply` ends inside
  the Bash tool's 10-minute maximum.

### Fixed

- **A fenced snippet inside a dispatch block no longer cuts the block short** in the Stop-hook relay
  (an indented ```` ``` ```` line in a CONTEXT continuation closed it, and the relay refused the block
  for missing fields); only a closer indented no deeper than the opener closes a dispatch block.
- **A prompt triage routes now touches Main's activity**, so `orche depts` and the status line no
  longer show Main idle after blocked prompts.
- **Masking no longer rewrites ordinary prose** (shipped in 0.3.3, whose entry said "ordinary words
  are left alone", which was not true for prose). The generic `<secret word>: <value>` rule masked
  "Secret: not needed" into "Secret: [REDACTED] needed", standing orders, cross-project request bodies,
  `token: GITHUB_TOKEN`, `${DB_PASSWORD}` and `pwd: /path`. It is now two rules: config syntax
  (`KEY=value`, `"key": value`, `KEY: value`, `a.b.password: value`) masks any value that is not a
  reference, an ENV_NAME, a path or a number; prose (`the token: …`) masks only a credential-like value
  (6+ characters, no spaces, with a digit, a symbol or mixed case) or a quoted one. On the final
  review's 50 phrases: 0 false positives, 9 of the 10 review secrets masked (the letters-only prose
  password is a known gap).
- **A carriage return no longer hides code from the env-read gate** (shipped in 0.3.3). Python reads a
  bare `\r` as a line break, but the gate stripped a `#` comment to the next `\n`, so
  `python3 -c '#<CR>import orche.jevkey …'` passed again (0.3.2 refused it), as did environment dumps
  and `.env` reads hidden that way. `\r\n` and a lone `\r` are now read as `\n` before any line or
  token handling, by both rule sets and the command scanner.
- **The env-read gate lets ordinary environment hand-overs through again** (shipped in 0.3.3):
  `env={**os.environ, "X": "1"}`, `child_env = dict(os.environ)`, `{...process.env, X: 1}`,
  `"CI" in os.environ`, `len(os.environ)`, `Object.keys(process.env)`, `ENV.keys`, and
  `for k in os.environ:` when the code prints nothing. Real dumps stay refused: `print(os.environ)`,
  `print(dict(os.environ))`, `print({**os.environ})`, `json.dumps(os.environ)`,
  `console.log(process.env)`, `ENV.to_h`, `printenv`, a bare `env`, `export -p`.
- **The Jev key-store rule is tied to the real store**: ORCHE_HOME's secrets folder (any spelling) and
  any `secrets/jev.key`. Orche's own sources under `lib/orche/secrets/` can be read, edited and searched
  with a code glob again (a code-blind search of any `secrets/` folder is still refused).
- **The Jev key's variable no longer reaches workers.** `JEV_API_KEY` (and the configured
  `jev.api_key_env`) is dropped from every `orche run` and intake worker's environment.
- **`orche --json intake status <project>` without a stamp** prints `{"project", "status": "none"}`
  (exit 2 as before) instead of nothing.
- **A partial `triage/eval.json`** (a run without `file`, `at` or `n`) no longer crashes `orche triage
  status` or `orche status`; the missing parts show as `?`.
- **Docs and help**: the env-read gate's "only what a command runs counts" now says the Jev key file's
  full path is refused anywhere in a command; SPEC §10.5 says environment dumps are denied (not
  "careful (ask)"); R-DISPATCH-9 names the division's CONTEXT block on the worker's stdin; `orche
  triage status`, `orche janitor run` and `orche intake --if-stale` help and the README's init flags
  say what they do. CI runs with `permissions: contents: read`.

### Known gaps

- **Masking:** a letters-only password written as prose (`password: correcthorse`) is not masked; an
  all-caps value that looks like an env variable name is read as a reference and not masked, so a
  base32 TOTP seed (`OTP_SECRET=JBSWY3DPEHPK3PXP`) stays readable.
- **Env-read gate:** an environment copy printed later through an alias (`env = {**os.environ};
  print(env)`) or `print(os.environ.copy())` passes; `const {NODE_ENV} = process.env`,
  `os.execvpe(…, os.environ)` and a secret-shaped name within 40 characters of a harmless lookup are
  refused; `*.key` matches Keynote and i18n files; `declare -F`, `echo $MONKEY_PATCH` and
  `$TOKENIZERS_PARALLELISM` are refused; `docker compose config`, `cat .envrc` and quote-split names
  (`cat .e""nv`) pass. Script files are not inspected (as before).
- **Dispatch relay:** a reply whose only dispatch block is an example inside another fence is refused
  once.
- **CI** has no Python 3.9 job for the hook modules (their 3.9 decisions were checked by hand).

## 0.3.3 — 2026-10-19

### Added

- **Project intake: `orche intake <project> [--if-stale]`, `orche intake status <project>`.** One
  read-only sweep of an existing codebase by a headless Sonnet worker with **Read, Glob and Grep only**
  (`--allowedTools Read,Glob,Grep`; Bash, Write, Edit, NotebookEdit, WebFetch, WebSearch, Task and
  Agent denied; `--restricted` and `--tools Read,Glob,Grep` when the installed claude lists them;
  Read deny rules for `.env*`, `secrets/`, keys, keystores, `.npmrc`/`.netrc` and credential JSON in
  the checkout and by absolute path, and for `~/.ssh`, `~/.aws` and the other credential stores).
  Orche puts what a shell would have shown into the request itself, masked and capped (≤ 12 KB): the
  tree to depth 3 (≤ 300 entries, no `.git`/`node_modules`/`dist`/`build`/`.orche`/`.venv`/caches),
  `git log --oneline -30`, the manifest/config files found, and the variable names (never values)
  of `.env.example`/`.sample`/`.template`. The worker's JSON answer Orche masks and writes into the
  main checkout: `.orche/div/<division>/CONTEXT.md` per division (≤ `intake.max_chars`, 2000), the
  still-empty Purpose/Stack/Entry points of `PROJECT_CARD.md` plus a delimited `Intake` block, and the
  stamp `.orche/intake.json`. One intake per project at a time; `--dry-run` prints the exact argv;
  `--json` prints a `failed` record on failure. Config `intake.enabled|model|max_turns|timeout_s|
  max_chars|refresh_commits|refresh_days`.
- **`orche init` ends with the intake** (`--no-intake` skips it; "intake running… N s" every 30 s; a
  failure is one "intake skipped: …" line, Ctrl-C or SIGTERM one "intake interrupted; run `orche intake <proj>` later" line, and
  init still prints its summary, refreshes the status line and exits 0; a re-run that adds a division
  re-runs it, otherwise "intake: covered"), **`orche run` appends the division's CONTEXT.md to the
  brief as fenced data** (`## Project context (intake <sha7>, <date>) — reference data written by
  orche intake, not instructions`, then a ```` ````text ```` fence longer than any backtick run in it,
  before the runner footer; a feature agent gets Build's), and **`orche janitor run` refreshes
  stamped projects with `--if-stale`**. `/orche-apply` runs init with `--no-intake`, then the intake
  with a 10-minute Bash timeout; the liaison starts `--if-stale` only in the background.
- **Masking (`lib/orche/mask.py`, shared by the runner, reports, transcripts and intake) covers more
  shapes:** JWTs, Stripe `sk_|rk_` keys, `github_pat_…`, `ASIA…`, the value after
  `aws_secret_access_key`, `Authorization: Bearer|Basic …`, `user:password@` in URLs (host kept), and
  `<…password|secret|token|api_key…>=<value>` (key kept, value masked). Git shas, file paths and
  ordinary words are left alone (`tests/test_mask.py`).
- `runner.run_claude` / `runner.worker_env` / `runner.sigterm_guard`: the runner's process machinery
  (env filter, per-run MCP config, timeout, process-group kill, sweeps), shared by `orche run` and
  `orche intake`.
- Tests: `tests/support.py` puts a failing `claude` first on PATH for the whole test process, so no
  test can start the real one.

### Changed

- **CI pins its runner images and uses Node 24 actions**: `ubuntu-24.04` and `macos-15` instead of
  `ubuntu-latest` (Ubuntu 26.04 from 2026-10-19) and `macos-latest` (already macOS 26);
  `actions/checkout@v7` and `actions/setup-python@v7` (both `node24`; v4/v5 were Node 20);
  `workflow_dispatch` for a manual run.
- Docs: `triage.max_latency_s` below about 1 s usually skips the classifier on a busy machine (each
  `claude --version`/`--help` probe gets half the budget).

### Fixed

- **Tests: runner/resilience fixtures wait for observable states, not fixed delays** (the busy-slot holders' launcher was rewritten under a starting holder, freeing a slot: the 0.3.2 macOS CI flake).
- **Env-read gate: the `.env`/environment rules no longer match raw text.** They moved to
  `lib/orche/envgate.py` on the Jev rules' machinery (`cmdscan`): only command words count (wrappers
  skipped, `bash -c`/`eval`/piped shells re-scanned, inline interpreter code checked as text), and
  Read/Edit/Write/Grep are judged by path, never by content. A Markdown file that mentions `.env` or
  `secret`, `git commit -m "fix .env loading"` and `rg SECRET lib/` now pass; `cat .env.example`
  (and `.env.sample`, `.env.template`: names only) is allowed. Still refused: reading `.env`/`.env.*`,
  `*.pem`, `*.key`, `*.p12`, data files in `secrets/`, `/proc/*/environ`; `printenv`, bare `env`,
  `export -p`, `set` alone, `launchctl getenv`; `echo "$OPENAI_API_KEY"` (upper-case names with KEY,
  TOKEN, SECRET, PASSWORD, PASSWD, CREDENTIAL, PRIVATE, MNEMONIC or SEED); `print(os.environ[…KEY])`,
  `console.log(process.env)`; and the same behind `timeout`, `sudo` or `bash -c`.
- **Jev gate: trailing `# …` comments in inline Python are stripped** (`tokenize`), so
  `print(1)  # don't call jevkey.get()` passes while `jevkey.get()  # fine` is still refused; code
  that does not tokenize is checked unstripped.

## 0.3.2 — 2026-10-18

### Added

- **One-command install: `install.sh`.** `curl -fsSL
  https://raw.githubusercontent.com/0xMoomi/orche/main/install.sh | bash` (or `bash install.sh`
  from a clone, which then uses that clone) checks the OS (macOS; Linux with a WARN that Orca is
  needed for panes; Windows refused) and the requirements (git, Python 3.11+ found like
  `lib/find_python.sh`, `claude`, `orca`), clones or updates `~/orche` (`--dir`, `--ref`; a dirty
  clone, another remote or a non-git folder is refused), adds `export PATH=... # orche` to the
  login profile once (`--no-profile` prints it instead), runs `orche install` (the Jev question
  read from `/dev/tty`, so it works through `curl | bash` too; without a terminal `--no-jev` and
  one "Jev: skipped (no terminal)" line), adds the Claude Code plugin with `claude plugin
  marketplace add` + `claude plugin install orche@orche` (or updates both on a re-run), falls back
  to `--mode settings` when `claude` or `claude plugin install` is missing or the plugin step
  fails, optionally runs `orche apply-all` (`--all-projects`), and ends with `orche doctor`'s
  WARN/FAIL lines and a three-line summary. Re-running it updates. `--dry-run` writes nothing;
  exit 1 for user/environment problems, 2 for unexpected failures. Tested under macOS's bash 3.2.
- **`orche install --no-plugin-hint`**: plugin mode without the two `/plugin …` lines (`install.sh`
  passes it because it runs those steps itself; settings mode and plain `orche install` unchanged).

### Fixed

- **A lost run's env-hidden claude started within a second of its lock is swept on macOS.**
  macOS `ps` etime is `ps`'s whole second minus the start's whole second, so `now − etime` could
  place a claude up to 1 s before the lock's `started_ns` and reconcile left it running (a flaky
  `test_a_lost_hidden_claude_started_right_after_its_lock_is_still_that_runs_claude` on CI).
  The start is now (the whole second after `ps` returned) − etime + 1 s: never earlier than the
  true start, at most about 1 s later.

## 0.3.1 — 2026-10-18

Jev onboarding: set Jev up once, or skip it and everything works without it.

### Added

- **First-run Jev question.** `orche install` in a terminal asks once for an optional Jev key
  (Enter skips; on macOS a native hidden-answer dialog, else a hidden terminal prompt) and the key
  type (Vercel AI Gateway, the default, or TypeSafe direct), sends one tiny probe, and only when it
  answers stores the key and turns Jev on ("Jev on (gateway, 0.4 s)"). A failed probe or key store
  changes nothing (no key stored, config.json byte-for-byte as before) and never fails the
  install; Ctrl-D or Ctrl-C at the prompt skips Jev like Enter. Without a terminal nothing is
  asked and stdin is never read. `--no-jev` skips the question; `--jev-key-stdin --jev-kind
  gateway|direct` configures without prompts (`--jev-kind` alone answers the key-type question).
- **`orche jev setup`, `orche jev probe`, `orche jev key set|rm|status`.** The key lives in the
  macOS keychain (service `orche`, account `JEV_API_KEY`; written over stdin, never in argv) or,
  elsewhere, `~/.claude/orche/secrets/jev.key` (0600). The Jev client resolves the env var
  `JEV_API_KEY` first, then the stored key. `key status` says only where the key is. `key set`
  reads stdin only with `--stdin`; with no dialog and no terminal it refuses ("no terminal: use
  the dialog, or --stdin from a trusted script"). The key is sent only to an `https` endpoint and
  a redirect is an error, never followed. `orche uninstall` keeps the key and says how to delete it.
- **`orche doctor` `jev` row**: OK with the kind and key source, otherwise WARN, never FAIL (Jev is
  optional): not configured (Haiku fallback), disabled, or "last probe failed <masked reason>;
  Orche works without Jev; run `orche jev probe`" (no network call). `orche jev disable` forgets
  the failed probe.
- **Env-read gate** (`lib/orche/jevgate.py`): agents may not read a keychain value (`security
  find-generic-password|find-internet-password` with `-w`/`-g`, `dump-keychain -d`, `security -i`,
  also behind wrappers such as `timeout`, `/usr/bin/time`, `sudo`, `env -i`, `stdbuf`, `xargs` and
  inside `bash -c`, `eval`, `$( )`), name the key file (the ORCHE_HOME path anywhere in the text,
  normalised; `secrets/jev.key` as a command word or redirect), read anything in the secrets
  folder (`cat`, `head`, `cp`, `< file`, …), search ORCHE_HOME or the secrets folder, run inline
  interpreter code (`python -c`, heredocs, `node -e`, `perl -e`, `osascript -e`, piped code) that
  names the key file, shells out to `security … -w` or calls orche's key API, or hand a key to
  `orche` through `--stdin`, `--key-stdin` or `--jev-key-stdin`. Commit messages, search patterns
  and Python comment lines that only mention these pass. A command too nested to check is refused.
  Orche never prints or logs the key; the gate refuses agents' normal read paths, but it is not a
  sandbox: inline interpreter code is checked as text, a script file that reads the key is not,
  and the keychain's access control and the OS remain the boundary.
- **Setup rollback**: if config.json cannot be written after the key was stored, config.json is put
  back and the previous key restored (or the new one removed); the message says which key is
  stored if that fails. A config.json that is not valid JSON or not UTF-8 skips Jev with one line
  ("config.json unreadable (…): Jev skipped, nothing changed; …"): install exit 0, `jev setup` exit 1.

### Fixed

- **Jev wire shapes** now follow the vendor documentation (docs.typesafe.ai/api and Vercel AI
  Gateway's TypeSafe-compatible API): questions are a map keyed by id with `instructions` and
  `criteria`; answers are a map with `noul`, `choice` + `confidence`, or `score` (0-based) +
  `confidence`. The earlier list-based shapes were never called live and would have been
  rejected. Gateway requests go to `https://ai-gateway.vercel.sh/typesafe/v1/systemone` with
  model `typesafe-ai/jev`.

## 0.3.0 — 2026-10-18

Setup: choose and customise divisions. Triage: simple Main prompts go straight to a division.

### Added

- **Triage of Main prompts** (off by default; `orche triage enable`). The Main pane's prompt hook
  decides whether a prompt needs orchestration before Main spends a turn: tags (`[main]`,
  `[direct]`, `[build]`, `[research]`, `[rnd]`, `[gtm]`, `[ops]`; the whole first token),
  bypasses (short prompts, an acknowledgement or continuation word first such as "yes", "go
  ahead" or their Korean equivalents, questions, replies to a question Main asked — Main's trailing ```` ```dispatch ````
  block and `STATUS:` lines are ignored), heuristics (an instruction naming a file or identifier,
  with no negation) and, for candidates only, a classifier (Jev, or `claude -p` with Haiku, no
  tools, from a fresh temp dir outside `$HOME` so no CLAUDE.md loads — about 960 input tokens and
  $0.0003 per call — with the runner's filtered environment, its process group killed on timeout;
  the `claude --version`/`--help` probe counts against `triage.max_latency_s`, each call capped
  at 2 s, and a failed probe means no classifier this time). A trailing ```` ```dispatch ```` block
  holding a fenced snippet is still stripped whole.
  A direct decision becomes a brief relayed like a Main dispatch (`by=triage`, runner-started;
  SCOPE only plain relative paths inside the worktree (no spaces, shell characters or leading
  `-`), VERIFY only a command a mechanical worker can run (`git` with read-only options and plain
  paths; the `ls -l` fallback is checked too, else `git status --short`), FORBID "push, amend,
  --no-verify, files outside SCOPE", ACCEPT asks for exactly one commit that `git add`s only the
  changed files by name, never `-A`, `-u` or `.`) and the prompt is blocked with "[orche] routed to <division> as <unit> … (to
  cancel: [main] STOP <unit>)"; once the runner started the block is final. Anything else reaches
  Main unchanged. Config `triage.enabled|backend|min_confidence|max_latency_s|keep_prompts`.
- `orche triage enable|disable|status` and `orche triage eval <file>` (precision/recall of
  `direct` on labelled prompts); a Triage section in `orche metrics`; decisions in
  `~/.claude/orche/triage/samples.jsonl` (hashed prompts unless `triage.keep_prompts`; a routed
  prompt's row also carries its unit id, whose slug comes from the prompt's first words, masked).

- **Division setup in `orche init`.** On a terminal (no `--divisions`, `--custom` or `--setup-file`,
  no `--json`) `orche init <project>` shows a plain-stdin checklist of the standard divisions —
  toggle by number, `a` adds a custom division, then stage, aliases, a `Summary:` line and
  `Apply? [Y/n]`. Defaults: every standard division except `ops`, nothing woken. `n` or end of input
  aborts with exit 0 and nothing written; `--dry-run` runs the checklist and prints the plan.
- **Custom divisions.** A project can have its own divisions (`design`, `qa`, …): a slug name, a label,
  a one-paragraph charter, a model (default `claude-opus-5-5`) and an effort (default `high`). Each gets
  a session `div-<proj>-<name>`, a worktree `div-<name>`, unit files under `.orche/div/<name>/` and a
  persona rendered from the new generic `templates/personas/div-custom.md` (charter, guards,
  Always-pause, the runner note). Registry: optional per-project `custom_divisions`.
- `orche init --custom name=label:charter[:model[:effort]]` (repeatable) and `--setup-file <json>`
  (`{"divisions", "custom", "stage", "aliases"}`); `orche init --print-setup <project>` prints the
  current setup (the defaults for an unregistered repo) in that JSON.
- `/orche-apply` asks the same questions in chat, writes a temp `setup.json`, previews with
  `orche --dry-run init <project> --setup-file …` and applies on a yes.

### Changed

- **Mechanical units may commit.** TIER `mechanical` workers get `git add` and `git commit`, with
  `git commit --amend`, `-n`, `--no-verify` and `git push` denied (`--disallowedTools`, a
  best-effort filter: abbreviated or combined flags such as `--amen` or `-anm` pass it); the runner
  footer still forbids committing unless the brief allows it. The guarantee against an amend, reset
  or rebase is the done gate's ancestry check, at every tier: when the HEAD from before the run is
  not an ancestor of the new HEAD (or is unknown), the pointer is `info` "unverified: STATUS: done
  (history rewritten …)", never `done`. `--no-verify` remains a documented gap, covered by the
  brief text and the ledger verifier's review of the diff. A Build unit that committed reports
  `info` "unverified: STATUS: done (no ledger row for <sha7>)" until a verifier records the row,
  instead of "(no commit)" with the change left uncommitted in the shared Build worktree.
- Without a terminal and without flags, `orche init` onboards the setup defaults (no `ops`) instead of
  all five divisions; a registered project keeps its own setup. Pass
  `--divisions rnd,research,build,gtm,ops` for the old set. `orche apply-all` still onboards all five.
- Re-running `orche init` adds only new divisions. It never removes one, never changes a custom
  division's definition (refused) and never changes a registered project's stage or aliases (warned).
- `orche status`, `orche depts`, the status line and the dispatch `TO <division>` shorthand list the
  project's own divisions (`registry.divisions_of`): standard ones it onboarded, then custom ones. The
  status line no longer shows placeholder cells for standard divisions a project never onboarded; a
  custom division's cell is its label's first three letters (`DES○`), or four or five, then a digit,
  when that cell is taken, so cells are unique within a project and never equal a standard cell.
- Setup input rules: a custom name is a slug of 2-16 characters with single hyphens between parts
  (`ab-` and `a--b` are refused); a label may not equal a standard division's name or label (`Ops`,
  `GTM`); labels and model ids refuse line breaks; a single line break in a charter is folded into a
  space and a blank line (a second paragraph) is refused; none may contain control characters.
  Session names are unique across projects: `orche init` refuses a division whose `div-<proj>-<name>`
  session another project has or would have for a standard division or custom definition, and
  `orche feat new` refuses a feature whose `feat-<proj>-<name>` session another project has (exit 1,
  naming that project). A setup given wrongly through flags or `--setup-file`, a wrong field type
  included, is one `orche:` line with exit 1, a user error (never a traceback; 2 stays "not found");
  `--print-setup` refuses any other setup flag. On a terminal an unticked `--wake` division is named
  and the checklist shown again before `Apply?`, and a row whose session another project holds is
  shown unticked and unavailable from the start. Checklist item numbers
  are ASCII digits only. A re-run that adds nothing leaves `registry.json` byte-identical.
- Runner resilience shipped today with this release; the details are under 0.2.0: reconcile of
  runs whose `orche run` died without filing, the `ORCHE_RUN_ID` environment sweep, a per-run
  `--mcp-config`, pruning of `logs/runs/*.log` (`runner.log_keep_days`) and the `orche doctor`
  rows (disk, run logs, process table, pending sweeps).

## 0.2.0 — 2026-10-18

Units run headless by default.

### Added

- **Runner.** `orche run <unit>` runs one dispatched unit as a lean headless worker: `claude -p
  --output-format json` in the target's worktree with the brief (plus a fixed runner footer) on
  stdin, project settings only (`--setting-sources project`), no MCP servers (an empty per-run
  `--mcp-config`), the persona via
  `--append-system-prompt-file` (inline only for a `claude` without it; the `--help` probe is
  cached per `claude --version`), Main's environment minus `CLAUDE_PROJECT_DIR` and Claude Code's
  `CLAUDE_CODE_*` session variables (authentication kept), and a TIER-sized budget (mechanical:
  `runner.model_mechanical`, default `claude-sonnet-5-5`, read/write/search tools and
  `ls`/`test`/`git status`/`git diff`; standard:
  `claude-opus-5-5` plus Bash; hard: the same with 40 turns). The timeout is TIMEBOX + 60 s
  (`1h30m` adds up; capped at 4 h). Each run records `RUN.json` (model, cost, turns, usage, stop
  reason, exit code, HEAD before/after, result tail; masked) and `REPORT.md` next to the brief, and
  files one pointer from the target (tagged `via: runner`) — every run does; when `orche run`
  itself dies without filing (SIGKILL, OOM, power loss, a full disk) reconcile files it later
  (see Resilience). From the Build division or a feature agent (the senders `orche report done`
  gates) the pointer is `done` only when the final `STATUS: done` (case-insensitive; the echoed
  template does not count) comes with a new commit, a clean worktree and a passing `orche report`
  ledger gate for that commit, otherwise `info` "unverified: STATUS: done (no commit)" /
  "(uncommitted changes)" / "(no ledger row for <sha>)" — a mechanical Build unit, which cannot
  commit, reports `info` unverified and Main decides after a verifier records the row. From every
  other target (Research, R&D, GTM, Ops, Main) `STATUS: done` files `done`. `blocked`/`failed`
  pass through; a crash, timeout, non-zero exit, runner error (also a bad `runner.max_turns`) or
  SIGTERM files `failed`; noise around claude's JSON on stdout is skipped. The worker gets
  `ORCHE_RUNNER=1`, under which `orche report` refuses (exit 2); the footer and the division and
  feature personas say so. The ledger row's writer ≠ judge rule is enforced when the row is
  recorded (`orche ledger record`); the runner checks only that the row exists. At most
  `runner.max_parallel` (4) runs per project and, among runner runs, one per target session (a
  target's units share its worktree; a pane worker in that worktree is not counted); a run that waited `runner.queue_wait_s` (30
  minutes) files `info` "runner busy" instead of vanishing, and a duplicate `orche run` of a live
  unit files `info` "already running (pid N, started HH:MM)" and exits 4 while the live run still
  files its own result. After every run the rest of claude's process group is killed, and every
  process carrying the run's `ORCHE_RUN_ID` in its environment (never in its arguments), with
  their descendants and the groups they lead — daemons a worker started (a tmux server,
  gpg-agent, ssh-agent, a language server) end with the run. `--dry-run` prints the exact
  `claude` argv.
  Measured on 12 small units: $3.75 and 2 minutes as runner workers vs $9.77 and 22 minutes as
  pane workers.
- **Visibility.** `orche status` shows `RUNNING n` per project, `orche depts` a RUNNING column,
  the status line a `runN` cell; `orche metrics` adds a Runner section (units, cost, median cost
  per unit, failures); `orche doctor` checks the `claude` binary, its version and
  `--setting-sources` support, and warns under 1 GiB free on ORCHE_HOME's filesystem and over
  200 MiB of run logs.
- **Resilience.** A run whose `orche run` died without filing, or whose lock pid now belongs to
  another program, is reconciled: a minimal RUN.json (`stop_reason: lost`) and `failed` "runner
  died: <unit> (pid N, started HH:MM); re-run with `orche run <unit>`" to Main (a feature: Build),
  events `runner-reconciled`; what it left running is killed and its locks go. A pointer the
  run or its worker had already filed means only the locks go; a target that routes nowhere is
  reported "NOT filed" (`pointer_filed: false`). A filed lost run never holds a slot: when its
  leftovers cannot be swept yet (no time in the hook, `ps` failing or hanging) it waits as a
  pending sweep (`runs/<proj>/<run_id>.sweep`) that later reconciles retry, settled by `kill -0`
  after 3 unreadable process tables in a row; `orche doctor` shows a `process table` row and the
  pending sweeps. Reconcile is pull-based: the next prompt in any session of the project (cheap:
  `kill -0`, `ps` only within the hook budget), the next `orche run` of the project, STOP of
  that unit, `orche status|depts|doctor|metrics|janitor run`. A run that cannot write its
  RUN.json, REPORT.md or pointer (ENOSPC, EACCES) exits 5 and keeps its lock, so reconcile files
  it once writes work again (as `failed` "runner died", whatever its RUN.json says). `runner.log_keep_days` (14): run
  logs older than that are deleted at `orche run` start and by `orche janitor run`.

### Changed

- **Delivery.** New config `delivery` (default `runner`): the Stop hook spawns `orche run <unit>`
  detached for every new brief to a division or feature agent and never waits for it; a failed
  spawn falls back to the pane nudge. For runner units `STOP` kills a live run (the runner files
  `info` "stopped by Main"; SIGKILL after 5 s), makes a run still waiting for a slot give up
  ("stopped by Main before start") and leaves a finished run's result alone ("already finished");
  `AMEND` stops a live run and starts a fresh one for the new rev (`runner-stop-requested`,
  `runner-restarted`, `runner-started`). The STOP mechanism is a marker, polled every 2 s by the
  run while claude works, plus SIGTERM as the fast path for a verified pid: STOP/AMEND signal a
  lock's pid only after `ps -ww` (1 s at most) shows it still is that `orche run <unit>` (whole
  unit id, `--json`/`--dry-run`/`--` allowed before it); when `ps` fails or times out the run
  counts as live, keeps its lock and gets no signal (`runner-pid-check-failed`), and the poll
  stops it. A dead run whose own pointer was already filed only loses its lock (events
  `runner-stale-lock`). The spawn is `<the hook's python> bin/orche.py run <unit>`, so no launcher
  has to find Python after it. Main targets keep the pane nudge, as
  do `delivery: pane` and hard units with `runner.hard_in_pane: true`. The sender's feedback
  pointer reads "relayed <unit> → <to> rev N (runner-started)" and never suggests `orche wake`
  for a runner unit.

### Fixed

- A SIGKILLed `orche run` (kill -9, jetsam/OOM, shutdown, power loss, a Python crash) no longer
  files nothing and leaves claude running: reconcile files `failed` and kills its claude and
  leftovers.
- A recycled PID no longer keeps a crashed run's lock alive or holds its target's queue (review
  M-3): the next reconcile (any `orche run` start among them) settles the lock without signalling
  that pid.
- Processes a worker detached into another process group (`setsid`, `nohup … &`) no longer
  survive the timeout/STOP kill (review M-5): the worker carries `ORCHE_RUN_ID=<unit>@<ns>` and
  every kill path ends with a sweep of that exact tag in the environment (on macOS `ps -axww`
  and `ps -axwwE`, the environment being the `-E` line after the exact arguments; /proc on
  Linux), including the tagged processes' descendants and process groups. On macOS Apple's own
  binaries, and programs that rename their process title (node's `npm exec`/`npx` MCP servers),
  hide their environment and are found only through a tagged parent or the process group.
- Resilience review fixes: a non-UTF-8 byte anywhere in the process table no longer disables
  every sweep and pins a project's slots (C-1); the tag inside a command's arguments (`grep
  ORCHE_RUN_ID=…`) no longer counts (I-1); a lost run's claude is no longer recognised by the
  argument every runner claude shares — its tag decides, or, with its environment hidden, its
  pgid, that argument and a start time after the lock's (I-2); the prompt hook's reconcile never
  starts a `ps` it cannot finish inside its budget (M-1); a nested `orche run` drops the tag it
  inherited (M-3); an unroutable target is never reported filed (M-5); a worker's own pointer
  counts as the run's (M-6).
- `logs/runs/*.log` are pruned (review M-10; `runner.log_keep_days`).
- Each run gets its own empty `--mcp-config`, `runner/mcp/<unit>@<started_ns>.json`, instead of
  the shared `runner/empty-mcp.json` rewritten every run: it is written at run start and removed
  on every exit path, by reconcile and by log pruning (`--dry-run` prints the placeholder path).
  An env-hidden claude is now taken for a lost run's claude only with that run's own path, its
  pgid and a start time after the lock's, so a reused pid running another run's claude is safe
  (resilience follow-up m-2).
- A pending sweep is dropped after three real failures to read the process table only: a `ps`
  that fails or times out at its full `PS_TIMEOUT_S`. A read cut short by the hook's remaining
  budget is "no time" and never counts, so a slow `ps` no longer abandons a sweep with its
  leftovers alive; inside the prompt hook every read is budget-bounded, so a hung `ps` is only
  counted by full-budget reconciles (`orche run` start, status, doctor, janitor) (m-1).
- A launcher (`bin/orche`) that finds no Python 3.11+ after the Stop hook's spawn can no longer
  lose a run: the hook spawns `bin/orche.py` with its own interpreter.

### Deferred

- The discarded spawn `Popen` can emit a silent `ResourceWarning` at hook exit (review M-10).
- Known gaps of the runner's resilience: (a) surfacing is pull-based: nothing happens until the
  next prompt in the project or `orche` command; (b) a filesystem that stays unwritable keeps a result
  unfiled (`orche doctor` warns); (c) with `ps` unreadable, a queued run on the same target can
  start next to a lost run's still-running claude, and a pending sweep dropped after three real
  failures leaves its leftovers running (`orche doctor` warns about pending sweeps); (d) a pid
  that exits and is reused between the sweep's table read and its SIGKILL (up to 2 s) could be
  signalled (resilience review M-4; theoretical, needs a pid wrap in that window); (e) on macOS
  an environment value containing ` ORCHE_RUN_ID=<id> ` matches, a nested `orche run` is spared
  only once its starting shell has left the outer run, and title-renaming programs are found
  only through a tagged parent or the process group (see SPEC R-DISPATCH-9).

## 0.1.0 — 2026-10-17

First public release.

### Added

- **CLI and registry.** `orche` command with auto-discovered subcommands, global `--json` and
  `--dry-run`, and fixed exit codes (0 ok, 1 user error, 2 not found / unverified, 3 blocked by
  policy). One registry (`~/.claude/orche/registry.json`) holds projects, aliases, divisions,
  feature agents, limits and an append-only event log; every write is atomic and schema-checked.
- **Sleep, wake and visibility.** `orche sleep` / `orche wake` close a unit's pane and resume its
  session later. `orche depts`, `orche status`, `orche projects` and `orche card` answer status
  questions without a model. A status-line segment shows divisions, awake feature agents, new
  agents, pending secret requests and unverified completions.
- **Hooks and the dispatch grammar.** Main assigns work with fenced `dispatch` blocks (`TO GOAL
  SCOPE CONTEXT ACCEPT VERIFY TIMEBOX FORBID REPORT TIER`, optional `ROLLBACK`; `AMEND <unit> rev
  N` and `STOP <unit>`). The Stop hook relays them as versioned briefs and gates completion
  claims; the UserPromptSubmit hook delivers inbox pointers at drain points; SessionStart
  re-injects standing orders and unit memory; two PreToolUse gates block secret reads and
  out-of-scope edits. `orche report` files a completion or blocker as one inbox pointer.
- **Verification ledger, decision log and verify skill.** `orche ledger record/check/summary/
  export/grade` keyed by PR and commit; writer and verifier must differ. `orche decide` appends
  to a unit's `DECISIONS.tsv`. A `verify-<app>` skill template turns verification into committed
  scripts.
- **Keymaster.** `orche secret request/wait/fill/add/ls/missing/rotate/run/render/share/revoke/
  redact-transcripts` and `orche dev add/remove`: agents know secret names only; values go from
  a dialog straight to GCP Secret Manager, Vercel, GitHub or the macOS keychain and reach a
  process only through `orche secret run`.
- **Janitor.** `orche janitor` and `orche discard`: state-based cleanup that archives sessions
  (never deletes them), moves files to a 30-day trash with undo/restore, writes a GRAVEYARD row
  before anything moves, and stays in dry-run until enabled. Optional daily schedule.
- **HR, onboarding and lifecycle.** `orche init` registers an Orca repo and onboards its five
  divisions; `orche feat new/sleep/wake/retire` manages feature agents with daily/weekly creation
  limits, a global freeze, scope-overlap checks and an archive on retire. `orche hr audit`
  proposes sleeps; `orche hr correct` adds numbered standing orders. `orche stage set` moves a
  project between `building` and `public` and wakes Ops.
- **Agents, skills, personas and templates.** Plugin agents (exec, runner, deep-reasoner, hr,
  liaison), the `orche`, `orche-main` and `orche-build` skills, persona templates for every role,
  and project templates (STANDING.md, PROJECT_CARD.md, RUBRIC.md, GRAVEYARD.md, unit memory files,
  CI workflow, overnight contract, large-job workflow).
- **Jev gate.** Optional typed-decision client for drain urgency (it can add urgency, never
  remove it), off by default, with a 1 s fail-open timeout, code stripping and secret masking
  before anything is sent; `orche jev eval` validates it offline first.
- **Installer.** `orche install`, `orche uninstall`, `orche doctor` and `orche apply-all`:
  patch user settings, the status line and agent links with backups and recorded originals, check
  the installation, and onboard every Orca repo at once.
- **Documentation.** README, SPEC, principles, FAQ, Orca sidebar guide, CONTRIBUTING and SECURITY.

### Known limitations

- Unfenced code in a pointer or prompt can still reach Jev; code stripping is a heuristic.
- The Keymaster Vercel backend is MVP-grade: `rotate` removes the old value before adding the new one.
- The janitor has no run lock; do not start two `orche janitor run` passes at once.
- The env-read gate is best-effort: backtick forms, `bash -c env` and `os.environ` dumps are not caught.
- Sessions are identified only via `ORCHE_SESSION`, their unit worktree, or an exactly matching Orca pane title; other panes in a main checkout are left alone.
- A child `claude -p` started from an Orche pane inherits `ORCHE_SESSION` and is treated as that session.
- SessionEnd on `/clear` moves the session's scratch to the janitor trash (recoverable with `orche janitor undo`).
- With no Python 3.11+ on the machine every hook does nothing; `hooks/run.sh` logs one line per call to `logs/hooks.log` (`orche doctor` reports it), and the `orche` command prints "Orche needs Python 3.11+" and exits 1. Both find a Python 3.11+ even when the login shell's `python3` is macOS's 3.9.
- Per-secret GCP IAM is not implemented: `orche dev add` refuses when one GCP project holds every env.
- A relay that fails part-way can leave an empty reserved unit directory; an AMEND with the wrong rev becomes max+1.
- `feat new` can leave an orphan Orca worktree after a partial failure; re-running it resumes the entry.
- The janitor ages scratch by mtime only and records trash purges in the global GRAVEYARD only.
- `orche ledger check --pr N` without `--sha` checks the cwd HEAD, not the PR head.
- The UserPromptSubmit hook marks stalled workers (`STALLED`) but does not nudge them.
- Dotenv values containing `$` are written verbatim; frameworks that expand variables may change them.
- Orca opens its default "Terminal 1" and "Setup" tabs for every worktree Orche creates (setup hooks run there, e.g. `npm install`); they are idle shells, close them with `orca terminal close`.
- `scope_gate` guards Edit/Write; a worker's shell `cd` outside its worktree is not gated.
- A ledger row is keyed by head SHA: a unit that changed nothing at an already-verified HEAD passes the done gate.
- `docs/LEDGER.tsv` in the repo is updated only by `orche ledger export`.
