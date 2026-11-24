#!/usr/bin/env python3
"""Pre-specified analyses A-E and the decision table.

Inputs (this folder): af_by_variant.csv (from 01_af_audit.py), reproduce_check.csv
Input (repo, read-only): results/phase1/benchmark_cohort_dedup.csv, columns
  variant, label, am_pathogenicity, cadd_phred, polyphen_score, sift_score_inv, included
  (the columns the paper used: scripts/paper/p3a_auc_ci.py lines 38-43).
SIFT is used as the paper's already-inverted column sift_score_inv, produced by
  scripts/phase1_build_cohort.py line 136: `round(1.0 - float(m.group(1)), 6)`.
The SpliceAI column is not read (explicit usecols everywhere).

Conventions
  Bootstrap CI : 2,000 resamples, numpy default_rng(42), percentile, resampling stratified
                 by label (positives and negatives resampled separately with replacement).
  DeLong       : paired, two-sided, scripts/phase1_utils_delong.py delong_test (imported;
                 Sun & Xu 2014 fast DeLong, adapted from yandexdataschool/roc_comparison).
  Interpretation: stratum with < 10 non-CF-causing variants -> "not interpretable"; the
                 point estimate goes in column point_estimate_not_interpretable and the
                 auc / ci columns are left blank.
  Category (c) : excluded from every analysis (count reported in each table).
  AF           : joint.ac / joint.an from gnomAD gnomad_r4; (a) no record and (b) AC=0 -> AF=0.
  Calibration  : binning copied from scripts/paper/p3b_calibration.py lines 41-43; Brier and
                 base-rate Brier from lines 63-66 of the same file.

Writes: A_af_only.csv, B_rare_1e-4.csv, C1_absent.csv, C2_rare_1e-5.csv, D_models.csv,
        D_cv.csv, E_calibration_rare.csv, decision.csv
"""
from __future__ import annotations

import random
import sys
import warnings
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from phase1_utils_delong import delong_test  # noqa: E402

SEED = 42
N_BOOT = 2000
MIN_NEG = 10
PAPER_AUC = 0.955
EPS = 1e-6
random.seed(SEED)
np.random.seed(SEED)

DELONG_IMPL = "scripts/phase1_utils_delong.py::delong_test (paired, two-sided; Sun & Xu 2014)"
BOOT_DESC = f"percentile bootstrap, {N_BOOT} resamples, default_rng({SEED}), stratified by label"
TOOLS = {  # label -> column, as in scripts/paper/p3a_auc_ci.py lines 38-43
    "AlphaMissense": "am_pathogenicity",
    "PolyPhen-2": "polyphen_score",
    "CADD": "cadd_phred",
    "SIFT": "sift_score_inv",
}
COHORT_COLS = ["variant", "label", "am_pathogenicity", "cadd_phred", "polyphen_score",
               "sift_score_inv", "included"]


def strat_boot_ci(y: np.ndarray, s: np.ndarray) -> tuple[float, float, int]:
    """Percentile CI for AUC with label-stratified resampling. NaN if a class is empty."""
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan"), float("nan"), 0
    rng = np.random.default_rng(SEED)
    aucs = np.empty(N_BOOT)
    for b in range(N_BOOT):
        idx = np.concatenate([rng.choice(pos, len(pos), replace=True),
                              rng.choice(neg, len(neg), replace=True)])
        aucs[b] = roc_auc_score(y[idx], s[idx])
    return float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5)), N_BOOT


def auc_row(y: np.ndarray, s: np.ndarray) -> dict[str, object]:
    """AUC + CI fields with the interpretation rule applied."""
    n_pos, n_neg = int((y == 1).sum()), int((y == 0).sum())
    base = {"n": len(y), "n_pos": n_pos, "n_neg": n_neg}
    if n_pos == 0 or n_neg == 0:
        return {**base, "auc": "", "ci_low": "", "ci_high": "",
                "point_estimate_not_interpretable": "", "ci_low_not_interpretable": "",
                "ci_high_not_interpretable": "", "interpretable": False,
                "interpretation": "not interpretable (AUC undefined: one class absent)"}
    auc = float(roc_auc_score(y, s))
    lo, hi, _ = strat_boot_ci(y, s)
    if n_neg < MIN_NEG:
        return {**base, "auc": "", "ci_low": "", "ci_high": "",
                "point_estimate_not_interpretable": round(auc, 6),
                "ci_low_not_interpretable": round(lo, 6), "ci_high_not_interpretable": round(hi, 6),
                "interpretable": False,
                "interpretation": f"not interpretable (< {MIN_NEG} non-CF-causing variants)"}
    return {**base, "auc": round(auc, 6), "ci_low": round(lo, 6), "ci_high": round(hi, 6),
            "point_estimate_not_interpretable": "", "ci_low_not_interpretable": "",
            "ci_high_not_interpretable": "", "interpretable": True, "interpretation": "interpretable"}


def stratum_table(d: pd.DataFrame, analysis: str, definition: str, n_c: int) -> pd.DataFrame:
    """AUC + CI for the four tools and paired DeLong vs AlphaMissense (complete-case pairs)."""
    rows = []
    for tool, col in TOOLS.items():
        cc = d.dropna(subset=["am_pathogenicity", col])
        y = cc["label"].to_numpy(dtype=int)
        r: dict[str, object] = {"analysis": analysis, "stratum_definition": definition, "tool": tool,
                                "score_column": col}
        r.update(auc_row(y, cc[col].to_numpy(dtype=float)))
        r["n_stratum"] = len(d)
        r["n_complete_case_pair_vs_AM"] = len(cc) if tool != "AlphaMissense" else ""
        z = p = ""
        if tool != "AlphaMissense" and (y == 1).any() and (y == 0).any():
            _, _, zf, pf = delong_test(y, cc["am_pathogenicity"].to_numpy(dtype=float),
                                       cc[col].to_numpy(dtype=float))
            z, p = round(zf, 6), pf
        interp = bool(r["interpretable"])
        r["delong_z_AM_minus_tool"] = z if interp else ""
        r["delong_p_vs_AM"] = p if interp else ""
        r["delong_z_not_interpretable"] = "" if interp else z
        r["delong_p_not_interpretable"] = "" if interp else p
        r["delong_implementation"] = DELONG_IMPL
        r["ci_method"] = BOOT_DESC
        r["n_category_c_excluded"] = n_c
        rows.append(r)
    return pd.DataFrame(rows)


def main() -> int:
    af = pd.read_csv(HERE / "af_by_variant.csv",
                     usecols=["variant", "label", "missingness_class", "af_joint_computed"])
    coh = pd.read_csv(ROOT / "results" / "phase1" / "benchmark_cohort_dedup.csv", usecols=COHORT_COLS)
    coh = coh[coh["included"]].drop(columns="included")
    d = coh.merge(af, on=["variant", "label"], how="inner", validate="one_to_one")
    assert len(d) == 257

    n_c = int((d["missingness_class"] == "c_af_missing").sum())
    d = d[d["missingness_class"] != "c_af_missing"].reset_index(drop=True)
    d["af"] = np.where(d["missingness_class"].isin(["a_no_record", "b_af_zero"]), 0.0,
                       d["af_joint_computed"])
    assert d["af"].notna().all()
    d["logAF"] = np.log10(d["af"] + EPS)
    d["neg_logAF"] = -d["logAF"]
    y_all = d["label"].to_numpy(dtype=int)

    # ---- A: AF-only baseline ------------------------------------------------
    a = {"analysis": "A", "score": "-log10(AF + 1e-6); (a) and (b) set to AF = 0",
         **auc_row(y_all, d["neg_logAF"].to_numpy()), "ci_method": BOOT_DESC,
         "n_category_c_excluded": n_c, "source": "af_by_variant.csv"}
    pd.DataFrame([a]).to_csv(HERE / "A_af_only.csv", index=False)

    # ---- B, C1, C2 ----------------------------------------------------------
    rare4 = d[d["af"] < 1e-4].reset_index(drop=True)
    absent = d[d["missingness_class"] == "a_no_record"].reset_index(drop=True)
    rare5 = d[d["af"] < 1e-5].reset_index(drop=True)
    B = stratum_table(rare4, "B", "AF < 1e-4, including (a) no record and (b) AF = 0", n_c)
    C1 = stratum_table(absent, "C1", "category (a) only: no gnomAD record", n_c)
    C2 = stratum_table(rare5, "C2", "AF < 1e-5, including (a) no record and (b) AF = 0", n_c)
    B.to_csv(HERE / "B_rare_1e-4.csv", index=False)
    C1.to_csv(HERE / "C1_absent.csv", index=False)
    C2.to_csv(HERE / "C2_rare_1e-5.csv", index=False)

    # ---- D: does AM add beyond AF? -----------------------------------------
    X0 = sm.add_constant(d[["logAF"]])
    X1 = sm.add_constant(d[["logAF", "am_pathogenicity"]])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        m0 = sm.Logit(y_all, X0).fit(disp=0, maxiter=500)
        m1 = sm.Logit(y_all, X1).fit(disp=0, maxiter=500)
        fit_warnings = "; ".join(sorted({str(x.message) for x in w}))
    lrt = 2.0 * (m1.llf - m0.llf)
    lrt_p = float(stats.chi2.sf(lrt, df=1))
    drows = []
    for name, m in (("M0: label ~ logAF", m0), ("M1: label ~ logAF + AM_score", m1)):
        for term in m.params.index:
            drows.append({"model": name, "term": term, "coef": m.params[term], "se": m.bse[term],
                          "z": m.tvalues[term], "p_wald": m.pvalues[term],
                          "loglik": m.llf, "converged": bool(m.mle_retvals["converged"]),
                          "n": len(d), "n_pos": int(y_all.sum()), "n_neg": int((y_all == 0).sum()),
                          "lrt_chi2": "", "lrt_df": "", "lrt_p": ""})
    drows.append({"model": "LRT M1 vs M0", "term": "am_pathogenicity", "coef": "", "se": "", "z": "",
                  "p_wald": "", "loglik": "", "converged": "", "n": len(d), "n_pos": int(y_all.sum()),
                  "n_neg": int((y_all == 0).sum()), "lrt_chi2": lrt, "lrt_df": 1, "lrt_p": lrt_p})
    D = pd.DataFrame(drows)
    D["estimator"] = "statsmodels Logit, unpenalised MLE; logAF = log10(AF + 1e-6)"
    D["fit_warnings"] = fit_warnings
    D["n_category_c_excluded"] = n_c
    D.to_csv(HERE / "D_models.csv", index=False)

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    oof0, oof1 = np.full(len(d), np.nan), np.full(len(d), np.nan)
    A0 = d[["logAF"]].to_numpy()
    A1 = d[["logAF", "am_pathogenicity"]].to_numpy()
    fold_negs = []
    for tr, te in skf.split(A0, y_all):
        f0 = LogisticRegression(penalty=None, solver="lbfgs", max_iter=10000).fit(A0[tr], y_all[tr])
        f1 = LogisticRegression(penalty=None, solver="lbfgs", max_iter=10000).fit(A1[tr], y_all[tr])
        oof0[te] = f0.predict_proba(A0[te])[:, 1]
        oof1[te] = f1.predict_proba(A1[te])[:, 1]
        fold_negs.append(int((y_all[te] == 0).sum()))
    assert not np.isnan(oof0).any() and not np.isnan(oof1).any()
    _, _, z_cv, p_cv = delong_test(y_all, oof1, oof0)
    cvrows = []
    for name, oof in (("M0: label ~ logAF", oof0), ("M1: label ~ logAF + AM_score", oof1)):
        r = {"model": name, **auc_row(y_all, oof)}
        cvrows.append(r)
    CV = pd.DataFrame(cvrows)
    CV["auc_type"] = "pooled out-of-fold predictions"
    CV["cv"] = f"StratifiedKFold(n_splits=5, shuffle=True, random_state={SEED}); sklearn LogisticRegression(penalty=None)"
    CV["non_cf_per_test_fold"] = "|".join(map(str, fold_negs))
    CV["delong_z_M1_minus_M0"] = round(z_cv, 6)
    CV["delong_p_M1_vs_M0"] = p_cv
    CV["delong_implementation"] = DELONG_IMPL
    CV["ci_method"] = BOOT_DESC + " (resampling pooled OOF predictions; models not refit)"
    CV["n_category_c_excluded"] = n_c
    CV.to_csv(HERE / "D_cv.csv", index=False)

    # ---- E: calibration in the rare stratum ---------------------------------
    N_BINS = 10
    y = rare4["label"].to_numpy(dtype=float)
    p = rare4["am_pathogenicity"].to_numpy(dtype=float)
    n_neg_rare = int((y == 0).sum())
    e_label = ("interpretable" if n_neg_rare >= MIN_NEG
               else f"not interpretable (< {MIN_NEG} non-CF-causing variants)")
    # -- copied from scripts/paper/p3b_calibration.py lines 41-43 --
    edges = np.linspace(0.0, 1.0, N_BINS + 1)
    # np.digitize with right=False puts p==1.0 in an overflow bin; fold it back.
    idx = np.clip(np.digitize(p, edges[1:-1], right=False), 0, N_BINS - 1)
    # -- end copy --
    erows: list[dict[str, object]] = []
    for b in range(N_BINS):
        sel = idx == b
        n = int(sel.sum())
        erows.append({
            "bin": b + 1, "bin_lo": round(float(edges[b]), 2), "bin_hi": round(float(edges[b + 1]), 2),
            "n": n, "n_pos": int(y[sel].sum()) if n else 0, "n_neg": int((y[sel] == 0).sum()) if n else 0,
            "mean_predicted": round(float(p[sel].mean()), 6) if n else "",
            "observed_fraction_positive": round(float(y[sel].mean()), 6) if n else "",
            "calibration_gap_obs_minus_pred": round(float(y[sel].mean() - p[sel].mean()), 6) if n else "",
            "value": "",
        })
    brier = float(brier_score_loss(y, p))          # p3b_calibration.py line 63
    base = float(y.mean())                         # line 65
    brier_base = float(np.mean((y - base) ** 2))   # line 66
    for name, val in (("brier_score", brier), ("brier_score_base_rate_model", brier_base)):
        erows.append({"bin": name, "bin_lo": "", "bin_hi": "", "n": len(y), "n_pos": int(y.sum()),
                      "n_neg": n_neg_rare, "mean_predicted": "", "observed_fraction_positive": "",
                      "calibration_gap_obs_minus_pred": "", "value": round(val, 6)})
    E = pd.DataFrame(erows)
    E["stratum"] = "AF < 1e-4, including (a) and (b)"
    E["interpretation"] = e_label
    E["binning_source"] = "scripts/paper/p3b_calibration.py lines 41-43; Brier lines 63-66"
    E["n_category_c_excluded"] = n_c
    E.to_csv(HERE / "E_calibration_rare.csv", index=False)

    # ---- decision.csv -------------------------------------------------------
    bam = B[B["tool"] == "AlphaMissense"].iloc[0]
    b_neg = int(bam["n_neg"])
    b_interp = bool(bam["interpretable"])
    b_auc = float(bam["auc"] if b_interp else bam["point_estimate_not_interpretable"])
    b_lo = float(bam["ci_low"] if b_interp else bam["ci_low_not_interpretable"])
    b_hi = float(bam["ci_high"] if b_interp else bam["ci_high_not_interpretable"])
    a_auc = float(a["auc"] if a["interpretable"] else a["point_estimate_not_interpretable"])
    note_b = "" if b_interp else "computed on a stratum labelled not interpretable; shown for the rule table only"

    c = {
        "B_n_neg_lt_10": (b_neg < MIN_NEG, b_neg, "B_rare_1e-4.csv", ""),
        "D_LRT_p_ge_0.05": (lrt_p >= 0.05, lrt_p, "D_models.csv", ""),
        "B_AM_CI_includes_0.5": (b_lo <= 0.5 <= b_hi, f"{b_lo:.6f}-{b_hi:.6f}", "B_rare_1e-4.csv", note_b),
        "B_AM_CI_includes_0.955": (b_lo <= PAPER_AUC <= b_hi, f"{b_lo:.6f}-{b_hi:.6f}", "B_rare_1e-4.csv", note_b),
        "B_AM_CI_lower_ge_0.85": (b_lo >= 0.85, b_lo, "B_rare_1e-4.csv", note_b),
        "D_LRT_p_lt_0.05": (lrt_p < 0.05, lrt_p, "D_models.csv", ""),
        "A_AUC_ge_0.75": (a_auc >= 0.75, a_auc, "A_af_only.csv", ""),
        "B_AUC_drop_gt_0.05_vs_0.955": (PAPER_AUC - b_auc > 0.05, PAPER_AUC - b_auc, "B_rare_1e-4.csv", note_b),
    }
    rules = [
        ("1 UNDERPOWERED", c["B_n_neg_lt_10"][0]),
        ("2 SHORTCUT", c["D_LRT_p_ge_0.05"][0] or c["B_AM_CI_includes_0.5"][0]),
        ("3 HOLDS", (c["B_AM_CI_includes_0.955"][0] or c["B_AM_CI_lower_ge_0.85"][0]) and c["D_LRT_p_lt_0.05"][0]),
        ("4 PARTIAL SHORTCUT", c["A_AUC_ge_0.75"][0] and c["B_AUC_drop_gt_0.05_vs_0.955"][0] and c["D_LRT_p_lt_0.05"][0]),
    ]
    first = next((name for name, ok in rules if ok), "5 No pre-specified rule applies")
    rows = [{"row_type": "condition", "name": k, "value": v[1], "result": "TRUE" if v[0] else "FALSE",
             "source_csv": v[2], "note": v[3]} for k, v in c.items()]
    logic = {
        "1 UNDERPOWERED": "B_n_neg_lt_10",
        "2 SHORTCUT": "D_LRT_p_ge_0.05 OR B_AM_CI_includes_0.5",
        "3 HOLDS": "(B_AM_CI_includes_0.955 OR B_AM_CI_lower_ge_0.85) AND D_LRT_p_lt_0.05",
        "4 PARTIAL SHORTCUT": "A_AUC_ge_0.75 AND B_AUC_drop_gt_0.05_vs_0.955 AND D_LRT_p_lt_0.05",
    }
    for name, ok in rules:
        rows.append({"row_type": "rule", "name": name, "value": logic[name],
                     "result": "TRUE" if ok else "FALSE", "source_csv": "decision.csv",
                     "note": "evaluated in order; first TRUE wins"})
    rows.append({"row_type": "decision", "name": first, "value": "first matching rule", "result": "APPLIES",
                 "source_csv": "decision.csv", "note": ""})
    pd.DataFrame(rows).to_csv(HERE / "decision.csv", index=False)

    pd.set_option("display.width", 250, "display.max_columns", 40)
    for f in ("A_af_only.csv", "B_rare_1e-4.csv", "C1_absent.csv", "C2_rare_1e-5.csv", "D_models.csv",
              "D_cv.csv", "E_calibration_rare.csv", "decision.csv"):
        print(f"\n== {f}")
        print(pd.read_csv(HERE / f).drop(columns=[x for x in ("ci_method", "delong_implementation",
              "stratum_definition", "binning_source", "estimator", "cv", "score_column") if x in
              pd.read_csv(HERE / f).columns]).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
