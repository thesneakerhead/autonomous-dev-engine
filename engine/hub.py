"""Feedback hub — a tiny service other apps POST user feedback to.

Frontend apps embed `sdk/feedback.js` (one project key each) → it POSTs here →
we store a ticket and (optionally) mirror to Slack/Telegram. The DB is the source
of truth; notifiers are pluggable and degrade silently when unconfigured. The
triage step reads `/api/tickets?status=new` and writes classifications back.
"""
import json
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import store

app = FastAPI(title="feedback-hub")
# the SDK is embedded cross-origin in other apps' pages → allow browser POSTs
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
SDK = os.path.join(os.path.dirname(__file__), os.pardir, "sdk", "feedback.js")


def _notify(text):
    """Best-effort mirror to Slack/Telegram. Silent no-op if env is unset."""
    import urllib.request
    slack = os.environ.get("SLACK_WEBHOOK_URL")
    if slack:
        try:
            urllib.request.urlopen(urllib.request.Request(
                slack, data=json.dumps({"text": text}).encode(),
                headers={"Content-Type": "application/json"}), timeout=8)
        except Exception:
            pass
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            urllib.request.urlopen(
                f"https://api.telegram.org/bot{tok}/sendMessage?chat_id={chat}&text={text[:300]}", timeout=8)
        except Exception:
            pass


@app.get("/sdk/feedback.js")
def sdk():
    return FileResponse(SDK, media_type="text/javascript")


@app.post("/feedback")
async def feedback(request: Request):
    body = await request.json()
    if not body.get("project") or not body.get("message"):
        return JSONResponse(status_code=400, content={"error": "project and message required"})
    con = store.connect()
    tid = store.add_ticket(con, body["project"], body.get("kind", "bug"),
                           body["message"], body.get("rating"), body.get("context"))
    _notify(f"[{body['project']}] {body.get('kind', 'feedback')}: {body['message'][:160]}")
    return {"ok": True, "ticket": tid}


@app.get("/api/tickets")
def tickets(status: str = None, project: str = None, limit: int = 50):
    con = store.connect()
    where, params = [], []
    if status:
        where.append("status=?"); params.append(status)
    if project:
        where.append("project=?"); params.append(project)
    sql = "SELECT * FROM tickets" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ?"
    return {"tickets": store.rows(con, sql, (*params, limit))}


@app.post("/api/tickets/{tid}/triage")
async def writeback(tid: int, request: Request):
    body = await request.json()
    con = store.connect()
    fields = {k: body[k] for k in ("category", "severity", "summary", "diagnosis",
                                   "status", "backlog_id", "duplicate_of") if k in body}
    if fields:
        sets = ", ".join(f"{k}=?" for k in fields)
        con.execute(f"UPDATE tickets SET {sets}, triaged=strftime('%s','now') WHERE id=?",
                    (*fields.values(), tid))
        con.commit()
    return {"ok": True}
