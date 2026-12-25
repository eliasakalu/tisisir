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


CHECKS = {"signin": "Test sign-in", "userinfo": "User details", "fresh": "Second sign-in", "clean": "No warnings"}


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


def chance_over(stage, elapsed, target, demo=None):
    """Of past cases that lasted this long, how many went past the target? Returns (share, count) or None.

    Conditioning on time already spent is what makes this useful: a stage on day 3 of a usual 2
    is not an average case any more. Fewer than 8 comparable cases gives no number at all.
    """
    if demo:
        from .demo import HISTORY
        days = HISTORY[stage]
    else:
        days = [r["days"] for r in db.all("SELECT days FROM history WHERE stage=?", stage)]
    past = [d for d in days if d > elapsed]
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
            c = chance_over(st, s["days"], target, case["demo"])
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


def group_cases(demo):
    if demo:
        return db.all("SELECT * FROM cases WHERE demo=? ORDER BY created", demo)
    return db.all("SELECT * FROM cases WHERE demo IS NULL ORDER BY created")


def measures(demo=None):
    """The four measures in the challenge brief. Real and example cases are never mixed."""
    cases = group_cases(demo)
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


def tracker(case, files_ready, files_needed):
    """The state of every square on the progress page. The website shows this and adds nothing."""
    conf, sp = conformance(case["id"]), spent(case["id"])
    passed = sum(conf.values())
    docs, live = case["docs_status"], case["launch_status"]
    blocked = launch_blockers(case)
    waiting = [b for b in blocked if b["code"] in ("docs", "signin", "userinfo", "fresh", "warnings")]

    def tile(key, name, state, note, share):
        s = sp.get(key)
        t = {"key": key, "name": name, "state": state, "note": note, "share": round(share, 2),
             "target": POLICY["targets"][key], "days": round(s["days"], 1) if s else None}
        t["late"] = bool(s and s["open"] and s["days"] > t["target"] and state != "done")
        return t

    sent = docs in ("submitted", "accepted")
    out = {
        "documents": tile("documents", "Documents", "done" if sent else "you",
                          "Sent" if sent else f"{files_ready} of {files_needed} ready", 1 if sent else files_ready / files_needed),
        "review": tile("review", "Review", {"accepted": "done", "submitted": "reviewer"}.get(docs, "locked"),
                       {"accepted": "Accepted", "submitted": "With FaydaVerse"}.get(docs, "Starts after documents"),
                       {"accepted": 1, "submitted": 0.5}.get(docs, 0)),
        "build": tile("build", "Build and test", "done" if passed == 4 else "progress" if passed else "ready",
                      f"{passed} of 4 checks", passed / 4),
        "launch": tile("launch", "Go live", {"live": "done", "requested": "reviewer"}.get(live, "locked" if waiting else "ready"),
                       {"live": "Connected", "requested": "With FaydaVerse"}.get(live, "Needs both tracks" if waiting else "Both tracks done"),
                       {"live": 1, "requested": 0.5}.get(live, 0)),
    }
    out["checks"] = [{"key": k, "name": CHECKS[k], "done": bool(conf[k])} for k in CHECKS]
    return out
