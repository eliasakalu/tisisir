# Design

```
institution ──► portal (web.py) ──► document checks (documents.py) ─┐
      │                                                             ├─► rule engine (engine.py, rules/*.yaml)
      └─ their app ──► test sign-in service (sandbox.py) ─► facts ──┤
                       pasted log (diagnose.py) ─────────► facts ───┘
                       question (knowledge.py) ─► sourced entry, or staff queue
```

## The rule engine

Facts go in, and findings come out with the conditions that produced them. Each fact is present, missing or unknown.
Rules are YAML, so FaydaVerse staff can read and change them without touching code.

## The test service

It copies the public shape of eSignet: the authorization code flow, `private_key_jwt`, PKCE and signed user details.
It decides pass or fail in ordinary code, apart from the rules that explain the result. Tests check that both agree.
It reports every fault in a request at once. A server that stops at the first costs one round trip for each.

## Where the public sources disagree

| Point | Source A | Source B | What Menged does |
|---|---|---|---|
| `jti` in the assertion | eSignet spec: required | A MOSIP maintainer in 2024: optional. The Fayda guide omits it | Required in the test service. Only a warning on pasted logs |
| Encrypted user details | eSignet spec: signed, then encrypted | Fayda guide: signed | Connectors read signed replies and stop with a clear error on encrypted ones |
| Checking the user-details signature | Good practice: always | Guide's Python sample skips it | Connectors always check |

## Dates

Ethiopian documents may use either calendar. `30/10/2019` is long past in one and still ahead in the other.
Menged converts dates marked E.C. or written with an Ethiopian month, and sends unmarked ones to a person.

## Lateness

A stage past its target is flagged. Before that, Menged shows how often past cases that had already lasted this long
went on to run late. With fewer than eight comparable cases it shows no number.

## Security choices

- The browser makes the key pair. The server refuses anything that contains a private key.
- Pasted logs are not saved. Questions have codes and tokens removed before saving.
- Request records hold decoded claims, never signatures, codes or verifiers.
- Staff download uploaded files. The site never displays them.
- Going live always needs a person and a client ID issued by FaydaVerse.
- Sign-in attempts are limited, forms carry tokens, and institutions cannot see each other's records.
