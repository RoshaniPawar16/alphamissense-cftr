#!/usr/bin/env python3
"""Assemble REPORT.md. Every number is read from a CSV in this folder at run time.

Reads : reproduce_check.csv, af_missingness.csv, af_handcheck.csv, af_multi_snv_summary.csv,
        af_crosscheck_summary.csv, inputs_manifest.csv, source_md_crosscheck.csv,
        A_af_only.csv, B_rare_1e-4.csv, C1_absent.csv, C2_rare_1e-5.csv, D_models.csv,
        D_cv.csv, E_calibration_rare.csv, decision.csv, git_diff_stat_main.txt
Writes: REPORT.md
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True

import pandas as pd

HERE = Path(__file__).resolve().parent


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(HERE / name, keep_default_na=False)


def f3(x: object) -> str:
    return "" if x == "" else f"{float(x):.3f}"


def sci(x: object) -> str:
    return "" if x == "" else f"{float(x):.2g}"


def md(rows: list[list[object]], header: list[str]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |")
    return "\n".join(out)


def stratum_md(df: pd.DataFrame) -> str:
    rows = []
    for r in df.to_dict("records"):
        interp = str(r["interpretable"]) == "True"
        if interp:
            auc = f"{f3(r['auc'])} ({f3(r['ci_low'])}–{f3(r['ci_high'])})"
            p = sci(r["delong_p_vs_AM"]) if r["tool"] != "AlphaMissense" else "–"
        else:
            auc = r["interpretation"]
            p = "not interpretable" if r["tool"] != "AlphaMissense" else "–"
        rows.append([r["tool"], r["n"], r["n_pos"], r["n_neg"], auc,
                     r["n_complete_case_pair_vs_AM"] or "–", p])
    return md(rows, ["Tool", "n", "n CF-causing", "n non-CF-causing", "AUC (95% CI)",
                     "n complete-case pair vs AM", "DeLong p vs AM"])


def main() -> int:
    rep = rd("reproduce_check.csv").iloc[0]
    miss = rd("af_missingness.csv")
    hand = rd("af_handcheck.csv")
    ms = rd("af_multi_snv_summary.csv").iloc[0]
    xc = rd("af_crosscheck_summary.csv").iloc[0]
    man = rd("inputs_manifest.csv")
    smd = rd("source_md_crosscheck.csv")
    A = rd("A_af_only.csv").iloc[0]
    B, C1, C2 = rd("B_rare_1e-4.csv"), rd("C1_absent.csv"), rd("C2_rare_1e-5.csv")
    D, CV, E, dec = rd("D_models.csv"), rd("D_cv.csv"), rd("E_calibration_rare.csv"), rd("decision.csv")
    stat_path = HERE / "git_diff_stat_main.txt"
    diffstat = stat_path.read_text().rstrip() if stat_path.exists() else "(not yet generated)"

    afrow = man[man["file_path"].str.endswith("gnomad_r4_CFTR_gene_variants_raw.json")].iloc[0]
    mclass = {r["missingness_class"]: r for r in miss.to_dict("records")}
    bam = B[B["tool"] == "AlphaMissense"].iloc[0]
    lrt = D[D["model"] == "LRT M1 vs M0"].iloc[0]
    cv0, cv1 = CV.iloc[0], CV.iloc[1]
    decision = dec[dec["row_type"] == "decision"].iloc[0]["name"]
    n_c = mclass["c_af_missing"]["n"]
    used = smd[smd["used_by_this_analysis"].astype(str) == "True"]

    L: list[str] = []
    w = L.append
    w("# Exploratory AF-stratified check of the AlphaMissense CFTR benchmark")
    w("")
    w("Branch `exploratory/af-check`. Exploratory, not for the manuscript. Computational analysis only.")
    w("Every number below is read from the CSV named under its table.")
    w("")
    w(f"> Note on one count. The rare stratum (analysis B) contains {bam['n_neg']} non-CF-causing variants "
      "(`B_rare_1e-4.csv`, column `n_neg`). That integer equals one of the figures the task listed as "
      "retracted. It is a new count from this analysis and is unrelated to the retracted repo figure; it is "
      "reported because the decision rule depends on it.")
    w("")

    # 1 ------------------------------------------------------------------
    w("## 1. Reproduction check")
    w("")
    w(md([[rep["n"], rep["n_pos"], rep["n_neg"], rep["auc_3dp"], rep["ci_low_3dp"], rep["ci_high_3dp"], rep["gate"]]],
         ["n", "n CF-causing", "n non-CF-causing", "AUC", "CI low", "CI high", "gate"]))
    w("")
    w(f"- Method: {rep['method']}.")
    w(f"- Files: {rep['source_files']}.")
    w(f"- Dedup: keep-first on `variant` (scripts/phase1_build_cohort.py, Step 4b). File has {rep['n_rows_in_file']} rows, "
      f"{rep['n_unique_variant']} unique `variant` values, all `included` = {rep['all_included_true']}.")
    w("- Unrounded values: AUC " + str(rep["auc"]) + ", CI " + str(rep["ci_low"]) + " to " + str(rep["ci_high"]) + ".")
    w("")
    w("Source: `reproduce_check.csv`")
    w("")

    # 2 ------------------------------------------------------------------
    w("## 2. AF field audit")
    w("")
    w("- **Already in repo?** `results/gnomad_cftr_lookup.csv` exists but was not used: it covers a different "
      "variant set, has exome, genome and max AF columns with no joint field, and has no generating script "
      "(`inputs_manifest.csv`).")
    w(f"- **Source:** {afrow['source']}.")
    w(f"- **Version:** {afrow['version']}.")
    w(f"- **Retrieval date:** {afrow['retrieval_date']} ({afrow['how_date_was_determined']}).")
    w(f"- **Raw file:** `{afrow['file_path']}`, sha256 `{afrow['sha256']}`.")
    w("- **Exact field names:** GraphQL `joint.ac` and `joint.an` on `gene.variants(dataset: gnomad_r4)`. "
      "The API returns no joint AF field. **AF is computed here as joint.ac / joint.an.** "
      "No popmax/grpmax, exome-only or genome-only value is used.")
    w("- **Matching:** benchmark `variant` → `am_variant` (data/cftr2_results_annotated.csv) → "
      "`protein_variant` in data/cftr_alphamissense.tsv → hg38 CHROM, POS, REF, ALT → gnomAD `variant_id` "
      "`7-POS-REF-ALT`, exact allele match.")
    w(f"- **Multi-SNV handling:** {ms['n_protein_changes_with_gt1_snv']} protein changes map to more than one SNV "
      f"({ms['n_with_2_snvs']} to two, {ms['n_with_3_snvs']} to three; {ms['n_cf_causing']} CF-causing, "
      f"{ms['n_non_cf_causing']} non-CF-causing). Rule: {ms['rule']}. AlphaMissense gives all candidate SNVs of one "
      "protein change the same score, so the AlphaMissense table alone cannot pick one. No summing, no max. "
      f"Candidates differ in missingness class for {ms['n_candidates_differ_in_missingness_class']} of these and in "
      f"AF < 1e-4 membership for {ms['n_candidates_differ_in_AF_lt_1e-4_membership']} "
      f"({ms['n_non_cf_causing_candidates_differ_in_AF_lt_1e-4_membership']} non-CF-causing). "
      "All candidates are listed in `af_multi_snv.csv`; summary in `af_multi_snv_summary.csv`.")
    w(f"- **Cross-check:** per-variant `variant(variantId, dataset: gnomad_r4)` queries for all {xc['n_variants']} chosen "
      f"SNVs agree with the gene-level list on record presence and joint counts for {xc['n_crosscheck_agrees']}; "
      f"{xc['n_crosscheck_disagrees']} disagree (`af_crosscheck_summary.csv`).")
    w(f"- **Upstream hashes:** {int((used['match'].astype(str) == 'True').sum())} of {len(used)} input files used here "
      "match the hashes in results/phase1/SOURCE.md (`source_md_crosscheck.csv`).")
    w("")
    w("### Three-way missingness")
    w("")
    w(md([[r["description"], r["n"], r["n_cf_causing"], r["n_non_cf_causing"]] for r in miss.to_dict("records")],
         ["Class", "n", "n CF-causing", "n non-CF-causing"]))
    w("")
    w(f"Category (c) count: {n_c}. Excluded from every AF-based analysis: {n_c}.")
    w("")
    w("Source: `af_missingness.csv`; per-variant values in `af_by_variant.csv`")
    w("")
    w("### Hand-check rows")
    w("")
    if n_c == 0:
        w("No category (c) variant exists, so none could be picked.")
        w("")
    w(md([[r["protein_change"], r["hg38_chrom_pos_ref_alt"], r["label"], f"`{r['raw_field_values_as_returned']}`",
           r["parsed_af_joint_ac_over_an"] if r["parsed_af_joint_ac_over_an"] != "" else "NA (set to 0 in analyses)",
           r["missingness_class"]] for r in hand.to_dict("records")],
         ["Protein change", "hg38 chrom:pos:ref:alt", "Label", "Raw value as returned", "Parsed AF (joint.ac/joint.an)", "Class"]))
    w("")
    w("Source: `af_handcheck.csv`")
    w("")

    # 3 ------------------------------------------------------------------
    w("## 3. Pre-specified analyses")
    w("")
    w(f"Bootstrap CIs: {B.iloc[0]['ci_method']}. DeLong: {B.iloc[0]['delong_implementation']}. "
      "Comparator columns: `polyphen_score`, `cadd_phred`, `sift_score_inv` (scripts/paper/p3a_auc_ci.py lines 38-43). "
      "SIFT inversion: scripts/phase1_build_cohort.py line 136, `round(1.0 - float(m.group(1)), 6)`. "
      "Strata with fewer than 10 non-CF-causing variants are labelled not interpretable and show counts only.")
    w("")
    w("### A. AF-only baseline, full set")
    w("")
    w(md([[A["score"], A["n"], A["n_pos"], A["n_neg"], f"{f3(A['auc'])} ({f3(A['ci_low'])}–{f3(A['ci_high'])})",
           A["n_category_c_excluded"]]],
         ["Score", "n", "n CF-causing", "n non-CF-causing", "AUC (95% CI)", "category (c) excluded"]))
    w("")
    w("Source: `A_af_only.csv`")
    w("")
    for title, df, src in (
        ("### B. Rare stratum (PRIMARY): AF < 1e-4, including (a) and (b)", B, "B_rare_1e-4.csv"),
        ("### C1. Absent from gnomAD only (category a)", C1, "C1_absent.csv"),
        ("### C2. AF < 1e-5, including (a) and (b)", C2, "C2_rare_1e-5.csv"),
    ):
        w(title)
        w("")
        w(stratum_md(df))
        w("")
        w(f"Source: `{src}`")
        w("")
    w("### D. Does AlphaMissense add beyond AF? Full set")
    w("")
    w(md([[r["model"], r["term"], f"{float(r['coef']):.3f}", f"{float(r['se']):.3f}", sci(r["p_wald"]),
           r["n"], r["n_pos"], r["n_neg"]] for r in D[D["coef"] != ""].to_dict("records")],
         ["Model", "Term", "Coefficient", "SE", "Wald p", "n", "n CF-causing", "n non-CF-causing"]))
    w("")
    w(f"LRT M1 vs M0: chi-square = {float(lrt['lrt_chi2']):.2f}, df = {lrt['lrt_df']}, p = {sci(lrt['lrt_p'])}. "
      f"Estimator: {D.iloc[0]['estimator']}. Both models converged. Category (c) excluded: {lrt['n_category_c_excluded']}.")
    w("")
    w("Source: `D_models.csv`")
    w("")
    w(md([[r["model"], r["n"], r["n_pos"], r["n_neg"], f"{f3(r['auc'])} ({f3(r['ci_low'])}–{f3(r['ci_high'])})"]
          for r in CV.to_dict("records")],
         ["Model", "n", "n CF-causing", "n non-CF-causing", "Pooled out-of-fold AUC (95% CI)"]))
    w("")
    w(f"Paired DeLong on pooled out-of-fold predictions, M1 vs M0: z = {float(cv0['delong_z_M1_minus_M0']):.2f}, "
      f"p = {sci(cv0['delong_p_M1_vs_M0'])}. CV: {cv0['cv']}. Non-CF-causing variants per test fold: "
      f"{cv0['non_cf_per_test_fold'].replace('|', ', ')}. CI: {cv0['ci_method']}.")
    w("")
    w("Source: `D_cv.csv`")
    w("")
    w("### E. Calibration in the rare stratum (AF < 1e-4)")
    w("")
    w(f"**{E.iloc[0]['interpretation']}.** Binning: {E.iloc[0]['binning_source']}.")
    w("")
    bins = E[~E["bin"].astype(str).str.startswith("brier")]
    w(md([[r["bin"], f"{r['bin_lo']}–{r['bin_hi']}", r["n"], r["n_pos"], r["n_neg"], r["mean_predicted"],
           r["observed_fraction_positive"], r["calibration_gap_obs_minus_pred"]] for r in bins.to_dict("records")],
         ["Bin", "Range", "n", "n CF-causing", "n non-CF-causing", "Mean predicted", "Observed fraction CF-causing", "Gap (obs − pred)"]))
    w("")
    br = {r["bin"]: r for r in E.to_dict("records")}
    w(md([[k, br[k]["n"], br[k]["n_pos"], br[k]["n_neg"], br[k]["value"]] for k in ("brier_score", "brier_score_base_rate_model")],
         ["Quantity", "n", "n CF-causing", "n non-CF-causing", "Value"]))
    w("")
    w("Source: `E_calibration_rare.csv`")
    w("")

    # 4 ------------------------------------------------------------------
    w("## 4. Decision rule")
    w("")
    w(f"**{decision}**: the rare stratum (B) has {bam['n_neg']} non-CF-causing variants, fewer than 10 (`decision.csv`).")
    w("")
    w(md([[r["row_type"], r["name"], r["value"], r["result"], r["source_csv"]] for r in dec.to_dict("records")],
         ["Row", "Name", "Value", "Result", "Source CSV"]))
    w("")
    w("Rules are evaluated in order and the first TRUE wins. Conditions that use the B estimate are shown for "
      "completeness and are computed on a stratum labelled not interpretable.")
    w("")
    w("Source: `decision.csv`")
    w("")

    # 5 ------------------------------------------------------------------
    w("## 5. Interview paragraph")
    w("")
    para = (
        f"On {rep['n']} CFTR2 missense variants ({rep['n_pos']} CF-causing, {rep['n_neg']} non-CF-causing), AlphaMissense AUC "
        f"reproduces at {rep['auc_3dp']} (95% CI {rep['ci_low_3dp']}–{rep['ci_high_3dp']}). gnomAD v4 joint allele frequency alone "
        f"gives AUC {f3(A['auc'])} ({f3(A['ci_low'])}–{f3(A['ci_high'])}). Only {bam['n_neg']} non-CF-causing variants have "
        f"AF below 1e-4, so the rare-variant test is underpowered by my pre-specified rule. Adding AlphaMissense to allele "
        f"frequency: LRT p = {sci(lrt['lrt_p'])}; cross-validated AUC {f3(cv0['auc'])} without, {f3(cv1['auc'])} with "
        f"(DeLong p = {sci(cv0['delong_p_M1_vs_M0'])})."
    )
    n_words = len(para.split())
    assert n_words <= 80, n_words
    w(para)
    w("")
    w(f"({n_words} words. Sources: `reproduce_check.csv`, `A_af_only.csv`, `B_rare_1e-4.csv`, `D_models.csv`, `D_cv.csv`.)")
    w("")

    # 6 ------------------------------------------------------------------
    w("## 6. Limitations")
    w("")
    w(f"- **Few non-CF-causing variants.** The benchmark has {rep['n_neg']}. Remaining per stratum: B {bam['n_neg']}, "
      f"C1 {C1.iloc[0]['n_neg']}, C2 {C2.iloc[0]['n_neg']} (`B_rare_1e-4.csv`, `C1_absent.csv`, `C2_rare_1e-5.csv`). "
      f"All {mclass['observed']['n_non_cf_causing']} have a gnomAD record with AF > 0 (`af_missingness.csv`). "
      f"Each CV test fold holds {cv0['non_cf_per_test_fold'].replace('|', ', ')} of them (`D_cv.csv`).")
    w("- **AF and the label are not independent.** CFTR2 uses population frequency as evidence when it assigns "
      "non-CF-causing status, so the AF-only AUC in A partly measures how the labels were made. This is circular "
      "for AF in the same way that training-label overlap would be for a predictor.")
    w("- **CFTR2 ascertainment bias.** CFTR2 variants come from patient registries. CF-causing variants are those "
      "seen in people with CF; non-CF-causing variants are those common enough to be assessed. Neither class is a "
      "random sample of CFTR missense variants.")
    w("- **Possible overlap with ClinVar.** AlphaMissense class thresholds were set on ClinVar, and CFTR2 "
      "classifications are submitted to ClinVar. AUC does not depend on the thresholds, but the benchmark is not "
      "shown to be independent of data used in AlphaMissense's calibration. Overlap was not measured here.")
    w(f"- **Protein-to-genomic mapping.** The benchmark is protein-level. {ms['n_protein_changes_with_gt1_snv']} protein "
      "changes have more than one candidate SNV and the chosen SNV follows the coordinate the paper's CADD query "
      "used, which came from the first ClinVar VCF line with a matching protein name. It was not checked against "
      f"the CFTR2 cDNA name. A different choice changes AF < 1e-4 membership for "
      f"{ms['n_candidates_differ_in_AF_lt_1e-4_membership']} protein changes, "
      f"{ms['n_non_cf_causing_candidates_differ_in_AF_lt_1e-4_membership']} of them non-CF-causing "
      "(`af_multi_snv_summary.csv`). Multi-nucleotide changes encoding the same amino acid are not covered.")
    w("- **gnomAD version.** The spec named v4.1. The API dataset `gnomad_r4` has no version field; the gnomAD "
      "browser source labels it v4.1.2 (`inputs_manifest.csv`). The response was not compared with the v4.1 "
      "joint sites VCF.")
    w("- **gnomAD ancestry composition.** gnomAD v4 is predominantly European-ancestry. CFTR variant frequencies "
      "differ by ancestry, so a joint AF threshold is not equally strict across populations. No ancestry-specific "
      "analysis was run.")
    w("- **gnomAD is not disease-free for CF.** CF is recessive, so carriers of CF-causing variants are present in "
      "gnomAD; AF > 0 does not indicate benignity. `joint.filters` flags were recorded and not used to drop records.")
    w("- **Analysis D.** The LRT is in-sample. The cross-validated AUC of M1 is lower than that of M0, the two "
      "bootstrap CIs overlap, and the paired DeLong p is in `D_cv.csv`; the in-sample and out-of-fold results "
      "point in different directions. Unpenalised fits with this few non-CF-causing variants can be unstable. "
      "The bootstrap CIs in `D_cv.csv` resample pooled out-of-fold predictions and do not refit the models. "
      "DeLong on pooled out-of-fold predictions treats them as one fixed score.")
    w("- **Ties.** (a) and (b) variants all share AF = 0 and tie in the AF-only score (`af_missingness.csv`).")
    w("- **Two bootstrap schemes.** Section 1 uses the paper's unstratified bootstrap to reproduce its CI. "
      "Sections A–E use label-stratified resampling as pre-specified. The intervals are not directly comparable.")
    w("- **Computational analysis only.** No wet-lab validation. One gene. Exploratory; not corrected for multiple "
      "comparisons.")
    w("")

    # 7 ------------------------------------------------------------------
    w("## 7. Appendix")
    w("")
    w("### Files created (all in `exploratory/af_stratified/`)")
    w("")
    files = sorted(p.name for p in HERE.iterdir() if p.is_file() and p.name != ".DS_Store") + (
        [] if (HERE / "REPORT.md").exists() else ["REPORT.md"])
    for f in sorted(set(files)):
        w(f"- `{f}`")
    w("")
    w("### `git diff --stat main`")
    w("")
    w("Run with the folder staged (`git diff --stat --cached main`) immediately before the commit, so that this "
      "file could contain it; saved in `git_diff_stat_main.txt`.")
    w("")
    w("```")
    w(diffstat)
    w("```")
    w("")
    (HERE / "REPORT.md").write_text("\n".join(L))
    print(f"wrote REPORT.md ({n_words}-word interview paragraph)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
