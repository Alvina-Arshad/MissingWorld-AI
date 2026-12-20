# Third-party notices

## Data

**UCI Student Performance dataset**
Cortez, P. (2008). *Student Performance* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5TG7T
Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
Files in `datasets/public/uci_student_performance/raw/` are unmodified copies. The files in `derived/` and `benchmarks/ground_truth/` were transformed by `scripts/prepare_uci.py`: identifiers added, a binary pass outcome defined, and simulated non-response masks applied.

**UCI Adult dataset**
Becker, B. & Kohavi, R. (1996). *Adult* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5XW20
Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
`datasets/public/uci_adult/raw/adult.zip` is the unmodified official archive. The files in `derived/` and `benchmarks/ground_truth/adult_*` were transformed by `scripts/prepare_public_experiments.py`: train and test files combined, identifiers added, age banded, outcome recoded, columns reduced, and simulated non-response masks applied.

**UCI Bank Marketing dataset**
Moro, S., Rita, P., & Cortez, P. (2014). *Bank Marketing* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5K306
Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
`datasets/public/uci_bank_marketing/raw/bank+marketing.zip` is the unmodified official archive. The files in `derived/` and `benchmarks/ground_truth/bank_*` were transformed by `scripts/prepare_public_experiments.py`: identifiers added, contact month grouped into quarters, outcome renamed, columns reduced, and simulated selective-reporting masks applied.

## Software

Third-party libraries are used under their own licences and installed from package registries. Their code isn't redistributed in this repository.

| Package | Licence |
|---|---|
| React, React DOM | MIT |
| React Router | MIT |
| @xyflow/react (React Flow) | MIT |
| Recharts | MIT |
| lucide-react | ISC |
| Tailwind CSS | MIT |
| Vite, Vitest | MIT |
| Playwright | Apache-2.0 |
| axe-core / @axe-core/playwright | MPL-2.0 |
| FastAPI, Starlette, Pydantic, Uvicorn, HTTPX | MIT / BSD-3-Clause |
| pandas, NumPy | BSD-3-Clause |
| DuckDB | MIT |
| Z3 (z3-solver) | MIT |
| openpyxl | MIT |
| pypdf | BSD-3-Clause |
| Hypothesis | MPL-2.0 |
| pytest | MIT |

Google Gemini is a hosted service. Its use is governed by Google's API terms.
