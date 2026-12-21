# Final screenshots (P3)

Captured on 2026-12-22 from a local build of the release candidate, using `frontend/scripts/final-screens.mjs`.

- **Server:** AI key configured and certificate signing on.
- **AI calls:** none. The Halvern case uses its saved reference extraction, labelled in the UI.

**Suggested order for Devpost:**

| # | File | Caption |
|---|---|---|
| 1 | `02-halvern-report-1440.png` | One report, investigated end to end. The figures contradict each other; under a hypothetical correction the decision is not established. 1,488 of 1,800 unknown outcomes would need to be positive. |
| 2 | `04-halvern-contradiction-repair-1440.png` | The agent stops before going further: the claims cannot all be true. You choose a hypothetical correction; the original evidence is never changed. |
| 3 | `03-halvern-confirm-constraints-1440.png` | Every extracted statement, its quote and the exact constraint it becomes. Conclusions are tested, not assumed. |
| 4 | `08-material-question-only-1440.png` | Only the question that changes the answer is asked ("87% of whom?"). Immaterial choices are recorded as assumptions. |
| 5 | `05-halvern-signed-certificates-1440.png` | 8 cross-engine checks pass. The certificates are verified by a standalone verifier and signed by MissingWorld (Ed25519). |
| 6 | `01-overview-start-buttons-1440.png` | Two ways in: **Start guided investigation** or **Investigate my own evidence**. |
| 7 | `07-investigate-start-1440.png` | The guided case and five focused cases, each with ground truth. |
| 8 | `09-halvern-report-mobile-390.png` | The same report on a phone (390 px). |
| 9 | `10-proof-certificates-1440.png` | Proof Certificates page: issue, verify, tamper with and download a certificate. |
| 10 | `06-halvern-full-report-1440.png` | Full-page capture of the complete report. |

Earlier screenshots, kept unchanged: `../p0/`, `../p1/`, `../p2/`.
