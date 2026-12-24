"""A small forward-chaining rule engine that can show its working.

Facts have three states, and the difference matters when reading partial logs:
  * present  - the key exists and has a value
  * missing  - the key exists and is None: we looked, and it was not there
  * unknown  - the key is absent: we have no evidence either way
A comparison on a missing or unknown fact is false, so the engine never blames
something it has not seen.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RULES_DIR = Path(__file__).parent / "rules"
OPS = ("==", "!=", ">=", "<=", ">", "<", "in", "present", "missing", "unknown")
_COND = re.compile(r"^(\w+)\s+(==|!=|>=|<=|>|<|in|present|missing|unknown)(?:\s+(.+))?$")
_REF = re.compile(r"\{(\w+)\}")


class RuleError(ValueError):
    pass


@dataclass
class Rule:
    id: str
    when: list
    set: dict = field(default_factory=dict)
    finding: dict | None = None
    unless_found: list = field(default_factory=list)


def _parse(text):
    m = _COND.match(text.strip())
    if not m:
        raise RuleError(f"cannot read condition: {text!r}")
    fact, op, raw = m.groups()
    if op in ("present", "missing", "unknown"):
        if raw:
            raise RuleError(f"{op} takes no value: {text!r}")
        return fact, op, None
    if raw is None:
        raise RuleError(f"{op} needs a value: {text!r}")
    if raw.startswith("$"):
        return fact, op, ("ref", raw[1:])
    try:
        return fact, op, ("lit", json.loads(raw))
    except json.JSONDecodeError as e:
        raise RuleError(f"value must be JSON or $fact: {text!r}") from e


def load(name):
    raw = yaml.safe_load((RULES_DIR / f"{name}.yaml").read_text("utf-8"))
    rules, seen = [], set()
    for r in raw["rules"]:
        if r["id"] in seen:
            raise RuleError(f"duplicate rule id {r['id']}")
        seen.add(r["id"])
        rules.append(Rule(r["id"], [_parse(c) for c in r["when"]], r.get("set", {}),
                          r.get("finding"), r.get("unless_found", [])))
    return rules


def _holds(cond, facts):
    fact, op, val = cond
    if op == "unknown":
        return fact not in facts
    if op == "missing":
        return fact in facts and facts[fact] is None
    have = facts.get(fact)
    if have is None:
        return False
    if op == "present":
        return True
    kind, want = val
    if kind == "ref":
        want = facts.get(want)
        if want is None:
            return False
    if op == "==":
        return have == want
    if op == "!=":
        return have != want
    if op == "in":
        return have in want
    try:
        return {">": have > want, "<": have < want, ">=": have >= want, "<=": have <= want}[op]
    except TypeError:
        return False


def _fill(text, facts):
    return _REF.sub(lambda m: str(facts.get(m[1], m[0])), text)


def run(rules, facts):
    """Return (findings, facts). Findings keep the order of the rule file."""
    facts = dict(facts)
    proof = {}
    changed = True
    while changed:
        changed = False
        for r in rules:
            if r.set and all(_holds(c, facts) for c in r.when):
                for k, v in r.set.items():
                    if k not in facts:
                        facts[k] = v
                        proof[k] = r.id
                        changed = True
    findings, codes = [], set()
    for r in rules:
        if not r.finding or codes.intersection(r.unless_found):
            continue
        if all(_holds(c, facts) for c in r.when):
            f = {k: _fill(v, facts) if isinstance(v, str) else v for k, v in r.finding.items()}
            f["code"] = f.get("code", r.id)
            f["evidence"] = [_show(c, facts) for c in r.when]
            f["derived_by"] = sorted({proof[c[0]] for c in r.when if c[0] in proof})
            f.setdefault("severity", "error")
            findings.append(f)
            codes.add(f["code"])
    return findings, facts


def _show(cond, facts):
    fact, op, val = cond
    name = fact.replace("_", " ")
    if op in ("missing", "unknown", "present"):
        return f"{name}: {op}"
    want = facts.get(val[1]) if val[0] == "ref" else val[1]
    if op == "==":
        return f"{name} is {facts.get(fact)}"
    return f"{name} is {facts.get(fact)} (compared {op} {want})"
