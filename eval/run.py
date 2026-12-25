"""Measure the parts that could be wrong. Run: python eval/run.py"""
import itertools
import json
import random
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from tisisir import create_app, db, diagnose, knowledge, simulator  # noqa: E402

app = create_app(DATABASE=tempfile.mkdtemp() + "/e.db", PUBLIC_URL="http://localhost")
# Mistakes that can sit in one request without hiding or cancelling each other.
STACK = ["aud_issuer", "iss_company", "sub_user", "no_jti", "wrong_key", "bad_type", "other_verifier", "token_redirect", "expired",
         "milliseconds", "code_old", "code_cut"]
CLASH = [{"expired", "milliseconds"}, {"code_old", "code_cut"}, {"token_redirect", "code_cut"}, {"other_verifier", "code_cut"}]


def causes(row):
    return {f["code"] for f in json.loads(row["findings"]) if f["severity"] == "error"}


def questions(name):
    rows = yaml.safe_load((HERE / name).read_text())
    known = [(", ".join(map(str, r[:-1])), r[-1]) for r in rows]
    got = [(q, want, (knowledge.answer(q) or {}).get("id", "none")) for q, want in known]
    ans, none = [g for g in got if g[1] != "none"], [g for g in got if g[1] == "none"]
    print(f"\n{name}\n  covered questions answered correctly: {sum(w == a for _, w, a in ans)}/{len(ans)}"
          f"\n  covered questions sent to a person:   {sum(a == 'none' for *_, a in ans)}/{len(ans)}"
          f"\n  covered questions answered wrongly:   {sum(a not in (w, 'none') for _, w, a in ans)}/{len(ans)}"
          f"\n  uncovered questions sent to a person: {sum(a == 'none' for *_, a in none)}/{len(none)}")
    for q, w, a in got:
        if w != a:
            print(f"    miss: {q!r} wanted {w}, got {a}")


with app.app_context():
    cid = db.do("INSERT INTO cases(name,kind,created) VALUES('Eval','bank',0)").lastrowid
    http = app.test_client()
    ones = [f for f in simulator.FAULTS if f != "none"]
    good = sum(causes(simulator.run(http, cid, f)) == {simulator.FAULTS[f][1]} for f in ones)
    print(f"One planted mistake: exact cause, nothing extra: {good}/{len(ones)}")
    combos = [c for n in (2, 3) for c in itertools.combinations(STACK, n) if not any(x <= set(c) for x in CLASH)]
    combos = random.Random(1).sample(combos, 120)
    exact = 0
    for c in combos:
        want, got = {simulator.FAULTS[f][1] for f in c}, causes(simulator.run(http, cid, c))
        exact += want == got
        if want != got:
            print("  miss", c, "got", got)
    print(f"Two or three planted together: every cause found, nothing extra: {exact}/{len(combos)}")
    clean = sum(causes(simulator.run(http, cid, "none")) == set() for _ in range(20))
    print(f"Correct requests with no false alarm: {clean}/20")

    public = yaml.safe_load((HERE / "public_logs.yaml").read_text()) if (HERE / "public_logs.yaml").exists() else []
    for p in public:
        r = diagnose.read_log(p["log"])
        got = [f["code"] + (" (warning)" if f["severity"] == "warning" else "") for f in r["findings"]]
        print(f"Public report {p['id']}: {', '.join(got) or 'no cause named'}; the thread confirmed: {p['confirmed']}")
    questions("questions_dev.yaml")
    questions("questions_test.yaml")
