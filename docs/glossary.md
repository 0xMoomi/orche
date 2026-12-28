# Orche glossary

The domain terms used by Orche's code, docs and architecture reviews.

## Language

**Roster**:
The read model over the registry that answers who a session is, where a cwd is, and where dispatched work and pointers go (`lib/orche/roster.py`). Built once per hook run or command.
_Avoid_: registry (the stored file), units (the old helper module).

**Member**:
A registered session of a project — its Main, a division or a feature agent — with its registry record.
_Avoid_: unit (that is dispatched work), role (that is a member's kind), agent (too broad).

**Identity**:
Which member a session is: `ORCHE_SESSION` when set, else the member whose worktree holds the cwd. Never guessed from the main checkout or a pane title.
_Avoid_: whoami, sender (a sender is an identity in dispatch).

**Unidentified session**:
A session without `ORCHE_SESSION` outside every member's worktree (for example in the main checkout). It drains nothing, dispatches nothing, parks nothing and runs no night predicate.
_Avoid_: unknown session.

**Unregistered session**:
A session whose `ORCHE_SESSION` names no member. It is identified (its inbox is its own) but has no role and cannot dispatch.
_Avoid_: unknown session, ghost.

**Place**:
Where a cwd is: its project (nearest registered checkout or `.orche/project` marker) and the unit worktree holding it, if any. Place decides scope and default project, never identity.
_Avoid_: location, context.

**Target**:
The member a dispatch `TO` resolves to: an exact session, else a division of the sender's project, else the Main of the project named by key or alias. A Main of another project means an external request.
_Avoid_: recipient.

**Recipient**:
The member that hears from a unit: the sender of its current brief revision when that is a live Main or division of the project; otherwise a feature agent's division, everyone else's Main.
_Avoid_: target.

**Daily brief**:
The facts Orche builds once per local day and project after quiet hours (what landed, what ended without landing, what waits for the owner, held work, yesterday's spend) and posts to Main as one waking `info`, which Main turns into its morning report to the owner (`lib/orche/flow/daily.py`). A quiet project gets none.
_Avoid_: morning report (that is Main's reply), digest.

**Held note**:
A non-urgent `info` pointer that is neither a pane delivery nor a runner filing (Orche's dispatch feedback, a pane's `orche report info`). It waits for a drain trigger; every other pointer reaches the next prompt.
_Avoid_: non-urgent pointer.

**Wake**:
Orche typing `[orche] inbox: new reports` into a recipient's idle pane after a waking pointer lands, once per batch, never into a draft or a dialog; it costs the recipient one turn. The command is `orche nudge <session>`.
_Avoid_: ping; "nudge" for the concept (the brief line `[orche] inbox: <unit> rev <N>` is the nudge a deliverer types).

**Undelivered**:
An `orche status` line: a unit's newest `via: dispatch` pointer still in its recipient's inbox after 10 minutes (`inbox.LATE`). Fix with `orche deliver <unit>`.
_Avoid_: lost, stuck.

**Unread**:
An `orche status` line: a session with waking pointers (reports) in its inbox for 10 minutes or more. Fix with `orche nudge <session>`.
_Avoid_: undelivered (that is a brief, not a report).

**Stalled**:
An `orche status` line: a repair `orche reconcile` has tried (`Orche retrying (k/cap)`) or escalated (`waiting on you`), e.g. an unread report, an undelivered or silent unit, a closed Main.
_Avoid_: stuck, hung.

**Reminder**:
The one `orche deliver --remind` line reconcile types into a silent pane unit's pane (report due: TIMEBOX + 10 min passed, pane idle), once per revision.
_Avoid_: nudge (that wakes a session to read its inbox).

**Queued**:
A delivery state: the line was typed into a busy pane and accepted without a turn start, so Claude Code holds it for the pane's next turn. It counts as delivered, not failed.
_Avoid_: pending, failed.

**Deliverer**:
`orche deliver <unit>`: the detached process that types a pane unit's nudge and reports a failed delivery to the sender; also the recovery command.
_Avoid_: relay (that is the Stop hook).

**Actor**:
Who gets credit in events, the HR log, graveyard and audit rows: `ORCHE_SESSION`, else `user`. Never inferred from the cwd.
_Avoid_: requester, by (those are field names).

**Memory dir**:
A member's folder for STATUS.md, HANDOFF.md and DECISIONS.tsv: `.orche/` (Main), `<worktree>/.orche/<div|feat>/<name>/` (division, feature).

**Unit**:
One dispatched piece of work with a brief, a report and (for code) a ledger row, named `<proj>-<slug>-<yyyymmdd>-<n>`.
_Avoid_: unit for a division or feature agent (say member); the old `units.Unit` type meant that.

**Headless call**:
One `claude -p` process that Orche starts, feeds, waits for and cleans up (`lib/orche/headless.py`): a unit worker, an intake sweep, a Liaison answer or card refresh, or a triage classification.
_Avoid_: worker (say unit worker), runner (that is `orche run`).

**Headless token**:
The Claude OAuth token (`claude setup-token`) that `orche auth set` stores and every headless call gets as `CLAUDE_CODE_OAUTH_TOKEN`; panes keep the interactive login.
_Avoid_: API key (it is a subscription token), Jev key (stored separately).

**Unit worker**:
The headless call that carries out one unit in its target's worktree. `orche run` (the runner) starts it and files its result.
_Avoid_: runner, headless worker.

**Call context**:
What a headless call may see. *project*: the cwd's project settings, all tools under permission rules, Orche's PreToolUse gates. *sealed*: `--restricted`, only the allowed tools, files confined to the cwd. *blank*: an empty directory outside `$HOME`, no tools, its own system prompt.
_Avoid_: mode, sandbox, profile.

**Run tag**:
`<unit>@<started_ns>` (intake: `intake-<project>@<started_ns>`; the Liaison: `ask-<project>@<started_ns>`, `card-<project>@<started_ns>`). A tagged call's `ORCHE_RUN_ID` and the name of its marker file; when the call ends, every process carrying the tag is killed.
_Avoid_: run id (the lock's field name for the same value).

**Liaison**:
The headless read-only role that answers other projects' questions (`orche ask`) and refreshes PROJECT_CARD.md (`orche card refresh`). Not a member: no pane, session, memory or registry record.
_Avoid_: liaison session, liaison pane (gone since 0.5.0).

**CEO Staff**:
A project's read-only pane (session `staff-<project>`, one per project, `lib/orche/staff.py`) in its own workspace under that project's Main, open by default, where the owner asks everyday questions; it knows the owner's exchanges with that Main from its transcripts and hands work to that Main as a held note. Not a member: one registry entry per project (`projects.<p>.staff.status`, asleep once closed in words), no memory or heartbeat.
_Avoid_: assistant, secretary, staff division (it is no division).

**Base commit**:
The commit a card reflects: `base <sha>` under `## Last refreshed`. A refresh reads what landed since it and moves it to HEAD when it writes.
_Avoid_: stamp (that is intake's).

**Card refresh**:
`orche card refresh <project>`: a git gate, then (only when commits outside the card and `.orche/` landed since the base commit) one Liaison call whose sections the CLI merges into the card.

**Effort**:
Claude Code's `--effort` level. A unit worker's effort comes from its TIER (mechanical low, standard medium, hard high); its model comes from the target's registry record. A division's or feature's pane effort is its persona file's `effort:` line; Main's and Staff's pane commands pass `--effort` (xhigh, medium). A division record carries none (an old `effort` key is ignored).
_Avoid_: tier (TIER is the brief's field).

**Vendor**:
Who runs a model string: `codex` for `codex` and `codex:<model id>`, else `claude` (`vendors.vendor_of`). A division's vendor decides how Orche starts it; a Codex division runs headless only.
_Avoid_: provider, backend.

**Recommended model**:
The model and pane effort config `kinds` gives a new division by its name (a name not listed takes the `custom` row), with the reason printed beside it. It is a default at onboarding; the division's recorded model wins afterwards.
_Avoid_: default model (Codex's own default is spelled `codex`).

**Model choice**:
The model a division records (`orche hr add --model`, `orche hr model`); `orche hr choices` builds the owner's questions (which division to add, which model) from the kinds and `models.catalog`. A change applies at the next run or pane start; Orche never restarts an awake pane for it.
_Avoid_: model switch (nothing switches mid-run).

**Division kind**:
A row of config `kinds` (rnd, research, build, gtm, ops, design, content, custom): recommended model and effort, label, description and reason (English; Main translates for the owner), and a charter where the kind has one. Adding a division by a kind's name takes its row.
_Avoid_: division type, template.

**Choices JSON**:
What `orche hr choices` prints: the owner's setup questions (`ask.add`, `ask.change`, `ask.model`, `ask.setup`, `ask.pick`), each an AskUserQuestion `tool` plus `values` mapping each label to what Main passes to `orche hr`.
_Avoid_: menu, picker config.
**Model string**:
What a division records as its model: a Claude id (`claude-opus-5-6`, aliases such as `sonnet`), `codex` or `codex:<model id>`; any other `prefix:` is refused (R-MODEL-1). No effort is stored with it.
_Avoid_: model name (the catalog label is the name shown to the owner).

**Choice dialog**:
The AskUserQuestion questions Main builds from `orche hr choices` when the owner asks in plain words, in any language ("add a division", "change a model"): only what the request leaves open, the recommendation first, an unavailable model never an option (R-MODEL-9, R-MODEL-10).
_Avoid_: wizard, form.

**Two-model reconcile**:
A hard design call sent as one brief to two divisions on different models; a third unit compares their REPORT.md files labelled A and B, never by model name (R-MODEL-8). No code of its own.
_Avoid_: council (the dropped command).

**Update**:
`orche update`: the Orche checkout fast-forwarded to `origin/main`, reinstalled by the new code and every project refreshed (`orche init <project> --refresh`); the owner asks Main in plain words, in any language ("update Orche"). A development checkout (uncommitted changes, another branch, local commits) is never pulled or reset: the install and the projects are aligned with it when the recorded version differs (R-PLAIN-2).
_Avoid_: upgrade, reinstall (the reinstall is one of its steps).

**Dispatch block**:
One block of text a Main or division sends with `orche dispatch` (stdin or `--file`; a `---` line separates blocks). Orche reads it as a new brief, an AMEND (a correction) or a STOP (a halt); `brief.parse` holds the grammar.
_Avoid_: brief (that is the stored file), order, ticket.

**Brief**:
A unit's instructions as stored in its unit folder: `BRIEF.md`, with a header (revision, unit, target, sender, worktree, branch, project root, the owner's pictures), the STANDING orders, the persona line, then `## Brief <unit>` and the fields. Written only by `brief.write`; read only through `brief.find` / `brief.newest`.
_Avoid_: dispatch block (what Main writes), task, spec.

**Revision**:
The number on a brief's first line (`rev: N`). A new brief is revision 1; each AMEND writes the next revision and keeps every one as `BRIEF.rev<N>.md`. A run, and the pointer it files, carry the revision the run was given (`brief_rev`).
_Avoid_: version, edit.

**Unit folder**:
`<project root>/.orche/units/<unit>/`, in the main checkout and git-excluded: `BRIEF.md` and `BRIEF.rev<N>.md` (the brief module's), `REPORT.md`, `REPORT.prev.md` and `RUN.json` (the run's).
_Avoid_: unit dir, brief dir, `ORCHE_HOME/briefs` (removed).

**Claim**:
The status a message states: its last `STATUS:` line whose word is done, release-ready, blocked, failed or stop, never a template echo such as `done|blocked|failed` (`donegate.claim`, SPEC §14.11). Done and release-ready are completion claims.
_Avoid_: status line (the runner's word), STATUS word, report status (that is the pointer's).

**Done gate**:
The checks a completion claim must pass before a session may stop, a pointer may say done, or a run is filed as done (`lib/orche/donegate.py`). There are three contexts: the Stop hook, `orche report` and the runner.
_Avoid_: completion gate (the old name), ledger gate (the ledger row is one of its checks).

**Kill gate**:
The check of a Bash or Monitor command that would end programs, before it runs (`lib/orche/killgate.py`, in the PreToolUse hook): it passes when every program it would end was started by that session, and is refused when one was not or when nobody can tell.
_Avoid_: sandbox (it stops accidents, not intent), sweep (that ends what a lost run left behind).

**Pre-review**:
The cross-vendor review of a gated unit's published head inside its own run, before the writer's division head sees it (`lib/orche/review/pre.py`): PASS, RETURN (reworked in the run, at most `review.rounds` times per revision) or error. A pane unit gets one round in `orche report done`.
_Avoid_: code review (the head's), the done gate (that checks the ledger row, not the change).

**Reviewer**:
The model that reads a change read-only and answers `VERDICT: PASS|RETURN`, recorded as `review:pre:<model>`: never a session, so never the writer. Of another vendor than the writer's when one runs, else the other Claude model (noted).
_Avoid_: verifier (the ledger's), judge (the general writer ≠ judge rule).

**Rework**:
The writer's attempt after a RETURN, inside the same run: the brief plus the findings as data; it fixes or rebuts each finding, commits, records the ledger row and ends with STATUS: done. History `kind: rework`.
_Avoid_: AMEND (a new revision; a rework is not one), retry (a lost or stopped run run again), escalation (one rung up after a failed attempt).

**Proof**:
What the done gate read for a claim: HEAD, its ledger row and the missing items.
_Avoid_: evidence (that is the ledger's evidence column), verdict (the ledger's verdict column).

**Ledger-gated member**:
A member whose completion claims need a ledger row: the Build division and every feature agent.
_Avoid_: gated sender, gated target, gated (alone; `gated_by_stage` is a different gate).

**Run**:
One execution of a unit by `orche run`: it takes a run slot, starts the unit worker, and files exactly one pointer and one Run record (`lib/orche/runs/`). An AMEND ends it and starts the unit's next one, which goes on.
_Avoid_: job (the run's resolved inputs, `runs/job.py`), task.

**Going on**:
A unit's later Run resumes the conversation its last one kept (`runs/resume.py`, `PROGRESS.json` `session`), told only what changed. It starts fresh for another model, target or worktree, without the conversation's file, for a revision that is done, and when the conversation answers with an error before it did anything (a refusal comes back at every resume).
_Avoid_: finishing continuation (one more call inside a Run that ended unverified or out of time), retry, restart.

**Run slot**:
One of a project's `runner.max_parallel` places for a live Run, held through its Run lock. Among Runs, one per target (`<target>.target.lock`), since a target's units share one worktree.
_Avoid_: queue, worker pool.

**Run lock**:
`ORCHE_HOME/runs/<project>/<unit>.lock`: the live Run's pid, run tag, worker pid and process group, and what it runs — target, revision, TIER, model, vendor, effort, worktree, branch. A Lost run is filed from it.
_Avoid_: lock file (the project's `.mutex` is one too), pid file.

**STOP marker**:
`ORCHE_HOME/runs/<project>/<unit>.stop`, written by STOP and AMEND. A Run honours only a marker written at or after its request time (`ORCHE_RUN_SINCE`), and removes only the marker it consumed.
_Avoid_: kill file, stop flag.

**Lost run**:
A Run whose `orche run` died without filing (SIGKILL, OOM, power loss) or whose pid now belongs to another program. Reconcile files it from its Run lock: `failed` "runner died" and a Run record with `stop_reason: lost`, both naming what ran.
_Avoid_: crashed run, zombie; a stale lock is a Lost run whose pointer was already filed.

**Run record**:
`RUN.json` in the unit folder: 25 keys in a fixed order — what ran (unit, project, to, worktree, branch, tier, model, vendor, effort), then the result (started … pr); then review, stage, held_vendor and holds when set. Built by one constructor; it holds the unit's last Run.
_Avoid_: run log (that is `logs/runs/<unit>.log`).

**Reservation**:
The cost a Run records when its worker started but left no cost figure and its progress record saw none: crashed at once, a Codex run without a completed turn, or a Lost run: its wall time in whole minutes rounded up (at least one) × $0.25, at most `flow.max_unit_cost_usd` (`history.reserve`), with `usage: null`. G4 counts it like any figure; a Run that never started its worker records no cost.
_Avoid_: estimate (Codex's token-priced figure), placeholder cost.

**Pending sweep**:
`ORCHE_HOME/runs/<project>/<run tag>.sweep`: a filed Lost run whose leftover processes are not killed yet. It holds no Run slot; every reconcile retries it.
_Avoid_: zombie lock.

**Urgent pointer**:
A waking pointer whose status is `blocked`, `question` or `failed`, or that carries `urgent: true`. It wakes without the quiet window; a `failed` report inside a lineage batch is held like any other; it sends the owner no notification (Orca's own covers Main's reply).
_Avoid_: priority, alert.

**Quiet window**:
How long the nudger waits after the newest waking pointer before it wakes Main (`inbox.quiet_s`, default 90 s, capped by `inbox.quiet_max_s`, 240 s), so a burst of waking pointers is one wake. Skipped when an urgent pointer is pending.
_Avoid_: debounce, delay.

**Reconcile**:
One `orche reconcile` pass: finds unread and undelivered pointers stuck past STALL_S (10 min, a constant in `lib/orche/reconcile.py`), nudges or re-delivers them with backoff, and escalates once the cap is reached. Run by the LaunchAgent every `reconcile.every_s` and by the hook kick.
_Avoid_: watchdog, cron job.

**Heartbeat**:
`ORCHE_HOME/reconcile/heartbeat.json`, written last by every reconcile pass. Its age tells `orche status` and `orche doctor` whether the flow is being watched; a heartbeat older than 3 × `every_s` makes the next hook start a pass (the hook kick).
_Avoid_: ping, liveness.

**Pass watchdog**:
The timer around one reconcile pass (`reconcile.watchdog`): 120 s after the pass took its lock it aborts it (SIGALRM; a thread 15 s later when a kernel wait ignores the signal), records `reconcile/last-abort.json` {at, phase, path, hint} and exits 3, so a stuck read never holds the lock for good.
_Avoid_: calling reconcile itself a watchdog (see Reconcile).

**Privacy grant**:
The owner's switch that lets the heartbeat job read projects under `~/Desktop`, `~/Documents`, `~/Downloads`, iCloud Drive (`~/Library/Mobile Documents`), `~/Library/CloudStorage` or a volume under `/Volumes`: the job's `Python.app` (for Homebrew's python, `…/Python.framework/Versions/X.Y/Resources/Python.app`; for a uv, pyenv or conda Python its `python3.x` binary) switched on in System Settings › Privacy & Security › Full Disk Access. Only the user (or MDM) can grant it; `orche install --grant` opens Finder and that pane and verifies the grant by a pass of the job itself (`job_at` in `heartbeat.json`, with no `unreadable` project). Without it a read there is denied (the job's pass records the project as `unreadable`) or blocks (the watchdog aborts the pass with hint `privacy`, `reconcile/last-abort.json`).
_Avoid_: TCC, FDA (in user-facing text).

**Autonomy window**:
The span since the later of local midnight and the owner's last prompt to Main (`flow/<slug>/owner-seen`). Flow guards count only inside it; the owner's next word resets it.
_Avoid_: session, day.

**Guard**:
One flow check (G1 revisions, G2 blocked twice, G3 rate, G4 spend, G5 runs, G6 chain, G7 refusal streak, G8 pause) at `orche dispatch` (G4 and G5 also at `orche run`) that refuses until the owner decides. `flow.enabled false` turns G1–G7 off, never G8. STOP is never guarded.
_Avoid_: limit, throttle.

**Run history**:
`ORCHE_HOME/runs/<p>/history.jsonl`, one line per run record written (finished, unrun or lost). The spend cap and the run cap count it.
_Avoid_: run log, ledger.

**Spend cap**:
The G4 guard: once a project ($30) or a unit ($10) spent that much on headless runs inside the autonomy window, its briefs, AMENDs and runs wait for the owner.
_Avoid_: budget, quota.

**Lineage**:
The id shared by every brief that grew from one owner request, written as `lineage:` in each brief header and carried on its report pointers. It is the first brief's unit.
_Avoid_: thread, chain id.

**Lineage batch**:
The units of one lineage a session waits on: for Main the lineage's roots, for any other session the units whose reports go to it, each with everything under them. Their reports that end a unit are held (`quiet: "batch"`) until every unit of the batch has settled; a head's unit settles only once the head reported after its workers. Blocked, question, owner steps and urgent notes wake at once, and the heartbeat wakes a hold whose units are past their TIMEBOX or that is a day old.
_Avoid_: digest, bundle.

**Lineage close**:
The one waking pointer from `orche` to a session when every unit it waits on in a lineage has settled (to Main it names `.orche/units/<L>/LINEAGE.md`). Until then the reports of that batch arrive held.
_Avoid_: lineage done, final report.

**Closing line**:
The last non-empty line outside fences of Main's reply: `RUNNING: …`, `OWNER: …` or `DONE: …`. `OWNER` records the ask and `DONE` closes it (`flow.owner`); Orca's own notification covers the reply, and Orche rings Main's tab (the bell) for an ask still open after 30 minutes.
_Avoid_: last line, sign-off, footer.

**Ask**:
The project's one open owner-facing item, `flow/<p>/ask.json`: written by Main's `OWNER:` closing line, a refused run start (a guard) or a fallback notification, replaced by the next ask, closed by `DONE:`, answered by the owner's next prompt in Main or by the secrets it names being filled.
_Avoid_: question, ticket, escalation.

**Bell**:
Orche's one notification path (`notify.ring`): one BEL byte written to the terminal of a project's Main pane, which Main's own hooks record (`inbox/<main-p>/.pane`); Orca shows it as its own notification (`Bell in <workspace>`) while its Terminal Bell notifications are on. It carries no text: that stays in the ask and the notice records.
_Avoid_: alert, macOS notification, osascript notification.

**Re-notification**:
The heartbeat's repeat of an open ask's notification (a ring of Main's tab), 30, 60, 120 and 240 min after the ask, then never; none inside `flow.quiet_hours`, one at their end. The `owner:` status line stays until the ask is answered or closed.
_Avoid_: reminder, retry, nag.

**Fallback notification**:
The heartbeat's notification (a ring of Main's tab) for a report to Main that waits on the owner (blocked, question, failed, an owner step, a lineage close) for 10 min with no tagged Main turn, owner prompt or ask since: `<unit>: <owner step or status>`, once per cause (R26). It covers a Main that forgot its closing tag.
_Avoid_: safety net, auto-escalation.

**Owner step**:
A unit's `OWNER:` line (the runner reads it from the final message; a pane unit passes `orche report --owner`), carried as the pointer field `owner` and shown first in Main's inbox as `OWNER STEP:`.
_Avoid_: blocker, request.

**Parent**:
The unit whose work led to a brief: for a division's brief, the division's newest brief. Main's briefs have none (`parent: -`). G6 caps parent depth at 3 and children at 5.
_Avoid_: caller, origin.

**Traffic control**:
A head's role (Build's from 0.9.0, every head's from 0.10.0): it splits a brief into slices, staffs a worker per slice, decides PASS or RETURN on finished work and lets the merge queue land it; it never merges by hand.
_Avoid_: integration (no head integrates).

**Head**:
The division session a worker belongs to (its Orca parent): it staffs, briefs, reviews and queues its own workers and reports its unit to Main. Main briefs heads, never workers.
_Avoid_: manager, lead.

**Worker**:
A feature agent (on the branch Orca names by default; `<prefix>/<name>` when the project sets `publish.per_project.<p>.branch_prefix` (Orche renames it right after creation)) under any head but Research, R&D and Ops: one slice per brief; it retires once its work landed. Standing workers are only `infra` under Build and an owner the same files earned by two queue returns in a week.
_Avoid_: Build's feature (features are not Build-only from 0.10.0).

**Publish**:
The push of a unit's branch and the opening of its PR after its done passed the gate.

**Merge queue**:
A project's FIFO of approved PRs (`orche queue`), tested one at a time on top of the newest base and landed on green by the integrator.
_Avoid_: integration branch.

**Entry**:
One PR in the merge queue, pinned to the head SHA that was approved.

**Integrator**:
The model-free process (`orche queue run <p>`) that tests and lands entries in its own checkout (`ORCHE_HOME/queue/<p>/checkout`, a clone, never a unit's worktree); one per project.

**Candidate**:
The merge commit of an entry's head onto the fetched base (`git merge --no-ff`), which the gate tests.

**Gate**:
`scripts/verify/ci.sh` plus the entry's committed VERIFY scripts, run on the candidate (or on the base alone for main's health) with a clean environment and one timeout.

**Landing**:
The integrator's `gh pr merge --match-head-commit <head>` of a green candidate's PR, then the proof that the landed commit has the base and the head as parents and the candidate's tree.
_Avoid_: merging by hand.

**Return**:
An entry leaving the queue red, conflicting or timed out; its writer gets an AMEND.
_Avoid_: reject.

**Closed queue**:
The queue after the base itself failed its gate (`main-red`) or a landing failed its proof (`proof`). A main-red closure lets only `--first` entries test until main is green again (a `--first` entry landed, or main passed its gate); a proof closure takes nothing, `--first` included, until `orche queue resume <project>`.

**Checklist**:
The eight lines a head review answers: 1 ACCEPT met by evidence, 2 VERIFY committed and passing at the head, 3 inside SCOPE, 4 no `[skip ci]` on code, 5 every pre-review [act] finding fixed or rebutted, 6 no other PR or feature on the same paths, 7 not high risk, 8 within `review.pane_lines` and not TIER hard. A failed line is `- N: why`.
_Avoid_: rubric (that is the grader's).

**Head review**:
The headless, read-only traffic-control review with the writer's head's persona (Build's for PR entries) and the checklist.
_Avoid_: Build review (any head reviews its own workers); pane review (that is the head reading the PR itself).

**Usage hold**:
A vendor's pause after a usage or rate limit, across projects, until its reset (`ORCHE_HOME/flow/usage-<vendor>.json`, `lib/orche/flow/usage.py`); the units it stopped are held (a quiet `info`, never `failed`) and the heartbeat re-runs them after it.
_Avoid_: rate-limit pause, project pause (the limit belongs to the vendor account, not to a project).

**Ladder**:
The TIER → model and effort table for headless attempts (config `ladder`); a **rung** is one row; **escalation** re-runs a failed mechanical attempt one rung up.

**Attempt**:
One model call inside a run (work, escalation, rework, review, build-review); the run's history lines record each one.

**Scale preset**:
A named set of caps (`default`, `20`, `30`) applied with `orche hr scale`.

**Setup report**:
`<project>/.orche/SETUP.md`, written by `orche init` (and `--refresh`): "Orche is set up", the install banner, what was made, how Orche works, what runs now, and the "Any time" list of optional features with the owner words that switch each on (`lib/orche/guide.py`). Main reports it after the first setup, as its first message: the banner as it is, then the rest in the owner's language; `orche doctor` ends with the same list.
_Avoid_: setup note (that is the five-line pointer to Main), onboarding summary.

**Main**: Per-project orchestrator session; decides, never codes

**Division**: Long-lived role session with its own worktree: R&D, Research, Build, GTM, Ops

**HR**: The one module (`lib/orche/hr/`) that performs every unit transition and alone writes the registry; also the `hr` agent that runs its commands

**Transition**: A change of a unit's or project's registry record (§14.12)

**HR record**: Event, registry save, HR-log line, status line, in that order (HR sends no notification)

**Awake limit**: `limits.max_awake_sessions`; active divisions and features count, Main does not

**Stage gate**: Ops stays dormant while the project is `building`

**Revision (rev)**: The number on a brief's first line; each AMEND writes the next one and keeps every revision

**STANDING.md**: Numbered standing orders auto-prepended to every brief; a worker's prompt carries a long list cut to the orders its task needs

**Inbox pointer**: Small JSON written by a worker on completion; references the report file

**Drain**: Injecting pending inbox pointers at the recipient's next prompt; held notes wait for a drain trigger (R-INBOX-2/3)

**Ledger**: `ORCHE_HOME/ledger/<proj>.tsv` (exported to `docs/LEDGER.tsv`); PR + SHA + verdict rows defining completion

**Verdict**: `live-ui-verified`, `unit-test-verified`, `type-check-only`, `verifier-blocked`, `verifier-failed`

**Rubric**: Per-repo grading criteria used by the separate-context grader

**Memory-save ritual**: Updating STATUS.md and DECISIONS.tsv (and HANDOFF.md) before a unit-end `/clear`

**HANDOFF.md**: Fixed-section note that a resumed session treats as authoritative

**TIER**: `mechanical` / `standard` / `hard`; routes the executor and effort (§4.8); a headless unit worker keeps its registry model and takes effort only (§14.10)

**Finish predicate**: Script that exits 0 when an autonomous run is done

**Escape hatch**: Condition under which an autonomous run stops and reports

**Always-pause**: Actions that always need user approval

**Final report**: Main's one complete report per request, written once at the lineage close it does not continue, from LINEAGE.md: the result first, one sentence per brief Main sent (what changed, where, checked or not), what failed or is unverified, then decisions (each as a decision reply); plain words in the owner's language, no unit ids or glyphs; it ends `DONE:` or the open `OWNER:` line. A wake with more than its own reports unseen gets the whole report instead; every other wake the status line (`RUNNING:` alone) or one decision (`OWNER:`)

**Decision reply**: Main's reply when only the owner can decide or do something new: at most twelve lines that are enough for someone who is no developer and reads nothing else (what it is about as the product's users see it, what each choice changes, costs and whether it can be undone, the recommendation, what happens without an answer), one decision, ending `OWNER:`. The reports write their open decisions the same way

**Whole report**: Main's reply when Orche's block lists what the owner has not seen (`## The owner has not seen this yet`, `lib/orche/flow/unseen.py`): it covers every line of that list, also what Main already reported, because the owner reads only the newest reply. Seen: the owner typed in Main, or opened its workspace in Orca, after a reply that told it

**News for the owner**: a report in Main's inbox that no unit of the project sent and that the owner has to hear (`addons.note(tell=True)`, marked `TELL THE OWNER`), such as the reply of the same project's Main on another machine. Main's reply always tells it, and it counts as unseen until one did (R-ADDON-5).

**Kept replies**: `flow/<p>/replies.jsonl`, Main's newest replies for a reader outside its window (R-VIS-8).

**Stage**: `building` or `public`; gates the Ops division

**Project card**: `PROJECT_CARD.md`, ≤2K-token summary for other projects

**Keymaster**: Model-free secrets broker (`orche secret`)

**Janitor**: State-based cleanup tool (`orche janitor`)

**GRAVEYARD**: Ledger of removed things with restore locations

**Jev**: External typed-decision model (Choice/Score/Noul) used only for gating

**Orca**: Desktop multi-agent manager: repos, worktrees, terminals, orchestration mail, automations

**Dormant**: Role exists in registry with no running panel; costs nothing (never started)

**Paused**: Role was put to sleep; its session resumes with `orche wake`

**Onboarding**: Worktree exists but onboarding has not finished; re-running the command resumes it

**Retired**: Role removed; worktree gone; session archived

## Relationships

- A project has one Main, divisions and (under their heads) workers; each is a **Member**. The **Liaison** is a *sealed* **Headless call**, not a Member.
- An **Identity** names at most one Member; a **Place** names at most one project and one unit worktree.
- A **Target** receives **Units**; a **Recipient** receives pointers.
- A **Unit** is carried out by one **Unit worker** per run.
- A Unit worker is a **Headless call** in the *project* **Call context**. An intake sweep is *sealed*; a triage classification is *blank*.
- The target's registry record gives a Unit worker its model; the Unit's TIER gives its **Effort**.
- A **Dispatch block** becomes a **Brief** (revision 1) or the next **Revision** of one (AMEND); a STOP writes nothing.
- A **Unit** has one **Unit folder** and one **Brief** with one or more **Revisions**; a pointer's `brief_rev` names one Revision.
- A **Claim** comes from one **Member**, the identity of the session (in a run, the target).
- The **Done gate** turns a Claim into a **Proof**. Only a **Ledger-gated member**'s Proof can have missing items.
- A **Unit** has zero or more **Runs**; each holds one **Run slot** through its **Run lock** and leaves one pointer and one **Run record**.
- A **STOP marker** stops the Run of its unit that was requested before it.
- A **Lost run** is filed from its Run lock and may leave a **Pending sweep**.
