import json

import jwt
import pytest

from tisisir import db, diagnose, engine, simulator


def practice(app, case_id, faults):
    with app.app_context():
        r = simulator.run(app.test_client(), case_id, faults)
        return r["ok"], r["error"], json.loads(r["findings"])


@pytest.fixture
def case_id(make):
    return make().case_id


@pytest.mark.parametrize("fault", list(simulator.FAULTS))
def test_each_mistake_is_named_and_nothing_else(app, case_id, fault):
    ok, err, found = practice(app, case_id, fault)
    codes = [f["code"] for f in found if f["severity"] == "error"]
    want = simulator.FAULTS[fault][1]
    assert codes == ([want] if want else [])
    assert bool(ok) == (want is None) == (err is None)


def test_three_mistakes_are_all_reported_at_once(app, case_id):
    _, err, found = practice(app, case_id, {"aud_issuer", "no_jti", "milliseconds"})
    assert err == "invalid_assertion"
    assert {f["code"] for f in found} == {"jwt_aud", "jwt_jti", "jwt_milliseconds"}


def test_partial_knowledge_never_accuses():
    assert diagnose.diagnose({}) == []
    assert diagnose.diagnose({"step": "token"}) == []
    # Missing means we looked. Unknown means we did not.
    assert [f["code"] for f in diagnose.diagnose({"jwt_jti": None})] == ["jwt_jti"]


def token(**over):
    c = {"iss": "abc", "sub": "abc", "aud": "https://e.test/token", "iat": 1700000000, "exp": 1700000300, "jti": "1", **over}
    return jwt.encode({k: v for k, v in c.items() if v is not None}, "k" * 40, algorithm="HS256").replace(
        jwt.encode({}, "k" * 40, algorithm="HS256").split(".")[0], "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9", 1)


def codes(log, **k):
    return [f["code"] for f in diagnose.read_log(log, **k)["findings"]]


def test_old_assertion_in_an_undated_log_is_not_called_expired():
    log = f"POST https://e.test/token client_id=abc client_assertion={token()} -> invalid_assertion"
    r = diagnose.read_log(log)
    assert r["findings"] == [] and r["candidates"]


def test_dated_log_can_prove_expiry_but_only_with_a_time_zone():
    body = f"POST https://e.test/token client_id=abc client_assertion={token()}"
    assert codes("2023-11-14T22:30:00Z " + body) == ["jwt_exp"]   # 700 s after exp
    assert codes("2023-11-14 22:30:00 " + body) == []


def test_log_reader_finds_causes():
    assert codes(f"POST https://e.test/token client_id=abc client_assertion={token(aud='https://e.test')}") == ["jwt_aud"]
    assert codes(f"POST https://e.test/token client_id=abc client_assertion={token(jti=None)}") == ["jwt_jti"]
    assert codes('decoded payload {"iss":"abc","sub":"abc","aud":"https://e.test/token","iat":1700000000000,'
                 '"exp":1700000300000,"jti":"x"} invalid_assertion') == ["jwt_milliseconds"]
    assert codes("Error: unable to get local issuer certificate") == ["tls"]
    assert codes("https://e.test/authorize?client_id=abc&response_type=code&scope=openid&state=1&code_challenge=a"
                 "&code_challenge_method=S256&redirect_uri=https%3A%2F%2Fa.test%2Fcb%2F", registered=["https://a.test/cb"]) == ["redirect_uri"]


def test_http_status_is_not_read_as_a_code():
    r = diagnose.read_log("grant_type=authorization_code status code: 400 invalid_transaction")
    assert r["findings"] == []


def test_response_content_type_is_not_blamed_on_the_request():
    log = "HTTP/1.1 400\nContent-Type: application/json\n{\"error\":\"invalid_assertion\"}"
    assert codes(log) == []


def test_secrets_are_removed():
    log = f"client_assertion={token()} code_verifier=supersecretverifier code: abcdef123 Authorization: Bearer abcdefghijklmnop"
    out = diagnose.redact(log + "\n-----BEGIN PRIVATE KEY-----\nMIIabc\n-----END PRIVATE KEY-----")
    for s in ("supersecretverifier", "abcdef123", "abcdefghijklmnop", "MIIabc", token().split(".")[2]):
        assert s not in out
    assert "leaked" in diagnose.read_log("-----BEGIN PRIVATE KEY-----\nMII")["notes"][0]


def test_hostile_numbers_do_not_crash_the_reader():
    for bad in ('NaN', 'Infinity', '1e999', '"soon"', 'true', '[1]'):
        r = diagnose.read_log('{"iss":"a","sub":"a","aud":"x","exp":%s,"iat":1} invalid_assertion' % bad)
        assert "jwt_time_type" in [f["code"] for f in r["findings"]], bad


def test_rule_files_are_sound():
    for name in ("diagnosis", "preflight", "launch"):
        assert engine.load(name)
    with pytest.raises(engine.RuleError):
        engine._parse("exp is bad")


def test_traces_hold_no_secrets(app, case_id):
    practice(app, case_id, "none")
    with app.app_context():
        blob = " ".join(r["facts"] for r in db.all("SELECT facts FROM traces"))
    assert "eyJ" not in blob and "verifier_state" in blob and "code_verifier" not in blob
