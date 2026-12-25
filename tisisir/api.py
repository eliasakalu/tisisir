"""Everything the website can ask for. Each answer is JSON, and each decision is made here."""
import io
import json
import re
import secrets
import tempfile
import threading
import zipfile
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, g, jsonify, request, send_file, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, demo, diagnose, documents, knowledge, llm, progress, sandbox, simulator, snippets

bp = Blueprint("api", __name__, url_prefix="/api")
POLICY = documents.POLICY
CONNECTORS = Path(__file__).parent.parent / "connectors"
_DUMMY = generate_password_hash("not-a-real-password")


class Problem(Exception):
    def __init__(self, message, field=None, status=400, code="invalid"):
        super().__init__(message)
        self.message, self.field, self.status, self.code = message, field, status, code


@bp.errorhandler(Problem)
def problem(e):
    return jsonify(error={"code": e.code, "message": e.message, "field": e.field}), e.status


@bp.errorhandler(HTTPException)
def http_problem(e):
    words = {404: "We could not find that.", 405: "That is not possible here.", 413: "That file is too large. The limit is 4 MB."}
    return jsonify(error={"code": str(e.code), "message": words.get(e.code, e.description), "field": None}), e.code


@bp.errorhandler(Exception)
def crash(e):
    current_app.logger.exception("request failed")
    return jsonify(error={"code": "server", "message": "Something failed on our side. Try again in a moment.", "field": None}), 500


@bp.before_request
def guard():
    g.user = db.one("SELECT * FROM users WHERE id=?", session["uid"]) if "uid" in session else None
    if request.method != "GET" and not secrets.compare_digest(session.get("csrf", "-"), request.headers.get("X-CSRF-Token", "")):
        raise Problem("This page has expired. Reload it and try again.", status=403, code="csrf")


def need(role):
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **k):
            if not g.user:
                raise Problem("Sign in to continue.", status=401, code="signed_out")
            if g.user["role"] != role:
                raise Problem("This page is not for your account.", status=403, code="forbidden")
            if role == "partner":
                g.case = db.one("SELECT * FROM cases WHERE id=?", g.user["case_id"])
            return fn(*a, **k)
        return inner
    return wrap


def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def field(name, limit=300):
    v = body().get(name, "")
    return v.strip()[:limit] if isinstance(v, str) else ""


def throttle(key, most, window, count=True):
    db.do("DELETE FROM attempts WHERE at<?", db.now() - 86400)
    if db.one("SELECT COUNT(*) n FROM attempts WHERE key=? AND at>?", key, db.now() - window)["n"] >= most:
        raise Problem("Too many attempts. Wait a few minutes and try again.", status=429, code="slow_down")
    if count:
        db.do("INSERT INTO attempts(key,at) VALUES(?,?)", key, db.now())


def ip():
    return str(request.remote_addr)


# ------------------------------------------------------------------- session
def who():
    u = g.user
    out = {"csrf": session.setdefault("csrf", secrets.token_urlsafe(24)), "ready": current_app.config["DATABASE_READY"], "user": None}
    if u:
        out["user"] = {"name": u["name"], "role": u["role"], "example": bool(u["demo"])}
        if u["role"] == "partner":
            out["user"]["institution"] = db.one("SELECT name FROM cases WHERE id=?", u["case_id"])["name"]
    return jsonify(out)


def enter(uid, **extra):
    session.clear()
    session.update(uid=uid, **extra)
    g.user = db.one("SELECT * FROM users WHERE id=?", uid)
    return who()


def need_database():
    if not current_app.config["DATABASE_READY"]:
        raise Problem("Accounts are switched off until a database is connected to this site.", status=503, code="no_database")


@bp.get("/session")
def get_session():
    return who()


@bp.get("/options")
def options():
    return jsonify(kinds=[{"key": k, "label": v["label"]} for k, v in POLICY["kinds"].items()],
                   faults=[{"key": k, "label": v[0][0].upper() + v[0][1:]} for k, v in simulator.FAULTS.items()])


@bp.post("/register")
def register():
    need_database()
    email, pw = field("email").lower(), body().get("password")
    if len(field("name")) < 3:
        raise Problem("Enter the institution name, as written on its licence.", "name")
    if field("kind") not in POLICY["kinds"]:
        raise Problem("Choose the kind of institution.", "kind")
    if not field("person"):
        raise Problem("Enter your name.", "person")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Problem("Enter a valid work email.", "email")
    if not isinstance(pw, str) or not 10 <= len(pw) <= 200:
        raise Problem("Use a password of at least 10 characters.", "password")
    throttle("reg:" + ip(), 10, 3600)
    if db.one("SELECT 1 x FROM users WHERE email=?", email):
        raise Problem("That email already has an account. Sign in instead.", "email")
    with db.together():
        cid = db.insert("cases", name=field("name"), kind=field("kind"), contact=email, created=db.now())
        uid = db.insert("users", email=email, name=field("person"), pw=generate_password_hash(pw), role="partner", case_id=cid)
        db.do("INSERT INTO clients(client_id,case_id) VALUES(?,?)", f"test-{secrets.token_hex(6)}", cid)
        # Both tracks open now. Waiting for paperwork before testing is where days are lost.
        progress.open_stage(cid, "documents")
        progress.open_stage(cid, "build")
        db.audit(email, "registered", cid)
    return enter(uid)


@bp.post("/login")
def login():
    need_database()
    email, pw = field("email").lower(), body().get("password")
    keys = ("in:" + email, "ip:" + ip())
    throttle(keys[0], 8, 900, count=False)
    throttle(keys[1], 40, 900, count=False)
    u = db.one("SELECT * FROM users WHERE email=? AND demo IS NULL", email)
    # Hash even when the account is unknown, so timing does not reveal who is registered.
    ok = check_password_hash(u["pw"] if u else _DUMMY, pw if isinstance(pw, str) else "")
    if not (u and ok):
        for k in keys:
            db.do("INSERT INTO attempts(key,at) VALUES(?,?)", k, db.now())
        raise Problem("That email and password do not match.", "password")
    db.do("DELETE FROM attempts WHERE key=?", keys[0])
    return enter(u["id"])


@bp.post("/logout")
def logout():
    session.clear()
    g.user = None
    return who()


@bp.post("/example")
def example():
    """Open a private, invented workspace. No account needed."""
    need_database()
    throttle("example:" + ip(), 12, 3600)
    demo.purge()
    partner, staff = demo.create()
    return enter(partner, example={"partner": partner, "staff": staff})


@bp.post("/example/switch")
def example_switch():
    ids = session.get("example")
    if not ids or field("role") not in ids:
        raise Problem("This works only inside the example workspace.", status=403)
    return enter(ids[field("role")], example=ids)


# -------------------------------------------------------------------- public
_iso_lock = threading.Lock()


def isolated():
    """A throwaway copy of the engine, so public visitors never touch real records."""
    app = current_app._get_current_object()
    with _iso_lock:
        if "tisisir_public" not in app.extensions:
            from . import create_app
            path = Path(tempfile.mkdtemp(prefix="tisisir-")) / "public.db"
            app.extensions["tisisir_public"] = create_app(DATABASE=str(path), PUBLIC_URL=app.config["PUBLIC_URL"])
    return app.extensions["tisisir_public"]


def public_run(fault):
    iso = isolated()
    with iso.app_context():
        cid = db.insert("cases", name="Example", kind="bank", created=db.now())
        try:
            row = simulator.run(iso.test_client(), cid, fault)
            return trace_json(row, sandbox.client(row["client_id"]))
        finally:
            db.do("DELETE FROM traces WHERE case_id=?", cid)
            db.do("DELETE FROM clients WHERE case_id=?", cid)
            db.do("DELETE FROM cases WHERE id=?", cid)


@bp.post("/try")
def try_fault():
    if field("fault") not in simulator.FAULTS:
        raise Problem("Choose a mistake from the list.", "fault")
    throttle("try:" + ip(), 60, 600)
    return jsonify(public_run(field("fault")))


@bp.get("/errors")
def errors():
    return jsonify(errors=[{"code": c, **e} for c, e in diagnose.ERRORS.items()])


@bp.post("/diagnose")
def read_log():
    raw = body().get("log")
    if not isinstance(raw, str) or len(raw.strip()) < 4:
        raise Problem("Paste an error or a log first.", "log")
    throttle("log:" + ip(), 60, 600)
    cl = db.one("SELECT * FROM clients WHERE case_id=? AND sim=0", g.user["case_id"]) if g.user and g.user["case_id"] else None
    regs = json.loads(cl["redirects"]) if cl else []
    r = diagnose.read_log(raw, None, regs)
    return jsonify(error=r["error"], findings=explain(r["findings"], cl, r["facts"]), notes=r["notes"], guide=r["guide"],
                   candidates=r.get("candidates", []), need=r.get("need"))


def explain(findings, cl, facts):
    regs = json.loads(cl["redirects"]) if cl else []
    out = snippets.fill(findings, cl["client_id"] if cl else "your-client-id", regs[0] if regs else None,
                        facts.get("token_endpoint") or sandbox.token_endpoint(), sandbox.base() + "/oidc/userinfo")
    for f in out:
        f["compare"] = compare(f["code"], facts)
        s = knowledge.SOURCES.get(f.get("source"), {})
        f["source"] = {"label": s.get("label", ""), "url": s.get("url", "")}
    return out


def compare(code, f):
    """What was sent beside what is expected, when both can be shown."""
    pairs = {
        "jwt_aud": ("jwt_aud", f.get("token_endpoint"), "aud"), "jwt_iss": ("jwt_iss", f.get("client_id"), "iss"),
        "jwt_sub": ("jwt_sub", f.get("client_id"), "sub"), "jwt_alg": ("jwt_alg", "RS256", "alg"),
        "jwt_jti": ("jwt_jti", "a new random ID each time", "jti"), "redirect_uri": ("redirect_uri", f.get("registered_redirect"), "redirect_uri"),
        "content_type": ("content_type", "application/x-www-form-urlencoded", "Content-Type"),
        "grant_type": ("grant_type", "authorization_code", "grant_type"), "response_type": ("response_type", "code", "response_type"),
        "pkce_method": ("code_challenge_method", "S256", "code_challenge_method"),
        "pkce_challenge": ("code_challenge", "the hash of your verifier", "code_challenge"),
    }
    if code == "jwt_milliseconds" and isinstance(f.get("jwt_iat"), (int, float)):
        return {"name": "iat", "sent": str(int(f["jwt_iat"])), "expected": str(int(f["jwt_iat"]) // 1000)}
    if code == "jwt_exp" and f.get("jwt_exp") is None:
        return {"name": "exp", "sent": None, "expected": "iat plus 300 seconds"}
    if code == "jwt_lifetime":
        return {"name": "exp minus iat", "sent": f"{f.get('jwt_lifetime')} seconds", "expected": "300 seconds"}
    if code not in pairs:
        return None
    key, want, name = pairs[code]
    if want is None or (code == "jwt_jti" and f.get("jwt_jti")):
        return None
    have = f.get(key)
    return {"name": name, "sent": None if have in (None, "nothing") else str(have), "expected": str(want)}


STEPS = {"authorize": "Sign-in link", "token": "Token request", "userinfo": "User details"}


def trace_json(t, cl):
    facts = json.loads(t["facts"])
    return {"id": t["id"], "step": STEPS[t["step"]], "ok": bool(t["ok"]), "error": t["error"], "at": t["at"], "practice": bool(t["sim"]),
            "findings": explain(json.loads(t["findings"]), cl, facts), "guide": diagnose.ERRORS.get(t["error"]),
            "facts": [{"name": k.replace("_", " "), "value": None if v is None else str(v)} for k, v in facts.items()]}


def trace_row(t):
    fs = json.loads(t["findings"])
    return {"id": t["id"], "step": STEPS[t["step"]], "ok": bool(t["ok"]), "error": t["error"], "at": t["at"], "practice": bool(t["sim"]),
            "title": fs[0]["title"] if fs else None, "more": max(0, len(fs) - 1)}


@bp.get("/tour")
def tour():
    """The guided example. Every result here is produced by the real checks when the page opens."""
    from datetime import date, timedelta
    throttle("tour:" + ip(), 40, 600)
    today = date.today()
    case = {"name": "Abay Bank", "tin": "0012345678", "licence_no": "EX/001/2026"}

    def licence(end):
        text = demo.samples("Abay Bank", today, end)["nbe_licence"]
        return {"text": text, **documents.check("nbe_licence", text.encode(), "licence.txt", case)}
    return jsonify(expired=licence(today - timedelta(days=40)), renewed=licence(today + timedelta(days=700)),
                   failed=public_run("aud_issuer"), passed=public_run("none"))


@bp.get("/connectors/<lang>")
def connector(lang):
    if lang not in ("python", "node"):
        abort(404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((CONNECTORS / lang).iterdir()):
            if f.is_file():
                z.writestr(f"fayda-{lang}/{f.name}", f.read_bytes())
    buf.seek(0)
    return send_file(buf, "application/zip", as_attachment=True, download_name=f"fayda-{lang}.zip")


# --------------------------------------------------------------- institution
def own_client(case=None):
    return db.one("SELECT * FROM clients WHERE case_id=? AND sim=0", (case or g.case)["id"])


def uploaded(case_id):
    out = {}
    for r in db.all("SELECT id,doc,filename,checks,at,dispute FROM documents WHERE case_id=?", case_id):
        checks = json.loads(r["checks"])
        if r["dispute"] and checks["verdict"] == "fix":
            checks["verdict"] = "human"  # an objection sends the file to a person instead of blocking it
        out[r["doc"]] = {"id": r["id"], "filename": r["filename"], "at": r["at"], "dispute": r["dispute"], "verdict": checks["verdict"],
                         "findings": [{"title": f["title"], "fix": f["fix"]} for f in checks["findings"]]}
    return out


def submission(case):
    """The whole request: fix (blocked), human (a person decides) or pass (rules accept)."""
    probs = documents.profile_problems(case, json.loads(case["claims"]))
    ups, need_docs = uploaded(case["id"]), documents.needed(case["kind"])
    vs = [p["verdict"] for p in probs] + [ups[d]["verdict"] if d in ups else "fix" for d in need_docs]
    v = "fix" if "fix" in vs else "human" if "human" in vs else "pass"
    ready = sum(d in ups and ups[d]["verdict"] != "fix" for d in need_docs)
    files = [{"key": d, "label": POLICY["docs"][d]["label"], "help": POLICY["docs"][d]["help"], "file": ups.get(d)} for d in need_docs]
    return {"verdict": v, "problems": probs, "files": files, "ready": ready, "needed": len(need_docs)}


def case_json(c):
    return {k: c[k] for k in ("id", "name", "kind", "tin", "licence_no", "purpose", "created", "docs_status", "docs_note", "launch_status",
                              "launch_note", "live_client_id", "live_redirect", "security_contact")} | {
        "kind_label": POLICY["kinds"][c["kind"]]["label"], "claims": json.loads(c["claims"]), "example": bool(c["demo"])}


def next_step(c, t):
    if c["launch_status"] == "live":
        return {"stage": "launch", "title": "You are live on Fayda", "text": "FaydaVerse approved the connection.", "href": None, "label": None}
    if c["launch_status"] == "requested":
        return {"stage": "launch", "title": "FaydaVerse is making the final check", "text": "There is nothing for you to do.", "href": None, "label": None}
    if c["docs_status"] == "returned":
        return {"stage": "documents", "title": "Your documents came back", "text": c["docs_note"] or "", "href": "/documents", "label": "Fix documents"}
    if c["docs_status"] == "draft":
        return {"stage": "documents", "title": "Get your documents ready", "text": "Each file is checked as you upload it. Your developers can test at the same time.",
                "href": "/documents", "label": "Open documents"}
    if t["build"]["state"] != "done":
        return {"stage": "build", "title": "Finish the test sign-in", "text": "Your documents are in. Now show that your app works.", "href": "/build", "label": "Open build"}
    if c["docs_status"] == "submitted":
        return {"stage": "review", "title": "A reviewer has your documents", "text": "Testing is complete, so nothing else waits on you.", "href": None, "label": None}
    return {"stage": "launch", "title": "You can ask to go live", "text": "Both tracks are done.", "href": "/launch", "label": "Ask to go live"}


def overview(c):
    s = submission(c)
    t = progress.tracker(c, s["ready"], s["needed"])
    return {"case": case_json(c), "tracker": t, "stall": progress.stall(c), "submission": s, "next": next_step(c, t),
            "blockers": [{"code": b["code"], "title": b["title"], "fix": b["fix"]} for b in progress.launch_blockers(c)]}


def fresh():
    return db.one("SELECT * FROM cases WHERE id=?", g.case["id"])


@bp.get("/case")
@need("partner")
def get_case():
    rows = db.all("SELECT * FROM traces WHERE case_id=? AND sim=0 ORDER BY id DESC LIMIT 4", g.case["id"])
    return jsonify(**overview(g.case), recent=[trace_row(r) for r in rows])


def docs_json(c):
    return jsonify(case=case_json(c), **submission(c), locked=c["docs_status"] in ("submitted", "accepted"),
                   auto=POLICY["auto_accept_documents"],
                   claims=[{"key": k, "label": v["label"], "sensitive": bool(v.get("sensitive"))} for k, v in POLICY["claims"].items()])


@bp.get("/documents")
@need("partner")
def get_documents():
    return docs_json(g.case)


def unlocked():
    if g.case["docs_status"] in ("submitted", "accepted"):
        raise Problem("These documents are already sent, so they cannot be changed.", status=409)


@bp.post("/profile")
@need("partner")
def profile():
    unlocked()
    want = body().get("claims")
    claims = [c for c in want if c in POLICY["claims"]] if isinstance(want, list) and builtins_all_str(want) else []
    if len(field("name")) < 3:
        raise Problem("Enter the institution name.", "name")
    db.do("UPDATE cases SET name=?,tin=?,licence_no=?,purpose=?,claims=? WHERE id=?", field("name"), re.sub(r"\D", "", field("tin", 20)),
          field("licence_no", 60), field("purpose", 2000), db.js(claims), g.case["id"])
    c = fresh()
    for r in db.all("SELECT * FROM documents WHERE case_id=?", c["id"]):  # a profile change can change what matches
        db.do("UPDATE documents SET checks=? WHERE id=?", db.js(documents.check(r["doc"], bytes(r["body"]), r["filename"], c)), r["id"])
    return docs_json(c)


def builtins_all_str(xs):
    return not [x for x in xs if not isinstance(x, str)]


def store(doc, data, name):
    res = documents.check(doc, data, name, g.case)
    db.do("INSERT INTO documents(case_id,doc,filename,body,checks,at) VALUES(?,?,?,?,?,?) ON CONFLICT(case_id,doc) "
          "DO UPDATE SET filename=excluded.filename,body=excluded.body,checks=excluded.checks,at=excluded.at,dispute=NULL",
          g.case["id"], doc, name, data, db.js(res), db.now())
    return docs_json(fresh())


@bp.post("/documents/<doc>")
@need("partner")
def upload(doc):
    unlocked()
    if doc not in documents.needed(g.case["kind"]):
        abort(404)
    f = request.files.get("file")
    data = f.read(documents.MAX_BYTES + 1) if f else b""
    name = re.sub(r"[^\w .()-]", "_", (f.filename if f else "") or "")[-120:]
    if not data:
        raise Problem("Choose a file first.", doc)
    if len(data) > documents.MAX_BYTES:
        raise Problem("That file is over 4 MB. Export a smaller PDF.", doc)
    if not (data[:5] == b"%PDF-" or name.lower().endswith(".txt")):
        raise Problem("Upload a PDF.", doc)
    return store(doc, data, name)


@bp.post("/documents/example-licence")
@need("partner")
def example_licence():
    """Inside the example workspace only: use a renewed licence, so nobody needs to find a file."""
    unlocked()
    if not g.case["demo"]:
        abort(404)
    return store("nbe_licence", demo.renewed_licence(g.case), "renewed-licence.txt")


@bp.post("/documents/<doc>/dispute")
@need("partner")
def dispute(doc):
    """A check can be wrong. The institution may say so, and a person then decides."""
    unlocked()
    why = field("why", 500)
    if len(why.split()) < 3:
        raise Problem("Say in a few words why the check is wrong.", "why")
    if not db.do("UPDATE documents SET dispute=? WHERE case_id=? AND doc=?", why, g.case["id"], doc).rowcount:
        abort(404)
    db.audit(g.user["email"], f"disputed the check on {doc}", g.case["id"])
    return docs_json(fresh())


@bp.post("/submit")
@need("partner")
def submit():
    unlocked()
    v = submission(g.case)["verdict"]
    if v == "fix":
        raise Problem("Some items still need fixing.", status=409)
    cid, auto = g.case["id"], v == "pass" and POLICY["auto_accept_documents"]
    with db.together():
        db.do("INSERT INTO submissions(case_id,at,outcome,decided,by_rules) VALUES(?,?,?,?,?)", cid, db.now(),
              "accepted" if auto else None, db.now() if auto else None, int(auto))
        db.do("UPDATE cases SET docs_status=?,docs_note=NULL WHERE id=?", "accepted" if auto else "submitted", cid)
        progress.close_stage(cid, "documents")
        progress.open_stage(cid, "review")
        if auto:
            progress.close_stage(cid, "review")
        db.audit("rules" if auto else g.user["email"], "documents accepted by rules" if auto else "documents submitted", cid)
    return docs_json(fresh())


def build_json(c):
    cl = own_client(c)
    rows = db.all("SELECT * FROM traces WHERE case_id=? ORDER BY id DESC LIMIT 20", c["id"])
    conf = progress.conformance(c["id"])
    b = sandbox.base()
    return jsonify(client_id=cl["client_id"], key=cl["jwk"], redirects=json.loads(cl["redirects"]), example=bool(c["demo"]),
                   endpoints={"authorize": b + "/authorize", "token": sandbox.token_endpoint(), "userinfo": b + "/oidc/userinfo",
                              "jwks": b + "/.well-known/jwks.json", "issuer": b},
                   checks=[{"key": k, "name": n, "done": bool(conf[k])} for k, n in progress.CHECKS.items()], requests=[trace_row(r) for r in rows])


@bp.get("/build")
@need("partner")
def get_build():
    return build_json(g.case)


@bp.post("/key")
@need("partner")
def key():
    try:
        k = json.loads(field("jwk", 8000))
        k = k["keys"][0] if "keys" in k else k
        if set(k) & {"d", "p", "q", "dp", "dq", "qi"}:
            raise Problem("That is the private key. It was not saved. Make a new pair and register only the public half.", "jwk")
        clean = {x: k[x] for x in ("kty", "n", "e")}
        if sandbox.jwt.PyJWK(clean, algorithm="RS256").key.key_size < 2048:
            raise ValueError
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, sandbox.jwt.PyJWTError) as e:
        raise Problem("That is not a usable public key. It must be an RSA key of 2048 bits or more, in JWK form.", "jwk") from e
    db.do("UPDATE clients SET jwk=?,key_at=? WHERE client_id=?", json.dumps(clean), db.now(), own_client()["client_id"])
    db.audit(g.user["email"], "registered a public key", g.case["id"])
    return build_json(g.case)


@bp.post("/redirects")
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
        if not ok or (p.scheme == "http" and p.hostname not in ("localhost", "127.0.0.1")):
            raise Problem(f"{u} is not allowed. Use https, or http only on localhost. No wildcards.", "redirects")
        good.append(u)
    db.do("UPDATE clients SET redirects=? WHERE client_id=?", db.js(good[:5]), own_client()["client_id"])
    return build_json(g.case)


@bp.post("/practice")
@need("partner")
def practice():
    f = field("fault")
    if f not in simulator.FAULTS:
        raise Problem("Choose a mistake from the list.", "fault")
    throttle(f"practice:{g.case['id']}", 60, 600)
    cl = own_client()
    cid = cl["client_id"] if g.case["demo"] and json.loads(cl["redirects"]) else None
    row = simulator.run(current_app.test_client(), g.case["id"], f, cid)
    return jsonify(id=row["id"])


@bp.get("/requests/<int:tid>")
@need("partner")
def get_request(tid):
    t = db.one("SELECT * FROM traces WHERE id=? AND case_id=?", tid, g.case["id"]) or abort(404)
    return jsonify(trace_json(t, sandbox.client(t["client_id"])))


def question_json(q):
    s = knowledge.SOURCES.get(q["source"], {}) if q["source"] else {}
    return {"id": q["id"], "text": q["text"], "at": q["at"], "waiting": q["status"] == "waiting", "answer": None if q["status"] == "waiting" else q["answer"],
            "source": {"label": s.get("label", ""), "url": s.get("url", "")}, "from_guide": q["answered_by"] == "guide", "helpful": q["helpful"]}


def questions_json():
    rows = db.all("SELECT * FROM questions WHERE case_id=? ORDER BY id DESC LIMIT 50", g.case["id"])
    return jsonify(questions=[question_json(q) for q in rows], languages=llm.enabled())


@bp.get("/questions")
@need("partner")
def get_questions():
    return questions_json()


@bp.post("/questions")
@need("partner")
def ask():
    q = field("text", 1000)
    if len(q) < 4:
        raise Problem("Type a question first.", "text")
    throttle(f"ask:{g.case['id']}", 40, 600)
    a, now, q = knowledge.answer(q), db.now(), diagnose.redact(q)
    if a:
        text, _ = llm.reword(a["text"], field("language"))
        db.insert("questions", case_id=g.case["id"], text=q, at=now, answer=text, source=a["source"], answered=db.now(), answered_by="guide", status="answered")
    else:
        db.insert("questions", case_id=g.case["id"], text=q, at=now, status="waiting")
    return questions_json()


@bp.post("/questions/<int:qid>/feedback")
@need("partner")
def ask_feedback(qid):
    """An answer that missed goes to a person, and its clock still counts from the first ask."""
    if not db.one("SELECT 1 x FROM questions WHERE id=? AND case_id=? AND answered_by='guide'", qid, g.case["id"]):
        abort(404)
    if body().get("helpful") is True:
        db.do("UPDATE questions SET helpful=1 WHERE id=?", qid)
    else:
        db.do("UPDATE questions SET helpful=0,status='waiting',answered=NULL,answered_by=NULL WHERE id=?", qid)
    return questions_json()


@bp.post("/launch")
@need("partner")
def launch():
    if g.case["launch_status"] in ("requested", "live"):
        raise Problem("You have already asked to go live.", status=409)
    db.do("UPDATE cases SET live_redirect=?,security_contact=? WHERE id=?", field("live_redirect"), field("security_contact"), g.case["id"])
    c = fresh()
    if body().get("go") is True:
        if progress.launch_blockers(c):
            raise Problem("Some items are still open.", status=409)
        with db.together():
            db.do("UPDATE cases SET launch_status='requested',launch_note=NULL WHERE id=?", c["id"])
            progress.close_stage(c["id"], "build")
            progress.open_stage(c["id"], "launch")
            db.audit(g.user["email"], "asked to go live", c["id"])
    return jsonify(overview(fresh()))


# --------------------------------------------------------------------- staff
def the_case(cid):
    c = db.one("SELECT * FROM cases WHERE id=?", cid)
    if not c or c["demo"] != g.user["demo"]:  # example reviewers see only their own example
        abort(404)
    return c


@bp.get("/staff/queue")
@need("staff")
def queue():
    rows, waiting = [], []
    for c in progress.group_cases(g.user["demo"]):
        qs = db.all("SELECT * FROM questions WHERE case_id=? AND status='waiting' ORDER BY at", c["id"])
        waiting += [{"id": q["id"], "text": q["text"], "at": q["at"], "case_id": c["id"], "institution": c["name"]} for q in qs]
        if c["launch_status"] == "live":
            continue
        s = progress.stall(c)
        decide = "Documents" if c["docs_status"] == "submitted" else "Go live" if c["launch_status"] == "requested" else None
        rows.append({"id": c["id"], "name": c["name"], "kind": POLICY["kinds"][c["kind"]]["label"], "days": round((db.now() - c["created"]) / 86400, 1),
                     "decide": decide, "reasons": s["reasons"], "risk": s["risk"], "group": "decide" if decide else "stuck" if s["reasons"] else "moving"})
    order = {"decide": 0, "stuck": 1, "moving": 2}
    rows.sort(key=lambda r: (order[r["group"]], -r["days"]))
    return jsonify(cases=rows, questions=sorted(waiting, key=lambda q: q["at"]))


@bp.get("/staff/cases/<int:cid>")
@need("staff")
def staff_case(cid):
    c = the_case(cid)
    labels = {k: v for k, v in POLICY["claims"].items()}
    log = db.all("SELECT * FROM audit WHERE case_id=? ORDER BY id DESC LIMIT 30", cid)
    return jsonify(**overview(c), claims=[{"label": labels[k]["label"], "sensitive": bool(labels[k].get("sensitive"))} for k in json.loads(c["claims"])],
                   log=[{"what": x["what"], "who": x["who"], "at": x["at"]} for x in log])


@bp.get("/staff/documents/<int:did>")
@need("staff")
def staff_document(did):
    d = db.one("SELECT * FROM documents WHERE id=?", did) or abort(404)
    the_case(d["case_id"])
    db.audit(g.user["email"], f"opened {d['doc']}", d["case_id"])
    # Always a download, so an uploaded file never runs inside this site.
    return send_file(io.BytesIO(bytes(d["body"])), "application/octet-stream", as_attachment=True, download_name=d["filename"])


def note():
    n = field("note", 1000)
    if len(n) < 5:
        raise Problem("Say what the institution should change.", "note")
    return n


@bp.post("/staff/cases/<int:cid>/documents")
@need("staff")
def staff_documents(cid):
    c = the_case(cid)
    if c["docs_status"] != "submitted":
        raise Problem("Someone has already decided this.", status=409)
    ok = body().get("accept") is True
    why, out = (None, "accepted") if ok else (note(), "returned")
    with db.together():
        db.do("UPDATE submissions SET outcome=?,decided=? WHERE case_id=? AND outcome IS NULL", out, db.now(), cid)
        db.do("UPDATE cases SET docs_status=?,docs_note=? WHERE id=?", out, why, cid)
        progress.close_stage(cid, "review")
        if not ok:
            progress.open_stage(cid, "documents")
        db.audit(g.user["email"], f"documents {out}", cid)
    return staff_case(cid)


@bp.post("/staff/cases/<int:cid>/launch")
@need("staff")
def staff_launch(cid):
    c = the_case(cid)
    if c["launch_status"] != "requested":
        raise Problem("Someone has already decided this.", status=409)
    if body().get("accept") is True:
        live = field("live_client_id")
        if not live:
            raise Problem("Enter the live client ID that FaydaVerse issued.", "live_client_id")
        if progress.launch_blockers(c):
            raise Problem("Something is outstanding again. Check the case.", status=409)
        with db.together():
            db.do("UPDATE cases SET launch_status='live',live_client_id=? WHERE id=?", live, cid)
            progress.close_stage(cid, "launch")
            if not c["demo"]:
                for st, s in progress.spent(cid).items():
                    db.do("INSERT INTO history(stage,days) VALUES(?,?)", st, s["days"])
            db.audit(g.user["email"], "approved going live", cid)
    else:
        why = note()
        with db.together():
            db.do("UPDATE cases SET launch_status='returned',launch_note=? WHERE id=?", why, cid)
            progress.close_stage(cid, "launch")
            progress.open_stage(cid, "build")
            db.audit(g.user["email"], "returned the go-live request", cid)
    return staff_case(cid)


@bp.post("/staff/questions/<int:qid>")
@need("staff")
def staff_answer(qid):
    q = db.one("SELECT * FROM questions WHERE id=? AND status='waiting'", qid) or abort(404)
    c = the_case(q["case_id"])
    text = field("answer", 3000)
    if len(text) < 5:
        raise Problem("Write an answer first.", "answer")
    # Staff word the shared question themselves, so no partner's details travel to another.
    shared = field("shared", 300)
    if body().get("share") is True and len(shared) < 8:
        raise Problem("Write a general version of the question to share.", "shared")
    db.do("UPDATE questions SET answer=?,source='staff',answered=?,answered_by=?,status='answered' WHERE id=?", text, db.now(), g.user["name"], qid)
    if body().get("share") is True and not c["demo"]:
        db.insert("kb_extra", question=shared, answer=text, added_by=g.user["email"], at=db.now())
    db.audit(g.user["email"], "answered a question", q["case_id"])
    return queue()


@bp.get("/staff/measures")
@need("staff")
def staff_measures():
    m = progress.measures(g.user["demo"])
    m["stages"] = [{"name": k, "days": v[0] if v else None, "count": v[1] if v else 0} for k, v in m["stages"].items()]
    return jsonify(**m, example=bool(g.user["demo"]))
