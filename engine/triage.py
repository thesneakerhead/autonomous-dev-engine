"""Triage new feedback tickets into actionable backlog items.

Triage *diagnoses* — it never writes app code. For each new ticket it assigns a
category/severity/summary/diagnosis and, when the ticket is a real bug or a
worthwhile feature, files a backlog item so an engine run can build the fix. You
can plug in an LLM (return JSON) via `triage_cmd`, or use the built-in heuristic.
"""
import json
import re
import time

from . import agent, store

_BUG = re.compile(r"\b(error|crash|broken|fail|failing|bug|can'?t|cannot|doesn'?t|won'?t|wrong|blank|nan|undefined)\b|[45]\d\d", re.I)
_FEATURE = re.compile(r"\b(add|please|would love|feature|support|wish|could you|option to|it'd be nice)\b", re.I)
_SPAM = re.compile(r"^\W*$|^(.)\1{6,}$")


def _heuristic(ticket):
    msg = ticket["message"] or ""
    if _SPAM.match(msg):
        return {"category": "spam", "severity": "low", "summary": "spam/empty",
                "diagnosis": "", "status": "dropped", "make_backlog": False}
    if _BUG.search(msg):
        return {"category": "bug", "severity": "high", "summary": msg[:80],
                "diagnosis": "Reported defect — needs reproduction and a fix.",
                "status": "backlogged", "make_backlog": True, "priority": 80}
    if _FEATURE.search(msg):
        return {"category": "feature", "severity": "medium", "summary": msg[:80],
                "diagnosis": "Requested capability — worth scoping.",
                "status": "backlogged", "make_backlog": True, "priority": 55}
    return {"category": "question", "severity": "low", "summary": msg[:80],
            "diagnosis": "", "status": "triaged", "make_backlog": False}


def _via_cmd(cmd, ticket, prompt):
    ok, out = agent.run(cmd, prompt + "\n\nTICKET:\n" + json.dumps(ticket), cwd=".", timeout=180)
    if not ok:
        return None
    m = re.search(r"\{.*\}", out, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def run_triage(con, project=None, triage_cmd=None, prompt=""):
    results = []
    for t in store.new_tickets(con, project):
        cls = (_via_cmd(triage_cmd, t, prompt) if triage_cmd else None) or _heuristic(t)
        backlog_id = None
        if cls.get("make_backlog") and cls.get("status") == "backlogged":
            backlog_id = store.add_backlog(
                con, t["project"], cls.get("summary") or (t["message"] or "")[:80],
                f"From user feedback: {t['message']!r}", cls.get("priority", 60), source="feedback")
        con.execute(
            "UPDATE tickets SET status=?, category=?, severity=?, summary=?, diagnosis=?, backlog_id=?, triaged=? WHERE id=?",
            (cls["status"], cls["category"], cls["severity"], cls.get("summary"),
             cls.get("diagnosis"), backlog_id, time.time(), t["id"]))
        con.commit()
        store.event(con, t["project"], "triage", "classified",
                    f"ticket {t['id']} -> {cls['category']}/{cls['severity']}"
                    + (f" -> backlog {backlog_id}" if backlog_id else ""))
        results.append({"ticket": t["id"], "category": cls["category"],
                        "severity": cls["severity"], "backlog_id": backlog_id})
    return results
