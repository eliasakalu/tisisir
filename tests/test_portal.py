import json

from conftest import Person, pdf, text, upload

from menged import db, progress

PURPOSE = "Account opening. We need to confirm that each new customer is a real person."


def good_docs(p, name="Abay Test Bank"):
    from datetime import date, timedelta
    p.post("/case/profile", name=name, tin="0012345678", licence_no="BSD/014/2025", purpose=PURPOSE, claims=["name"])
    letter = (date.today() - timedelta(days=5)).strftime("%d %B %Y")
    upload(p, "request_letter", pdf(f"{name} asks to connect to Fayda sign-in", letter))
    upload(p, "nbe_licence", pdf(name, "Licence BSD/014/2025", "Valid until 30 June 2099"))
    upload(p, "tin_certificate", pdf(name + " taxpayer certificate", "TIN 0012345678"))
    upload(p, "data_protection", pdf(name + " stores as little data as it can and deletes it"))


def state(app, p):
    with app.app_context():
        return dict(db.one("SELECT * FROM cases WHERE id=?", p.case_id))


def test_clean_documents_are_accepted_at_once(app, make):
    p = make()
    good_docs(p)
    assert "Accepted" in p.post("/case/submit").text
    assert state(app, p)["docs_status"] == "accepted"


def test_bad_documents_cannot_be_submitted(app, make):
    p = make()
    good_docs(p)
    upload(p, "tin_certificate", pdf("Abay Test Bank taxpayer certificate", "TIN 9999999999"))
    p.post("/case/submit")
    assert state(app, p)["docs_status"] == "draft"
    p.post("/case/profile", name="Abay Test Bank", tin="9999999999", licence_no="BSD/014/2025", purpose=PURPOSE, claims=["name"])
    p.post("/case/submit")  # correcting the profile re-checks the stored file
    assert state(app, p)["docs_status"] == "accepted"


def test_sensitive_data_needs_a_person_then_return_and_fix(app, make, staff):
    p = make()
    good_docs(p)
    p.post("/case/profile", name="Abay Test Bank", tin="0012345678", licence_no="BSD/014/2025", purpose=PURPOSE, claims=["name", "individual_id"])
    p.post("/case/submit")
    assert state(app, p)["docs_status"] == "submitted"
    assert p.post("/case/profile", name="Changed after review").status_code == 400
    assert "Abay Test Bank" in staff.get("/staff").text
    staff.post(f"/staff/case/{p.case_id}/documents", decision="return", note="Remove the Fayda number")
    assert "Remove the Fayda number" in p.get("/case").text
    with app.app_context():
        assert progress.measures(0)["first_time"] == (0, 1)
        assert progress.spent(p.case_id)["documents"]["open"]


def test_partners_cannot_see_each_other_or_staff_pages(app, make):
    a, b = make(), make("Other Bank", email="x@other.test")
    a.post("/case/practice", fault="no_jti")
    with app.app_context():
        tid = db.one("SELECT MAX(id) m FROM traces")["m"]
    assert a.get(f"/case/request/{tid}").status_code == 200
    assert b.get(f"/case/request/{tid}").status_code == 404
    for u in ("/staff", "/staff/measures", f"/staff/case/{a.case_id}", "/staff/document/1"):
        assert b.get(u).status_code == 403
    assert "Sign in" in Person(app).get("/case").text


def test_posts_need_the_form_token(make):
    assert make().c.post("/case/practice", data={"fault": "none"}).status_code == 400


def test_private_key_is_refused(app, make):
    p = make()
    r = p.post("/case/key", jwk=json.dumps({"kty": "RSA", "n": "AQAB", "e": "AQAB", "d": "secret"}))
    assert "private key" in r.text
    for bad in ("nonsense", "{}", "[]", "3", '{"keys":[]}', '{"kty":"RSA","n":"AQAB","e":"AQAB"}'):
        assert p.post("/case/key", jwk=bad).status_code == 200
    with app.app_context():
        assert db.one("SELECT jwk FROM clients WHERE case_id=?", p.case_id)["jwk"] is None


def test_redirect_rules(app, make):
    p = make()
    for bad in ("http://bank.test/cb", "javascript:alert(1)", "https://*.bank.test/cb", "https://a@b.test/cb", "https://b.test/#x", "https://b.test:99999/"):
        assert "is not allowed" in p.post("/case/redirects", redirects=bad).text, bad
    p.post("/case/redirects", redirects="https://bank.test/cb\nhttp://localhost:5000/cb")
    with app.app_context():
        assert len(json.loads(db.one("SELECT redirects FROM clients WHERE case_id=?", p.case_id)["redirects"])) == 2


def test_test_service_never_redirects_to_an_unregistered_address(make):
    p = make()
    assert p.c.get(f"/sandbox/authorize?client_id={p.client_id}&redirect_uri=https://evil.test").status_code == 400
    assert p.c.post("/sandbox/authorize/decision", data={"client_id": p.client_id, "redirect_uri": "https://evil.test", "challenge": "x"}).status_code == 400


def test_practice_does_not_count_towards_going_live(app, make):
    p = make()
    p.post("/case/practice", fault="none")
    with app.app_context():
        assert not any(progress.conformance(p.case_id).values())
    p.post("/case/launch", go="1", live_redirect="https://bank.et/cb", security_contact="sec@bank.et")
    assert state(app, p)["launch_status"] == "none"


def test_unknown_question_goes_to_staff_and_can_be_shared(app, make, staff):
    p = make()
    p.post("/case/ask", q="Can two branches share one connection contract?")
    assert "With a person" in p.get("/case/ask").text
    with app.app_context():
        qid = db.one("SELECT id FROM questions")["id"]
    staff.post(f"/staff/question/{qid}", answer="Yes, one contract covers all branches.", share="1", shared_question="Can branches share one contract?")
    assert "one contract covers" in p.get("/case/ask").text
    q = make("Third Bank", email="z@third.test")
    q.post("/case/ask", q="Can our branches share a contract?")
    assert "one contract covers" in q.get("/case/ask").text


def test_wrong_answer_can_be_sent_to_a_person(app, make):
    p = make()
    p.post("/case/ask", q="Do I need PKCE?")
    p.post("/case/ask/1", helpful="no")
    with app.app_context():
        assert db.one("SELECT status FROM questions")["status"] == "waiting"


def test_login_is_throttled(app, make):
    make()
    p = Person(app)
    codes = [p.post("/login", email="dev@bank.test", password="wrong").status_code for _ in range(9)]
    assert codes[:8] == [400] * 8 and codes[8] == 429


def test_untrusted_text_is_escaped(make):
    p = make(name="<script>alert(1)</script> Bank")
    assert "<script>alert(1)" not in p.get("/case").text


def test_stall_uses_only_matching_history(app, make):
    p = make()
    with app.app_context():
        for x in range(20):
            db.do("INSERT INTO history(stage,days,simulated) VALUES('build',?,1)", float(x))
        c = db.one("SELECT * FROM cases WHERE id=?", p.case_id)
        assert progress.stall(c) == {"reasons": [], "risk": None}
        for x in range(20):
            db.do("INSERT INTO history(stage,days,simulated) VALUES('build',?,0)", float(x))
        early = progress.chance_over("build", 0, 4)[0]
        late = progress.chance_over("build", 3, 4)[0]
        assert late > early
        db.do("UPDATE stages SET started=started-6*86400 WHERE stage='build'")
        assert "Build and test has taken 6.0 days" in progress.stall(c)["reasons"][0]["text"]


def test_demo_data_renders_and_stays_separate(app):
    from menged.cli import seed
    with app.app_context():
        seed()
        assert progress.measures(0)["cases"] == 0 and progress.measures(1)["live"] == 3
    s = Person(app)
    s.post("/login", email="staff@demo.test", password="demo-password")
    for u in ["/staff", "/staff/measures", "/staff/measures?simulated=1"] + [f"/staff/case/{i}" for i in range(1, 7)]:
        r = s.get(u)
        assert r.status_code == 200, u
    d = Person(app)
    d.post("/login", email="dev@demo.test", password="demo-password")
    for u in ("/case", "/case/documents", "/case/build", "/case/log", "/case/ask", "/case/launch"):
        assert d.get(u).status_code == 200, u
    assert "invented" in text(d.get("/case").text)
