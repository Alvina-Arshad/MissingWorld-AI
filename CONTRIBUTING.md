# Contributing

1. Backend: `cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`.
   Frontend: `cd frontend && npm ci`.
2. Before opening a PR, run:
   - `cd backend && .venv/bin/python -m pytest -q`
   - `backend/.venv/bin/python benchmarks/run_benchmarks.py`
   - `cd frontend && npx tsc --noEmit && npm test && npx playwright test`
3. Rules for the engines:
   - Decision arithmetic uses `fractions.Fraction`.
   - Every new world or solver output must be re-verified independently.
   - Add a brute-force or property test for every new decision rule.
4. Rules for AI:
   - Model output goes into a typed schema and is validated.
   - Never execute model-generated code, SQL or shell commands.
   - Treat document content as untrusted.
   - Never present saved output as live output.
5. Don't edit benchmark evaluation sets to hide a failure. Fix the engine, or document the limitation.
6. Don't commit secrets. `.env` is git-ignored.
