"""Fayda sign-in for Python servers. Needs PyJWT with cryptography: pip install "pyjwt[crypto]"

    fayda = FaydaClient.from_env()
    url, state, verifier = fayda.login_url()      # keep state and verifier in the user's session
    user = fayda.finish(request.args, state, verifier)
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import jwt

ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"


class FaydaError(Exception):
    """code is Fayda's own error, or one of: access_denied, state_mismatch, encrypted_userinfo, bad_response."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


class FaydaClient:
    def __init__(self, client_id, private_key_base64, redirect_uri, authorize_url, token_url, userinfo_url, jwks_url,
                 issuer=None, timeout=15):
        raw = json.loads(base64.b64decode(private_key_base64))
        key = raw["keys"][0] if "keys" in raw else raw
        self._key = jwt.PyJWK(key, algorithm="RS256").key
        self._jwks = jwt.PyJWKClient(jwks_url, timeout=timeout)
        self.client_id, self.redirect_uri, self.issuer, self.timeout = client_id, redirect_uri, issuer, timeout
        self.authorize_url, self.token_url, self.userinfo_url = authorize_url, token_url, userinfo_url

    @classmethod
    def from_env(cls):
        e = os.environ
        return cls(e["FAYDA_CLIENT_ID"], e["FAYDA_PRIVATE_KEY_BASE64"], e["FAYDA_REDIRECT_URI"], e["FAYDA_AUTHORIZE_URL"],
                   e["FAYDA_TOKEN_URL"], e["FAYDA_USERINFO_URL"], e["FAYDA_JWKS_URL"], e.get("FAYDA_ISSUER"))

    def login_url(self, claims=("name",), locales=None):
        """Pass claims=() for a yes/no check that returns no personal data."""
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        q = {"client_id": self.client_id, "redirect_uri": self.redirect_uri, "response_type": "code",
             "scope": "openid profile email" if claims else "openid", "state": state,
             "code_challenge": challenge, "code_challenge_method": "S256"}
        if claims:
            q["claims"] = json.dumps({"userinfo": {c: {"essential": True} for c in claims}, "id_token": {}})
        if locales:
            q["claims_locales"] = locales
        return self.authorize_url + "?" + urllib.parse.urlencode(q), state, verifier

    def finish(self, query, expected_state, verifier):
        """Call once with the query of the redirect. Returns the user's details."""
        if not expected_state or not hmac.compare_digest(query.get("state") or "", expected_state):
            raise FaydaError("state_mismatch", "start the sign-in again")
        if query.get("error"):
            raise FaydaError(query["error"], query.get("error_description") or "")
        if not query.get("code"):
            raise FaydaError("bad_response", "no code in the redirect")
        now = int(time.time())
        assertion = jwt.encode({"iss": self.client_id, "sub": self.client_id, "aud": self.token_url, "iat": now,
                                "exp": now + 300, "jti": str(uuid.uuid4())}, self._key, algorithm="RS256")
        t = json.loads(self._http(self.token_url, urllib.parse.urlencode({
            "grant_type": "authorization_code", "code": query["code"], "redirect_uri": self.redirect_uri,
            "client_id": self.client_id, "client_assertion_type": ASSERTION_TYPE, "client_assertion": assertion,
            "code_verifier": verifier}).encode()))
        ident = self._verify(t["id_token"], aud=True)
        user = self._verify(self._http(self.userinfo_url, None, {"Authorization": "Bearer " + t["access_token"]}).strip())
        if user.get("sub") != ident["sub"]:
            raise FaydaError("bad_response", "the two answers are about different people")
        return user

    def _verify(self, token, aud=False):
        if token.count(".") == 4:
            raise FaydaError("encrypted_userinfo", "this client is set up for encrypted replies; ask FaydaVerse for the settings")
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=["RS256"], audience=self.client_id if aud else None, issuer=self.issuer,
                              leeway=60, options={"verify_aud": aud, "require": ["sub"]})
        except jwt.PyJWTError as e:
            raise FaydaError("bad_response", str(e)) from e

    def _http(self, url, body, headers=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, headers or {}), timeout=self.timeout) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            try:
                d = json.loads(e.read())
            except ValueError:
                d = {}
            raise FaydaError(d.get("error", f"http_{e.code}"), d.get("error_description", "")) from e
