"""A tiny website with a Fayda test sign-in.

1. Put the fayda-test.env file from the Build page in this folder.
2. pip install "pyjwt[crypto]"
3. python example_app.py, then open http://localhost:5000
"""
import html
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

for line in Path("fayda-test.env").read_text().splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        os.environ[k.strip()] = v.strip()

from fayda_client import FaydaClient, FaydaError  # noqa: E402

fayda = FaydaClient.from_env()
callback = urlsplit(fayda.redirect_uri)
pending = {}  # one user at a time is enough here; a real site keeps this in each user's session


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        path, query = urlsplit(self.path).path, dict(parse_qsl(urlsplit(self.path).query))
        if path == "/login":
            url, pending["state"], pending["verifier"] = fayda.login_url()
            self.send_response(302)
            self.send_header("Location", url)
            self.end_headers()
        elif path == callback.path:
            try:
                user = fayda.finish(query, pending.pop("state", None), pending.pop("verifier", None))
                self.page("Signed in as " + user.get("name", user["sub"]), "Sign in again")
            except FaydaError as e:
                self.page("Sign-in failed: " + str(e), "Try again")
        else:
            self.page("Fayda test sign-in", "Sign in with Fayda")

    def page(self, title, link):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<h1>{html.escape(title)}</h1><p><a href='/login'>{link}</a></p>".encode())


if __name__ == "__main__":
    port = callback.port or 5000
    print(f"Open http://localhost:{port}")
    HTTPServer(("127.0.0.1", port), Site).serve_forever()
