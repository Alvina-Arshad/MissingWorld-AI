# Known limitations

## Statistical scope

- **Claim types** that can be verified numerically:
  - binary proportions
  - counts
  - threshold comparisons on proportions
  - two-group proportion comparisons
  - means, but only when finite outcome limits are supplied

  Regression coefficients, medians, correlations, time trends, forecasts and causal effects are labelled *unsupported*. They get no numerical verdict.
- **A reference population is required.** That can be a reference list or a known total N. MissingWorld can't find people who are entirely absent from both. Without N, it reports *Insufficient information*.
- **Unrestricted bounds are wide by design.** They narrow only with assumptions you confirm (rate ranges, group bounds). MissingWorld doesn't estimate how plausible any assumption is.
- **No probability model.** Worlds aren't given probabilities. MCAR, MAR and MNAR scenarios are labelled illustrations, not estimates.
- **Simple constraints only.** Subgroup constraints are boxes per group plus one global threshold. More general linear constraints, such as cross-group relations, aren't exposed yet.
- **Group comparisons** report bounds on the difference. Threshold decisions on differences aren't supported.
- **One outcome per investigation.** There's no multi-claim batch verification.

## AI

- **Live model quality was measured only on a small developer-authored set** (12 documents, 13 gold claims). With `gemini-3.5-flash-lite`, recall was 1.0 but precision was 0.42, because the model also extracts supporting counts. Population scope was right in 69% of matched claims, and 1 of 4 unsupported generalisations went unflagged. This is why human review is required.
- **Results vary between models and runs.** In one live run, flash-lite missed the Aldermoor 80% threshold, and the reviewer had to add it.
- **Free-tier quota.** About 20 requests a day on `gemini-3.8-flash`, with a fallback to the lite and 3.5 models. Latency on 3.8-flash was 20–50 s per extraction.
- **Gemini is the only implemented provider.** The interface allows others, and adding one is P1.
- **Injection defences reduce risk but can't remove it.** They are prompt isolation, schema-only output, quote grounding, heuristics, and a model that can't act. A model can still extract a claim wrongly. That's why every claim needs human confirmation.
- **The agent loop is bounded** to 8 steps. The deterministic planner covers the same tools without AI.

## Data handling

- **Memory-only sessions.** Restarting the server deletes all uploads. Multiple server instances would need sticky sessions or a shared store, which isn't implemented.
- **Files:**
  - PDFs need a text layer, because there's no OCR.
  - XLSX reads the first sheet's cached values, and formulas aren't recalculated.
  - The upload limit is 10 MB.
- **Re-identification risk.** Small subgroups are shown as aggregates, but small-cell suppression isn't automatic. Users are responsible for uploading only data they're allowed to analyse.

## Evaluation

- **All benchmark and evaluation sets are developer-authored.** No independent real-world validation has taken place.
- **The masking experiment uses one public dataset.** Its threshold is close to the true rate by design.

## Product

- **No accounts, persistence or sharing.** This is deliberate: there's no fake authentication.
- **Not formally audited.** Accessibility is tested with axe-core and keyboard checks but isn't formally audited. Screen readers haven't been tested.
- **No working public deployment.** The Deployxa project currently serves only the static frontend, because the Dockerfile builder isn't used. See DEPLOYMENT.md.
- **Not a certification.** The Integrity Report is a reproducibility artifact, not a statistical, legal or scientific certification.
