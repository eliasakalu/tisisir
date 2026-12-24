import json
import os
import sqlite3
import time

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  pw TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('partner','staff')), case_id INTEGER REFERENCES cases(id));
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, tin TEXT,
  licence_no TEXT, purpose TEXT, claims TEXT NOT NULL DEFAULT '[]', contact TEXT, security_contact TEXT,
  live_redirect TEXT, created REAL NOT NULL, docs_status TEXT NOT NULL DEFAULT 'draft', docs_note TEXT,
  launch_status TEXT NOT NULL DEFAULT 'none', launch_note TEXT, live_client_id TEXT, simulated INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS stages(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
  stage TEXT NOT NULL, started REAL NOT NULL, finished REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_stage ON stages(case_id, stage) WHERE finished IS NULL;
CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
  at REAL NOT NULL, outcome TEXT, decided REAL, by_rules INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
  doc TEXT NOT NULL, filename TEXT NOT NULL, body BLOB NOT NULL, checks TEXT NOT NULL, at REAL NOT NULL, dispute TEXT, UNIQUE(case_id, doc));
CREATE TABLE IF NOT EXISTS clients(client_id TEXT PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
  jwk TEXT, redirects TEXT NOT NULL DEFAULT '[]', sim INTEGER NOT NULL DEFAULT 0,
  key_at REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS auth_codes(code TEXT PRIMARY KEY, client_id TEXT NOT NULL, redirect_uri TEXT NOT NULL,
  challenge TEXT NOT NULL, person TEXT NOT NULL, claims TEXT NOT NULL, locales TEXT NOT NULL, nonce TEXT,
  at REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY, client_id TEXT NOT NULL, person TEXT NOT NULL,
  claims TEXT NOT NULL, locales TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS jtis(client_id TEXT, jti TEXT, at REAL, PRIMARY KEY(client_id, jti));
CREATE TABLE IF NOT EXISTS traces(id INTEGER PRIMARY KEY, case_id INTEGER, client_id TEXT, sim INTEGER NOT NULL DEFAULT 0,
  step TEXT NOT NULL, ok INTEGER NOT NULL, error TEXT, facts TEXT NOT NULL, findings TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), text TEXT NOT NULL,
  at REAL NOT NULL, answer TEXT, source TEXT, answered REAL, answered_by TEXT, helpful INTEGER, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kb_extra(id INTEGER PRIMARY KEY, question TEXT NOT NULL, answer TEXT NOT NULL,
  added_by TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, stage TEXT NOT NULL, days REAL NOT NULL, simulated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at REAL NOT NULL, who TEXT NOT NULL, what TEXT NOT NULL, case_id INTEGER);
CREATE TABLE IF NOT EXISTS attempts(key TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""


def now():
    return time.time()


def connect(path):
    c = sqlite3.connect(path, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c


def get():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def init(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = connect(path)
    c.executescript(SCHEMA)
    for table, col, kind in (("documents", "dispute", "TEXT"), ("clients", "key_at", "REAL NOT NULL DEFAULT 0")):
        if col not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:  # databases made before this column
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
    c.commit()
    c.close()
    os.chmod(path, 0o600)


def one(sql, *a):
    return get().execute(sql, a).fetchone()


def all(sql, *a):
    return get().execute(sql, a).fetchall()


def do(sql, *a):
    cur = get().execute(sql, a)
    get().commit()
    return cur


def audit(who, what, case_id=None):
    do("INSERT INTO audit(at,who,what,case_id) VALUES(?,?,?,?)", now(), who, what, case_id)


def setting(k, make):
    """Read a setting, creating it once. Safe if two workers race."""
    row = one("SELECT v FROM settings WHERE k=?", k)
    if not row:
        do("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", k, make())
        row = one("SELECT v FROM settings WHERE k=?", k)
    return row["v"]


def js(v):
    return json.dumps(v, ensure_ascii=False)
