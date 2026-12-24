// Fayda sign-in for Node.js 18 or later. No packages needed.
//
//   const fayda = FaydaClient.fromEnv();
//   const { url, state, verifier } = fayda.loginUrl();   // keep state and verifier in the user's session
//   const user = await fayda.finish(req.query, state, verifier);
import { createHash, createPrivateKey, createPublicKey, randomBytes, randomUUID, sign, timingSafeEqual, verify } from "node:crypto";

const ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer";
const b64 = (x) => Buffer.from(typeof x === "string" ? x : JSON.stringify(x)).toString("base64url");
const same = (a, b) => {
  const [x, y] = [Buffer.from(String(a ?? "")), Buffer.from(String(b ?? ""))];
  return x.length > 0 && x.length === y.length && timingSafeEqual(x, y);
};

export class FaydaError extends Error {
  constructor(code, detail = "") {
    super(detail ? `${code}: ${detail}` : code);
    this.code = code;
    this.detail = detail;
  }
}

export class FaydaClient {
  constructor({ clientId, privateKeyBase64, redirectUri, authorizeUrl, tokenUrl, userinfoUrl, jwksUrl, issuer, timeout = 15000 }) {
    const raw = JSON.parse(Buffer.from(privateKeyBase64, "base64").toString());
    this.key = createPrivateKey({ key: raw.keys ? raw.keys[0] : raw, format: "jwk" });
    Object.assign(this, { clientId, redirectUri, authorizeUrl, tokenUrl, userinfoUrl, jwksUrl, issuer, timeout });
  }

  static fromEnv(e = process.env) {
    return new FaydaClient({
      clientId: e.FAYDA_CLIENT_ID, privateKeyBase64: e.FAYDA_PRIVATE_KEY_BASE64, redirectUri: e.FAYDA_REDIRECT_URI,
      authorizeUrl: e.FAYDA_AUTHORIZE_URL, tokenUrl: e.FAYDA_TOKEN_URL, userinfoUrl: e.FAYDA_USERINFO_URL,
      jwksUrl: e.FAYDA_JWKS_URL, issuer: e.FAYDA_ISSUER,
    });
  }

  // Pass { claims: [] } for a yes/no check that returns no personal data.
  loginUrl({ claims = ["name"], locales } = {}) {
    const state = randomBytes(24).toString("base64url");
    const verifier = randomBytes(48).toString("base64url");
    const q = new URLSearchParams({
      client_id: this.clientId, redirect_uri: this.redirectUri, response_type: "code",
      scope: claims.length ? "openid profile email" : "openid", state,
      code_challenge: createHash("sha256").update(verifier).digest("base64url"), code_challenge_method: "S256",
    });
    if (claims.length) {
      q.set("claims", JSON.stringify({ userinfo: Object.fromEntries(claims.map((c) => [c, { essential: true }])), id_token: {} }));
    }
    if (locales) q.set("claims_locales", locales);
    return { url: `${this.authorizeUrl}?${q}`, state, verifier };
  }

  // Call once with the query of the redirect. Returns the user's details.
  async finish(query, expectedState, verifier) {
    if (!same(query.state, expectedState)) throw new FaydaError("state_mismatch", "start the sign-in again");
    if (query.error) throw new FaydaError(query.error, query.error_description);
    if (!query.code) throw new FaydaError("bad_response", "no code in the redirect");
    const now = Math.floor(Date.now() / 1000);
    const unsigned = `${b64({ alg: "RS256", typ: "JWT" })}.${b64({
      iss: this.clientId, sub: this.clientId, aud: this.tokenUrl, iat: now, exp: now + 300, jti: randomUUID(),
    })}`;
    const assertion = `${unsigned}.${sign("RSA-SHA256", Buffer.from(unsigned), this.key).toString("base64url")}`;
    const t = JSON.parse(await this.#http(this.tokenUrl, {
      method: "POST",
      body: new URLSearchParams({
        grant_type: "authorization_code", code: query.code, redirect_uri: this.redirectUri, client_id: this.clientId,
        client_assertion_type: ASSERTION_TYPE, client_assertion: assertion, code_verifier: verifier,
      }),
    }));
    const ident = await this.#verify(t.id_token);
    if (![ident.aud].flat().includes(this.clientId)) throw new FaydaError("bad_response", "the ID token is for another client");
    if (!(ident.exp > now - 60)) throw new FaydaError("bad_response", "the ID token has expired");
    const user = await this.#verify((await this.#http(this.userinfoUrl, { headers: { Authorization: `Bearer ${t.access_token}` } })).trim());
    if (!user.sub || user.sub !== ident.sub) throw new FaydaError("bad_response", "the two answers are about different people");
    return user;
  }

  async #verify(token) {
    const parts = String(token).split(".");
    if (parts.length === 5) throw new FaydaError("encrypted_userinfo", "this client is set up for encrypted replies; ask FaydaVerse for the settings");
    if (parts.length !== 3) throw new FaydaError("bad_response", "expected a signed JWT");
    const head = JSON.parse(Buffer.from(parts[0], "base64url"));
    if (head.alg !== "RS256") throw new FaydaError("bad_response", `unexpected algorithm ${head.alg}`);
    let jwk = this.keys?.find((k) => k.kid === head.kid);
    if (!jwk) {
      this.keys = JSON.parse(await this.#http(this.jwksUrl)).keys;
      jwk = this.keys.find((k) => k.kid === head.kid);
    }
    const ok = jwk && verify("RSA-SHA256", Buffer.from(`${parts[0]}.${parts[1]}`), createPublicKey({ key: jwk, format: "jwk" }), Buffer.from(parts[2], "base64url"));
    if (!ok) throw new FaydaError("bad_response", "the signature is not valid");
    const body = JSON.parse(Buffer.from(parts[1], "base64url"));
    if (this.issuer && body.iss !== this.issuer) throw new FaydaError("bad_response", `unexpected issuer ${body.iss}`);
    return body;
  }

  async #http(url, init = {}) {
    const r = await fetch(url, { ...init, signal: AbortSignal.timeout(this.timeout) });
    const text = await r.text();
    if (r.ok) return text;
    let d = {};
    try { d = JSON.parse(text); } catch { /* not JSON */ }
    throw new FaydaError(d.error ?? `http_${r.status}`, d.error_description);
  }
}
