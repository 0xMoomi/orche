# Orche FAQ

Short answers; [spec](spec.md) has the rules behind each one.

## Is Orche a harness or an orchestrator?

An orchestration layer. Claude Code is the harness: one agent's loop, tools, hooks and context.
Orca manages repos, worktrees and terminal panes. Orche sits on top of both and decides who does
what, how work is handed over (`orche dispatch` briefs, inbox pointers), and when it counts as done (a
verification-ledger row). It ships as a Claude Code plugin (agents, skills, hooks) plus the
`orche` CLI; it does not replace or wrap Claude Code.

## Why `/clear` at unit boundaries instead of compacting?

Compact asks a model to summarize; what it drops is uncontrolled, it costs an extra call, and the
context keeps growing. Orche keeps memory in files the owner writes on purpose: the persona
(`.claude/agents/<session>.md`), `.orche/STANDING.md`, the unit's `CHARTER.md`, `STATUS.md`,
`DECISIONS.tsv` and `HANDOFF.md`, inbox pointers, and transcripts that are kept (and archived on
retire, never deleted). After `/clear` or a resume, the SessionStart hook re-injects them. The
Stop hook refuses a `STATUS: done` claim until `STATUS.md` was updated in the session.

## How do corrections work?

Tell Main, in plain words and in your language ("pages unit: don't change fonts"). Main issues
`AMEND <unit> rev N` with `SUPERSEDES rev N-1: <what>`; the hook writes `BRIEF.md` rev N (history
in `BRIEF.rev<N>.md`) and the worker goes on with it in the same conversation: it still knows the files it
read and what it tried. The same holds after its time ran out, after a usage limit and after a crash. A
report carrying an older `brief_rev` never approves the newer revision. "Stop that" becomes `STOP <unit>`. For a
rule that should hold from now on, tell Main "from now on always …" (it runs
`orche hr correct <proj> --text "..."`, a numbered standing order).

## How do I address another project?

Put its name or alias in square brackets, e.g. "What changed in [app] lately?". Candidates are
a closed list: registered projects and their aliases (`orche init --aliases`). Main echoes
`Understood: source = <project>, output = <project>` and asks one line when it is ambiguous.
Questions go through the project cards (`orche card <proj>`) and `orche ask <proj> "…"`; work requests become
an `external-request` pointer in the other Main's inbox, which its user confirms. Do not use
`@`: in Claude Code it mentions a session, so Orche never uses it for projects.

## What wakes Main?

A report that wakes (a `done`, `failed`, `blocked` or `question`, for example) makes Orche wake
Main's pane, as described below. When Main next takes a prompt, the
UserPromptSubmit hook injects urgent pointers right away (flag `urgent`, or status `failed`,
`blocked`, `question`, `stop`, `external-request`) and holds the rest until a drain point: a
prompt starting with `[drain]`, a status question, 4 or more pending pointers, or one older than
90 minutes. A dispatch addressed to Main (for example from another project) also wakes Main's
pane with an `[orche] inbox: <unit> rev <N>` line. Orche wakes a pane by writing its wake file,
which the pane's own hook turns into a turn; it types the line only for a pane that does not
watch that file yet. With Jev enabled, it may mark a pointer
urgent, never the reverse.

## Why is Ops dormant?

Ops handles monitoring, incidents, releases and backups, which only matter once real users
exist. The setup leaves Ops unchecked by default; check it in the `orche init` checklist (or add it later
with `orche init <proj> --divisions <current>,ops`). New projects start at stage `building`, and Ops
cannot be woken while a project is in that stage (`orche init --wake ops` is refused). To go live, tell Main (it asks once, then runs
`orche stage set <proj> public --yes`): it records the stage, wakes Ops and prints the Ops
checklist. "Back to building" runs `orche stage set <proj> building --yes`; Ops' files stay.

## What does the Janitor never touch?

Onboarding units; `.env*` files; `memory/` and agent-memory directories; the registry and cards;
ledger, GRAVEYARD, DECISIONS, STATUS, HANDOFF and CHARTER files; the project's main checkout. Dirty
or live checkouts are reported as skips, not cleaned. Only state retires things (`retired`, a
GRAVEYARD row, `orche discard`, a worker whose work landed, once nothing is live or uncommitted in
it; the merge queue retires it right at landing); a worktree Orche does not know goes once its branch
landed, it is clean, holds no `.env` and was not written for a day (`git worktree remove`, never
forced; the branch stays); age touches only regenerable artifacts. Dependencies and build output git
ignores (`node_modules`, `.next`, `dist` and the like) of a unit quiet 7 days are deleted outright when
that really frees at least 100 MB (files shared with a package store do not count), since a reinstall
or rebuild brings them back; build output is protected only where it holds a `.env` file. Sessions are archived, never deleted; other files go to a 30-day trash
with `orche janitor undo`. It stays a dry run until you tell Main to turn the janitor on (it runs
`orche janitor enable`).

## How does Keymaster keep secrets out of transcripts?

Agents only know secret names. An agent runs `orche secret request NAME --env dev --why "..."`, which
notifies you; tell Main to hand it over (it runs `orche secret fill`, never the value in chat) and you paste the value into a dialog that runs outside the agent, and Keymaster stores it in GCP
Secret Manager, Vercel, GitHub or the keychain, passing it on stdin, never argv, then clears the
clipboard. Processes get values via `orche secret run -- <cmd>`, injected into that process only.
A PreToolUse gate denies `.env*` reads and environment dumps; `orche secret redact-transcripts`
cleans up old leaks after a backup.

## What is Jev, and why is it off by default?

Jev is an external, fast model for typed decisions (choice, score, true/false). Orche can use it
to decide whether a report should interrupt Main. It is never used for code. It is off because
it sends (masked, code-stripped) text off the machine, has no published independent evaluation
or SLA, and must first pass offline validation on your own data: `orche jev eval extract`,
label in a separate session, `orche jev eval run`, `orche jev eval report`. Then tell Main
to turn Jev on (it runs `orche jev enable`). Calls time out after 1 s and fail open.

## What does `orche init` leave in my repo, and what should I commit?

Nothing: `orche init` (and `orche init --refresh`) adds every Orche file to the repository's
`.git/info/exclude`: `.orche/` (STANDING.md, the project marker, briefs and reports, the setup
report), `.claude/settings.local.json`, the units' personas (`.claude/agents/div-*.md`,
`.claude/agents/feat-*.md`) and the template files `PROJECT_CARD.md`, `docs/RUBRIC.md`,
`docs/GRAVEYARD.md`, `docs/LEDGER.tsv` and `.env.example`. They never keep the main checkout dirty.
A file your project already committed stays tracked (git applies exclude to untracked files only).
Unit memory in each worktree (`.orche/div/<name>/`, `.orche/feat/<name>/`) is the unit's choice;
it is archived when the unit retires. Existing files are never overwritten.

## Why did my PR merge without me?

Every PR passes two checks before it lands. First the head review, then the
merge queue gate: `scripts/verify/ci.sh` plus the brief's VERIFY, run on top of the current main. When all are green the
queue merges it. A second-vendor cross-check runs only when someone asks for one. Set `queue.land: owner` and each PR waits for your approval instead: tell Main to merge the waiting PRs (it runs
`orche queue approve <p> --all`).
A merge deploys only if your host deploys main. Orche never merges with `--admin` and never force-pushes.

## How many agents can run at once?

Tell Main in your language ("up to 20 agents", "30"): it asks the scale question and runs `orche hr scale <preset>`.

| Preset | max_parallel | total | min_free_mb | feature_min_free_disk_mb | feature panes | about |
|---|---|---|---|---|---|---|
| default | 4 | 8 | 2048 | 2048 | off | — |
| 20 | 12 | 16 | 2048 | 8192 | off | $40/h |
| 30 | 20 | 24 | 3072 | 10240 | off | $60/h |

A run waits while free memory is below `min_free_mb` (RAM), and `orche feat new` refuses while free disk is below
`feature_min_free_disk_mb`. Workers run headless without panes in every preset; `orche feat wake` opens one.

With a Claude subscription (Max), many agents share one usage window and soon reach it. Orche then holds that vendor
until the window resets and re-runs the held work. An API key or Codex keeps going meanwhile.

## Which model does each division use?

Each division has its own model: Claude by default, Codex optional (headless only). The recommended models:

| Kind | Model | Why |
|---|---|---|
| `rnd` | Opus 5.6 | prototypes and spikes: the strongest reasoning |
| `research` | Sonnet 5.6 | sourced summaries at half Opus's price |
| `build` | Opus 5.6 | integration, tests and the ledger: correctness first |
| `gtm` | Sonnet 5.6 | launch copy and content |
| `ops` | Sonnet 5.6 | runbooks and checklists (dormant until stage public) |
| `design` | Opus 5.6 | UI, UX and design calls |
| `content` | Sonnet 5.6 | blog posts, docs and social copy |
| your own | Opus 5.6 | an unknown charter: the strongest model |

Any division can also be moved to Opus 5.6, Sonnet 5.6, Codex or Fable 5.2, the most capable model, which costs
twice Opus 5.6 per token. Tell Main "switch research to Sonnet" and it changes one with `orche hr model`.

Main itself runs Opus 5.6 at xhigh effort by default: its pane command pins both, since Opus 5.6 starts at medium and
the `effortLevel` setting does not reach it; `/model` or `/effort` in Main's pane still wins until the pane is reopened.
Tell Main "run Main on Fable at high effort" and it records that for the project (`orche hr model <project> main`);
the next time Main's pane opens it starts on that model. `orche metrics` shows what each role spends.

## What is team mode?

A repository that declares its team plugin and that plugin's own marketplace in `.claude/settings.json` runs in team mode:
push, pull request and merge wait for your word. Say "install the team plugin" and Main follows the repository's own setup
guide. A repository that already follows a team workflow (PRs to develop, `dev/des-47` branches, Entire) is read at setup;
nothing to configure.

## Can I start in an empty folder?

Yes. Orche asks whether to create the repository there (GitHub, private by default) and which preset fits, with the
recommended answers first.
