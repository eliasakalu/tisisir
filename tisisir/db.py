"""One small layer over SQLite (your computer) and Postgres (hosting).

Queries are written once, with ? marks. The few words that differ are translated here.
"""
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager

from flask import current_app, g

# AUTOINCREMENT matters: without it SQLite reuses the ID of a deleted user, and an old
# session could then open a new person's account. Postgres never reuses IDs.
SCHEMA = """
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, kind TEXT NOT NULL, tin TEXT,
  licence_no TEXT, purpose TEXT, claims TEXT NOT NULL DEFAULT '[]', contact TEXT, security_contact TEXT,
  live_redirect TEXT, created REAL NOT NULL, docs_status TEXT NOT NULL DEFAULT 'draft', docs_note TEXT,
  launch_status TEXT NOT NULL DEFAULT 'none', launch_note TEXT, live_client_id TEXT, simulated INTEGER NOT NULL DEFAULT 0, demo TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  pw TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('partner','staff')), case_id INTEGER REFERENCES cases(id), demo TEXT);
CREATE TABLE IF NOT EXISTS stages(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL REFERENCES cases(id),
  stage TEXT NOT NULL, started REAL NOT NULL, finished REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_stage ON stages(case_id, stage) WHERE finished IS NULL;
CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL REFERENCES cases(id),
  at REAL NOT NULL, outcome TEXT, decided REAL, by_rules INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL REFERENCES cases(id),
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
CREATE TABLE IF NOT EXISTS traces(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, client_id TEXT, sim INTEGER NOT NULL DEFAULT 0,
  step TEXT NOT NULL, ok INTEGER NOT NULL, error TEXT, facts TEXT NOT NULL, findings TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL REFERENCES cases(id), text TEXT NOT NULL,
  at REAL NOT NULL, answer TEXT, source TEXT, answered REAL, answered_by TEXT, helpful INTEGER, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kb_extra(id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL, answer TEXT NOT NULL,
  added_by TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, stage TEXT NOT NULL, days REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, who TEXT NOT NULL, what TEXT NOT NULL, case_id INTEGER);
CREATE TABLE IF NOT EXISTS attempts(key TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS traces_case ON traces(case_id, id);
CREATE INDEX IF NOT EXISTS stages_case ON stages(case_id);
CREATE INDEX IF NOT EXISTS attempts_key ON attempts(key, at);
"""


def is_postgres(url):
    return url.startswith(("postgres://", "postgresql://"))


def now():
    return time.time()


class Postgres:
    """Enough of the sqlite3 connection interface for this app."""

    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        # Hosted poolers share connections between clients, which breaks prepared statements.
        self.raw = psycopg.connect(url, row_factory=dict_row, connect_timeout=10, prepare_threshold=None)
        self.commit, self.rollback, self.close = self.raw.commit, self.raw.rollback, self.raw.close

    def execute(self, sql, args=()):
        if sql.startswith("INSERT OR IGNORE"):
            sql = sql.replace("INSERT OR IGNORE", "INSERT", 1) + " ON CONFLICT DO NOTHING"
        return self.raw.execute(sql.replace("%", "%%").replace("?", "%s"), args)


def connect(url):
    if is_postgres(url):
        return Postgres(url)
    c = sqlite3.connect(url, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c


def get():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def init(url):
    if is_postgres(url):
        c = connect(url)
        sql = re.sub(r"\bid INTEGER PRIMARY KEY AUTOINCREMENT\b", "id SERIAL PRIMARY KEY", SCHEMA)
        sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql).replace(" BLOB ", " BYTEA ")
        # Several servers can start at once. The lock lets one of them create the tables.
        c.execute("SELECT pg_advisory_xact_lock(7423190)")
        for stmt in filter(str.strip, sql.split(";")):
            c.execute(stmt)
        c.commit()
        c.close()
        return
    os.makedirs(os.path.dirname(os.path.abspath(url)), exist_ok=True)
    c = connect(url)
    c.executescript(SCHEMA)
    c.commit()
    c.close()
    os.chmod(url, 0o600)


def one(sql, *a):
    return get().execute(sql, a).fetchone()


def all(sql, *a):
    return get().execute(sql, a).fetchall()


def do(sql, *a):
    cur = get().execute(sql, a)
    if not g.get("batch"):
        get().commit()
    return cur


def insert(table, **cols):
    """Insert one row and return its id. Table and column names always come from our own code."""
    marks = ",".join("?" * len(cols))
    row = get().execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({marks}) RETURNING id", tuple(cols.values())).fetchone()
    if not g.get("batch"):
        get().commit()
    return row["id"]


@contextmanager
def together():
    """Make several writes succeed or fail as one."""
    g.batch = True
    try:
        yield
        get().commit()
    except BaseException:
        get().rollback()
        raise
    finally:
        g.batch = False


def audit(who, what, case_id=None):
    do("INSERT INTO audit(at,who,what,case_id) VALUES(?,?,?,?)", now(), who, what, case_id)


def setting(k, make):
    """Read a setting, creating it once. Safe if two servers race."""
    row = one("SELECT v FROM settings WHERE k=?", k)
    if not row:
        do("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", k, make())
        row = one("SELECT v FROM settings WHERE k=?", k)
    return row["v"]


def js(v):
    return json.dumps(v, ensure_ascii=False)
