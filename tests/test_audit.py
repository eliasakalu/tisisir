"""Faults found in the code audit of 25 December 2026. Each test failed before its fix."""
import time
from datetime import date

import jwt
import pytest
from conftest import pdf, upload
from test_portal import PURPOSE, good_docs, state

from menged import db, diagnose, documents, knowledge, progress

CASE = {"name": "Abay Test Bank", "tin": "0012345678", "licence_no": "BSD/014/2025", "kind": "bank", "purpose": ""}
T = date(2026, 12, 25)


def tok(**c):
    from cryptography.hazmat.primitives.asymmetric import rsa
    return jwt.encode({"iss": "abc", "sub": "abc", "aud": "https://e.test/token", "iat": 1700000000, "exp": 1700000300, "jti": "1", **c},
                      rsa.generate_private_key(public_exponent=65537, key_size=2048), algorithm="RS256")


def codes(log):
    return [f["code"] for f in diagnose.read_log(log)["findings"]]


def test_an_id_token_is_not_read_as_the_assertion():
    other = tok(iss="https://e.test", sub="user1")
    assert codes(f"POST https://e.test/token id_token={other} client_id=abc invalid_assertion") == []
    assert codes(f"https://e.test/token id_token={other} client_id=abc client_assertion={tok(aud='x')}") == ["jwt_aud"]


def test_an_earlier_log_line_does_not_make_the_clock_look_fast():
    log = "2023-11-14T20:00:00Z server started\n2023-11-14T22:13:25Z POST https://e.test/token client_id=abc client_assertion=" + tok()
    assert codes(log) == []


def test_every_error_code_has_a_full_guide(app):
    for code, e in diagnose.ERRORS.items():
        assert e["means"] and e["causes"] and e["steps"] and e["need"], code
        assert diagnose.read_log('{"error":"%s"}' % code)["guide"] == e
        with app.app_context():
            assert knowledge.answer(f"we keep getting {code}, why?")["id"] == code
    assert app.test_client().get("/errors").status_code == 200


def test_every_error_the_test_service_sends_is_in_the_guide():
    import re
    from pathlib import Path
    src = (Path(diagnose.__file__).parent / "sandbox.py").read_text()
    sent = set(re.findall(r'"((?:invalid|unsupported)_\w+|access_denied)"', src))
    assert sent and sent <= set(diagnose.ERRORS)


@pytest.mark.parametrize("log", ["eyJ" * 20000, "http://" * 8500, "client_assertion=eyJ" * 3000, '{"iss"' * 10000])
def test_hostile_logs_are_read_quickly(log):
    t = time.time()
    diagnose.read_log(log)
    diagnose.redact(log)
    assert time.time() - t < 0.5


@pytest.mark.parametrize("doc,lines,verdict", [
    ("request_letter", ["Abay Test Bank, founded on 12 March 2005, asks to connect", "Date: 20 December 2026"], "pass"),
    ("request_letter", ["Abay Test Bank asks to connect and will launch on 1 March 2027", "20 December 2026"], "pass"),
    ("nbe_licence", ["Abay Test Bank BSD/014/2025", "This licence expires if not renewed. Issued 1 March 2020"], "human"),
    ("nbe_licence", ["Abay Test Bank BSD/014/2025", "Expiry date: 30/10/2022"], "human"),
])
def test_valid_documents_are_not_rejected(doc, lines, verdict):
    assert documents.check(doc, pdf(*lines), "a.pdf", CASE, T)["verdict"] == verdict


def test_a_wrong_check_can_be_disputed(app, make, staff):
    p = make()
    good_docs(p)
    upload(p, "data_protection", pdf("ABTB keeps as little customer data as it can and deletes it"))
    p.post("/case/submit")
    assert state(app, p)["docs_status"] == "draft"
    p.post("/case/dispute/data_protection", why="The document uses our registered short name")
    p.post("/case/submit")
    assert state(app, p)["docs_status"] == "submitted"
    assert "registered short name" in staff.get(f"/staff/case/{p.case_id}").text
    assert p.post("/case/dispute/data_protection", why="too late to change this").status_code == 400


def test_a_new_upload_clears_the_objection(app, make):
    p = make()
    good_docs(p)
    upload(p, "tin_certificate", pdf("Another bank taxpayer certificate TIN 111"))
    p.post("/case/dispute/tin_certificate", why="This is really our certificate")
    upload(p, "tin_certificate", pdf("Another bank taxpayer certificate TIN 111"))
    p.post("/case/submit")
    assert state(app, p)["docs_status"] == "draft"


def test_a_new_key_needs_new_test_results(app, make):
    p = make()
    with app.app_context():
        for step in ("authorize", "token", "token", "userinfo"):
            db.do("INSERT INTO traces(case_id,client_id,step,ok,facts,findings,at) VALUES(?,?,?,1,'{}','[]',?)", p.case_id, p.client_id, step, db.now())
        assert all(progress.conformance(p.case_id).values())
        db.do("UPDATE clients SET key_at=? WHERE client_id=?", db.now() + 1, p.client_id)
        assert not any(progress.conformance(p.case_id).values())


def test_asking_for_undeclared_details_is_a_warning(app, make):
    import json
    p = make()
    p.post("/case/profile", name="Abay Test Bank", purpose=PURPOSE, claims=["name"])
    p.post("/case/redirects", redirects="https://bank.test/cb")
    q = {"client_id": p.client_id, "redirect_uri": "https://bank.test/cb", "response_type": "code", "scope": "openid", "state": "s",
         "code_challenge": "c", "code_challenge_method": "S256"}
    for asked, want in ((["name"], []), (["name", "address"], ["undeclared_claims"])):
        r = p.c.get("/sandbox/authorize", query_string={**q, "claims": json.dumps({"userinfo": {c: None for c in asked}})})
        assert r.status_code == 200
        with app.app_context():
            f = json.loads(db.one("SELECT findings FROM traces ORDER BY id DESC LIMIT 1")["findings"])
        assert [x["code"] for x in f] == want


def test_an_older_database_is_upgraded(tmp_path):
    from menged import create_app
    path = str(tmp_path / "old.db")
    db.init(path)
    c = db.connect(path)
    c.execute("ALTER TABLE documents DROP COLUMN dispute")
    c.execute("ALTER TABLE clients DROP COLUMN key_at")
    c.commit()
    c.close()
    create_app(DATABASE=path)
    c = db.connect(path)
    assert "dispute" in {r["name"] for r in c.execute("PRAGMA table_info(documents)")}
