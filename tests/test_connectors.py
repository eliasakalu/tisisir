"""The whole journey over real HTTP: both connectors, then review, then going live."""
import base64
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from conftest import new_database
from test_portal import good_docs, state
from werkzeug.serving import make_server

from tisisir import create_app, db, progress

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "connectors/python"))
from fayda_client import FaydaClient, FaydaError  # noqa: E402

BACK = "http://localhost:5000/callback"


@pytest.fixture
def app(tmp_path):
    a = create_app(DATABASE=new_database(tmp_path), TESTING=True)
    srv = make_server("127.0.0.1", 0, a, threaded=True)
    a.config["PUBLIC_URL"] = f"http://127.0.0.1:{srv.port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield a
    srv.shutdown()


@pytest.fixture
def env(app, make):
    p = make()
    k = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(rsa.generate_private_key(public_exponent=65537, key_size=2048)))
    p.post("/key", jwk=json.dumps({x: k[x] for x in ("kty", "n", "e")}))
    p.post("/redirects", redirects=BACK)
    b = app.config["PUBLIC_URL"] + "/sandbox"
    return p, {"FAYDA_CLIENT_ID": p.client_id, "FAYDA_PRIVATE_KEY_BASE64": base64.b64encode(json.dumps({"keys": [k]}).encode()).decode(),
               "FAYDA_REDIRECT_URI": BACK, "FAYDA_AUTHORIZE_URL": b + "/authorize", "FAYDA_TOKEN_URL": b + "/oauth/v2/token",
               "FAYDA_USERINFO_URL": b + "/oidc/userinfo", "FAYDA_JWKS_URL": b + "/.well-known/jwks.json", "FAYDA_ISSUER": b}


def approve(app, url, action="allow"):
    """What the person does in the browser. Returns the redirect address."""
    import html
    import re
    c = app.test_client()
    page = c.get("/sandbox/authorize?" + urlsplit(url).query)
    assert page.status_code == 200, page.text
    form = {k: html.unescape(v) for k, v in re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', page.text)}
    return c.post("/sandbox/authorize/decision", data={**form, "person": "p1", "action": action}).headers["Location"]


def py(env):
    e = env
    return FaydaClient(e["FAYDA_CLIENT_ID"], e["FAYDA_PRIVATE_KEY_BASE64"], BACK, e["FAYDA_AUTHORIZE_URL"], e["FAYDA_TOKEN_URL"],
                       e["FAYDA_USERINFO_URL"], e["FAYDA_JWKS_URL"], e["FAYDA_ISSUER"])


def test_python_connector(app, env):
    f = py(env[1])
    url, st, ver = f.login_url(("name", "birthdate"))
    back = dict(parse_qsl(urlsplit(approve(app, url)).query))
    u = f.finish(back, st, ver)
    assert u["name"] == "Test Person One" and u["birthdate"] and "email" not in u
    with pytest.raises(FaydaError) as e:
        f.finish(back, st, ver)
    assert e.value.code == "invalid_transaction"
    with pytest.raises(FaydaError) as e:
        f.finish(back, "other", ver)
    assert e.value.code == "state_mismatch"
    url, st, ver = f.login_url()
    with pytest.raises(FaydaError) as e:
        f.finish(dict(parse_qsl(urlsplit(approve(app, url, "cancel")).query)), st, ver)
    assert e.value.code == "access_denied"
    url, st, ver = f.login_url(())
    u = f.finish(dict(parse_qsl(urlsplit(approve(app, url)).query)), st, ver)
    assert u["sub"] and "name" not in u


def node(app, env, change=lambda x: x):
    p = subprocess.Popen(["node", str(ROOT / "tests/node_flow.mjs")], env={**os.environ, **env, "NO_PROXY": "127.0.0.1"}, text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    back = change(approve(app, p.stdout.readline().strip()))
    out, _ = p.communicate(back + "\n", timeout=30)
    return json.loads(out)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_node_connector(app, env):
    u = node(app, env[1])
    assert u["name#am"] == "ሙከራ አንድ" and u["gender"] == "Female"
    assert node(app, env[1], lambda b: b.replace("state=", "state=x"))["code"] == "state_mismatch"


def test_from_registration_to_live(app, env, staff):
    p, e = env
    good_docs(p)
    p.post("/submit")
    f = py(e)
    for _ in range(2):
        url, st, ver = f.login_url()
        f.finish({k: v[0] for k, v in parse_qs(urlsplit(approve(app, url)).query).items()}, st, ver)
    with app.app_context():
        assert all(progress.conformance(p.case_id).values())
    go = lambda url: p.post("/launch", go=True, live_redirect=url, security_contact="sec@bank.et")  # noqa: E731
    assert go("http://localhost/cb").status_code == 409 and state(app, p)["launch_status"] == "none"
    assert "not safe to use" in p.get("/case").text
    assert go("https://bank.et/cb").status_code == 200 and state(app, p)["launch_status"] == "requested"
    approve_url = f"/staff/cases/{p.case_id}/launch"
    assert staff.post(approve_url, accept=True, live_client_id="").status_code == 400   # never live without an ID from FaydaVerse
    assert state(app, p)["launch_status"] == "requested"
    staff.post(approve_url, accept=True, live_client_id="live-123")
    assert p.get("/case").json["next"]["title"] == "You are live on Fayda"
    with app.app_context():
        m = progress.measures()
        assert m["live"] == 1 and m["first_time"] == (1, 1)
        assert db.one("SELECT COUNT(*) n FROM history")["n"] == 4
