#!/usr/bin/env python3
"""Command-line entrypoint for the autonomous dev engine.

    python cli.py init
    python cli.py add-project --key demo --name "Demo" --repo /path/to/repo
    python cli.py objective --project demo --text "Ship a delightful onboarding" --priority 90
    python cli.py feedback --project demo --kind bug --message "Export button 500s"
    python cli.py triage --project demo
    python cli.py run --project demo          # one engine iteration → a proposal
    python cli.py proposals --project demo
    python cli.py approve --id 1
    python cli.py apply --project demo         # merge approved proposals
"""
import argparse
import json
import os

import yaml

from engine import applier, loop, store, triage

CONFIG = os.environ.get("ENGINE_CONFIG", "config.yaml")


def load_config():
    if not os.path.exists(CONFIG):
        return {"projects": {}}
    with open(CONFIG) as f:
        return yaml.safe_load(f) or {"projects": {}}


def project_cfg(cfg, key):
    p = (cfg.get("projects") or {}).get(key)
    if not p:
        raise SystemExit(f"project '{key}' not in {CONFIG}")
    return {"key": key, **p}


def main():
    ap = argparse.ArgumentParser(description="autonomous dev engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")
    p = sub.add_parser("add-project"); p.add_argument("--key", required=True); p.add_argument("--name", required=True)
    p.add_argument("--repo", required=True); p.add_argument("--url", default="")
    p = sub.add_parser("objective"); p.add_argument("--project", required=True); p.add_argument("--text", required=True); p.add_argument("--priority", type=int, default=50)
    p = sub.add_parser("feedback"); p.add_argument("--project", required=True); p.add_argument("--kind", default="bug"); p.add_argument("--message", required=True); p.add_argument("--rating", type=int)
    p = sub.add_parser("triage"); p.add_argument("--project")
    p = sub.add_parser("run"); p.add_argument("--project", required=True)
    p = sub.add_parser("proposals"); p.add_argument("--project", required=True); p.add_argument("--status")
    p = sub.add_parser("approve"); p.add_argument("--id", type=int, required=True)
    p = sub.add_parser("reject"); p.add_argument("--id", type=int, required=True)
    p = sub.add_parser("apply"); p.add_argument("--project", required=True)
    args = ap.parse_args()

    con = store.connect()
    cfg = load_config()

    if args.cmd == "init":
        print("store ready at", store.DB_PATH)
    elif args.cmd == "add-project":
        store.upsert_project(con, args.key, args.name, args.repo, args.url)
        print(f"project '{args.key}' registered (add its runtime config to {CONFIG})")
    elif args.cmd == "objective":
        oid = store.add_objective(con, args.project, args.text, args.priority)
        print("objective", oid, "added")
    elif args.cmd == "feedback":
        tid = store.add_ticket(con, args.project, args.kind, args.message, args.rating)
        print("ticket", tid, "created")
    elif args.cmd == "triage":
        print(json.dumps(triage.run_triage(con, args.project), indent=2))
    elif args.cmd == "run":
        print(json.dumps(loop.run_iteration(con, project_cfg(cfg, args.project)), indent=2))
    elif args.cmd == "proposals":
        for pr in store.proposals(con, args.project, args.status):
            print(f"#{pr['id']} [{pr['status']}] {pr['branch']}  {pr['title']}  ({pr['diffstat']})")
    elif args.cmd == "approve":
        store.set_proposal_status(con, args.id, "approved"); print("approved", args.id)
    elif args.cmd == "reject":
        store.set_proposal_status(con, args.id, "rejected"); print("rejected", args.id)
    elif args.cmd == "apply":
        print(json.dumps(applier.apply_approved(con, project_cfg(cfg, args.project)), indent=2))


if __name__ == "__main__":
    main()
