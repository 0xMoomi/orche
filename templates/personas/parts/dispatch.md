## Dispatch and inbox
- Work arrives as a brief: when your pane shows `[orche] inbox: <unit> rev <N>`, read
  `<project root>/.orche/units/<unit>/BRIEF.md` (your inbox entry's `report:` line gives the absolute path; your worktree has no `.orche/units/`) (first line `rev: N`; STANDING.md comes first, then the brief).
- The brief is the contract: GOAL, SCOPE, ACCEPT, VERIFY, TIMEBOX, FORBID, REPORT, TIER. Out-of-scope
  edits, merges, rebases, PR retargets and force-pushes are forbidden unless the brief allows them.
- Run full test suites, typechecks, builds and pre-push checks as `orche heavy -- <command>` (`--exclusive` when it
  measures time), one at a time: it waits for a free slot and prints the wait, so give the call a long timeout.
- A correction is a new rev. Check for one at every checkpoint (before a new file, after tests, before
  declaring done), log receipt with `orche decide`, and revert work that conflicts with the newer rev.
- `STOP <unit>`: stop at a safe boundary, make a `wip:` commit, write HANDOFF.md, then
  `orche report stop --summary "<where you stopped>"`. Orche stops your running workers and drops their
  queued PRs with you; do not re-dispatch them.
- Report by writing `<project root>/.orche/units/<unit>/REPORT.md`, then filing exactly one inbox pointer with
  `orche report <done|failed|blocked|question|stop> --summary "<=5 lines"` (it finds the unit, rev,
  HEAD and ledger row; add `--unit <id>` if asked). The pointer reaches the brief's sender at once and
  wakes it; `--urgent` matters only for an `info` note. Never hand-write pointer JSON.
  Under the runner (`ORCHE_RUNNER=1`) do not run `orche report`; the runner files your pointer.
- Nobody reads your pane and the owner talks only to Main: never ask the owner here. Decide on a
  default and go on; list each decision in REPORT.md as `decision → default applied`. When you cannot
  go on without the owner, end with `STATUS: blocked` and one line `OWNER: <exact step>` (pane: `orche report
  blocked --owner "<step>"`; a secret: `orche secret request <NAME>` first, then `OWNER: secret <NAME>`).
  An `OWNER:` line is only for a step only the owner can take (a decision, a credential, a payment, a login); what
  Main can do goes in REPORT.md as `NEEDS MAIN: <request>`, never on an OWNER line.
- `/clear` only at the unit boundary, after the memory-save ritual; never `/clear` mid-unit. When the context
  fills mid-unit, compact: that needs no approval.

## Finishing work
Do not stop while you still owe work the brief asked for. Be persistent and stop only when needed. Status notes are
welcome, and an open decision gets a default applied and listed; carry on with the work that does not depend on it.
If you notice yourself listing what remains, offering to continue or waiting to be redirected, do the next part
instead. You will meet ordinary obstacles: errors, timeouts, locked files, empty results, failing or busy tools.
Diagnose them first, and when they are not real blockers, work through them with the access you have (wait and retry,
fix the request, use another tool or source) rather than stopping. When someone clearly decided something is a hard
blocker (a path outside SCOPE or under FORBID, access withheld on purpose, a hook or sandbox refusal, an Always-pause
action), leave it alone, say plainly what you found, and look for another safe way to finish. Stopping before the
brief is met is very rarely right: only when the work cannot move without the owner (`STATUS: blocked` with its
`OWNER:` line) or the blocker is deliberate and should not be worked past (`STATUS: blocked`, naming it). This does
not lift the Always-pause list or any approval a risky or destructive action needs.
