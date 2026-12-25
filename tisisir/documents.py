"""Checks a document before anyone submits it. Reads text only; it never judges authenticity."""
import io
import re
import unicodedata
from datetime import date

import yaml
from pypdf import PdfReader

from . import engine

POLICY = yaml.safe_load((engine.RULES_DIR / "policy.yaml").read_text("utf-8"))
RULES = engine.load("preflight")
MAX_BYTES, MAX_PAGES = 4 * 1024 * 1024, 30  # Vercel refuses request bodies over 4.5 MB

MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
ETH_MONTHS = {n: i + 1 for i, names in enumerate([
    ("meskerem", "መስከረም"), ("tikimt", "ጥቅምት"), ("hidar", "ኅዳር", "ህዳር"), ("tahsas", "ታኅሣሥ", "ታህሳስ"),
    ("tir", "ጥር"), ("yekatit", "የካቲት"), ("megabit", "መጋቢት"), ("miazia", "ሚያዝያ"), ("ginbot", "ግንቦት"),
    ("sene", "ሰኔ"), ("hamle", "ሐምሌ", "ሀምሌ"), ("nehase", "ነሐሴ", "ነሃሴ"), ("pagume", "ጳጉሜ", "ጳጉሜን")]) for n in names}
_EC = r"(?:\s*(?P<cal>E\.?\s?C\.?|G\.?\s?C\.?|ዓ\.?\s?ም\.?|እ\.?ኢ\.?አ\.?|እ\.?ኤ\.?አ\.?))?"
_DATE = re.compile(
    r"(?:(?P<y1>\d{4})[-/.](?P<m1>\d{1,2})[-/.](?P<d1>\d{1,2})"
    r"|(?P<d2>\d{1,2})[-/.](?P<m2>\d{1,2})[-/.](?P<y2>\d{4})"
    r"|(?P<d3>\d{1,2})\s+(?P<n3>[^\W\d_]+)\.?,?\s+(?P<y3>\d{4})"
    r"|(?P<n4>[^\W\d_]+)\s+(?P<d4>\d{1,2}),?\s+(?P<y4>\d{4}))" + _EC, re.I)
_EXPIRY = re.compile(r"(?:expir\w*|valid\s+(?:until|to|through|up\s*to)|end\s+date|renew\w*\s+(?:before|by)|የሚያበቃበት|እስከ)", re.I)


def from_ethiopian(y, m, d):
    """Ethiopian to Gregorian, through the day count both calendars share."""
    if not (1 <= m <= 13 and 1 <= d <= (30 if m < 13 else 6 if y % 4 == 3 else 5)):
        raise ValueError("not an Ethiopian date")
    jdn = 1723856 + 365 + 365 * (y - 1) + y // 4 + 30 * m + d - 31
    return date.fromordinal(jdn - 1721425)


def read_date(m, today):
    """Return (state, date). state is 'ok' or 'unclear'."""
    g = m.groupdict()
    i = next(n for n in "1234" if g[f"y{n}"])
    y, d = int(g[f"y{i}"]), int(g[f"d{i}"])
    named = (g.get(f"n{i}") or "").lower()
    cal = re.sub(r"[.\s]", "", g["cal"] or "").upper()
    eth = cal in ("EC", "ዓም", "እኢአ")
    greg = cal in ("GC", "እኤአ")
    if named:
        if named in ETH_MONTHS:
            return "ok", from_ethiopian(y, ETH_MONTHS[named], d)
        if named not in MONTHS:
            return None, None
        mo, greg = MONTHS[named], True  # an English month name settles the calendar
    else:
        mo = int(g[f"m{i}"])
    if eth:
        return "ok", from_ethiopian(y, mo, d)
    if not greg and today.year - 9 <= y <= today.year - 2:
        # e.g. 2019 in 2026: a dead licence if Gregorian, a current one if Ethiopian. Do not guess.
        return "unclear", None
    if mo > 12 and i == "2":
        mo, d = d, mo
    elif i == "2" and d <= 12 and mo <= 12 and d != mo:
        pass  # day first, as written in Ethiopia
    return "ok", date(y, mo, d)


def find_date(text, today, near=None):
    """Return (state, date, words). With near, only a date right after that phrase counts."""
    # Stop at "issued", or a licence with no end date would seem to have expired on its issue date.
    spots = [re.split(r"(?i)\bissue", text[m.end(): m.end() + 60])[0] for m in near.finditer(text)] if near else [text]
    best, good = ("absent", None, None), []
    for s in spots:
        for m in _DATE.finditer(s):
            try:
                state, d = read_date(m, today)
            except ValueError:
                continue
            if state == "ok":
                if near:
                    return "ok", d, m[0].strip()
                good.append((d, m[0].strip()))
            if state == "unclear" and best[0] == "absent":
                best = ("unclear", None, m[0].strip())
    if good:
        # A letter may mention its founding date or a planned launch. Its own date is the latest one not in the future.
        past = [g for g in good if g[0] <= today]
        return ("ok", *(max(past) if past else min(good)))
    return best


def _norm(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    s = re.sub(r"\b(?:s\.?\s?c\.?|share company|plc|p\.l\.c\.?)(?!\w)", " ", s)
    return re.sub(r"[\W_]+", " ", s).strip()


def read_text(data, filename):
    """Return text, '' when there is no text layer, or None when the file will not open."""
    if data[:5] == b"%PDF-":
        try:
            r = PdfReader(io.BytesIO(data))
            if r.is_encrypted and not r.decrypt(""):
                return None
            return "\n".join((p.extract_text() or "") for p in r.pages[:MAX_PAGES]).strip()
        except Exception:  # pypdf raises many types on damaged input
            return None
    if filename.lower().endswith(".txt"):
        try:
            return data.decode("utf-8").strip()
        except UnicodeDecodeError:
            return None
    return None


def check(doc, data, filename, case, today=None):
    today = today or date.today()
    spec = POLICY["docs"][doc]
    text = read_text(data, filename)
    f = {"readable": None if text is None else len(text) >= 40, "name": case["name"], "tin": case["tin"],
         "licence_no": case["licence_no"]}
    if f["readable"]:
        f["name_found"] = f" {_norm(case['name'])} " in f" {_norm(text)} "
        digits = re.sub(r"(?<=\d)[\s-](?=\d)", "", text)
        if spec.get("tin"):
            f["tin_found"] = bool(case["tin"]) and bool(re.search(rf"(?<!\d){re.escape(case['tin'])}(?!\d)", digits))
        if spec.get("licence"):
            f["licence_found"] = bool(case["licence_no"]) and f" {_norm(case['licence_no'])} " in f" {_norm(text)} "
        if spec.get("expiry"):
            state, d, words = find_date(text, today, _EXPIRY)
            f.update(expiry_state=state, expiry_text=words)
            if d:
                f.update(expiry_days=(d - today).days, expiry_date=d.isoformat())
        if spec.get("max_age"):
            state, d, words = find_date(text, today)
            f.update(letter_state=state, max_age=spec["max_age"])
            if d:
                f.update(letter_age=(today - d).days, letter_date=d.isoformat())
    findings, _ = engine.run(RULES, f)
    for x in findings:
        x.pop("evidence", None)
    verdict = "fix" if any(x["verdict"] == "fix" for x in findings) else "human" if findings else "pass"
    return {"verdict": verdict, "findings": findings}


def needed(kind):
    return POLICY["kinds"][kind]["docs"]


def profile_problems(case, claims):
    """Checks on the application itself. Same verdicts as documents."""
    out = []
    add = lambda v, t, x: out.append({"verdict": v, "title": t, "fix": x})  # noqa: E731
    need = needed(case["kind"])
    if "tin_certificate" in need and not re.fullmatch(r"\d{10}", case["tin"] or ""):
        add("fix", "The TIN must have 10 digits", "Correct it on your profile.")
    if any(POLICY["docs"][d].get("licence") for d in need) and not case["licence_no"]:
        add("fix", "The licence number is missing", "Add it on your profile.")
    if len((case["purpose"] or "").split()) < 8:
        add("fix", "Say more about how you will use Fayda", "Two sentences are enough: which service, and why it needs identity.")
    if not claims:
        add("fix", "No data chosen", "Choose the user details your service needs, or only the name.")
    risky = [POLICY["claims"][c]["label"] for c in claims if POLICY["claims"][c].get("sensitive")]
    if risky:
        add("human", "You asked for sensitive data", f"A reviewer will check why you need: {', '.join(risky)}. Remove it if you can.")
    return out
