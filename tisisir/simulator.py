"""A practice client that makes real requests to the sandbox with one mistake planted in them.

Used in two places: the "practise with a broken request" page, and the accuracy measurement,
where the planted mistake is the known right answer.
"""
import json
import secrets
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from . import db, sandbox

# key: (label for people, cause code the diagnosis should name)
FAULTS = {
    "none": ("A correct sign-in", None),
    "aud_issuer": ("aud set to the site address, not the token endpoint", "jwt_aud"),
    "iss_company": ("iss set to the company name", "jwt_iss"),
    "sub_user": ("sub set to a user ID", "jwt_sub"),
    "no_jti": ("jti left out", "jwt_jti"),
    "jti_reused": ("the same assertion used twice", "jwt_jti"),
    "milliseconds": ("times in milliseconds", "jwt_milliseconds"),
    "expired": ("an expired assertion", "jwt_exp"),
    "no_exp": ("exp left out", "jwt_exp"),
    "no_iat": ("iat left out", "jwt_iat"),
    "clock_fast": ("a server clock 10 minutes fast", "jwt_clock"),
    "text_times": ("times sent as text", "jwt_time_type"),
    "wrong_key": ("signed with a different private key", "jwt_signature"),
    "hs256": ("signed with a shared secret", "jwt_alg"),
    "cut_jwt": ("assertion cut short", "assertion_malformed"),
    "client_secret": ("a client secret in place of an assertion", "client_secret"),
    "no_assertion": ("no assertion at all", "assertion_missing"),
    "bad_type": ("assertion type misspelled", "assertion_type"),
    "json_body": ("token request sent as JSON", "content_type"),
    "bad_grant": ("wrong grant type", "grant_type"),
    "code_twice": ("authorization code used twice", "auth_code_used"),
    "code_old": ("authorization code too old", "auth_code_expired"),
    "code_cut": ("authorization code cut short", "auth_code_unknown"),
    "no_code": ("authorization code left out", "auth_code_missing"),
    "no_verifier": ("PKCE verifier left out", "pkce_verifier"),
    "challenge_as_verifier": ("PKCE challenge sent as the verifier", "pkce_verifier"),
    "other_verifier": ("PKCE verifier from another session", "pkce_verifier"),
    "slash": ("extra slash on the redirect address", "redirect_uri"),
    "http": ("http in place of https", "redirect_uri"),
    "token_redirect": ("different redirect address in the token request", "redirect_uri"),
    "no_pkce": ("no PKCE challenge", "pkce_challenge"),
    "plain_pkce": ("PKCE method set to plain", "pkce_method"),
    "implicit": ("response type set to token", "response_type"),
    "no_openid": ("scope without openid", "scope"),
    "claims_broken": ("claims encoded twice", "claims"),
    "id_token_userinfo": ("ID token sent to userinfo", "bearer"),
}


def ensure_client(case_id):
    cid = f"practice-{case_id}"
    if not sandbox.client(cid):
        db.do("INSERT INTO clients(client_id,case_id,jwk,redirects,sim) VALUES(?,?,?,?,1)", cid, case_id, None, json.dumps(["https://bank.example.test/callback"]))
    return cid


def run(http, case_id, faults, cid=None):
    """Run one sign-in through `http` (a Flask test client). Returns the last trace row."""
    faults = {faults} if isinstance(faults, str) else set(faults)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    # Example workspaces run as their own client, so the checks fill in. Nobody else may.
    cid = cid or ensure_client(case_id)
    db.do("UPDATE clients SET jwk=? WHERE client_id=?", json.dumps({k: pub[k] for k in ("kty", "n", "e")}), cid)
    start = db.one("SELECT COALESCE(MAX(id),0) m FROM traces")["m"]
    _drive(http, cid, key, faults)
    db.get().commit()
    return db.one("SELECT * FROM traces WHERE client_id=? AND id>? ORDER BY id DESC LIMIT 1", cid, start)


def _drive(http, cid, key, x):
    uri = json.loads(sandbox.client(cid)["redirects"])[0]
    verifier = secrets.token_urlsafe(40)
    q = {"client_id": cid, "redirect_uri": uri, "response_type": "code", "scope": "openid profile email",
         "state": secrets.token_urlsafe(8), "code_challenge": sandbox.s256(verifier), "code_challenge_method": "S256"}
    if "slash" in x: q["redirect_uri"] += "/"
    if "http" in x: q["redirect_uri"] = q["redirect_uri"].replace("https", "http")
    if "no_pkce" in x: q.pop("code_challenge"), q.pop("code_challenge_method")
    if "plain_pkce" in x: q["code_challenge_method"] = "plain"
    if "implicit" in x: q["response_type"] = "token"
    if "no_openid" in x: q["scope"] = "profile"
    if "claims_broken" in x: q["claims"] = "%7B%22userinfo%22%3A%7B%7D%7D"
    if http.get("/sandbox/authorize", query_string=q).status_code != 200:
        return
    r = http.post("/sandbox/authorize/decision", data={
        "client_id": cid, "redirect_uri": uri, "state": q["state"], "challenge": q["code_challenge"],
        "claims": "name", "person": "p1", "action": "allow"})
    code = parse_qs(urlsplit(r.headers["Location"]).query)["code"][0]
    if "code_old" in x:
        db.do("UPDATE auth_codes SET at=at-900 WHERE code=?", code)

    now = int(time.time())
    if "clock_fast" in x: now += 600
    c = {"iss": cid, "sub": cid, "aud": sandbox.token_endpoint(), "iat": now, "exp": now + 300, "jti": str(uuid.uuid4())}
    if "aud_issuer" in x: c["aud"] = c["aud"].split("/sandbox")[0]
    if "iss_company" in x: c["iss"] = "Example Bank"
    if "sub_user" in x: c["sub"] = "user-1042"
    if "no_jti" in x: del c["jti"]
    if "no_exp" in x: del c["exp"]
    if "no_iat" in x: del c["iat"]
    if "milliseconds" in x: c["iat"], c["exp"] = now * 1000, now * 1000 + 300_000
    if "expired" in x: c["iat"], c["exp"] = now - 4000, now - 400
    if "text_times" in x: c["iat"], c["exp"] = str(now), str(now + 300)
    if "wrong_key" in x: key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signed = _raw_jwt(c, key) if "text_times" in x else (
        jwt.encode(c, "a-shared-secret-that-is-long-enough!", algorithm="HS256") if "hs256" in x
        else jwt.encode(c, key, algorithm="RS256"))
    body = {"grant_type": "authorization_code", "code": code, "redirect_uri": uri, "client_id": cid,
            "client_assertion": signed, "client_assertion_type": sandbox.ASSERTION_TYPE, "code_verifier": verifier}
    if "cut_jwt" in x: body["client_assertion"] = signed.split(".")[0] + ".eyJpc3Mi"
    if "client_secret" in x:
        del body["client_assertion"], body["client_assertion_type"]
        body["client_secret"] = "shhh"
    if "no_assertion" in x: del body["client_assertion"], body["client_assertion_type"]
    if "bad_type" in x: body["client_assertion_type"] = "jwt-bearer"
    if "bad_grant" in x: body["grant_type"] = "client_credentials"
    if "code_cut" in x: body["code"] = code[:-4]
    if "no_code" in x: del body["code"]
    if "no_verifier" in x: del body["code_verifier"]
    if "challenge_as_verifier" in x: body["code_verifier"] = q["code_challenge"]
    if "other_verifier" in x: body["code_verifier"] = secrets.token_urlsafe(40)
    if "token_redirect" in x: body["redirect_uri"] = uri.replace("/callback", "/login")
    send = lambda: http.post("/sandbox/oauth/v2/token", **({"json": body} if "json_body" in x else {"data": body}))  # noqa: E731
    r = send()
    if "jti_reused" in x:
        db.do("UPDATE auth_codes SET used=0 WHERE code=?", code)
        r = send()
    if "code_twice" in x:
        c["jti"] = str(uuid.uuid4())
        body["client_assertion"] = jwt.encode(c, key, algorithm="RS256")
        r = send()
    if r.status_code != 200:
        return
    t = r.get_json()
    http.get("/sandbox/oidc/userinfo", headers={
        "Authorization": "Bearer " + t["id_token" if "id_token_userinfo" in x else "access_token"]})


def _raw_jwt(claims, key):
    """PyJWT refuses to sign text times, but other libraries do not."""
    from jwt.api_jws import encode
    return encode(json.dumps(claims).encode(), key, algorithm="RS256")
