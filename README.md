# Autonomous Dev Engine

**A framework for running coding agents as a continuous, self-serve dev team —
safely.** User feedback becomes triaged backlog items; per-project engine loops
then build **one change at a time in an isolated git worktree**, verify it, and
open it as a **proposal** for human approval. The engine never merges to your main
branch — a human does, and an applier handles the merge.

```
  users ──▶ feedback hub ──▶ triage ──▶ backlog ──▶ engine loop (per project)
   (SDK)      (tickets)     (diagnose)   (ranked)         │
                                                          ├─ pick item, steered by objectives
                                                          ├─ isolated git worktree off main
                                                          ├─ run the coding agent (pluggable)
                                                          ├─ verify (tests/lint) — discard if red
                                                          └─ commit branch → PENDING proposal
                                                                     │
                            human reviews ──approve──▶ applier ──merge──▶ main
```

It's the orchestration layer around whatever coding agent you already use
(`claude -p`, `aider`, your own) — turning "an agent that can code" into "a
supervised system that ships reviewed changes toward goals you set."

## Why it's built this way

Letting an agent loose on a repo is easy; doing it *without it becoming a liability*
is the hard part. Three design choices make it safe to run unattended:

1. **Isolated worktrees.** Every build happens in a throwaway `git worktree` off
   the base commit. The live checkout is never touched, a dirty tree never blocks a
   build, and a bad build is discarded by deleting a directory.
2. **Propose, never merge.** The engine's output is a branch + a `pending`
   proposal. A human approves; a separate applier merges. The agent has no path to
   `main`. Approved-but-stale changes that no longer merge cleanly are *rebuilt*
   fresh rather than force-merged.
3. **Objectives over impulse.** Each project has a human-ranked list of
   **objectives**. The loop steers every build toward the top objective and respects
   review-queue **backpressure** (stop proposing once N proposals await review — the
   reviewer, not the agent, is the bottleneck).

## What's in the box

| Component | Role |
|---|---|
| `engine/store.py` | SQLite source of truth: projects, objectives, backlog, proposals, tickets, events. |
| `engine/hub.py` + `sdk/feedback.js` | Feedback intake — a ~2 KB embeddable widget → tickets; Slack/Telegram mirrors (optional). |
| `engine/triage.py` | Turns new tickets into classified, actionable backlog items (heuristic, or plug in an LLM). |
| `engine/loop.py` | One engine iteration: pick → worktree → agent → verify → propose. |
| `engine/worktree.py` | Git-worktree isolation + safe merge. |
| `engine/agent.py` | Pluggable agent runner (any coding CLI) + a built-in demo agent. |
| `engine/applier.py` | Merges approved proposals; files rebuilds on merge conflicts. |
| `cli.py` | `init · add-project · objective · feedback · triage · run · proposals · approve · apply`. |

## Quickstart (no LLM required)

The built-in `demo` agent makes a tiny, verifiable change so you can watch the
whole pipeline run end-to-end, then swap in a real agent.

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml        # point `demo.repo_path` at a throwaway git repo

python cli.py init
python cli.py add-project --key demo --name Demo --repo /path/to/repo
python cli.py objective --project demo --text "Ship a delightful export experience" --priority 90

# user feedback → triage → backlog
python cli.py feedback --project demo --kind bug --message "CSV export button 500s on empty range"
python cli.py triage --project demo

# one engine iteration → a pending proposal on a branch
python cli.py run --project demo
python cli.py proposals --project demo

# human in the loop → merge
python cli.py approve --id 1
python cli.py apply --project demo
```

## Plugging in a real coding agent

In `config.yaml`, set `agent_cmd` to any CLI that edits the working directory from
a prompt (the rendered prompt is appended as the final argument, or piped on stdin
with `stdin_prompt: true`):

```yaml
projects:
  myapp:
    repo_path: /srv/myapp
    base: main
    agent_cmd: ["claude", "-p", "--dangerously-skip-permissions"]
    verify_cmd: ["pytest", "-q"]
    pending_cap: 6
```

The engine renders [`prompts/engine.md`](prompts/engine.md) with the project, the
selected backlog item, and the human's objectives, then runs the agent inside the
worktree. Whatever the agent leaves on disk is verified and (if green) proposed.

## Scheduling

Run engines on a cadence with cron or systemd timers — e.g. a triage pass every few
minutes and a build per project a few times a day:

```
# crontab
*/10 * * * *  cd /opt/dev-engine && python cli.py triage
0 2,13,19 * * *  cd /opt/dev-engine && python cli.py run --project myapp
0 9 * * *  cd /opt/dev-engine && python cli.py apply --project myapp
```

A launcher can also skip a run when there's nothing to do (empty backlog / feedback
queue) so you don't spend an agent invocation on an empty queue.

## Proposal lifecycle

```
open ──engine──▶ in_progress ──build+verify──▶ proposal: pending
                                                   │
                            human ──approve──▶ approved ──applier──▶ deployed
                                    └─reject──▶ rejected
                     merge no longer clean ──▶ rejected + rebuild backlog (source=merge-conflict)
```

## Design notes

- **Human-in-the-loop by construction.** There is deliberately no code path from
  agent output to `main`. Approval is a manual state transition.
- **Idempotent, resumable.** State lives in SQLite; a crashed run leaves a backlog
  item `in_progress` that the next run reclaims. Worktrees are always torn down.
- **Agent-agnostic.** The loop knows nothing about any specific model — it shells
  out. Swapping agents is a one-line config change.
- **Backpressure as a first-class signal.** Throughput is capped by review capacity,
  not agent speed, so the queue can't be flooded.

## Tech

Python stdlib + `git worktree` for the engine/CLI · FastAPI for the optional hub ·
SQLite (WAL) store · pluggable agent CLI · YAML config.

## License

MIT
