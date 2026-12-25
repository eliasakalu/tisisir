# Tisisir (ትስስር, "linkage")

Tisisir helps a bank, agency or company connect to Fayda sign-in. It names the exact cause of a failed test, checks
documents on upload, and shows who has to act.

Built for KAMA 2026, challenge FaydaVerse-02, "Institutions connected in days". This is an independent prototype. It has
never been connected to Fayda and holds no real data.

![Progress page](docs/screens/progress.png)

## Run it on your computer

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:8000. Choose **Open an example workspace** to try it as a bank and as a reviewer. No account is
needed. The website is already built, so Node.js is not required to run it.

## Put it on Vercel

```bash
npx vercel login
npx vercel                           # accept the suggested settings
npx vercel install neon              # free Postgres database; connect it to this project
npx vercel --prod                    # deploy again so the site can use the database
```

Until a database is connected, the public pages work and accounts are switched off. Then create a reviewer:

```bash
npx vercel env pull .env.local --environment=production
set -a; source .env.local; set +a
flask --app tisisir add-staff you@example.com "Your Name"
```

`.env.local` holds the database password. Git ignores it. Delete it when you are done.

Using your own domain? Add `TISISIR_URL=https://your-domain` in the Vercel project settings, and deploy again.

## Change the website

```bash
cd frontend
npm install
npm run dev                          # needs `python app.py` running in another terminal
npm run build                        # writes public/ and tisisir/site.html; commit both
```

## How it is built

| Part | Purpose |
|---|---|
| `frontend/` | SvelteKit website. It shows what the API returns and decides nothing |
| `tisisir/api.py` | JSON API: accounts, documents, tests, questions and staff decisions |
| `tisisir/sandbox.py` | Test sign-in service that follows the public eSignet specification |
| `tisisir/diagnose.py`, `rules/` | Finds causes from facts, with rules that staff can read |
| `tisisir/kb/` | Sourced answers and the guide to every error code |
| `tisisir/db.py` | SQLite on your computer, Postgres when hosted |
| `connectors/` | Python and Node.js clients, each with a small sample app |

The full documentation is [docs/Tisisir_Documentation.docx](docs/Tisisir_Documentation.docx).

## What has been measured

| Test | Result |
|---|---|
| Automated tests, on SQLite and on Postgres | 107 of 107 |
| Browser tests, including both sample apps signing in | 8 of 8 |
| One planted mistake: exact cause, nothing extra | 35 of 35 |
| Two or three planted together | 120 of 120 |
| Correct requests with no false alarm | 20 of 20 |
| Public forum failures with a confirmed cause | 2 of 2 named |
| New questions our entries cover | 22 of 30 right, 5 sent to a person, 3 wrong |
| New questions they do not cover: sent to a person | 14 of 15 |

The planted mistakes and the rules have the same author, so these figures show that the rules are consistent, not that
they cover every real failure. No effect on the 14 days has been measured.

## Tests

```bash
pip install -r requirements-dev.txt && pytest
TEST_DATABASE_URL=postgresql://... pytest      # erases that database
cd frontend && npx playwright install chromium && npm test
```

## Settings

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | Postgres address. Without it, a file in `data/` is used |
| `TISISIR_URL` | Public address. Found automatically on Vercel |
| `TISISIR_SECRET` | Session secret. Created and stored in the database if unset |
| `TISISIR_BEHIND_PROXY` | Set to `1` only behind your own trusted proxy |
| `TISISIR_LLM_URL`, `_KEY`, `_MODEL` | Optional translation of answers |

Fonts: Schibsted Grotesk, JetBrains Mono and Noto Sans Ethiopic, under the SIL Open Font License. Icons: Lucide, ISC.
