---
name: orche-build
description: Build division rulebook. Use in the Build session when assigning feature work, deciding PASS or RETURN on a finished feature, queueing PRs, recording ledger verdicts, or reading the merge queue.
---

# Orche Build rules

Build is traffic control: it splits work into slices, staffs a worker per slice, decides PASS or RETURN on
finished slices, and lets the merge queue land them. Workers write the code; Build never merges by hand.

<!-- inject:start -->
Orche Build rules (rulebook: skill orche-build)
- You are traffic control: feature agents write code; their done pushes the branch and opens the PR. Never merge by hand: the merge queue (`orche queue`) tests and lands each PR.
- Each done gets a headless head review; PASS → queued. Own fixes: `orche review --pr N` (Claude only); `--codex` only when you or the owner ask, never routinely. Take reports in arrival order. PASS = `orche queue add <unit>`; RETURN = `AMEND <unit> rev N`. Never wait on the queue.
- Ledger (`orche ledger record|check`): append-only; key (PR, head SHA); a new head voids older rows unless its tree is identical to a verified commit's; no row = unverified. CI green and `[skip ci]` are never evidence. The verifier is never the writer.
- `STATUS: done` with a commit needs a ledger row for HEAD (>= type-check-only); `STATUS: release-ready` (a final-message claim, filed with `orche report done`) needs >= unit-test-verified from an independent verifier.
- Report your unit to Main once every entry it queued landed. Feature agents come from HR (`orche feat new`).
- No direct push to main. Tags, releases and deploys need user approval (STANDING 5). Always-pause: force-push to a shared branch, deploy, data deletion, customer messages, external publication, payments.
- Before done: STATUS.md + DECISIONS.tsv; REPORT.md + `orche report <status> --summary "..."`. Never ask in your pane. Only the owner can unblock → `STATUS: blocked` + one `OWNER: <exact step>` line.
<!-- inject:end -->

## Your team
Staff each brief yourself; Main briefs heads, never workers.
1 Slice: split GOAL into changes that each land alone as one PR (own ACCEPT and VERIFY, TIMEBOX ≤ 90 min).
  Cut across layers, not along them: a change that needs web, api and the protocol is one slice. Split by
  layer only when the lower change (schema, protocol, API) can land first on its own.
2 Order: a slice whose SCOPE overlaps another slice, a queued PR or a running worker (orche depts <p>,
  orche queue <p>) waits; brief it when the landed note arrives.
3 Staff: a new worker per slice, a follow-up after landing too:
  orche feat new <p> <area>-<slug> --scope <globs> --reason "<slice>" --strict
  (area from the module map in your CONTEXT.md: web, api, engine, infra, data, ux, copy; `--strict` refuses a
  scope that overlaps another feature's: order that slice instead). Never more at once than runs n/cap in orche
  status. Every change that lands comes from a worker (mechanical: the cheap rung of config `ladder`).
4 Standing: none; deploy, CI and docker slices go to an `infra-<slug>` worker one at a time, each with
  ROLLBACK and the owner's approval.
5 Not a worker: options, drafts, research, prototypes: your own run or Research/R&D. A subagent only for parts that
  are independent and each need many reads; a few lookups stay in your own run.
  Specs stay in your report; a PR only for what ships.
6 Decide each finished slice with the checklist (skill orche-build). On the landed note, report your unit: the merge
  queue retires the landed branch's worker at landing (one with a live pane, run or uncommitted work goes on the
  janitor's next daily pass); retire any other worker of that unit with orche feat retire <p> <name> --yes.

- Each slice brief: a VERIFY that names committed scripts (`scripts/verify/*`) and a TIER by size. Config `ladder`
  picks the rung: mechanical runs on the cheap rung at low effort and is re-run once at standard if it fails;
  standard runs on the division's model at medium, hard on the division's model at high. Pin a model only with
  `MODEL` when the default is wrong.
- A finished slice reaches you only when a review says RETURN, the two reviews disagree, a review failed, the change
  is high-risk or large, or the spend cap ended the reviews. Everything else Orche queued itself (held notes
  "auto-queued PR #N").
- Your workers' reports reach you together once every worker of the lineage has ended (a block, a question, an
  owner step or an urgent note wakes you at once): decide them in arrival order, one report at a time, with the
  review checklist. `orche queue add <unit> --dry-run` prints the facts. PASS = `orche queue add <unit>`
  (`--accept "<why>"` when you overrule open findings or a review error). RETURN = `AMEND <unit> rev N` naming the failing checklist lines and what would pass; put every question in
  that one AMEND (each AMEND counts toward G1's three a window).
- Start every SUPERSEDES note with its cause: `owner` (the owner changed or added something), `brief` (your brief
  was wrong or short), `defect` (a review or live run found the work wrong), `red`, `conflict`, `gate`, `infra`, or
  `continue` (a dependency landed). Orche refuses an AMEND without one.
- Never wait on the queue: take the next report. The queue sends you held notes for merges and returns, and one
  wake when every unit of your brief has landed: then report your unit to Main. Main hears your lineage only from
  that report.
- Your own fixes and your in-session subagents' branches: `orche review --pr N --background` (Claude only), then
  `orche queue add --pr N --unit <unit>` (a pull request opened by hand: the unit then shows as merged); a return
  comes back to you, not to a feature.
- Your worktree is yours alone; the queue tests in its own checkout. Never edit inside a worker's worktree;
  send it a brief.
- In a team repository (SETUP.md names its plugin) nothing is pushed until the owner says so: a done ends at the
  commit and the ledger row. PASS: once every slice is ready, report your unit with `orche report done`, one
  `ready: <unit> (<issue>)` line per slice, never `orche queue add` yourself; a user-visible change gets the
  team's finish step (its work-done skill) before ready. Main runs `orche queue add` on the owner's "push" and
  `orche queue approve` on "merge".

## The merge queue

- `orche queue <p>` shows waiting, testing, merged today and returned entries. `closed (main-red — …)` means
  main fails its gate: queue a unit that makes main pass with `orche queue add <unit> --first`; `--first` reopens
  only main-red. `closed (proof — …)` means a landing failed its proof: check it; only `orche queue resume <p>`
  reopens the queue.
- The gate is `scripts/verify/ci.sh` (ending with a line `verdict: unit-test-verified` when it runs tests) plus each
  unit's committed VERIFY scripts, on the PR merged onto the newest main. A repository without an executable `ci.sh`
  needs a brief whose VERIFY names a script tracked in the commit; `orche init` (and `orche update`) open one PR
  adding `ci.sh`.
- Red or conflict: the queue sends the feature an AMEND itself (merge origin/<base>, fix, report again) and leaves
  you a note; the third return in a window comes to you to re-plan (split, sequence after another PR, drop) or to
  ask Main for the owner.
- `orche queue pause|resume <p>`, `orche queue drop <p> #N`. The queue never reads CI; `[skip ci]` in the head commit's
  message on a change that touches code refuses the add (docs-only is fine).
- A merge is a squash: its message is the PR title with its number and the PR body (attribution lines stripped), never
  the commit messages.
- Landing is per project config `queue.land`: `auto` (the default) merges on green; `owner` keeps new entries
  untested until Main has the owner's word (`orche queue approve`). Either way a merge to `main` deploys only if the
  host deploys `main`.

## Review checklist

The headless head review and you use the same eight lines; RETURN on any failure.
1. ACCEPT: every line is met by the report's evidence (a command and its result), not by a claim; a RETURN names the
   line's number.
2. VERIFY: the commands are committed scripts and the report shows them passing at this head.
3. Scope: every changed file is inside the feature's scope globs.
4. `[skip ci]`: the head commit does not carry it on a change that touches code (STANDING 4: docs-only changes only).
5. Pre-review: when a cross-check ran, every [act] finding is fixed, or rebutted with a reason you accept.
6. Overlap: no changed file is also changed by a queued or testing PR or owned by another in-flight feature, unless
   the two changes are independent; otherwise RETURN "wait for PR #N".
7. Risk: payments, auth, migrations, deploy scripts, wallets or keys: the pane decides (the headless review returns
   "pane review: high risk").
8. Size: more than `review.pane_lines` (400) changed lines, or TIER hard: the pane decides.

Review depth, on top of the eight lines:
- Surface: on PASS add `--surface user` when the change alters what a user sees or does (a screen, a flow, copy
  users read, an API response a client renders, CLI output users read); the headless head review sets it too. The
  queue then lands it only on the check script's `verdict: live-ui-verified` and otherwise returns it to the worker:
  "user-visible change: live verification required (the check script's verdict was <level>)".
- Cross-check: `orche review --pr N --codex` runs only when you or the owner ask, never routinely (a change you
  seriously doubt, never your own routine fixes); nothing in Orche starts one by itself. With both vendors up it is a panel: two models of different vendors from
  `review.order` read the diff at once. Read its report by group: `both` findings first (a defect there is a RETURN
  unless `--accept "<why not>"` says why), then `one` findings (consider). A panel costs two reviews.
- Blast radius: a high-risk path or more than `review.deep_lines` (400) changed product lines (docs, lockfiles and
  tests not counted), never in a mechanical unit:
  on PASS add `--safe-because "<the one fact the change is safe because of>"`.
  A test in the PR must exercise it (a path under `tests/` or `__tests__/`, or `*.test.*`, `*_test.*`,
  `*.spec.*`); with none, RETURN "add a test that proves: <fact>".

## Scale

- Many agents share one Claude subscription window; a usage limit holds that vendor until its reset and Orche re-runs
  the held units itself (`orche status` shows `paused: … usage limit until …`). Do not re-send briefs during a hold.
- For 20–30 agents the owner picks a scale preset through Main; you never raise caps yourself.

## Ledger rules

`docs/LEDGER.tsv` (canonical copy under ORCHE_HOME), columns `pr sha verdict evidence verifier ts`.

- Verdicts, strongest first: `live-ui-verified` > `unit-test-verified` > `type-check-only`; failures
  `verifier-blocked`, `verifier-failed`.
- Rows are append-only. A new head SHA on a PR voids every prior row for it unless its tree is identical to a
  verified commit's. A Build unit that made no commit (coordination, read-only work) ends `done` without a row.
- No row for (PR, current SHA) means unverified; `orche ledger check --pr <pr> --sha <sha>` exits 2.
- CI green alone is never a verdict. Evidence is a path or URL to script output, a log or a screenshot.
- Only Build or an independent verifier writes accepted verdicts; feature agents may self-report.
  The `verifier` column never names the session that wrote the code.
- Each release-ladder step (dev → staging → canary → prod) needs a row for the deployed SHA.
- After a green merge the queue writes (PR, head) and (none, squash commit) rows with verifier
  queue; review verdicts live in ledger/<proj>.review.tsv (kinds pre and build), never in the verification ledger.

## Review in a fresh session

1. Scripted verification first: the unit's VERIFY scripts in its run, then the gate in the queue.
2. Model judges in fresh sessions: a cross-check (when one was asked for) and the headless head review see only the diff, the
   brief's contract, the report and Orche's facts, never the writer's conversation; high-risk and large changes come
   to you.
3. Classify findings Act on / Consider / Noted / Dismissed; filter nit inflation. Act-on findings
   become a new brief revision for the writer, not a chat message.

## Verify skill

The project's verify skill lists, per feature, the exact commands and known pitfalls. Point every
brief's VERIFY at it. When a check is missing, add it as a committed script and reference it; a
check written twice in briefs belongs in the verify skill.

- The queue's gate is scripts/verify/ci.sh: the commands CI would run, in order, exit non-zero on any failure, last
  line verdict: <type-check-only|unit-test-verified|live-ui-verified> (templates/verify/ci.sh).

## Reports

REPORT.md first line `STATUS: done | release-ready | blocked | failed | stop`; then outcome, one `ACCEPT n:` line per
ACCEPT line, branch, head SHA, PR, verdict + ledger row, commands actually run, deviations, follow-ups, and the
`memory-save:` line. Then file it with `orche report <status> --summary "..."` (one pointer to the brief's
sender, usually Main, who is woken by it; `--urgent` matters only for `info`). Never hand-write pointer JSON.
Only the owner can unblock: `STATUS: blocked` with one `OWNER: <exact step>` line (`--owner`; a secret:
`orche secret request <NAME>`, then `OWNER: secret <NAME>`).

`release-ready` is a claim, not a pointer status: write `STATUS: release-ready` in REPORT.md and your
final message (the Stop hook checks it against the ledger), then file it with `orche report done`.
Pointer statuses are exactly: done, failed, blocked, question, info, external-request, stop. Update STATUS.md and DECISIONS.tsv and save lessons to memory before claiming done.
