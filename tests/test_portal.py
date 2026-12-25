import json

import pytest
from conftest import Person, pdf, upload

from tisisir import db, progress

PURPOSE = "Account opening. We need to confirm that each new customer is a real person."


def profile(p, name="Abay Test Bank", tin="0012345678", claims=("name",)):
    return p.post("/profile", name=name, tin=tin, licence_no="BSD/014/2025", purpose=PURPOSE, claims=list(claims))


def good_docs(p, name="Abay Test Bank"):
    from datetime import date, timedelta
    profile(p, name)
    letter = (date.today() - timedelta(days=5)).strftime("%d %B %Y")
    upload(p, "request_letter", pdf(f"{name} asks to connect to Fayda sign-in", letter))
    upload(p, "nbe_licence", pdf(name, "Licence BSD/014/2025", "Valid until 30 June 2099"))
    upload(p, "tin_certificate", pdf(name + " taxpayer certificate", "TIN 0012345678"))
    assert upload(p, "data_protection", pdf(name + " stores as little data as it can and deletes it")).status_code == 200


def state(app, p):
    with app.app_context():
        return dict(db.one("SELECT * FROM cases WHERE id=?", p.case_id))


def message(r):
    return r.json["error"]["message"]


def test_clean_documents_are_accepted_at_once(app, make):
    p = make()
    good_docs(p)
    assert p.get("/documents").json["verdict"] == "pass"
    assert p.post("/submit").status_code == 200
    assert state(app, p)["docs_status"] == "accepted"
    t = p.get("/case").json["tracker"]
    assert (t["documents"]["state"], t["review"]["state"], t["build"]["state"], t["launch"]["state"]) == ("done", "done", "ready", "locked")


def test_bad_documents_cannot_be_submitted(app, make):
    p = make()
    good_docs(p)
    upload(p, "tin_certificate", pdf("Abay Test Bank taxpayer certificate", "TIN 9999999999"))
    assert p.post("/submit").status_code == 409
    assert state(app, p)["docs_status"] == "draft"
    profile(p, tin="9999999999")  # correcting the profile re-checks the stored file
    p.post("/submit")
    assert state(app, p)["docs_status"] == "accepted"


def test_sensitive_data_needs_a_person_then_return_and_fix(app, make, staff):
    p = make()
    good_docs(p)
    profile(p, claims=("name", "individual_id"))
    p.post("/submit")
    assert state(app, p)["docs_status"] == "submitted"
    assert profile(p, name="Changed after review").status_code == 409
    assert staff.get("/staff/queue").json["cases"][0]["decide"] == "Documents"
    assert staff.post(f"/staff/cases/{p.case_id}/documents", accept=False, note="").json["error"]["field"] == "note"
    staff.post(f"/staff/cases/{p.case_id}/documents", accept=False, note="Remove the Fayda number")
    assert p.get("/case").json["next"]["text"] == "Remove the Fayda number"
    assert staff.post(f"/staff/cases/{p.case_id}/documents", accept=True).status_code == 409
    with app.app_context():
        assert progress.measures()["first_time"] == (0, 1)
        assert progress.spent(p.case_id)["documents"]["open"]


def test_partners_cannot_see_each_other_or_staff_pages(app, make, staff):
    a, b = make(), make("Other Bank", email="x@other.test")
    good_docs(a)
    tid = a.post("/practice", fault="no_jti").json["id"]
    assert a.get(f"/requests/{tid}").status_code == 200
    assert b.get(f"/requests/{tid}").status_code == 404
    with app.app_context():
        did = db.one("SELECT id FROM documents")["id"]
    for u in ("/staff/queue", "/staff/measures", f"/staff/cases/{a.case_id}", f"/staff/documents/{did}"):
        assert b.get(u).status_code == 403
        assert Person(app).get(u).status_code == 401
    r = staff.get(f"/staff/documents/{did}")
    assert r.status_code == 200 and r.data[:5] == b"%PDF-" and "attachment" in r.headers["Content-Disposition"]
    for u in ("/case", "/documents", "/build", "/questions"):
        assert Person(app).get(u).status_code == 401
        assert staff.get(u).status_code == 403


def test_changes_need_the_page_token(make):
    p = make()
    assert p.c.post("/api/practice", json={"fault": "none"}).status_code == 403
    assert p.c.post("/api/practice", json={"fault": "none"}, headers={"X-CSRF-Token": "wrong"}).status_code == 403


def test_private_key_is_refused(app, make):
    p = make()
    assert "private key" in message(p.post("/key", jwk=json.dumps({"kty": "RSA", "n": "AQAB", "e": "AQAB", "d": "secret"})))
    for bad in ("nonsense", "{}", "[]", "3", '{"keys":[]}', '{"kty":"RSA","n":"AQAB","e":"AQAB"}', ""):
        assert p.post("/key", jwk=bad).status_code == 400, bad
    assert p.get("/build").json["key"] is None


def test_redirect_rules(make):
    p = make()
    for bad in ("http://bank.test/cb", "javascript:alert(1)", "https://*.bank.test/cb", "https://a@b.test/cb", "https://b.test/#x", "https://b.test:99999/"):
        assert "is not allowed" in message(p.post("/redirects", redirects=bad)), bad
    assert len(p.post("/redirects", redirects="https://bank.test/cb\nhttp://localhost:5000/cb").json["redirects"]) == 2


def test_test_service_never_redirects_to_an_unregistered_address(make):
    p = make()
    assert p.c.get(f"/sandbox/authorize?client_id={p.client_id}&redirect_uri=https://evil.test").status_code == 400
    assert p.c.post("/sandbox/authorize/decision", data={"client_id": p.client_id, "redirect_uri": "https://evil.test", "challenge": "x"}).status_code == 400


def test_practice_does_not_count_towards_going_live(app, make):
    p = make()
    p.post("/redirects", redirects="https://bank.test/callback")
    p.post("/practice", fault="none")
    assert not any(c["done"] for c in p.get("/build").json["checks"])
    assert p.post("/launch", go=True, live_redirect="https://bank.et/cb", security_contact="sec@bank.et").status_code == 409
    assert state(app, p)["launch_status"] == "none"


def test_unknown_question_goes_to_staff_and_can_be_shared(make, staff):
    p = make()
    q = p.post("/questions", text="Can two branches share one connection contract?").json["questions"][0]
    assert q["waiting"]
    qid = staff.get("/staff/queue").json["questions"][0]["id"]
    assert staff.post(f"/staff/questions/{qid}", answer="Yes, one contract covers all branches.", share=True, shared="").status_code == 400
    staff.post(f"/staff/questions/{qid}", answer="Yes, one contract covers all branches.", share=True, shared="Can branches share one contract?")
    assert "one contract covers" in p.get("/questions").json["questions"][0]["answer"]
    other = make("Third Bank", email="z@third.test")
    assert "one contract covers" in other.post("/questions", text="Can our branches share a contract?").json["questions"][0]["answer"]


def test_wrong_answer_can_be_sent_to_a_person(make):
    p = make()
    q = p.post("/questions", text="Do I need PKCE?").json["questions"][0]
    assert q["answer"]
    assert p.post(f"/questions/{q['id']}/feedback", helpful=False).json["questions"][0]["waiting"]


def test_login_is_throttled(app, make):
    make()
    p = Person(app)
    codes = [p.post("/login", email="dev@bank.test", password="wrong").status_code for _ in range(9)]
    assert codes[:8] == [400] * 8 and codes[8] == 429


def test_odd_input_gets_a_clear_answer_not_a_crash(make):
    p = make()
    for url in ("/login", "/register", "/profile", "/key", "/redirects", "/practice", "/questions", "/launch", "/diagnose", "/try"):
        for bad in ([], "x", 3, None, {"password": 5, "log": 7, "claims": [1, {}], "fault": [], "text": {}, "jwk": 1, "email": []}):
            r = p.c.post("/api" + url, json=bad, headers=p.headers())
            assert r.status_code < 500, (url, bad)


def test_stall_uses_only_real_history(app, make):
    p = make()
    with app.app_context():
        c = db.one("SELECT * FROM cases WHERE id=?", p.case_id)
        assert progress.stall(c) == {"reasons": [], "risk": None}
        for x in range(20):
            db.do("INSERT INTO history(stage,days) VALUES('build',?)", float(x))
        assert progress.chance_over("build", 3, 4)[0] > progress.chance_over("build", 0, 4)[0]
        db.do("UPDATE stages SET started=started-6*86400 WHERE stage='build'")
        assert "Build and test has taken 6.0 days" in progress.stall(c)["reasons"][0]["text"]


def test_example_workspace_is_complete_private_and_removable(app, make, staff, monkeypatch):
    from tisisir import demo
    real = make()
    v, w = Person(app), Person(app)
    assert v.post("/example").json["user"]["example"]
    w.post("/example")
    # the journey: fix the licence, submit, pass the checks, ask, approve
    assert v.get("/documents").json["verdict"] == "fix"
    assert v.post("/documents/example-licence").json["verdict"] == "pass"
    v.post("/submit")
    assert v.post("/practice", fault="aud_issuer").status_code == 200
    v.post("/practice", fault="none"), v.post("/practice", fault="none")
    case = v.post("/launch", go=True, live_redirect="https://bank.et/cb", security_contact="sec@bank.et").json
    assert case["case"]["launch_status"] == "requested"
    cid = case["case"]["id"]
    assert v.post("/example/switch", role="staff").json["user"]["role"] == "staff"
    names = {c["name"] for c in v.get("/staff/queue").json["cases"]}
    assert "Abay Bank" in names and "Abay Test Bank" not in names
    assert v.get(f"/staff/cases/{real.case_id}").status_code == 404
    assert v.post(f"/staff/cases/{cid}/launch", accept=True, live_client_id="live-1").json["case"]["launch_status"] == "live"
    assert v.get("/staff/measures").json["live"] == 3
    # neither another visitor nor real staff can see it
    w.post("/example/switch", role="staff")
    assert w.get(f"/staff/cases/{cid}").status_code == 404
    assert staff.get(f"/staff/cases/{cid}").status_code == 404
    assert [c["name"] for c in staff.get("/staff/queue").json["cases"]] == ["Abay Test Bank"]
    assert staff.get("/staff/measures").json["cases"] == 1
    assert real.post("/documents/example-licence").status_code == 404
    assert real.post("/example/switch", role="staff").status_code == 403
    with app.app_context():
        assert db.one("SELECT COUNT(*) n FROM history")["n"] == 0
        demo.purge()
        assert db.one("SELECT COUNT(*) n FROM cases")["n"] == 11  # today's examples stay
        monkeypatch.setattr(demo, "LIFE", -5)
        demo.purge()
        assert db.one("SELECT COUNT(*) n FROM cases")["n"] == 1


def test_ids_of_deleted_users_are_never_reused(app):
    with app.app_context():
        a = db.insert("users", email="a", name="a", pw="!", role="staff")
        db.do("DELETE FROM users WHERE id=?", a)
        assert db.insert("users", email="b", name="b", pw="!", role="staff") > a


def test_example_accounts_have_no_password(app):
    v = Person(app)
    v.post("/example")
    with app.app_context():
        email = db.one("SELECT email FROM users WHERE demo IS NOT NULL")["email"]
    assert Person(app).post("/login", email=email, password="!").status_code == 400


def test_public_pages_use_the_real_engine_and_leave_no_trace(app):
    p = Person(app)
    r = p.post("/try", fault="aud_issuer").json
    assert r["error"] == "invalid_assertion" and r["findings"][0]["compare"]["name"] == "aud"
    assert r["findings"][0]["compare"]["expected"] == "http://localhost/sandbox/oauth/v2/token"
    t = p.get("/tour").json
    assert t["expired"]["verdict"] == "fix" and t["renewed"]["verdict"] == "pass" and not t["failed"]["ok"] and t["passed"]["ok"]
    assert len(p.get("/errors").json["errors"]) == 20
    assert p.post("/diagnose", log="invalid_grant").json["candidates"]
    with app.app_context():
        assert db.one("SELECT COUNT(*) n FROM traces")["n"] == 0


def test_comparisons_show_both_sides(app):
    from tisisir import simulator
    p = Person(app)
    for f in simulator.FAULTS:
        for x in p.post("/try", fault=f).json["findings"]:
            c = x["compare"]
            assert c is None or (c["expected"] and c["sent"] != c["expected"]), f


@pytest.mark.parametrize("lang,file", [("python", "fayda_client.py"), ("node", "fayda-client.mjs")])
def test_connector_download(app, lang, file):
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(Person(app).get(f"/connectors/{lang}").data))
    assert f"fayda-{lang}/{file}" in z.namelist() and len(z.namelist()) == 2


def test_without_a_database_public_pages_work_and_accounts_say_why(tmp_path):
    from tisisir import create_app
    p = Person(create_app(DATABASE=str(tmp_path / "x.db"), DATABASE_READY=False))
    assert p.post("/try", fault="none").status_code == 200
    assert p.post("/example").status_code == 503
    assert p.post("/login", email="a@b.et", password="x").json["error"]["code"] == "no_database"
