"""A test sign-in service shaped like Fayda eSignet.

It follows the public eSignet specification and never contacts Fayda. The protocol checks
below decide pass or fail by themselves. The diagnosis rules only explain the result, and a
test asserts that the two always agree.
"""
import base64
import hashlib
import json
import secrets
import uuid
from urllib.parse import urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from flask import Blueprint, current_app, jsonify, make_response, redirect, render_template, request

from . import db, diagnose

bp = Blueprint("sandbox", __name__, url_prefix="/sandbox", static_folder="static", static_url_path="/assets")
CODE_LIFE, TOKEN_LIFE = 120, 3600
ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
# Invented people. No real Fayda data is used anywhere.
PEOPLE = {
    "p1": {"name#en": "Test Person One", "name#am": "ሙከራ አንድ", "gender": "Female", "birthdate": "1995/01/01",
           "email": "one@example.test", "phone_number": "+251900000001"},
    "p2": {"name#en": "Test Person Two", "name#am": "ሙከራ ሁለት", "gender": "Male", "birthdate": "1980/06/15",
           "email": "two@example.test", "phone_number": "+251900000002"},
}


def base():
    return current_app.config["PUBLIC_URL"] + "/sandbox"


def token_endpoint():
    return base() + "/oauth/v2/token"


def _new_key():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption()).decode()


def server_key():
    return db.setting("sandbox_key", _new_key)


def s256(v):
    return base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=")


def client(cid):
    return db.one("SELECT * FROM clients WHERE client_id=?", cid or "")


def record(cl, step, error, facts):
    findings = diagnose.diagnose(facts)
    if cl:
        db.do("INSERT INTO traces(case_id,client_id,sim,step,ok,error,facts,findings,at) VALUES(?,?,?,?,?,?,?,?,?)",
              cl["case_id"], cl["client_id"], cl["sim"], step, 0 if error else 1, error, db.js(facts), db.js(findings), db.now())
        db.do("DELETE FROM traces WHERE client_id=? AND id NOT IN (SELECT id FROM traces WHERE client_id=? ORDER BY id DESC LIMIT 500)",
              cl["client_id"], cl["client_id"])
    return findings


# ------------------------------------------------------------------ authorize
@bp.get("/authorize")
def authorize():
    q = request.args
    cl = client(q.get("client_id"))
    regs = json.loads(cl["redirects"]) if cl else []
    f = {"step": "authorize", "client_id": q.get("client_id") or None, "client_known": bool(cl),
         "scope_has_openid": "openid" in q.get("scope", "").split()}
    for k in ("response_type", "state", "code_challenge", "code_challenge_method"):
        f[k] = q.get(k) or None
    f.update(diagnose.redirect_facts(q.get("redirect_uri") or None, regs))
    claims = {}
    if q.get("claims"):
        try:
            claims = json.loads(q["claims"])
            f["claims_valid"] = isinstance(claims, dict)
        except ValueError:
            f["claims_valid"] = False
    wanted = claims.get("userinfo") if isinstance(claims, dict) else None
    if cl and not cl["sim"] and isinstance(wanted, dict):
        declared = json.loads(db.one("SELECT claims FROM cases WHERE id=?", cl["case_id"])["claims"])
        f["undeclared_claims"] = ", ".join(sorted(set(wanted) - set(declared))) or None
    err = None
    if not cl:
        err = "invalid_client_id"
    elif q.get("redirect_uri") not in regs:
        err = "invalid_redirect_uri"
    elif f["response_type"] != "code":
        err = "unsupported_response_type"
    elif not f["scope_has_openid"]:
        err = "invalid_scope"
    elif not f["code_challenge"]:
        err = "invalid_pkce_challenge"
    elif f["code_challenge_method"] != "S256":
        err = "unsupported_pkce_challenge_method"
    elif f.get("claims_valid") is False:
        err = "invalid_claim"
    findings = record(cl, "authorize", err, f)
    if err:
        # Never redirect on a bad client or address: that would make an open redirect.
        return render_template("sandbox_error.html", error=err, findings=findings), 400
    ask = sorted((wanted or {}).keys()) if isinstance(wanted, dict) else []
    if not ask and "profile" in q.get("scope", "").split():
        ask = ["birthdate", "gender", "name"]
    if not ask and "email" in q.get("scope", "").split():
        ask = ["email"]
    return render_template("sandbox_consent.html", people=PEOPLE, ask=ask, q={
        "client_id": q["client_id"], "redirect_uri": q["redirect_uri"], "state": q.get("state", ""),
        "nonce": q.get("nonce", ""), "challenge": q["code_challenge"], "claims": ",".join(ask),
        "locales": q.get("claims_locales", "")})


@bp.post("/authorize/decision")
def decision():
    p = request.form
    cl = client(p.get("client_id"))
    uri = p.get("redirect_uri", "")
    if not cl or uri not in json.loads(cl["redirects"]) or p.get("person", "p1") not in PEOPLE or not p.get("challenge"):
        return render_template("sandbox_error.html", error="invalid_request", findings=[]), 400
    out = {"state": p["state"]} if p.get("state") else {}
    if p.get("action") == "cancel":
        out.update(error="access_denied", error_description="The user cancelled")
    else:
        out["code"] = secrets.token_urlsafe(24)
        db.do("INSERT INTO auth_codes(code,client_id,redirect_uri,challenge,person,claims,locales,nonce,at) VALUES(?,?,?,?,?,?,?,?,?)",
              out["code"], cl["client_id"], uri, p["challenge"], p.get("person", "p1"), p.get("claims", ""),
              p.get("locales", ""), p.get("nonce") or None, db.now())
    return redirect(uri + ("&" if urlsplit(uri).query else "?") + urlencode(out), 302)


# ---------------------------------------------------------------------- token
@bp.post("/oauth/v2/token")
def token():
    ctype = (request.mimetype or "none").lower()
    form_ok = ctype == "application/x-www-form-urlencoded"
    body = request.form if form_ok else {}
    if not form_ok:
        got = request.get_json(silent=True)
        body = {k: v for k, v in got.items() if isinstance(v, str)} if isinstance(got, dict) else {}
    now = db.now()
    g = lambda k: body.get(k) or None  # noqa: E731
    cl = client(g("client_id"))
    f = {"step": "token", "content_type": ctype, "content_type_form": form_ok, "grant_type": g("grant_type"),
         "client_id": g("client_id"), "client_known": bool(cl), "client_secret_present": bool(g("client_secret")),
         "assertion_type_ok": g("client_assertion_type") == ASSERTION_TYPE}

    row = db.one("SELECT * FROM auth_codes WHERE code=? AND client_id=?", g("code") or "", g("client_id") or "")
    if not g("code"):
        f["code_state"] = "missing"
    elif not row:
        f["code_state"] = "unknown"
    elif row["used"]:
        f["code_state"] = "used"
    elif now - row["at"] > CODE_LIFE:
        f.update(code_state="expired", code_age=int(now - row["at"]))
    else:
        f["code_state"] = "good"
    if row:
        f.update(diagnose.redirect_facts(g("redirect_uri"), [row["redirect_uri"]]))
        if f["redirect_uri"] is None:
            f.update(redirect_uri="nothing", registered_redirect=row["redirect_uri"], redirect_diff="path")

    a = diagnose.assertion_facts(g("client_assertion"), token_endpoint(), now)
    f.update(a, strict_jti=True)
    assertion_ok = False
    if a["assertion_state"] == "read" and cl and cl["jwk"]:
        try:
            jwt.decode(g("client_assertion"), jwt.PyJWK(json.loads(cl["jwk"]), algorithm="RS256").key, algorithms=["RS256"],
                       options={"verify_aud": False, "verify_exp": False, "verify_iat": False, "verify_sub": False,
                                "verify_jti": False, "verify_iss": False, "verify_nbf": False, "require": []})
            f["signature_ok"] = True
        except jwt.PyJWTError:
            f["signature_ok"] = False
        if f["signature_ok"]:
            assertion_ok = _claims_ok(f)
            if f.get("jwt_jti"):
                # Insert is the check, so two requests racing with one jti cannot both pass.
                seen = db.do("INSERT OR IGNORE INTO jtis(client_id,jti,at) VALUES(?,?,?)", cl["client_id"], str(f["jwt_jti"]), now).rowcount == 0
                f["jti_reused"] = seen
                assertion_ok = assertion_ok and not seen
    elif a["assertion_state"] == "read" and cl:
        f["signature_ok"] = False

    v = g("code_verifier")
    if not v:
        f["verifier_state"] = "missing"
    elif row:
        f["verifier_state"] = ("good" if s256(v) == row["challenge"] else
                               "sent_challenge" if v == row["challenge"] else "mismatch")

    err = None
    if not form_ok or f["grant_type"] != "authorization_code":
        err = "invalid_request"
    elif not cl:
        err = "invalid_client_id"
    elif f["code_state"] == "missing":
        err = "invalid_request"
    elif f["code_state"] != "good":
        err = "invalid_transaction"
    elif f.get("redirect_diff") != "none":
        err = "invalid_redirect_uri"
    elif not f["assertion_type_ok"] and a["assertion_state"] != "missing":
        err = "invalid_assertion_type"
    elif not assertion_ok:
        err = "invalid_assertion"
    elif f["verifier_state"] != "good":
        err = "invalid_grant"
    if not err and db.do("UPDATE auth_codes SET used=1 WHERE code=? AND used=0", row["code"]).rowcount == 0:
        err, f["code_state"] = "invalid_transaction", "used"
    findings = record(cl, "token", err, f)
    if err:
        # Same terse shape as eSignet, plus a pointer to the full explanation.
        r = jsonify(error=err, error_description=err)
        r.headers["X-Tisisir-Causes"] = ",".join(x["code"] for x in findings if x["severity"] == "error")
        r.headers["Cache-Control"] = "no-store"
        return r, 400
    at = secrets.token_urlsafe(32)
    for table, life in (("tokens", TOKEN_LIFE), ("auth_codes", 86400), ("jtis", 86400)):
        db.do(f"DELETE FROM {table} WHERE at<?", now - life - 3600)
    db.do("INSERT INTO tokens(token,client_id,person,claims,locales,at) VALUES(?,?,?,?,?,?)", at, cl["client_id"], row["person"], row["claims"], row["locales"], now)
    idt = {"iss": base(), "sub": _psut(cl["client_id"], row["person"]), "aud": cl["client_id"], "iat": int(now),
           "exp": int(now) + TOKEN_LIFE}
    if row["nonce"]:
        idt["nonce"] = row["nonce"]
    r = jsonify(access_token=at, id_token=_sign(idt), token_type="Bearer", expires_in=TOKEN_LIFE)
    r.headers["Cache-Control"] = "no-store"
    return r


def _claims_ok(f):
    exp, iat = f["jwt_exp"], f["jwt_iat"]
    return (f["jwt_iss"] == f["client_id"] and f["jwt_sub"] == f["client_id"] and f.get("aud_ok") is True
            and f["jwt_jti"] is not None and f.get("times_numeric") is not False
            and exp is not None and iat is not None and max(exp, iat) <= 1e11
            and exp > iat and f["expired_by"] <= 0 and f["iat_ahead_by"] <= 30)


def _psut(cid, person):
    """A different stable ID per partner, as Fayda does, so partners cannot join their data."""
    return hashlib.sha256(f"{cid}:{person}".encode()).hexdigest()[:36]


def _sign(claims):
    return jwt.encode(claims, server_key(), algorithm="RS256", headers={"kid": "tisisir-test"})


# ------------------------------------------------------------------- userinfo
@bp.get("/oidc/userinfo")
def userinfo():
    head = request.headers.get("Authorization", "")
    tok = head[7:].strip() if head.startswith("Bearer ") else ""
    row = db.one("SELECT * FROM tokens WHERE token=?", tok)
    f = {"step": "userinfo", "bearer_state": "good"}
    if not tok:
        f["bearer_state"] = "missing"
    elif not row:
        f["bearer_state"] = "id_token" if tok.count(".") == 2 else "unknown"
    elif db.now() - row["at"] > TOKEN_LIFE:
        f["bearer_state"] = "expired"
    cl = client(row["client_id"]) if row else None
    if not cl and f["bearer_state"] == "id_token":
        try:  # find whose attempt this was; the token is ours only if the signature checks out
            pub = serialization.load_pem_private_key(server_key().encode(), None).public_key()
            cl = client(jwt.decode(tok, pub, algorithms=["RS256"], options={"verify_aud": False})["aud"])
        except (jwt.PyJWTError, KeyError):
            pass
    err = None if f["bearer_state"] == "good" else "invalid_token"
    record(cl, "userinfo", err, f)
    if err:
        return jsonify(error=err, error_description=err), 401
    p, out = PEOPLE[row["person"]], {"sub": _psut(row["client_id"], row["person"])}
    langs = row["locales"].split()
    for c in filter(None, row["claims"].split(",")):
        if c == "name":
            if len(langs) > 1:
                out.update({f"name#{x}": p[f"name#{x}"] for x in langs if f"name#{x}" in p})
            else:
                out["name"] = p["name#am" if langs == ["am"] else "name#en"]
        elif c in p:
            out[c] = p[c]
    out.update(iss=base(), aud=row["client_id"], iat=int(db.now()), jti=str(uuid.uuid4()))
    r = make_response(_sign(out))
    r.headers.update({"Content-Type": "application/jwt", "Cache-Control": "no-store"})
    return r


@bp.get("/.well-known/jwks.json")
def jwks():
    pub = serialization.load_pem_private_key(server_key().encode(), None).public_key()
    k = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(pub))
    return jsonify(keys=[{**{x: k[x] for x in ("kty", "n", "e")}, "kid": "tisisir-test", "use": "sig", "alg": "RS256"}])


@bp.get("/.well-known/openid-configuration")
def discovery():
    b = base()
    return jsonify(issuer=b, authorization_endpoint=b + "/authorize", token_endpoint=token_endpoint(),
                   userinfo_endpoint=b + "/oidc/userinfo", jwks_uri=b + "/.well-known/jwks.json",
                   response_types_supported=["code"], token_endpoint_auth_methods_supported=["private_key_jwt"],
                   token_endpoint_auth_signing_alg_values_supported=["RS256"], code_challenge_methods_supported=["S256"],
                   userinfo_signing_alg_values_supported=["RS256"], subject_types_supported=["pairwise"],
                   scopes_supported=["openid", "profile", "email"], id_token_signing_alg_values_supported=["RS256"])
