"""Stages, the four pilot measures and stall warnings."""
import json
from statistics import median

from . import db, engine
from .documents import POLICY

LABELS = {"documents": "Prepare documents", "review": "Review", "build": "Build and test", "launch": "Go live"}
DAY = 86400
LAUNCH = engine.load("launch")


def open_stage(case_id, stage, at=None):
    db.do("INSERT OR IGNORE INTO stages(case_id,stage,started) VALUES(?,?,?)", case_id, stage, at or db.now())


def close_stage(case_id, stage, at=None):
    db.do("UPDATE stages SET finished=? WHERE case_id=? AND stage=? AND finished IS NULL", at or db.now(), case_id, stage)


def spent(case_id):
    """Days in each stage. Going back to a stage adds to its total."""
    out = {}
    for r in db.all("SELECT * FROM stages WHERE case_id=?", case_id):
        s = out.setdefault(r["stage"], {"days": 0.0, "open": False, "since": None})
        s["days"] += ((r["finished"] or db.now()) - r["started"]) / DAY
        if r["finished"] is None:
            s.update(open=True, since=r["started"])
    return out


def conformance(case_id):
    """What the institution's own app has shown against the test service. Practice runs do not count."""
    # A new key means new code or settings, so results from before it no longer prove anything.
    rows = db.all("SELECT t.* FROM traces t JOIN clients c ON c.client_id=t.client_id "
                  "WHERE t.case_id=? AND t.sim=0 AND t.ok=1 AND t.at>=c.key_at ORDER BY t.id DESC LIMIT 200", case_id)
    tokens = [r for r in rows if r["step"] == "token"]
    latest = {s: next((r for r in rows if r["step"] == s), None) for s in ("authorize", "token")}
    clean = all(r is not None and json.loads(r["findings"]) == [] for r in latest.values())
    return {"signin": bool(tokens), "userinfo": any(r["step"] == "userinfo" for r in rows),
            "fresh": len(tokens) >= 2, "clean": clean}


CHECKS = {"signin": "Complete a test sign-in", "userinfo": "Read user details", "fresh": "Sign in twice with fresh assertions",
          "clean": "Finish with no warnings"}


def launch_blockers(case):
    c = conformance(case["id"])
    live = case["live_redirect"] or None
    f = {"docs_status": case["docs_status"], "live_redirect": live, "security_contact": case["security_contact"] or None,
         **{f"passed_{k}": v for k, v in c.items()}}
    if live:
        f["live_https"] = safe_live(live)
    return engine.run(LAUNCH, f)[0]


def safe_live(url):
    from urllib.parse import urlsplit
    try:
        u = urlsplit(url)
        host = u.hostname or ""
    except ValueError:
        return False
    return (u.scheme == "https" and "." in host and not host.replace(".", "").isdigit() and not u.fragment
            and u.username is None and not host.endswith((".test", ".localhost", ".local", ".example")))


def chance_over(stage, elapsed, target, simulated=0):
    """Of past cases that lasted this long, how many went past the target? Returns (share, count) or None.

    Conditioning on time already spent is what makes this useful: a stage on day 3 of a usual 2
    is not an average case any more. Fewer than 8 comparable cases gives no number at all.
    """
    past = [r["days"] for r in db.all("SELECT days FROM history WHERE stage=? AND simulated=?", stage, simulated) if r["days"] > elapsed]
    if len(past) < 8:
        return None
    over = sum(d > target for d in past)
    return (over + 1) / (len(past) + 2), len(past)


def stall(case):
    """Is this case stuck, on what, and who should act?"""
    sp, reasons = spent(case["id"]), []
    risk = None
    for st, s in sp.items():
        if not s["open"]:
            continue
        target = POLICY["targets"][st]
        if s["days"] > target:
            who = "FaydaVerse" if st == "review" or (st == "launch" and case["launch_status"] == "requested") else "Institution"
            reasons.append({"text": f"{LABELS[st]} has taken {s['days']:.1f} days. The target is {target}.", "who": who})
        else:
            c = chance_over(st, s["days"], target, case["simulated"])
            if c and (risk is None or c[0] > risk["share"]):
                risk = {"share": c[0], "n": c[1], "stage": LABELS[st]}
    fails = db.all("SELECT findings FROM traces WHERE case_id=? AND sim=0 ORDER BY id DESC LIMIT 5", case["id"])
    codes = [next((x["title"] for x in json.loads(r["findings"]) if x["severity"] == "error"), None) for r in fails]
    if len(codes) >= 3 and codes[0] and codes[0] == codes[1] == codes[2]:
        reasons.append({"text": f"The last three test requests failed for the same reason: {codes[0]}.", "who": "Institution"})
    wait = db.one("SELECT COUNT(*) n, MIN(at) a FROM questions WHERE case_id=? AND status='waiting'", case["id"])
    if wait["n"] and db.now() - wait["a"] > DAY:
        reasons.append({"text": "A question has waited more than a day for an answer.", "who": "FaydaVerse"})
    if case["docs_status"] == "returned":
        reasons.append({"text": "Documents were returned and not yet sent again.", "who": "Institution"})
    return {"reasons": reasons, "risk": risk}


def measures(simulated):
    """The four measures in the challenge brief. Real and simulated cases are never mixed."""
    cases = db.all("SELECT * FROM cases WHERE simulated=?", simulated)
    ids = [c["id"] for c in cases]
    golive = []
    for c in cases:
        done = db.one("SELECT MAX(finished) f FROM stages WHERE case_id=? AND stage='launch'", c["id"])["f"]
        if c["launch_status"] == "live" and done:
            golive.append((done - c["created"]) / DAY)
    per = {k: [] for k in LABELS}
    for i in ids:
        for k, s in spent(i).items():
            if not s["open"]:
                per[k].append(s["days"])
    first = [db.one("SELECT outcome FROM submissions WHERE case_id=? ORDER BY id LIMIT 1", i) for i in ids]
    first = [r["outcome"] for r in first if r and r["outcome"]]
    qs = [q for i in ids for q in db.all("SELECT * FROM questions WHERE case_id=?", i)]
    waits = [(q["answered"] - q["at"]) / 3600 for q in qs if q["answered"]]
    return {"cases": len(ids), "live": len(golive), "days": median(golive) if golive else None,
            "stages": {LABELS[k]: (median(v), len(v)) if v else None for k, v in per.items()},
            "first_time": (sum(o == "accepted" for o in first), len(first)),
            "questions": len(qs) / len(ids) if ids else None, "answer_hours": median(waits) if waits else None,
            "auto": (sum(q["answered_by"] == "guide" for q in qs), len(qs))}
