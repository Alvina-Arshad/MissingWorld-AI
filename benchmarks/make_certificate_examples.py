"""Write example certificates to docs/certificates/examples/ (synthetic data only).

    backend/.venv/bin/python benchmarks/make_certificate_examples.py
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.certificates import issue  # noqa: E402
from app.certificates import verify_certificate as V  # noqa: E402
from app.engines import adversarial as adv  # noqa: E402
from app.engines import decision as dec  # noqa: E402
from app.engines import multiclaim as mc  # noqa: E402

OUT = ROOT / "docs" / "certificates" / "examples"
OUT.mkdir(parents=True, exist_ok=True)


def save(name, cert):
    (OUT / name).write_text(json.dumps(cert, indent=2, ensure_ascii=False) + "\n")
    print(f"{name}: {V.verify(cert)['status']}")


spec = mc.preset("employee-contradiction")
good = issue.multiclaim_certificate(spec, mc.solve(spec))
save("employee-contradiction.valid.json", good)
t = json.loads(json.dumps(good))
t["result"]["repair"]["objective"] = "60"
save("employee-contradiction.altered.json", t)
save("employee-contradiction.altered-resealed.json", issue.reseal(t))
s2 = mc.preset("consistent")
save("consistent-report.valid.json", issue.multiclaim_certificate(s2, mc.solve(s2)))
p = adv.AdvProblem(N=12, y=4, groups=[{"name": "A", "m": 4, "observed_n": 3, "observed_y": 2}, {"name": "B", "m": 3, "observed_n": 0, "observed_y": 0}],
                   conditions=[{"label": "Overall rate >= 50%", "op": ">=", "threshold": "1/2"}], reference={"A": 3, "B": 2},
                   reference_label="Synthetic reference world", objective="min_changes")
save("adversarial-min-changes.valid.json", issue.adversarial_certificate(p, adv.solve(p)))
d = dec.DProblem(N=10, y=3, groups=[{"name": "A", "m": 4, "cost": 3}], threshold="1/2", fixed_false_approve=100, fixed_false_reject=40)
save("decision-small.valid.json", issue.decision_certificate(d, dec.solve(d)))
shutil.copy(ROOT / "backend" / "app" / "certificates" / "verify_certificate.py", OUT.parent / "verify_certificate.py")
