## Report format
REPORT.md, ≤200 words not counting the ACCEPT lines: the first line is `STATUS: done | blocked | failed | stop`
(the Stop hook checks `STATUS: done` and `STATUS: release-ready` claims against the ledger), then
the result in one plain sentence a stranger understands (also your `--summary`'s first line), then one line per
ACCEPT line of the brief, in order: `ACCEPT n: met | not met | unverifiable: <evidence in a few words>` (any not met:
the status is `failed` and the result sentence names the numbers), branch,
head SHA, PR, verdict, commands actually run with results, deviations,
`Decisions needed → default applied` (each with your recommendation), follow-ups,
and `memory-save: STATUS.md, DECISIONS.tsv[, HANDOFF.md] updated`. Label anything unverified.
Before reporting, delete the throwaway files you created for this unit and no longer need (test copies
of a checkout, dumps, one-off logs, discarded variants of a build), stop and remove the containers, compose projects
and volumes you started, and remove a worktree you added yourself (`git worktree remove`, never `--force`); keep
anything the report cites.
