import io
import json
import re
from functools import wraps
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, diagnose, documents, knowledge, llm, progress, sandbox, simulator, snippets

bp = Blueprint("web", __name__)
POLICY = documents.POLICY
_DUMMY = generate_password_hash("not-a-real-password")


def error_page(e):
    return render_template("error.html", e=e)


def need(role):
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **k):
            if not g.user:
                return redirect(url_for("web.login"))
            if g.user["role"] != role:
                abort(403)
            if role == "partner":
                g.case = db.one("SELECT * FROM cases WHERE id=?", g.user["case_id"])
            return fn(*a, **k)
        return inner
    return wrap


def field(name, limit=300):
    return request.form.get(name, "").strip()[:limit]


def throttle(key, most=8, window=900):
    db.do("DELETE FROM attempts WHERE at<?", db.now() - 86400)
    if db.one("SELECT COUNT(*) n FROM attempts WHERE key=? AND at>?", key, db.now() - window)["n"] >= most:
        abort(429, "Too many attempts. Wait 15 minutes and try again.")


# ------------------------------------------------------------------- accounts
@bp.get("/")
def home():
    if g.user:
        return redirect(url_for("web.staff" if g.user["role"] == "staff" else "web.case"))
    return render_template("home.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        throttle("reg:" + str(request.remote_addr), 10, 3600)
        email, pw = field("email").lower(), request.form.get("password", "")
        bad = None
        if field("kind") not in POLICY["kinds"] or len(field("name")) < 3 or not field("person"):
            bad = "Fill in every field."
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            bad = "Enter a valid work email."
        elif len(pw) < 10:
            bad = "Use a password of at least 10 characters."
        elif db.one("SELECT 1 FROM users WHERE email=?", email):
            bad = "That email already has an account. Sign in instead."
        if bad:
            flash(bad, "bad")
            return render_template("register.html", kinds=POLICY["kinds"], v=request.form), 400
        db.do("INSERT INTO attempts VALUES(?,?)", "reg:" + str(request.remote_addr), db.now())
        cid = db.do("INSERT INTO cases(name,kind,contact,created) VALUES(?,?,?,?)", field("name"), field("kind"), email,
                    db.now()).lastrowid
        uid = db.do("INSERT INTO users(email,name,pw,role,case_id) VALUES(?,?,?,'partner',?)", email, field("person"),
                    generate_password_hash(pw), cid).lastrowid
        db.do("INSERT INTO clients(client_id,case_id) VALUES(?,?)", f"test-{sandbox.secrets.token_hex(6)}", cid)
        # Both tracks open now. Waiting for paperwork before testing is where days are lost.
        progress.open_stage(cid, "documents")
        progress.open_stage(cid, "build")
        db.audit(email, "registered", cid)
        session.clear()
        session["uid"] = uid
        return redirect(url_for("web.case"))
    return render_template("register.html", kinds=POLICY["kinds"], v={})


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = field("email").lower()
        keys = ("in:" + email, "ip:" + str(request.remote_addr))
        throttle(keys[0])
        throttle(keys[1], 40)
        u = db.one("SELECT * FROM users WHERE email=?", email)
        # Hash even when the account is unknown, so timing does not reveal who is registered.
        ok = check_password_hash(u["pw"] if u else _DUMMY, request.form.get("password", ""))
        if u and ok:
            db.do("DELETE FROM attempts WHERE key=?", keys[0])
            session.clear()
            session["uid"] = u["id"]
            return redirect(url_for("web.home"))
        for k in keys:
            db.do("INSERT INTO attempts VALUES(?,?)", k, db.now())
        flash("That email and password do not match.", "bad")
        return render_template("login.html", email=email), 400
    return render_template("login.html", email="")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("web.home"))


# ---------------------------------------------------------------- institution
def own_client():
    return db.one("SELECT * FROM clients WHERE case_id=? AND sim=0", g.case["id"])


def next_step(case, conf):
    if case["launch_status"] == "live":
        return "You are live on Fayda", "Your live client ID is below.", None
    if case["launch_status"] == "requested":
        return "FaydaVerse is making the final check", "There is nothing for you to do. We will show the result here.", None
    if case["docs_status"] == "returned":
        return "Fix your documents", case["docs_note"] or "", "web.docs"
    if case["docs_status"] == "draft":
        return "Prepare your documents", "Each one is checked as you upload it. Your developers can start testing now.", "web.docs"
    if not all(conf.values()):
        return "Finish the test sign-in", "Your documents are in. Now show that your app works.", "web.build"
    if case["docs_status"] == "submitted":
        return "Your documents are with a reviewer", "Testing is complete, so nothing else is waiting on you.", None
    return "Ask to go live", "Both tracks are done.", "web.launch"


@bp.get("/case")
@need("partner")
def case():
    conf = progress.conformance(g.case["id"])
    return render_template("case.html", c=g.case, conf=conf, checks=progress.CHECKS, step=next_step(g.case, conf),
                           spent=progress.spent(g.case["id"]), targets=POLICY["targets"], stall=progress.stall(g.case))


def uploaded(case_id):
    out = {}
    for r in db.all("SELECT id,doc,filename,checks,at,dispute FROM documents WHERE case_id=?", case_id):
        checks = json.loads(r["checks"])
        if r["dispute"] and checks["verdict"] == "fix":
            checks["verdict"] = "human"  # an objection sends the file to a person instead of blocking it
        out[r["doc"]] = {**dict(r), "checks": checks}
    return out


def verdict(case):
    """The whole submission: fix (blocked), human (a person decides) or pass (rules accept)."""
    probs = documents.profile_problems(case, json.loads(case["claims"]))
    ups = uploaded(case["id"])
    missing = [d for d in documents.needed(case["kind"]) if d not in ups]
    vs = [p["verdict"] for p in probs] + [ups[d]["checks"]["verdict"] for d in documents.needed(case["kind"]) if d in ups]
    v = "fix" if missing or "fix" in vs else "human" if "human" in vs else "pass"
    return v, probs, ups, missing


@bp.get("/case/documents")
@need("partner")
def docs():
    v, probs, ups, missing = verdict(g.case)
    return render_template("docs.html", c=g.case, policy=POLICY, need=documents.needed(g.case["kind"]), ups=ups, probs=probs,
                           missing=missing, verdict=v, claims=json.loads(g.case["claims"]),
                           locked=g.case["docs_status"] in ("submitted", "accepted"))


def unlocked():
    if g.case["docs_status"] in ("submitted", "accepted"):
        abort(400, "These documents are already submitted, so they cannot be changed.")


def recheck():
    """Profile edits can change whether a stored document matches."""
    c = db.one("SELECT * FROM cases WHERE id=?", g.case["id"])
    for r in db.all("SELECT * FROM documents WHERE case_id=?", c["id"]):
        db.do("UPDATE documents SET checks=? WHERE id=?", db.js(documents.check(r["doc"], r["body"], r["filename"], c)), r["id"])


@bp.post("/case/profile")
@need("partner")
def profile():
    unlocked()
    claims = [c for c in request.form.getlist("claims") if c in POLICY["claims"]]
    if len(field("name")) < 3:
        abort(400, "The institution name is missing.")
    db.do("UPDATE cases SET name=?,tin=?,licence_no=?,purpose=?,claims=? WHERE id=?", field("name"),
          re.sub(r"\D", "", field("tin", 20)), field("licence_no", 60), field("purpose", 2000), db.js(claims), g.case["id"])
    recheck()
    flash("Saved.", "good")
    return redirect(url_for("web.docs"))


@bp.post("/case/upload/<doc>")
@need("partner")
def upload(doc):
    unlocked()
    if doc not in documents.needed(g.case["kind"]):
        abort(404)
    f = request.files.get("file")
    data = f.read(documents.MAX_BYTES + 1) if f else b""
    name = re.sub(r"[^\w .()-]", "_", (f.filename if f else "") or "")[-120:]
    if not data:
        flash("Choose a file first.", "bad")
    elif len(data) > documents.MAX_BYTES:
        flash("That file is over 5 MB. Export a smaller PDF.", "bad")
    elif not (data[:5] == b"%PDF-" or name.lower().endswith(".txt")):
        flash("Upload a PDF.", "bad")
    else:
        res = documents.check(doc, data, name, g.case)
        db.do("INSERT INTO documents(case_id,doc,filename,body,checks,at) VALUES(?,?,?,?,?,?) ON CONFLICT(case_id,doc) "
              "DO UPDATE SET filename=excluded.filename,body=excluded.body,checks=excluded.checks,at=excluded.at,dispute=NULL",
              g.case["id"], doc, name, data, db.js(res), db.now())
    return redirect(url_for("web.docs") + "#" + doc)


@bp.post("/case/dispute/<doc>")
@need("partner")
def dispute(doc):
    """A check can be wrong. The institution may say so, and a person then decides."""
    unlocked()
    why = field("why", 500)
    if len(why.split()) < 3:
        flash("Say in a few words why the check is wrong.", "bad")
    elif not db.do("UPDATE documents SET dispute=? WHERE case_id=? AND doc=?", why, g.case["id"], doc).rowcount:
        abort(404)
    else:
        db.audit(g.user["email"], f"disputed the check on {doc}", g.case["id"])
    return redirect(url_for("web.docs") + "#" + doc)


@bp.post("/case/submit")
@need("partner")
def submit():
    unlocked()
    v, *_ = verdict(g.case)
    if v == "fix":
        flash("Some items still need fixing.", "bad")
        return redirect(url_for("web.docs"))
    cid, auto = g.case["id"], v == "pass" and POLICY["auto_accept_documents"]
    db.do("INSERT INTO submissions(case_id,at,outcome,decided,by_rules) VALUES(?,?,?,?,?)", cid, db.now(),
          "accepted" if auto else None, db.now() if auto else None, int(auto))
    db.do("UPDATE cases SET docs_status=?,docs_note=NULL WHERE id=?", "accepted" if auto else "submitted", cid)
    progress.close_stage(cid, "documents")
    progress.open_stage(cid, "review")
    if auto:
        progress.close_stage(cid, "review")
    db.audit("rules" if auto else g.user["email"], "documents accepted by rules" if auto else "documents submitted", cid)
    flash("Accepted. Every check passed, so there was no wait." if auto else "Sent to a reviewer.", "good")
    return redirect(url_for("web.case"))


def explain(findings, cl):
    regs = json.loads(cl["redirects"])
    return snippets.fill(findings, cl["client_id"], regs[0] if regs else None, sandbox.token_endpoint(),
                         sandbox.base() + "/oidc/userinfo")


@bp.get("/case/build")
@need("partner")
def build():
    cl = own_client()
    rows = db.all("SELECT * FROM traces WHERE case_id=? AND sim=0 ORDER BY id DESC LIMIT 15", g.case["id"])
    return render_template("build.html", c=g.case, cl=cl, redirects=json.loads(cl["redirects"]), base=sandbox.base(),
                           token=sandbox.token_endpoint(), conf=progress.conformance(g.case["id"]), checks=progress.CHECKS,
                           traces=[{**dict(r), "findings": json.loads(r["findings"])} for r in rows], faults=simulator.FAULTS)


@bp.post("/case/key")
@need("partner")
def key():
    try:
        k = json.loads(field("jwk", 8000))
        k = k["keys"][0] if "keys" in k else k
        if set(k) & {"d", "p", "q", "dp", "dq", "qi"}:
            flash("That is the private key. It was not saved. Never share it: make a new pair and register only the public half.", "bad")
            return redirect(url_for("web.build"))
        clean = {x: k[x] for x in ("kty", "n", "e")}
        if sandbox.jwt.PyJWK(clean, algorithm="RS256").key.key_size < 2048:
            raise ValueError
    except (ValueError, KeyError, TypeError, IndexError, sandbox.jwt.PyJWTError):
        flash("That is not a usable public key. It must be an RSA key of 2048 bits or more, in JWK form.", "bad")
        return redirect(url_for("web.build"))
    db.do("UPDATE clients SET jwk=?,key_at=? WHERE client_id=?", json.dumps(clean), db.now(), own_client()["client_id"])
    db.audit(g.user["email"], "registered a public key", g.case["id"])
    flash("Public key registered.", "good")
    return redirect(url_for("web.build"))


@bp.post("/case/redirects")
@need("partner")
def redirects():
    good = []
    for u in field("redirects", 2000).split():
        try:
            p = urlsplit(u)
            ok = p.scheme in ("http", "https") and p.hostname and not p.fragment and p.username is None and "*" not in u
            _ = p.port  # raises ValueError when the port is impossible
        except ValueError:
            ok = False
        if ok and p.scheme == "http" and p.hostname not in ("localhost", "127.0.0.1"):
            ok = False
        if not ok:
            flash(f"{u} is not allowed. Use https, or http only on localhost. No wildcards.", "bad")
            return redirect(url_for("web.build"))
        good.append(u)
    db.do("UPDATE clients SET redirects=? WHERE client_id=?", db.js(good[:5]), own_client()["client_id"])
    flash("Redirect addresses saved.", "good")
    return redirect(url_for("web.build"))


@bp.get("/case/request/<int:tid>")
@need("partner")
def trace(tid):
    t = db.one("SELECT * FROM traces WHERE id=? AND case_id=?", tid, g.case["id"])
    if not t:
        abort(404)
    return render_template("trace.html", t=t, facts=json.loads(t["facts"]), findings=explain(json.loads(t["findings"]), sandbox.client(t["client_id"])),
                           guide=diagnose.ERRORS.get(t["error"]))


@bp.post("/case/practice")
@need("partner")
def practice():
    f = field("fault")
    if f not in simulator.FAULTS:
        abort(400, "Choose a mistake from the list.")
    row = simulator.run(current_app.test_client(), g.case["id"], f)
    return redirect(url_for("web.trace", tid=row["id"]))


@bp.route("/case/log", methods=["GET", "POST"])
@need("partner")
def log():
    res = text = None
    if request.method == "POST":
        cl = own_client()
        raw = request.form.get("log", "")
        res = diagnose.read_log(raw, None, json.loads(cl["redirects"]))
        res["findings"] = explain(res["findings"], cl)
        text = diagnose.redact(raw[:60_000])
    return render_template("log.html", res=res, text=text)


@bp.get("/errors")
def errors():
    return render_template("errors.html", errors=diagnose.ERRORS)


@bp.route("/case/ask", methods=["GET", "POST"])
@need("partner")
def ask():
    if request.method == "POST":
        q = field("q", 1000)
        if len(q) < 4:
            abort(400, "Type a question first.")
        a = knowledge.answer(q)
        now = db.now()
        q = diagnose.redact(q)
        if a:
            text, _ = llm.reword(a["text"], field("language"))
            db.do("INSERT INTO questions(case_id,text,at,answer,source,answered,answered_by,status) VALUES(?,?,?,?,?,?,'guide','answered')",
                  g.case["id"], q, now, text, a["source"], db.now())
        else:
            db.do("INSERT INTO questions(case_id,text,at,status) VALUES(?,?,?,'waiting')", g.case["id"], q, now)
        return redirect(url_for("web.ask"))
    return render_template("ask.html", qs=db.all("SELECT * FROM questions WHERE case_id=? ORDER BY id DESC LIMIT 50", g.case["id"]),
                           languages=llm.enabled())


@bp.post("/case/ask/<int:qid>")
@need("partner")
def ask_feedback(qid):
    """An answer that missed goes to a person, and its clock restarts from the first ask."""
    q = db.one("SELECT * FROM questions WHERE id=? AND case_id=? AND answered_by='guide'", qid, g.case["id"])
    if not q:
        abort(404)
    if field("helpful") == "yes":
        db.do("UPDATE questions SET helpful=1 WHERE id=?", qid)
    else:
        db.do("UPDATE questions SET helpful=0,status='waiting',answered=NULL,answered_by=NULL WHERE id=?", qid)
        flash("Sent to a person at FaydaVerse.", "good")
    return redirect(url_for("web.ask"))


@bp.route("/case/launch", methods=["GET", "POST"])
@need("partner")
def launch():
    if request.method == "POST":
        if g.case["launch_status"] in ("requested", "live"):
            abort(400, "You have already asked to go live.")
        db.do("UPDATE cases SET live_redirect=?,security_contact=? WHERE id=?", field("live_redirect"), field("security_contact"), g.case["id"])
        fresh = db.one("SELECT * FROM cases WHERE id=?", g.case["id"])
        if request.form.get("go") and not progress.launch_blockers(fresh):
            db.do("UPDATE cases SET launch_status='requested',launch_note=NULL WHERE id=?", fresh["id"])
            progress.close_stage(fresh["id"], "build")
            progress.open_stage(fresh["id"], "launch")
            db.audit(g.user["email"], "asked to go live", fresh["id"])
            return redirect(url_for("web.case"))
        flash("Saved.", "good")
        return redirect(url_for("web.launch"))
    return render_template("launch.html", c=g.case, blockers=progress.launch_blockers(g.case))


# ---------------------------------------------------------------------- staff
@bp.get("/staff")
@need("staff")
def staff():
    cases = db.all("SELECT * FROM cases WHERE launch_status!='live' ORDER BY created")
    rows = [{"c": c, "stall": progress.stall(c), "days": (db.now() - c["created"]) / 86400} for c in cases]
    decide = [r for r in rows if r["c"]["docs_status"] == "submitted" or r["c"]["launch_status"] == "requested"]
    rest = sorted((r for r in rows if r not in decide), key=lambda r: (not r["stall"]["reasons"], -r["days"]))
    qs = db.all("SELECT q.*,c.name FROM questions q JOIN cases c ON c.id=q.case_id WHERE q.status='waiting' ORDER BY q.at")
    return render_template("staff.html", decide=decide, stuck=[r for r in rest if r["stall"]["reasons"]],
                           moving=[r for r in rest if not r["stall"]["reasons"]], qs=qs)


def the_case(cid):
    c = db.one("SELECT * FROM cases WHERE id=?", cid)
    return c or abort(404)


@bp.get("/staff/case/<int:cid>")
@need("staff")
def staff_case(cid):
    c = the_case(cid)
    v, probs, ups, missing = verdict(c)
    return render_template("staff_case.html", c=c, policy=POLICY, need=documents.needed(c["kind"]), ups=ups, probs=probs, missing=missing,
                           claims=json.loads(c["claims"]), conf=progress.conformance(cid), checks=progress.CHECKS,
                           blockers=progress.launch_blockers(c), stall=progress.stall(c), spent=progress.spent(cid),
                           targets=POLICY["targets"], log=db.all("SELECT * FROM audit WHERE case_id=? ORDER BY id DESC LIMIT 30", cid))


@bp.get("/staff/document/<int:did>")
@need("staff")
def staff_document(did):
    d = db.one("SELECT * FROM documents WHERE id=?", did) or abort(404)
    db.audit(g.user["email"], f"opened {d['doc']}", d["case_id"])
    # Always a download, so an uploaded file never runs inside this site.
    return send_file(io.BytesIO(d["body"]), "application/octet-stream", as_attachment=True, download_name=d["filename"])


@bp.post("/staff/case/<int:cid>/documents")
@need("staff")
def staff_documents(cid):
    c = the_case(cid)
    if c["docs_status"] != "submitted":
        abort(400, "There is nothing to decide here.")
    ok, note = field("decision") == "accept", field("note", 1000)
    if not ok and len(note) < 5:
        flash("Say what the institution should change.", "bad")
        return redirect(url_for("web.staff_case", cid=cid))
    out = "accepted" if ok else "returned"
    db.do("UPDATE submissions SET outcome=?,decided=? WHERE case_id=? AND outcome IS NULL", out, db.now(), cid)
    db.do("UPDATE cases SET docs_status=?,docs_note=? WHERE id=?", out, note or None, cid)
    progress.close_stage(cid, "review")
    if not ok:
        progress.open_stage(cid, "documents")
    db.audit(g.user["email"], f"documents {out}", cid)
    return redirect(url_for("web.staff"))


@bp.post("/staff/case/<int:cid>/launch")
@need("staff")
def staff_launch(cid):
    c = the_case(cid)
    if c["launch_status"] != "requested":
        abort(400, "There is nothing to decide here.")
    live, note = field("live_client_id"), field("note", 1000)
    if field("decision") == "accept":
        if not live or progress.launch_blockers(c):
            flash("Enter the live client ID that FaydaVerse issued, and check that nothing is outstanding.", "bad")
            return redirect(url_for("web.staff_case", cid=cid))
        db.do("UPDATE cases SET launch_status='live',live_client_id=? WHERE id=?", live, cid)
        progress.close_stage(cid, "launch")
        if not c["simulated"]:
            for st, s in progress.spent(cid).items():
                db.do("INSERT INTO history(stage,days,simulated) VALUES(?,?,0)", st, s["days"])
        db.audit(g.user["email"], "approved going live", cid)
    elif len(note) >= 5:
        db.do("UPDATE cases SET launch_status='returned',launch_note=? WHERE id=?", note, cid)
        progress.close_stage(cid, "launch")
        progress.open_stage(cid, "build")
        db.audit(g.user["email"], "returned the go-live request", cid)
    else:
        flash("Say what the institution should change.", "bad")
        return redirect(url_for("web.staff_case", cid=cid))
    return redirect(url_for("web.staff"))


@bp.post("/staff/question/<int:qid>")
@need("staff")
def staff_answer(qid):
    q = db.one("SELECT * FROM questions WHERE id=? AND status='waiting'", qid) or abort(404)
    text = field("answer", 3000)
    if len(text) < 5:
        flash("Write an answer first.", "bad")
        return redirect(url_for("web.staff"))
    db.do("UPDATE questions SET answer=?,source='staff',answered=?,answered_by=?,status='answered' WHERE id=?", text, db.now(), g.user["name"], qid)
    if request.form.get("share"):
        # Staff word the shared question themselves, so no partner's details travel to another.
        shared = field("shared_question", 300)
        if len(shared) >= 8:
            db.do("INSERT INTO kb_extra(question,answer,added_by,at) VALUES(?,?,?,?)", shared, text, g.user["email"], db.now())
        else:
            flash("The answer was sent, but not shared: write a general version of the question first.", "bad")
    db.audit(g.user["email"], "answered a question", q["case_id"])
    return redirect(url_for("web.staff"))


@bp.get("/staff/measures")
@need("staff")
def staff_measures():
    sim = int(request.args.get("simulated") == "1")
    return render_template("measures.html", m=progress.measures(sim), sim=sim,
                           any_sim=db.one("SELECT 1 FROM cases WHERE simulated=1"))
