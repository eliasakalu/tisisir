"""Example workspaces: a private, invented set of cases for one visitor. Deleted after a day."""
import json
import random
import secrets

from . import db

_r = random.Random(7)
# Invented stage times, used only to show the lateness estimate inside example workspaces.
HISTORY = {st: [_r.lognormvariate(0, .6) * mid for _ in range(40)]
           for st, mid in {"documents": 1.6, "review": 0.6, "build": 3.1, "launch": 0.7}.items()}
LIFE = 86400
PURPOSE = "Account opening. We need to confirm that a new customer is who they say they are."


def purge():
    # The group name starts with its own birth time. The cases inside pretend to be days old already.
    groups = [r["demo"] for r in db.all("SELECT DISTINCT demo FROM cases WHERE demo IS NOT NULL")]
    for group in [g for g in groups if int(g.split("-")[0]) < db.now() - LIFE][:20]:
        remove(group)


def remove(group):
    ids = "(SELECT id FROM cases WHERE demo=?)"
    with db.together():
        for t in ("auth_codes", "tokens", "jtis"):
            db.do(f"DELETE FROM {t} WHERE client_id IN (SELECT client_id FROM clients WHERE case_id IN {ids})", group)
        for t in ("traces", "questions", "documents", "submissions", "stages", "audit", "clients"):
            db.do(f"DELETE FROM {t} WHERE case_id IN {ids}", group)
        db.do("DELETE FROM users WHERE demo=?", group)
        db.do("DELETE FROM cases WHERE demo=?", group)


def create():
    """Return (partner user id, reviewer user id)."""
    group, now, day = f"{int(db.now())}-{secrets.token_hex(8)}", db.now(), 86400

    def add(name, kind, age, **k):
        cols = {"tin": "0012345678", "licence_no": "EX/001/2026", "claims": '["name"]', "contact": "dev@example.test", "purpose": PURPOSE, **k}
        cid = db.insert("cases", name=name, kind=kind, created=now - age * day, simulated=1, demo=group, **cols)
        db.do("INSERT INTO clients(client_id,case_id,redirects) VALUES(?,?,?)", f"test-{secrets.token_hex(6)}", cid,
              json.dumps(["https://bank.example.test/callback"]))
        return cid

    def span(cid, stage, a, b=None):
        db.do("INSERT INTO stages(case_id,stage,started,finished) VALUES(?,?,?,?)", cid, stage, now - a * day, None if b is None else now - b * day)

    def sent(cid, at, outcome="accepted"):
        db.do("INSERT INTO submissions(case_id,at,outcome,decided) VALUES(?,?,?,?)", cid, now - at * day, outcome, now - at * day if outcome else None)

    with db.together():
        # Nobody can sign in with these: "!" is not a password hash. Only this visitor's session opens them.
        staff = db.insert("users", email=f"reviewer-{group}@example.test", name="Example reviewer", pw="!", role="staff", demo=group)
        for i, (n, kind, total) in enumerate((("Tana Example Bank", "bank", 5.2), ("Semien Example Finance", "microfinance", 6.8))):
            s = 20 + i * 3
            c = add(n, kind, s, docs_status="accepted", launch_status="live", live_client_id=f"live-example-{i + 1}")
            span(c, "documents", s, s - 1.2), span(c, "review", s - 1.2, s - 1.5)
            span(c, "build", s, s - total + .5), span(c, "launch", s - total + .5, s - total)
            sent(c, s - 1.2, "returned" if i else "accepted")
            for w, who in ((0, "guide"), (3, "Example reviewer")):
                db.insert("questions", case_id=c, text="Example question", at=now - s * day, answer="Example answer", source="guide",
                          answered=now - s * day + w * 3600, answered_by=who, status="answered")
        c = add("Awash Example Wallet", "payment", 6.5, docs_status="accepted")
        span(c, "documents", 6.5, 5), span(c, "review", 5, 4.6), span(c, "build", 6.5), sent(c, 5)
        c = add("Bale Example Agency", "agency", 1.5, docs_status="submitted", claims='["name", "individual_id"]')
        span(c, "documents", 1.5, .4), span(c, "review", .4), span(c, "build", 1.5), sent(c, .4, None)
        db.insert("questions", case_id=c, text="Can two agencies share one client ID?", at=now - 1.2 * day, status="waiting")
        c = add("Abay Bank", "bank", 1.2)
        span(c, "documents", 1.2), span(c, "build", 1.2)
        partner = db.insert("users", email=f"bank-{group}@example.test", name="Example developer", pw="!", role="partner", case_id=c, demo=group)
        _files(c)
    return partner, staff


def _files(cid):
    """Three good files and one expired licence, so there is something to fix."""
    from datetime import date, timedelta

    from . import documents
    case = db.one("SELECT * FROM cases WHERE id=?", cid)
    today = date.today()
    for doc, text in samples(case["name"], today, today - timedelta(days=40)).items():
        body = text.encode()
        db.insert("documents", case_id=cid, doc=doc, filename=f"{doc.replace('_', '-')}.txt", body=body, at=db.now(),
                  checks=db.js(documents.check(doc, body, "x.txt", case)))


def samples(name, today, licence_end):
    return {
        "request_letter": f"{name} asks to connect its account opening service to Fayda sign-in.\nDate: {today:%d %B %Y}\n",
        "nbe_licence": f"National Bank licence (example)\n{name}\nLicence number EX/001/2026\nValid until {licence_end:%d %B %Y}\n",
        "tin_certificate": f"Taxpayer certificate (example)\n{name}\nTIN 0012345678\n",
        "data_protection": f"{name} keeps only the name it receives from Fayda and deletes it when an account is closed.\n",
    }


def renewed_licence(case):
    from datetime import date, timedelta
    today = date.today()
    return samples(case["name"], today, today + timedelta(days=700))["nbe_licence"].encode()


__all__ = ["create", "purge", "remove", "HISTORY", "renewed_licence", "samples"]
