// Key pairs are made here in the browser, so the private half never reaches this server.
const make = document.getElementById("make-key");
if (make) {
  const say = document.getElementById("key-status");
  if (!globalThis.crypto?.subtle) {
    make.disabled = true;
    say.textContent = "Your browser can only make keys on a secure (https) page. Paste a public key instead.";
  }
  make.addEventListener("click", async () => {
    make.disabled = true;
    say.textContent = "Making your keys…";
    try {
      const pair = await crypto.subtle.generateKey(
        { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["sign", "verify"]);
      const priv = await crypto.subtle.exportKey("jwk", pair.privateKey);
      const { kty, n, e } = priv;
      const env = Object.entries({ ...make.dataset, faydaPrivateKeyBase64: btoa(JSON.stringify({ keys: [{ ...priv, use: "sig" }] })) })
        .map(([k, v]) => `${k.replace(/[A-Z]/g, (c) => "_" + c).toUpperCase()}=${v}`).join("\n");
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([env + "\n"])), download: "fayda-test.env" });
      a.click();
      document.getElementById("jwk").value = JSON.stringify({ kty, n, e });
      say.textContent = "Your settings file, fayda-test.env, was downloaded. It holds the private key, so keep it secret. Now register the public half below.";
    } catch {
      say.textContent = "Your browser could not make the keys. Try another browser, or paste a public key.";
    }
    make.disabled = false;
  });
}
