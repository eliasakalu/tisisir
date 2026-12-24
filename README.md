# Menged (መንገድ, "road")

An onboarding engineer for Fayda. It guides an institution from its first request to a live Fayda sign-in,
finds the exact cause when a test fails, and leaves only the unusual cases to FaydaVerse staff.

Built for KAMA 2026, challenge FaydaVerse-02, "Institutions connected in days". This is an independent
prototype. It has never been connected to Fayda and holds no real data.

![Progress page](docs/screens/progress.png)

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app menged demo                             # invented institutions, for showing people
flask --app menged run --port 8000
```

Open http://localhost:8000. The `demo` command prints two accounts, one for an institution and one for staff.
For a real start, skip `demo` and run `flask --app menged add-staff you@example.com "Your Name"`.

## Five-minute demonstration

1. Sign in as the institution. Documents and testing are both open, so neither waits for the other.
2. **Build** → *Practise with a mistake* → Run it. Fayda would say only `invalid_assertion`. Menged names the claim and gives the code.
3. **Read a log** → paste a case from `eval/public_logs.yaml`, which come from real forum reports.
4. **Ask** something covered ("Is there a client secret?"), then something that is not ("What does each check cost?").
5. Sign in as staff. The queue holds only what the rules could not settle.

## How each part answers the brief

| What the pilot measures | What Menged does |
|---|---|
| Days from request to go-live, against 14 | Runs paperwork and testing side by side |
| Days in each stage | Times every stage, flags late ones and names who must act |
| Requests complete the first time | Checks documents on upload and blocks submission until they pass |
| Questions per partner, and speed of answers | Answers from sourced entries at once, and sends the rest to a person |

The staff **Measures** page calculates all four from recorded events.

## Why rules, and where a language model fits

A bank needs to know that a diagnosis is right, and why. So rules decide, and each result lists the facts behind it.
The rule engine separates *missing* (we looked, it was not there) from *unknown* (we cannot tell), so a partial log
never leads to a made-up cause. A language model is optional and off by default. It may only translate an approved
answer, and its text is dropped if any code, number or address changes. See [docs/DESIGN.md](docs/DESIGN.md).

## What has been measured

Full output is in [eval/RESULTS.txt](eval/RESULTS.txt). Run `python eval/run.py` to repeat it.

| Test | Result |
|---|---|
| One planted mistake: exact cause, nothing extra | 35 of 35 |
| Two or three planted together: all found, nothing extra | 120 of 120 |
| Correct requests with no false alarm | 20 of 20 |
| Public forum failures with a confirmed cause | 2 of 2 named |
| New questions our entries cover: answered correctly | 19 of 30 (10 went to a person, 1 was wrong) |
| New questions they do not cover: sent to a person | 14 of 15 (1 was answered wrongly) |

Read these with care. The planted mistakes and the rules have the same author, so they show that the rules are
consistent, not that they cover every real failure. Two forum cases are far too few to give a rate. FaydaVerse's
anonymised partner questions are the test that matters. **No effect on the 14 days has been measured.** The
numbers in demonstration mode are invented.

## Before real use

See [docs/PILOT.md](docs/PILOT.md) for what FaydaVerse must confirm and what is not built.

## Settings

| Variable | Meaning |
|---|---|
| `MENGED_URL` | Public address, for example `https://connect.example.et`. Also turns on secure cookies. |
| `MENGED_DB` | Database file. Default `data/menged.db` |
| `MENGED_SECRET` | Session secret. Created and stored in the database if unset |
| `MENGED_BEHIND_PROXY` | Set to `1` only behind a proxy that sets `X-Forwarded-For` and `X-Forwarded-Proto` |
| `MENGED_LLM_URL`, `_KEY`, `_MODEL` | Optional translation of answers |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

They include both connectors signing in over real HTTP, and one institution going from registration to live.

Fonts: Overpass and Noto Serif Ethiopic, under the SIL Open Font License (texts in `menged/static`).
