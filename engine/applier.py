"""Merge approved proposals into the base branch — the only step that touches the
live branch, and only for changes a human explicitly approved.

If a proposal was approved but its base has since moved and the merge no longer
applies cleanly, we don't force it: the proposal is marked `rejected` and a
`merge-conflict` backlog item is filed so the engine rebuilds the same change
fresh on current `main` next run (a rebuild, not a duplicate).
"""
from . import store, worktree


def apply_approved(con, project):
    key, repo, base = project["key"], project["repo_path"], project.get("base", "main")
    done = []
    for p in store.proposals(con, key, "approved"):
        ok, detail = worktree.merge_branch(repo, p["branch"], base)
        if ok:
            store.set_proposal_status(con, p["id"], "deployed")
            store.event(con, key, "applier", "deployed", f"#{p['id']} {p['branch']}")
            done.append({"proposal": p["id"], "result": "deployed"})
        else:
            store.set_proposal_status(con, p["id"], "rejected")
            bid = store.add_backlog(con, key, p["title"],
                                    f"Rebuild — approved change no longer merges cleanly: {p['rationale'] if 'rationale' in p else ''}",
                                    priority=95, source="merge-conflict")
            store.event(con, key, "applier", "merge-conflict", f"#{p['id']} -> rebuild backlog {bid}: {detail}")
            done.append({"proposal": p["id"], "result": "merge-conflict", "rebuild_backlog": bid})
    return done
