import os

# Any Z3 use outside a _Z3_LOCK section raises in tests (see app/engines/solver.py).
os.environ.setdefault("MW_Z3_STRICT", "1")
