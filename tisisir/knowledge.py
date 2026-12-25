"""Answers questions from a fixed set of sourced entries, or says it does not know.

Nothing here writes an answer. It either finds an entry that covers the question or passes
the question to a person. Once staff answer, their answer can join the set.
"""
import math
import re
from collections import Counter

import yaml

from . import db, diagnose
from .engine import RULES_DIR

_KB = yaml.safe_load((RULES_DIR.parent / "kb" / "fayda.yaml").read_text("utf-8"))
SOURCES = {**_KB["sources"], "confirm": {"label": "Not published. Confirm with FaydaVerse", "url": ""},
           "errors": {"label": "Error guide in this portal", "url": "/errors"}}
STOP = set("a an the is are was do does did i we my our you your it its this that to of for in on at with and or if can "
           "could should would will be been have has had what how why when where which who me us from as by not no get "
           "must should may mandatory required require possible allowed normal ever still now only just instead they them their gave say says "
           "said tell got getting give want whether look like start finish "
           "need use using used there any some please want about fayda so but into am".split())
SAME = {"url": "address", "uri": "address", "callback": "redirect", "expire": "expiry", "expired": "expiry", "expires": "expiry",
        "sandbox": "test", "production": "live", "prod": "live", "keypair": "key", "error": "", "problem": "", "issue": "",
        "photo": "picture", "image": "picture", "licence": "license", "enroll": "enrol", "fetch": "request", "login": "signin",
        "laptop": "computer", "customer": "user"}
# Set on eval/questions_dev.yaml. eval/questions_test.yaml was written afterwards and only measured.
MIN_COVER, MIN_SCORE = 0.5, 3.2


def words(text):
    text = text.lower().replace("sign-in", "signin").replace("sign in", "signin")
    out = []
    for w in re.findall(r"[^\W_]+(?:_[^\W_]+)*", text):
        for p in [w] + (w.split("_") if "_" in w else []):
            p = SAME.get(p, p)
            if not p or p in STOP:
                continue
            if len(p) > 4 and p.endswith("ies"):
                p = p[:-3] + "y"
            elif len(p) > 4 and p.endswith("ing"):
                p = p[:-3]
            elif len(p) > 5 and p.endswith("ed"):
                p = p[:-2] + ("e" if p[-3] in "cgvsu" else "")
            elif len(p) > 3 and p.endswith("s") and not p.endswith("ss"):
                p = p[:-1]
            out.append(SAME.get(p, p))
    return [w for w in out if w]


def entries():
    extra = [{"id": f"staff-{r['id']}", "q": r["question"], "also": "", "a": r["answer"], "source": "staff"}
             for r in db.all("SELECT * FROM kb_extra")]
    return _KB["entries"] + extra


def search(question, items=None):
    items = entries() if items is None else items
    docs = [Counter(words(e["q"]) * 3 + words(e.get("also", "")) * 2 + words(e["a"])) for e in items]
    avg = sum(sum(d.values()) for d in docs) / len(docs)
    df = Counter(w for d in docs for w in d)
    idf = lambda w: math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))  # noqa: E731
    q = list(dict.fromkeys(words(question)))
    if not q:
        return []
    total = sum(idf(w) for w in q)
    out = []
    for e, d in zip(items, docs, strict=True):
        n = sum(d.values())
        score = sum(idf(w) * d[w] * 2.2 / (d[w] + 1.2 * (0.25 + 0.75 * n / avg)) for w in q if w in d)
        # Cover: how much of what the person asked appears in the entry at all. A high score on
        # one shared word is how a search answers a question nobody asked.
        cover = sum(idf(w) for w in q if w in d) / total
        out.append((score, cover, e))
    return sorted(out, key=lambda t: -t[0] * t[1])


def answer(question):
    """Return the entry that answers this, or None."""
    # People also type the code with spaces, as in "invalid transaction".
    spaced = {c.replace("_", " "): c for c in diagnose.ERRORS if c.count("_") and c != "unknown_error"}
    low = " ".join(question.lower().split())
    code = diagnose.find_error(question) or next((spaced[k] for k in sorted(spaced, key=len, reverse=True) if k in low), None)
    if code:  # an exact error code is not a matter of likeness
        e = diagnose.ERRORS[code]
        return {"id": code, "title": code, "source": "errors", "label": SOURCES["errors"]["label"], "url": SOURCES["errors"]["url"],
                "text": f"{e['means']} What to do: " + " ".join(f"{i}. {s}" for i, s in enumerate(e["steps"], 1))}
    hits = search(question)
    if not hits:
        return None
    score, cover, e = hits[0]
    if cover < MIN_COVER or score < MIN_SCORE:
        return None
    s = SOURCES[e["source"]]
    return {"id": e["id"], "title": e["q"], "text": e["a"], "source": e["source"], "label": s["label"], "url": s["url"]}
