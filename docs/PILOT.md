# From prototype to pilot

## What FaydaVerse must confirm

1. The real document list, and who may accept documents. `rules/policy.yaml` is a placeholder.
2. Whether clean documents may be accepted without a person. This is one setting: `auto_accept_documents`.
3. Whether user details are encrypted, and whether `jti` is required.
4. Exact endpoint addresses and `acr_values` for the test area.
5. How a live client ID is issued, and whether the partner portal has an API for it. Staff type it in today.
6. Where the system may be hosted, and the retention period for uploaded documents.
7. Where the 14 days go. The brief does not break them down, so the stage targets here are guesses.

## Four weeks of immersion

| Week | Work | Result |
|---|---|---|
| 1 | Follow recent connections through the partner portal's records | A measured breakdown of the 14 days |
| 2 | Load real stage times (`import-history`) and the anonymised partner questions | True accuracy figures, and new entries for the gaps |
| 3 | Replace the draft policy. Compare the test service with FaydaVerse's own | A corrected test service and rules |
| 4 | Take one willing institution through beside the present process | A side-by-side comparison and a pilot plan |

## Not built yet

- Any connection to FaydaVerse's systems, email or SMS.
- Two-step sign-in, password reset, and several users per institution.
- Virus scanning and encryption at rest for uploaded documents. Both are needed before real ones are stored.
- Reading scans. They go to a person.
- Deciding whether a document is genuine. Matching text is not proof, so FaydaVerse must keep its own checks.
- Amharic, Afaan Oromo and Tigrinya screens. Translation of answers exists but has not been tried with a live model.
- A security review by someone other than the author.
- Rate limits on the test service, and storage beyond a single server.
- The Dockerfile has been written but not yet built or tested.
