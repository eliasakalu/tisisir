"""Short fixes in Python and Node.js, filled with the institution's own settings."""

CODE = {
    "assertion": ("""now = int(time.time())
assertion = jwt.encode({
    "iss": "%(client_id)s",
    "sub": "%(client_id)s",
    "aud": "%(token_url)s",
    "iat": now,
    "exp": now + 300,
    "jti": str(uuid.uuid4()),
}, private_key, algorithm="RS256")""", """const now = Math.floor(Date.now() / 1000);
const claims = {
  iss: "%(client_id)s",
  sub: "%(client_id)s",
  aud: "%(token_url)s",
  iat: now,
  exp: now + 300,
  jti: crypto.randomUUID(),
};
// sign claims with your private key, algorithm RS256"""),
    "pkce": ("""verifier = secrets.token_urlsafe(48)          # keep in the session
digest = hashlib.sha256(verifier.encode()).digest()
challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
# sign-in link:  code_challenge=challenge, code_challenge_method=S256
# token request: code_verifier=verifier""", """const verifier = randomBytes(48).toString("base64url"); // keep in the session
const challenge = createHash("sha256").update(verifier).digest("base64url");
// sign-in link:  code_challenge=challenge, code_challenge_method=S256
// token request: code_verifier=verifier"""),
    "form": ("""requests.post("%(token_url)s", data={   # data, not json
    "grant_type": "authorization_code",
    "code": request.args["code"],
    "redirect_uri": "%(redirect)s",
    "client_id": "%(client_id)s",
    "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
    "client_assertion": assertion,
    "code_verifier": verifier,
})""", """await fetch("%(token_url)s", {
  method: "POST",
  body: new URLSearchParams({   // a form, not JSON
    grant_type: "authorization_code",
    code: req.query.code,
    redirect_uri: "%(redirect)s",
    client_id: "%(client_id)s",
    client_assertion_type: "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
    client_assertion: assertion,
    code_verifier: verifier,
  }),
});"""),
    "redirect": ("""REDIRECT_URI = "%(redirect)s"   # same value in both requests""",
                 """const REDIRECT_URI = "%(redirect)s"; // same value in both requests"""),
    "userinfo": ("""requests.get("%(userinfo_url)s",
    headers={"Authorization": "Bearer " + tokens["access_token"]})""", """await fetch("%(userinfo_url)s", {
  headers: { Authorization: `Bearer ${tokens.access_token}` },
});"""),
    "key": ("""# Print the public half your server really loads,
# then compare n with the key registered here.
key = json.loads(base64.b64decode(os.environ["FAYDA_PRIVATE_KEY_BASE64"]))
print(key["n"][:20])""", """// Print the public half your server really loads,
// then compare n with the key registered here.
const key = JSON.parse(Buffer.from(process.env.FAYDA_PRIVATE_KEY_BASE64, "base64"));
console.log(key.n.slice(0, 20));"""),
}


def fill(findings, client_id, redirect, token_url, userinfo_url):
    v = {"client_id": client_id, "redirect": redirect or "https://your-site.example/callback", "token_url": token_url,
         "userinfo_url": userinfo_url}
    seen = set()
    for f in findings:
        s = f.get("snippet")
        if s in CODE and s not in seen:  # one copy of each fix is enough
            seen.add(s)
            f["python"], f["node"] = (c % v for c in CODE[s])
    return findings
