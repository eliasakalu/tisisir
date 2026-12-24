"""flask --app menged <command>"""
import csv
import random

import click
from werkzeug.security import generate_password_hash

from . import db, progress


def register(app):
    @app.cli.command("add-staff")
    @click.argument("email")
    @click.argument("name")
    @click.password_option()
    def add_staff(email, name, password):
        """Create a FaydaVerse reviewer account."""
        if len(password) < 10:
            raise click.ClickException("Use at least 10 characters.")
        db.do("INSERT INTO users(email,name,pw,role) VALUES(?,?,?,'staff')", email.lower(), name, generate_password_hash(password))
        click.echo("Added.")

    @app.cli.command("import-history")
    @click.argument("path", type=click.Path(exists=True))
    def import_history(path):
        """Load past stage durations from a CSV with the columns stage,days."""
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = [(r["stage"], float(r["days"])) for r in csv.DictReader(f)]
        bad = {s for s, _ in rows} - set(progress.LABELS)
        if bad or any(not 0 <= d < 1000 for _, d in rows):
            raise click.ClickException(f"Unknown stages {sorted(bad)} or impossible days. Use: {', '.join(progress.LABELS)}")
        db.do("DELETE FROM history WHERE simulated=1")  # real records replace the invented ones
        for s, d in rows:
            db.do("INSERT INTO history(stage,days,simulated) VALUES(?,?,0)", s, d)
        click.echo(f"Loaded {len(rows)} records.")

    @app.cli.command("demo")
    def demo():
        """Fill an empty database with invented institutions, for demonstrations only."""
        if db.one("SELECT 1 FROM cases"):
            raise click.ClickException("The database is not empty.")
        seed()
        click.echo("Staff:       staff@demo.test / demo-password\nInstitution: dev@demo.test / demo-password")


def seed():
    rnd = random.Random(7)
    pw, now, day = generate_password_hash("demo-password"), db.now(), 86400
    db.do("INSERT INTO users(email,name,pw,role) VALUES('staff@demo.test','Demo Reviewer',?,'staff')", pw)
    for st, mid in {"documents": 1.6, "review": 0.6, "build": 3.1, "launch": 0.7}.items():
        for _ in range(40):
            db.do("INSERT INTO history(stage,days,simulated) VALUES(?,?,1)", st, rnd.lognormvariate(0, .6) * mid)

    def add(name, kind, age, **k):
        cols = {"tin": "0012345678", "licence_no": "DEMO/001/2026", "claims": '["name", "birthdate"]', "contact": "dev@demo.test",
                "purpose": "Account opening. We need to confirm that a new customer is who they say they are.", **k}
        cid = db.do(f"INSERT INTO cases(name,kind,created,simulated,{','.join(cols)}) VALUES(?,?,?,1,{','.join('?' * len(cols))})",
                    name, kind, now - age * day, *cols.values()).lastrowid
        db.do("INSERT INTO clients(client_id,case_id) VALUES(?,?)", f"test-demo{cid:04d}", cid)
        return cid

    def span(cid, stage, a, b=None):
        db.do("INSERT INTO stages(case_id,stage,started,finished) VALUES(?,?,?,?)", cid, stage, now - a * day, None if b is None else now - b * day)

    def submitted(cid, at, outcome="accepted"):
        db.do("INSERT INTO submissions(case_id,at,outcome,decided) VALUES(?,?,?,?)", cid, now - at * day, outcome, now - at * day)

    for i, (n, total) in enumerate((("Demo Bank Alpha", 5.2), ("Demo Microfinance Beta", 6.8), ("Demo Insurance Gamma", 4.4))):
        s = 20 + i * 3
        c = add(n, "bank", s, docs_status="accepted", launch_status="live", live_client_id=f"live-demo-{i}")
        span(c, "documents", s, s - 1.2), span(c, "review", s - 1.2, s - 1.5)
        span(c, "build", s, s - total + .5), span(c, "launch", s - total + .5, s - total)
        submitted(c, s - 1.2, "returned" if i == 1 else "accepted")
        for w in (0, .01, 3):
            db.do("INSERT INTO questions(case_id,text,at,answer,source,answered,answered_by,status) VALUES(?,?,?,?,?,?,?,'answered')",
                  c, "Demo question", now - s * day, "Demo answer", "guide", now - s * day + w * 3600, "guide" if w < 1 else "Demo Reviewer")
    c = add("Demo Wallet Delta", "payment", 6.5, docs_status="accepted")
    span(c, "documents", 6.5, 5), span(c, "review", 5, 4.6), span(c, "build", 6.5)
    submitted(c, 5)
    c = add("Demo Agency Epsilon", "agency", 1.5, docs_status="submitted", claims='["name", "individual_id"]')
    span(c, "documents", 1.5, .4), span(c, "review", .4), span(c, "build", 1.5)
    submitted(c, .4, None)
    db.do("INSERT INTO questions(case_id,text,at,status) VALUES(?,?,?,'waiting')", c, "Can two agencies share one client ID?", now - 1.2 * day)
    c = add("Demo Bank Zeta", "bank", .3)
    span(c, "documents", .3), span(c, "build", .3)
    db.do("INSERT INTO users(email,name,pw,role,case_id) VALUES('dev@demo.test','Demo Developer',?,'partner',?)", pw, c)
