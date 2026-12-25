// A tiny website with a Fayda test sign-in.
//
// 1. Put the fayda-test.env file from the Build page in this folder.
// 2. node --env-file=fayda-test.env example-app.mjs, then open http://localhost:5000
import { createServer } from "node:http";
import { FaydaClient } from "./fayda-client.mjs";

const fayda = FaydaClient.fromEnv();
const callback = new URL(fayda.redirectUri);
let pending = {}; // one user at a time is enough here; a real site keeps this in each user's session
const safe = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

createServer(async (req, res) => {
  const url = new URL(req.url, callback.origin);
  const page = (title, link) => {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(`<h1>${safe(title)}</h1><p><a href="/login">${link}</a></p>`);
  };
  if (url.pathname === "/login") {
    pending = fayda.loginUrl();
    res.writeHead(302, { Location: pending.url });
    return res.end();
  }
  if (url.pathname !== callback.pathname) return page("Fayda test sign-in", "Sign in with Fayda");
  const { state, verifier } = pending;
  pending = {};
  try {
    const user = await fayda.finish(Object.fromEntries(url.searchParams), state, verifier);
    page(`Signed in as ${user.name ?? user.sub}`, "Sign in again");
  } catch (e) {
    page(`Sign-in failed: ${e.message}`, "Try again");
  }
}).listen(callback.port || 5000, "127.0.0.1", () => console.log(`Open http://localhost:${callback.port || 5000}`));
