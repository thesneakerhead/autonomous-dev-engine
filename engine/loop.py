"""One engine iteration for one project.

Each run ships at most ONE change as a *proposal* on a branch — it never merges to
the base branch. The pipeline:

  backpressure check → pick backlog item (steered by the human's objectives)
  → isolated worktree off base → run the coding agent → verify → commit + record a
  pending proposal (or discard on failure) → tear down the worktree.

A human reviews pending proposals; `applier.py` merges the approved ones.
"""
import os
import re
import time

from . import agent, store, worktree

PROMPT = os.path.join(os.path.dirname(__file__), os.pardir, "prompts", "engine.md")


def _render(template_path, ctx):
    with open(template_path) as f:
        text = f.read()
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text


def _slug(title):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-")[:40] or "change"


def run_iteration(con, project):
    """`project` is a config dict: key, repo_path, base (branch), agent_cmd (list),
    verify_cmd (list, optional), pending_cap (int). Returns a result dict."""
    key = project["key"]
    repo = project["repo_path"]
    base = project.get("base", "main")
    cap = project.get("pending_cap", 6)

    pending = store.proposals(con, key, "pending")
    if len(pending) >= cap:
        return {"status": "backpressure", "pending": len(pending),
                "note": f"{len(pending)} proposals awaiting review (cap {cap}) — reviewer is the bottleneck"}

    objs = store.objectives(con, key)
    items = store.open_backlog(con, key)
    if not items:
        return {"status": "no-work", "note": "backlog empty — nothing open to build"}

    # objective-steered pick: the top-priority open item (objectives are surfaced to
    # the agent in the prompt so its implementation advances the north star).
    item = items[0]
    store.set_backlog_status(con, item["id"], "in_progress")

    branch = f"feat/{_slug(item['title'])}"
    wt = worktree.create(repo, branch, base)
    try:
        prompt = _render(PROMPT, {
            "project": project.get("name", key),
            "repo": repo,
            "objectives": "\n".join(f"  {o['priority']}. {o['text']}" for o in objs) or "  (none set)",
            "title": item["title"],
            "rationale": item["rationale"] or "",
        })
        ok, out = agent.run(project["agent_cmd"], prompt, cwd=wt,
                            timeout=project.get("timeout", 1800),
                            stdin_prompt=project.get("stdin_prompt", False))

        if not ok or not worktree.has_changes(wt):
            store.set_backlog_status(con, item["id"], "open")  # let it be retried
            store.event(con, key, "engine", "no-op", f"item {item['id']}: {out[:200]}")
            return {"status": "no-op", "item": item["title"], "agent_ok": ok}

        # verify in the sandbox before proposing anything
        if project.get("verify_cmd"):
            import subprocess
            v = subprocess.run(project["verify_cmd"], cwd=wt, capture_output=True, text=True)
            if v.returncode != 0:
                store.set_backlog_status(con, item["id"], "open")
                store.event(con, key, "engine", "verify-failed",
                            f"item {item['id']}: {(v.stdout + v.stderr)[-300:]}")
                return {"status": "verify-failed", "item": item["title"]}

        worktree.commit_all(wt, f"{item['title']}\n\n{item['rationale'] or ''}")
        stat = worktree.diffstat(wt, base)
        store.set_backlog_status(con, item["id"], "done")
        pid = store.add_proposal(con, key, item["id"], item["title"], branch, out[-1500:], stat)
        store.event(con, key, "engine", "proposal", f"#{pid} {branch} :: {stat}")
        return {"status": "proposed", "proposal_id": pid, "branch": branch,
                "item": item["title"], "diffstat": stat}
    finally:
        worktree.remove(repo, wt)  # branch persists for review; sandbox is discarded
