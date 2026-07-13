"""SQLite store — the source of truth for projects, human objectives, the build
backlog, agent proposals, and inbound feedback tickets. One file, no external DB,
so the whole engine runs anywhere.
"""
import json
import os
import sqlite3
import time

DB_PATH = os.environ.get("ENGINE_DB", "data/engine.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
  key TEXT PRIMARY KEY, name TEXT, repo_path TEXT, app_url TEXT, created REAL);

-- the human's ranked north-star; objectives outrank raw backlog priority
CREATE TABLE IF NOT EXISTS objectives(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, text TEXT,
  priority INTEGER DEFAULT 50, status TEXT DEFAULT 'active', created REAL);

-- work the engine can pick up; 'source' = feedback | engine | merge-conflict
CREATE TABLE IF NOT EXISTS backlog(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, title TEXT, rationale TEXT,
  priority INTEGER DEFAULT 50, source TEXT DEFAULT 'engine',
  status TEXT DEFAULT 'open',            -- open | in_progress | done | dropped
  created REAL);

-- one agent build = one proposal on a branch; a human approves, the applier merges
CREATE TABLE IF NOT EXISTS proposals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, backlog_id INTEGER,
  title TEXT, branch TEXT, summary TEXT, diffstat TEXT,
  status TEXT DEFAULT 'pending',          -- pending | approved | deployed | rejected
  created REAL, decided REAL);

-- inbound user feedback; triage classifies and (if actionable) files a backlog item
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, kind TEXT DEFAULT 'bug',
  message TEXT, rating INTEGER, context TEXT DEFAULT '{}',
  status TEXT DEFAULT 'new',               -- new | triaged | backlogged | duplicate | dropped
  category TEXT, severity TEXT, summary TEXT, diagnosis TEXT,
  backlog_id INTEGER, duplicate_of INTEGER, created REAL, triaged REAL);

CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, actor TEXT, action TEXT,
  detail TEXT, created REAL);
CREATE INDEX IF NOT EXISTS backlog_status ON backlog(project, status);
CREATE INDEX IF NOT EXISTS proposals_status ON proposals(project, status);
CREATE INDEX IF NOT EXISTS tickets_status ON tickets(project, status);
"""


def connect():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params).fetchall()]


def one(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return dict(r) if r else None


def event(con, ref, actor, action, detail=""):
    con.execute("INSERT INTO events(ref,actor,action,detail,created) VALUES(?,?,?,?,?)",
                (ref, actor, action, detail, time.time()))
    con.commit()


# ── convenience helpers used across the engine ────────────────────────────────
def upsert_project(con, key, name, repo_path, app_url=""):
    con.execute("INSERT INTO projects(key,name,repo_path,app_url,created) VALUES(?,?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET name=excluded.name, repo_path=excluded.repo_path, app_url=excluded.app_url",
                (key, name, repo_path, app_url, time.time()))
    con.commit()


def add_objective(con, project, text, priority=50):
    cur = con.execute("INSERT INTO objectives(project,text,priority,created) VALUES(?,?,?,?)",
                      (project, text, priority, time.time()))
    con.commit()
    return cur.lastrowid


def objectives(con, project):
    return rows(con, "SELECT * FROM objectives WHERE project=? AND status='active' "
                     "ORDER BY priority DESC, id", (project,))


def add_backlog(con, project, title, rationale, priority=50, source="engine"):
    cur = con.execute("INSERT INTO backlog(project,title,rationale,priority,source,created) VALUES(?,?,?,?,?,?)",
                      (project, title, rationale, priority, source, time.time()))
    con.commit()
    return cur.lastrowid


def open_backlog(con, project):
    return rows(con, "SELECT * FROM backlog WHERE project=? AND status='open' "
                     "ORDER BY priority DESC, id", (project,))


def set_backlog_status(con, bid, status):
    con.execute("UPDATE backlog SET status=? WHERE id=?", (status, bid))
    con.commit()


def add_proposal(con, project, backlog_id, title, branch, summary, diffstat):
    cur = con.execute("INSERT INTO proposals(project,backlog_id,title,branch,summary,diffstat,created) "
                      "VALUES(?,?,?,?,?,?,?)",
                      (project, backlog_id, title, branch, summary, diffstat, time.time()))
    con.commit()
    return cur.lastrowid


def proposals(con, project, status=None):
    if status:
        return rows(con, "SELECT * FROM proposals WHERE project=? AND status=? ORDER BY id DESC", (project, status))
    return rows(con, "SELECT * FROM proposals WHERE project=? ORDER BY id DESC", (project,))


def set_proposal_status(con, pid, status):
    con.execute("UPDATE proposals SET status=?, decided=? WHERE id=?", (status, time.time(), pid))
    con.commit()


def add_ticket(con, project, kind, message, rating=None, context=None):
    cur = con.execute("INSERT INTO tickets(project,kind,message,rating,context,created) VALUES(?,?,?,?,?,?)",
                      (project, kind, message, rating, json.dumps(context or {}), time.time()))
    con.commit()
    return cur.lastrowid


def new_tickets(con, project=None, limit=20):
    if project:
        return rows(con, "SELECT * FROM tickets WHERE status='new' AND project=? ORDER BY id LIMIT ?", (project, limit))
    return rows(con, "SELECT * FROM tickets WHERE status='new' ORDER BY id LIMIT ?", (limit,))
