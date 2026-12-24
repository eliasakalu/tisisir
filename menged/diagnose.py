"""Turn evidence (a sandbox request or a pasted log) into facts, then into causes."""
import base64
import json
import math
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from . import engine

RULES = engine.load("diagnosis")
# Forums and chat apps turn plain quotes into curly ones.
QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"})
KNOWN_ERRORS = {
    "invalid_assertion", "invalid_assertion_type", "invalid_transaction", "invalid_redirect_uri",
    "invalid_request", "invalid_grant", "invalid_client_id", "invalid_client", "invalid_token", "invalid_input",
    "unsupported_pkce_challenge_method", "invalid_scope", "unknown_error", "invalid_dpop_proof",
    "use_dpop_nonce", "invalid_claim", "invalid_acr",
}
# When a log shows only a code, list what could cause it and what to paste next.
CANDIDATES = {
    "invalid_assertion": (["iss or sub is not your client ID", "aud is not the exact token endpoint",
                           "jti is missing or reused", "exp has passed or uses milliseconds",
                           "the private key does not match the registered public key"],
                          "the client_assertion value and the token endpoint address"),
    "invalid_transaction": (["the code was already used", "the code expired", "the sign-in was interrupted"],
                            "the full token request with its time, and any retries around it"),
    "invalid_request": (["a required field is missing", "the body was sent as JSON", "the code is not valid"],
                        "the token request body and its Content-Type header"),
    "invalid_redirect_uri": (["a slash, http/https or host difference from the registered address"],
                             "the redirect_uri you sent and the one you registered"),
    "invalid_assertion_type": (["client_assertion_type is missing or misspelled"], "the token request body"),
    "invalid_grant": (["the PKCE verifier does not match", "the code was used or expired"],
                      "the token request body, with the code and verifier hidden"),
    "invalid_token": (["the access token expired", "the ID token was sent instead"], "the userinfo request headers"),
}


def b64json(part):
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def url_diff(sent, registered):
    """Name the first part in which two addresses differ, or None if they match."""
    if sent == registered:
        return None
    if sent.rstrip("/") == registered.rstrip("/"):
        return "trailing_slash"
    try:
        a, b = urlsplit(sent), urlsplit(registered)
        if a.scheme != b.scheme and a[1:] == b[1:]:
            return "scheme"
        if (a.hostname or "") != (b.hostname or ""):
            return "host"
        if a.port != b.port:
            return "port"
    except ValueError:
        return "host"
    if a.path.lower() == b.path.lower() and a.path != b.path:
        return "case"
    return "path" if a.path != b.path else "query"


def closest(sent, registered):
    order = ["trailing_slash", "scheme", "case", "query", "path", "port", "host"]
    return min(registered, key=lambda r: order.index(url_diff(sent, r) or "trailing_slash"), default=None)


def redirect_facts(sent, registered):
    if sent is None:
        return {"redirect_uri": None}
    if not registered:
        return {"redirect_uri": sent}
    if sent in registered:
        return {"redirect_uri": sent, "redirect_diff": "none"}
    best = closest(sent, registered)
    return {"redirect_uri": sent, "registered_redirect": best, "redirect_diff": url_diff(sent, best)}


def assertion_facts(jwt_text, token_endpoint=None, now=None):
    """Facts from an assertion. Pass now only when we know when it was received."""
    if not jwt_text:
        return {"assertion_state": "missing"}
    try:
        head, body, _sig = jwt_text.split(".")
        head, body = b64json(head), b64json(body)
        if not isinstance(head, dict) or not isinstance(body, dict):
            raise ValueError
    except (ValueError, UnicodeDecodeError):
        return {"assertion_state": "malformed"}
    f = {"assertion_state": "read", "jwt_alg": head.get("alg")}
    for c in ("iss", "sub", "aud", "exp", "iat", "jti"):
        v = body.get(c)
        f[f"jwt_{c}"] = v if v != "" else None
    aud = f["jwt_aud"]
    if aud is not None and token_endpoint:
        f["token_endpoint"] = token_endpoint
        f["aud_ok"] = token_endpoint in (aud if isinstance(aud, list) else [aud])
    exp, iat = f["jwt_exp"], f["jwt_iat"]
    given = [t for t in (exp, iat) if t is not None]
    if any(isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) for t in given):
        f["times_numeric"] = False
        for k in ("jwt_exp", "jwt_iat"):
            if f[k] is not None:
                f[k] = str(f[k])
        return f
    if exp is not None and iat is not None:
        f["jwt_lifetime"] = int(exp - iat)
    if now is not None:
        if exp is not None:
            f["expired_by"] = int(now - exp)
        if iat is not None:
            f["iat_ahead_by"] = int(iat - now)
    return f


def diagnose(facts):
    findings, _ = engine.run(RULES, facts)
    return findings


# ---------------------------------------------------------------- pasted logs
_JWT = re.compile(r"eyJ[\w-]{5,}\.[\w-]+(?:\.[\w-]*)?")
_PRIVATE = re.compile(r"-----BEGIN (?:RSA |ENCRYPTED )?PRIVATE KEY-----|\"d\"\s*:\s*\"[\w-]{40,}\"")
_TIME = re.compile(r"\b(20\d\d-\d\d-\d\d[T ]\d\d:\d\d:\d\d)(?:[.,]\d+)?\s*(Z|[+-]\d\d:?\d\d)?")
_FIELDS = ("client_id", "redirect_uri", "grant_type", "response_type", "scope", "state", "code_challenge",
           "code_challenge_method", "code_verifier", "client_assertion_type", "client_secret", "code")
_SECRET_FIELDS = ("code_verifier", "client_secret", "code", "access_token", "id_token", "refresh_token",
                  "password", "otp", "individual_id")


def _field(text, name):
    m = re.search(rf"(?<![\w]){name}[\"']?\s*(?:=>|[=:])\s*[\"']?([^\s&\"',}}]+)", text)
    return unquote(m[1]) if m else None


def redact(text):
    """Remove signatures, keys and one-time values before a log is stored."""
    text = re.sub(r"-----BEGIN[^-]*PRIVATE KEY-----.*?(?:-----END[^-]*PRIVATE KEY-----|\Z)", "[private key removed]",
                  text, flags=re.S)
    text = re.sub(r'("(?:d|p|q|dp|dq|qi)"\s*:\s*")[\w-]{16,}', r"\1[removed]", text)
    text = _JWT.sub(lambda m: ".".join(m[0].split(".")[:1]) + ".[removed]", text)
    for n in _SECRET_FIELDS:
        text = re.sub(rf"(?<![\w])({n}[\"']?\s*(?:=>|[=:])\s*[\"']?)([^\s&\"',}}]+)", r"\1[removed]", text)
    return re.sub(r"(?i)(bearer\s+)[\w.-]{12,}", r"\1[removed]", text)


def read_log(text, client_id=None, registered=(), token_endpoint=None):
    """Facts, findings and notes for a pasted log. Says 'not enough evidence' when that is true."""
    text = text[:60_000].translate(QUOTES)
    facts, notes = {}, []
    if _PRIVATE.search(text):
        notes.append("Your paste contained a private key. It was not saved, but treat that key as leaked: "
                     "make a new pair and register the new public key.")
    codes = [c for c in re.findall(r"\b(?:invalid|unsupported|unknown|use)_\w+", text) if c in KNOWN_ERRORS]
    error = codes[0] if codes else None
    vals = {n: _field(text, n) for n in _FIELDS}
    if vals["code"] and (re.fullmatch(r"\d{3}|E\w+", vals["code"]) or vals["code"] in KNOWN_ERRORS):
        vals["code"] = None  # "status code: 400" is not an authorization code
    url = re.search(r"https?://[^\s\"'<>]*authorize\?[^\s\"'<>]+", text)
    urls_token = re.findall(r"https?://[^\s\"'<>?]*/token\b", text)
    is_token = bool(vals["grant_type"] or "client_assertion" in text or urls_token
                    or error in ("invalid_assertion", "invalid_transaction", "invalid_grant", "invalid_assertion_type"))
    if url:
        q = {k: v[0] for k, v in parse_qs(urlsplit(url[0]).query).items()}
        facts["step"] = "authorize"
        for k in ("response_type", "state", "code_challenge", "code_challenge_method"):
            facts[k] = q.get(k)
        facts["scope_has_openid"] = "openid" in q.get("scope", "").split()
        facts["client_id"] = q.get("client_id")
        facts.update(redirect_facts(q.get("redirect_uri"), registered))
        if "claims" in q:
            try:
                facts["claims_valid"] = isinstance(json.loads(q["claims"]), dict)
            except ValueError:
                facts["claims_valid"] = False
    elif is_token:
        facts["step"] = "token"
        ctype = re.search(r"(?i)content-type[\"']?\s*[:=]\s*[\"']?([\w./+-]+)", text)
        # A response header is also called Content-Type, so trust it only near a request.
        if ctype and re.search(r"(?i)\bPOST\b|request|headers", text[: ctype.start() + 1]):
            facts["content_type"] = ctype[1]
            facts["content_type_form"] = ctype[1].lower() == "application/x-www-form-urlencoded"
        if vals["grant_type"]:
            facts["grant_type"] = vals["grant_type"]
        if vals["redirect_uri"]:
            facts.update(redirect_facts(vals["redirect_uri"], registered))
        whole_body = bool(vals["grant_type"] and vals["code"])
        if vals["client_secret"]:
            facts["client_secret_present"] = True
            if "client_assertion" not in text:
                facts["assertion_state"] = "missing"
        elif whole_body and "client_assertion" not in text:
            facts["assertion_state"] = "missing"
            facts.setdefault("content_type_form", True)
        if vals["client_assertion_type"]:
            facts["assertion_type_ok"] = vals["client_assertion_type"].endswith(
                "oauth:client-assertion-type:jwt-bearer")
        if whole_body and not vals["code_verifier"]:
            facts["verifier_state"] = "missing"
            facts.setdefault("content_type_form", True)
        endpoint = urls_token[0] if urls_token else token_endpoint
        m = _JWT.search(text)
        if m:
            now = None
            t = _TIME.search(text)
            # Without a zone the time is ambiguous by hours, so it cannot prove expiry.
            if t and t[2]:
                now = datetime.fromisoformat((t[1].replace(" ", "T")) + t[2].replace("Z", "+00:00")) \
                    .astimezone(timezone.utc).timestamp()
            facts.update(assertion_facts(m[0], endpoint, now))
        else:
            facts.update(_claims_from_text(text, endpoint))
        cid = vals["client_id"] or client_id
        if cid:
            facts["client_id"] = cid
    low = text.lower()
    if re.search(r"unable to (?:get local issuer|verify the first)|certificate verify failed|self.signed cert|pkix path", low):
        facts["log_hint"] = "tls"
    elif re.search(r"econnrefused|etimedout|enotfound|connection (?:timed out|refused)|could not resolve|connect timeout", low):
        facts["log_hint"] = "network"
    elif "cors" in low or "access-control-allow-origin" in low:
        facts["log_hint"] = "cors"
    findings = diagnose(facts)
    out = {"error": error, "findings": findings, "notes": notes, "facts": facts}
    if not any(f["severity"] == "error" for f in findings):
        causes, need = CANDIDATES.get(error, ([], "the request you sent and the full error response"))
        out["candidates"], out["need"] = causes, need
    return out


def _claims_from_text(text, endpoint):
    """Many people paste the decoded payload rather than the token."""
    for m in re.finditer(r"\{[^{}]*\"(?:iss|sub|aud)\"[^{}]*\}", text):
        try:
            body = json.loads(m[0])
        except ValueError:
            continue
        alg = re.search(r"\"alg\"\s*:\s*\"(\w+)\"", text)
        fake = ".".join(base64.urlsafe_b64encode(json.dumps(x).encode()).decode().rstrip("=")
                        for x in ({"alg": alg[1] if alg else None}, body)) + ".x"
        f = assertion_facts(fake, endpoint)
        if not alg:
            f.pop("jwt_alg")
        return f
    return {}
