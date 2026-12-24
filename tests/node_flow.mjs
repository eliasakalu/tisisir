// One sign-in with the Node connector: prints the link, reads the redirect, prints the user.
import { createInterface } from "node:readline/promises";
import { FaydaClient } from "../connectors/node/fayda-client.mjs";
const f = FaydaClient.fromEnv();
const s = f.loginUrl({ claims: ["name", "gender"], locales: "en am" });
console.log(s.url);
const rl = createInterface({ input: process.stdin });
const back = (await rl[Symbol.asyncIterator]().next()).value;
rl.close();
try {
  console.log(JSON.stringify(await f.finish(Object.fromEntries(new URL(back).searchParams), s.state, s.verifier)));
} catch (e) {
  console.log(JSON.stringify({ code: e.code }));
}
