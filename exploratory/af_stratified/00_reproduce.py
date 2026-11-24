#!/usr/bin/env python3
"""Step 0 gate: reproduce the paper's AlphaMissense AUC and 95% CI.

Benchmark set : results/phase1/benchmark_cohort_dedup.csv (rows with included=True)
Paper code    : scripts/paper/p3a_auc_ci.py (COHORT at line 31; bootstrap_ci at lines 46-82:
                percentile bootstrap, 2,000 resamples, numpy default_rng(42), unstratified
                index resampling, single-class resamples discarded)
Dedup logic   : scripts/phase1_build_cohort.py Step 4b (keep-first on `variant`)

The paper's bootstrap_ci function is imported, not re-implemented.
Only non-SpliceAI columns are read (the cohort file has none).

Writes: exploratory/af_stratified/reproduce_check.csv
Exit code 0 = PASS, 1 = FAIL (STOP).
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # never create __pycache__ outside this folder

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "paper"))
from p3a_auc_ci import N_BOOT, SEED, bootstrap_ci  # noqa: E402

random.seed(42)
np.random.seed(42)

COHORT = ROOT / "results" / "phase1" / "benchmark_cohort_dedup.csv"
COLS = ["variant", "label", "am_pathogenicity", "included"]

EXPECT = {"n": 257, "n_pos": 224, "n_neg": 33, "auc": 0.955, "ci_low": 0.914, "ci_high": 0.987}


def main() -> int:
    df = pd.read_csv(COHORT, usecols=COLS)
    n_rows = len(df)
    n_unique = df["variant"].nunique()
    all_included = bool(df["included"].all())
    d = df[df["included"]].reset_index(drop=True)
    y = d["label"].to_numpy()
    s = d["am_pathogenicity"].to_numpy(dtype=float)
    assert SEED == 42 and N_BOOT == 2000
    auc, lo, hi, _, _, _, n_valid = bootstrap_ci(y, s, N_BOOT, SEED)

    got = {
        "n": len(d),
        "n_pos": int(y.sum()),
        "n_neg": int((y == 0).sum()),
        "auc": round(auc, 6),
        "ci_low": round(lo, 6),
        "ci_high": round(hi, 6),
    }
    checks = {
        "n": got["n"] == EXPECT["n"],
        "n_pos": got["n_pos"] == EXPECT["n_pos"],
        "n_neg": got["n_neg"] == EXPECT["n_neg"],
        "auc": round(auc, 3) == EXPECT["auc"],
        "ci_low": round(lo, 3) == EXPECT["ci_low"],
        "ci_high": round(hi, 3) == EXPECT["ci_high"],
        "dedup_unique_variant": n_rows == n_unique,
    }
    passed = all(checks.values())
    row = {
        **got,
        "auc_3dp": f"{auc:.3f}",
        "ci_low_3dp": f"{lo:.3f}",
        "ci_high_3dp": f"{hi:.3f}",
        "method": (
            f"percentile bootstrap, {N_BOOT} resamples, numpy default_rng({SEED}), "
            "unstratified index resampling, single-class resamples discarded "
            f"(valid={n_valid}); function imported from scripts/paper/p3a_auc_ci.py"
        ),
        "source_files": (
            "results/phase1/benchmark_cohort_dedup.csv; scripts/paper/p3a_auc_ci.py; "
            "scripts/phase1_build_cohort.py (Step 4b dedup)"
        ),
        "n_rows_in_file": n_rows,
        "n_unique_variant": n_unique,
        "all_included_true": all_included,
        "gate": "PASS" if passed else "FAIL",
    }
    pd.DataFrame([row]).to_csv(HERE / "reproduce_check.csv", index=False)
    for k, v in row.items():
        print(f"{k}: {v}")
    print("checks:", checks)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
