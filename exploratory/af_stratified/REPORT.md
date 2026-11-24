# Exploratory AF-stratified check of the AlphaMissense CFTR benchmark

Branch `exploratory/af-check`. Exploratory, not for the manuscript. Computational analysis only.
Every number below is read from the CSV named under its table.

> Note on one count. The rare stratum (analysis B) contains 7 non-CF-causing variants (`B_rare_1e-4.csv`, column `n_neg`). That integer equals one of the figures the task listed as retracted. It is a new count from this analysis and is unrelated to the retracted repo figure; it is reported because the decision rule depends on it.

## 1. Reproduction check

| n | n CF-causing | n non-CF-causing | AUC | CI low | CI high | gate |
|---|---|---|---|---|---|---|
| 257 | 224 | 33 | 0.955 | 0.914 | 0.987 | PASS |

- Method: percentile bootstrap, 2000 resamples, numpy default_rng(42), unstratified index resampling, single-class resamples discarded (valid=2000); function imported from scripts/paper/p3a_auc_ci.py.
- Files: results/phase1/benchmark_cohort_dedup.csv; scripts/paper/p3a_auc_ci.py; scripts/phase1_build_cohort.py (Step 4b dedup).
- Dedup: keep-first on `variant` (scripts/phase1_build_cohort.py, Step 4b). File has 257 rows, 257 unique `variant` values, all `included` = True.
- Unrounded values: AUC 0.954951, CI 0.914231 to 0.987217.

Source: `reproduce_check.csv`

## 2. AF field audit

- **Already in repo?** `results/gnomad_cftr_lookup.csv` exists but was not used: it covers a different variant set, has exome, genome and max AF columns with no joint field, and has no generating script (`inputs_manifest.csv`).
- **Source:** gnomAD GraphQL API https://gnomad.broadinstitute.org/api; gene-level query for CFTR [AF FILE: joint.ac, joint.an].
- **Version:** gnomAD dataset gnomad_r4, GRCh38; API exposes no version field; gnomAD browser source labels gnomad_r4 as 'gnomAD v4.1.2' (see gnomad_retrieval_meta.json).
- **Retrieval date:** 2026-11-24T13:06:53.092514+00:00 (UTC clock at the moment the HTTP response was written to disk by 01_af_audit.py (gnomad_retrieval_meta.json gene_query_finished_utc)).
- **Raw file:** `exploratory/af_stratified/gnomad_r4_CFTR_gene_variants_raw.json`, sha256 `b1cdf022a5631f4b1993dabed8557bcc614bafa1bd7d7d66759f2bcf4377a5d3`.
- **Exact field names:** GraphQL `joint.ac` and `joint.an` on `gene.variants(dataset: gnomad_r4)`. The API returns no joint AF field. **AF is computed here as joint.ac / joint.an.** No popmax/grpmax, exome-only or genome-only value is used.
- **Matching:** benchmark `variant` → `am_variant` (data/cftr2_results_annotated.csv) → `protein_variant` in data/cftr_alphamissense.tsv → hg38 CHROM, POS, REF, ALT → gnomAD `variant_id` `7-POS-REF-ALT`, exact allele match.
- **Multi-SNV handling:** 29 protein changes map to more than one SNV (25 to two, 4 to three; 25 CF-causing, 4 non-CF-causing). Rule: SNV in results/phase1/inputs_cadd_raw.json coord (the SNV the paper scored with CADD). AlphaMissense gives all candidate SNVs of one protein change the same score, so the AlphaMissense table alone cannot pick one. No summing, no max. Candidates differ in missingness class for 21 of these and in AF < 1e-4 membership for 3 (2 non-CF-causing). All candidates are listed in `af_multi_snv.csv`; summary in `af_multi_snv_summary.csv`.
- **Cross-check:** per-variant `variant(variantId, dataset: gnomad_r4)` queries for all 257 chosen SNVs agree with the gene-level list on record presence and joint counts for 257; 0 disagree (`af_crosscheck_summary.csv`).
- **Upstream hashes:** 3 of 3 input files used here match the hashes in results/phase1/SOURCE.md (`source_md_crosscheck.csv`).

### Three-way missingness

| Class | n | n CF-causing | n non-CF-causing |
|---|---|---|---|
| (a) no gnomAD record | 82 | 82 | 0 |
| (b) record present, joint AC = 0 (AF = 0) | 11 | 11 | 0 |
| (c) record present, joint AF missing/NA (joint null or AN = 0) | 0 | 0 | 0 |
| record present, joint AF > 0 | 164 | 131 | 33 |
| all benchmark variants | 257 | 224 | 33 |

Category (c) count: 0. Excluded from every AF-based analysis: 0.

Source: `af_missingness.csv`; per-variant values in `af_by_variant.csv`

### Hand-check rows

No category (c) variant exists, so none could be picked.

| Protein change | hg38 chrom:pos:ref:alt | Label | Raw value as returned | Parsed AF (joint.ac/joint.an) | Class |
|---|---|---|---|---|---|
| Ser13Phe (S13F) | chr7:117480132:C:T | CF-causing | `NO RECORD (variant_id absent from gene-level variants list)` | NA (set to 0 in analyses) | a_no_record |
| Gly91Arg (G91R) | chr7:117509140:G:A | CF-causing | `{"joint":{"ac":0,"an":1513700,"homozygote_count":0,"filters":["AC0"]},"exome":{"ac":0,"an":1361460,"af":0,"filters":["AC0"]},"genome":null}` | 0.0 | b_af_zero |
| Val470Met (V470M) | chr7:117559479:G:A | Non CF-causing | `{"joint":{"ac":701593,"an":1597726,"homozygote_count":164304,"filters":[]},"exome":{"ac":616894,"an":1445762,"af":0.42669125347048825,"filters":[]},"genome":{"ac":84699,"an":151964,"af":0.5573622700113184,"filters":[]}}` | 0.4391197239076037 | observed |
| Leu227Arg (L227R) | chr7:117535348:T:G | CF-causing | `{"joint":{"ac":1,"an":1614122,"homozygote_count":0,"filters":[]},"exome":{"ac":1,"an":1461866,"af":6.840572254912557e-07,"filters":["AS_VQSR"]},"genome":null}` | 6.195318569476161e-07 | observed |
| Arg75Gln (R75Q) | chr7:117509093:G:A | Non CF-causing | `{"joint":{"ac":48477,"an":1611610,"homozygote_count":1043,"filters":[]},"exome":{"ac":45647,"an":1459320,"af":0.03127963709124798,"filters":[]},"genome":{"ac":2830,"an":152290,"af":0.01858296670825399,"filters":[]}}` | 0.03007985803016859 | observed |

Source: `af_handcheck.csv`

## 3. Pre-specified analyses

Bootstrap CIs: percentile bootstrap, 2000 resamples, default_rng(42), stratified by label. DeLong: scripts/phase1_utils_delong.py::delong_test (paired, two-sided; Sun & Xu 2014). Comparator columns: `polyphen_score`, `cadd_phred`, `sift_score_inv` (scripts/paper/p3a_auc_ci.py lines 38-43). SIFT inversion: scripts/phase1_build_cohort.py line 136, `round(1.0 - float(m.group(1)), 6)`. Strata with fewer than 10 non-CF-causing variants are labelled not interpretable and show counts only.

### A. AF-only baseline, full set

| Score | n | n CF-causing | n non-CF-causing | AUC (95% CI) | category (c) excluded |
|---|---|---|---|---|---|
| -log10(AF + 1e-6); (a) and (b) set to AF = 0 | 257 | 224 | 33 | 0.984 (0.969–0.994) | 0 |

Source: `A_af_only.csv`

### B. Rare stratum (PRIMARY): AF < 1e-4, including (a) and (b)

| Tool | n | n CF-causing | n non-CF-causing | AUC (95% CI) | n complete-case pair vs AM | DeLong p vs AM |
|---|---|---|---|---|---|---|
| AlphaMissense | 226 | 219 | 7 | not interpretable (< 10 non-CF-causing variants) | – | – |
| PolyPhen-2 | 226 | 219 | 7 | not interpretable (< 10 non-CF-causing variants) | 226 | not interpretable |
| CADD | 226 | 219 | 7 | not interpretable (< 10 non-CF-causing variants) | 226 | not interpretable |
| SIFT | 226 | 219 | 7 | not interpretable (< 10 non-CF-causing variants) | 226 | not interpretable |

Source: `B_rare_1e-4.csv`

### C1. Absent from gnomAD only (category a)

| Tool | n | n CF-causing | n non-CF-causing | AUC (95% CI) | n complete-case pair vs AM | DeLong p vs AM |
|---|---|---|---|---|---|---|
| AlphaMissense | 82 | 82 | 0 | not interpretable (AUC undefined: one class absent) | – | – |
| PolyPhen-2 | 82 | 82 | 0 | not interpretable (AUC undefined: one class absent) | 82 | not interpretable |
| CADD | 82 | 82 | 0 | not interpretable (AUC undefined: one class absent) | 82 | not interpretable |
| SIFT | 82 | 82 | 0 | not interpretable (AUC undefined: one class absent) | 82 | not interpretable |

Source: `C1_absent.csv`

### C2. AF < 1e-5, including (a) and (b)

| Tool | n | n CF-causing | n non-CF-causing | AUC (95% CI) | n complete-case pair vs AM | DeLong p vs AM |
|---|---|---|---|---|---|---|
| AlphaMissense | 197 | 197 | 0 | not interpretable (AUC undefined: one class absent) | – | – |
| PolyPhen-2 | 197 | 197 | 0 | not interpretable (AUC undefined: one class absent) | 197 | not interpretable |
| CADD | 197 | 197 | 0 | not interpretable (AUC undefined: one class absent) | 197 | not interpretable |
| SIFT | 197 | 197 | 0 | not interpretable (AUC undefined: one class absent) | 197 | not interpretable |

Source: `C2_rare_1e-5.csv`

### D. Does AlphaMissense add beyond AF? Full set

| Model | Term | Coefficient | SE | Wald p | n | n CF-causing | n non-CF-causing |
|---|---|---|---|---|---|---|---|
| M0: label ~ logAF | const | -13.398 | 2.459 | 5.1e-08 | 257 | 224 | 33 |
| M0: label ~ logAF | logAF | -3.351 | 0.575 | 5.6e-09 | 257 | 224 | 33 |
| M1: label ~ logAF + AM_score | const | -18.720 | 4.733 | 7.7e-05 | 257 | 224 | 33 |
| M1: label ~ logAF + AM_score | logAF | -3.385 | 0.877 | 0.00011 | 257 | 224 | 33 |
| M1: label ~ logAF + AM_score | am_pathogenicity | 8.200 | 2.351 | 0.00049 | 257 | 224 | 33 |

LRT M1 vs M0: chi-square = 25.52, df = 1, p = 4.4e-07. Estimator: statsmodels Logit, unpenalised MLE; logAF = log10(AF + 1e-6). Both models converged. Category (c) excluded: 0.

Source: `D_models.csv`

| Model | n | n CF-causing | n non-CF-causing | Pooled out-of-fold AUC (95% CI) |
|---|---|---|---|---|
| M0: label ~ logAF | 257 | 224 | 33 | 0.981 (0.964–0.993) |
| M1: label ~ logAF + AM_score | 257 | 224 | 33 | 0.946 (0.869–0.998) |

Paired DeLong on pooled out-of-fold predictions, M1 vs M0: z = -1.07, p = 0.28. CV: StratifiedKFold(n_splits=5, shuffle=True, random_state=42); sklearn LogisticRegression(penalty=None). Non-CF-causing variants per test fold: 7, 7, 6, 6, 7. CI: percentile bootstrap, 2000 resamples, default_rng(42), stratified by label (resampling pooled OOF predictions; models not refit).

Source: `D_cv.csv`

### E. Calibration in the rare stratum (AF < 1e-4)

**not interpretable (< 10 non-CF-causing variants).** Binning: scripts/paper/p3b_calibration.py lines 41-43; Brier lines 63-66.

| Bin | Range | n | n CF-causing | n non-CF-causing | Mean predicted | Observed fraction CF-causing | Gap (obs − pred) |
|---|---|---|---|---|---|---|---|
| 1 | 0.0–0.1 | 1 | 1 | 0 | 0.0772 | 1.0 | 0.9228 |
| 2 | 0.1–0.2 | 1 | 0 | 1 | 0.1493 | 0.0 | -0.1493 |
| 3 | 0.2–0.3 | 0 | 0 | 0 |  |  |  |
| 4 | 0.3–0.4 | 6 | 3 | 3 | 0.358267 | 0.5 | 0.141733 |
| 5 | 0.4–0.5 | 5 | 5 | 0 | 0.4649 | 1.0 | 0.5351 |
| 6 | 0.5–0.6 | 10 | 9 | 1 | 0.56295 | 0.9 | 0.33705 |
| 7 | 0.6–0.7 | 11 | 10 | 1 | 0.645055 | 0.909091 | 0.264036 |
| 8 | 0.7–0.8 | 24 | 24 | 0 | 0.768858 | 1.0 | 0.231142 |
| 9 | 0.8–0.9 | 35 | 34 | 1 | 0.858791 | 0.971429 | 0.112637 |
| 10 | 0.9–1.0 | 133 | 133 | 0 | 0.960921 | 1.0 | 0.039079 |

| Quantity | n | n CF-causing | n non-CF-causing | Value |
|---|---|---|---|---|
| brier_score | 226 | 219 | 7 | 0.047049 |
| brier_score_base_rate_model | 226 | 219 | 7 | 0.030014 |

Source: `E_calibration_rare.csv`

## 4. Decision rule

**1 UNDERPOWERED**: the rare stratum (B) has 7 non-CF-causing variants, fewer than 10 (`decision.csv`).

| Row | Name | Value | Result | Source CSV |
|---|---|---|---|---|
| condition | B_n_neg_lt_10 | 7 | TRUE | B_rare_1e-4.csv |
| condition | D_LRT_p_ge_0.05 | 4.3879015434486105e-07 | FALSE | D_models.csv |
| condition | B_AM_CI_includes_0.5 | 0.827756-0.988911 | FALSE | B_rare_1e-4.csv |
| condition | B_AM_CI_includes_0.955 | 0.827756-0.988911 | TRUE | B_rare_1e-4.csv |
| condition | B_AM_CI_lower_ge_0.85 | 0.827756 | FALSE | B_rare_1e-4.csv |
| condition | D_LRT_p_lt_0.05 | 4.3879015434486105e-07 | TRUE | D_models.csv |
| condition | A_AUC_ge_0.75 | 0.984037 | TRUE | A_af_only.csv |
| condition | B_AUC_drop_gt_0.05_vs_0.955 | 0.029363999999999946 | FALSE | B_rare_1e-4.csv |
| rule | 1 UNDERPOWERED | B_n_neg_lt_10 | TRUE | decision.csv |
| rule | 2 SHORTCUT | D_LRT_p_ge_0.05 OR B_AM_CI_includes_0.5 | FALSE | decision.csv |
| rule | 3 HOLDS | (B_AM_CI_includes_0.955 OR B_AM_CI_lower_ge_0.85) AND D_LRT_p_lt_0.05 | TRUE | decision.csv |
| rule | 4 PARTIAL SHORTCUT | A_AUC_ge_0.75 AND B_AUC_drop_gt_0.05_vs_0.955 AND D_LRT_p_lt_0.05 | FALSE | decision.csv |
| decision | 1 UNDERPOWERED | first matching rule | APPLIES | decision.csv |

Rules are evaluated in order and the first TRUE wins. Conditions that use the B estimate are shown for completeness and are computed on a stratum labelled not interpretable.

Source: `decision.csv`

## 5. Interview paragraph

On 257 CFTR2 missense variants (224 CF-causing, 33 non-CF-causing), AlphaMissense AUC is 0.955 (95% CI 0.914–0.987). gnomAD v4 allele frequency alone gives 0.984 (0.969–0.994), and all 33 non-CF-causing variants are in gnomAD. Only 7 have frequency below 1e-4, so CFTR2 cannot test AlphaMissense on rare variants. Adding AlphaMissense to frequency improved in-sample fit (LRT p = 4.4e-07) but did not raise cross-validated AUC (0.946 with, 0.981 without; DeLong p = 0.28).

(71 words. Sources: `reproduce_check.csv`, `A_af_only.csv`, `af_missingness.csv`, `B_rare_1e-4.csv`, `D_models.csv`, `D_cv.csv`.)

## 6. Limitations

- **Few non-CF-causing variants.** The benchmark has 33. Remaining per stratum: B 7, C1 0, C2 0 (`B_rare_1e-4.csv`, `C1_absent.csv`, `C2_rare_1e-5.csv`). All 33 have a gnomAD record with AF > 0 (`af_missingness.csv`). Each CV test fold holds 7, 7, 6, 6, 7 of them (`D_cv.csv`).
- **AF and the label are not independent.** In the CFTR2 criteria paper (Sosnay et al. 2013, Nat Genet 45:1160–1167, doi:10.1038/ng.2745), variants not meeting clinical or functional criteria were classified as non-CF-causing when observed on the non-transmitted CFTR allele in at least two fertile fathers of CF patients (penetrance study of 2,188 fathers), and the authors checked that these variants occurred at general-population (1000 Genomes) frequency in the fathers and at least 10-fold lower frequency in CF patients; a variant must therefore be frequent enough to be seen in such a sample to receive the label, so the AF-only AUC in A partly measures how the labels were made. This is circular for AF in the same way that training-label overlap would be for a predictor.
- **AlphaMissense and allele frequency.** AlphaMissense was trained with population-frequency weak labels, so its score may encode allele frequency; analysis D cannot fully separate the two.
- **CFTR2 ascertainment bias.** CFTR2 variants come from patient registries. CF-causing variants are those seen in people with CF; non-CF-causing variants are those common enough to be assessed. Neither class is a random sample of CFTR missense variants.
- **Possible overlap with ClinVar.** AlphaMissense class thresholds were set on ClinVar, and CFTR2 classifications are submitted to ClinVar. AUC does not depend on the thresholds, but the benchmark is not shown to be independent of data used in AlphaMissense's calibration. Overlap was not measured here.
- **Protein-to-genomic mapping.** The benchmark is protein-level. 29 protein changes have more than one candidate SNV and the chosen SNV follows the coordinate the paper's CADD query used, which came from the first ClinVar VCF line with a matching protein name. It was not checked against the CFTR2 cDNA name. A different choice changes AF < 1e-4 membership for 3 protein changes, 2 of them non-CF-causing (`af_multi_snv_summary.csv`). Multi-nucleotide changes encoding the same amino acid are not covered.
- **gnomAD version.** The spec named v4.1. The API dataset `gnomad_r4` has no version field; the gnomAD browser source labels it v4.1.2 (`inputs_manifest.csv`). The response was not compared with the v4.1 joint sites VCF.
- **gnomAD ancestry composition.** gnomAD v4 is predominantly European-ancestry. CFTR variant frequencies differ by ancestry, so a joint AF threshold is not equally strict across populations. No ancestry-specific analysis was run.
- **gnomAD is not disease-free for CF.** CF is recessive, so carriers of CF-causing variants are present in gnomAD; AF > 0 does not indicate benignity. `joint.filters` flags were recorded and not used to drop records.
- **Analysis D.** The LRT is in-sample. The cross-validated AUC of M1 is lower than that of M0, the two bootstrap CIs overlap, and the paired DeLong p is in `D_cv.csv`; the in-sample and out-of-fold results point in different directions. Unpenalised fits with this few non-CF-causing variants can be unstable. The bootstrap CIs in `D_cv.csv` resample pooled out-of-fold predictions and do not refit the models. DeLong on pooled out-of-fold predictions treats them as one fixed score.
- **Ties.** (a) and (b) variants all share AF = 0 and tie in the AF-only score (`af_missingness.csv`).
- **Two bootstrap schemes.** Section 1 uses the paper's unstratified bootstrap to reproduce its CI. Sections A–E use label-stratified resampling as pre-specified. The intervals are not directly comparable.
- **Computational analysis only.** No wet-lab validation. One gene. Exploratory; not corrected for multiple comparisons.

## 7. Appendix

### Files created (all in `exploratory/af_stratified/`)

- `00_reproduce.py`
- `01_af_audit.py`
- `02_analyses.py`
- `03_manifest.py`
- `04_report.py`
- `A_af_only.csv`
- `B_rare_1e-4.csv`
- `C1_absent.csv`
- `C2_rare_1e-5.csv`
- `D_cv.csv`
- `D_models.csv`
- `E_calibration_rare.csv`
- `REPORT.md`
- `af_by_variant.csv`
- `af_crosscheck_summary.csv`
- `af_handcheck.csv`
- `af_missingness.csv`
- `af_multi_snv.csv`
- `af_multi_snv_summary.csv`
- `decision.csv`
- `git_diff_stat_main.txt`
- `gnomad_r4_CFTR_gene_variants_raw.json`
- `gnomad_r4_per_variant_crosscheck_raw.json`
- `gnomad_retrieval_meta.json`
- `inputs_manifest.csv`
- `reproduce_check.csv`
- `source_md_crosscheck.csv`

### `git diff --stat main`

Run with the folder staged (`git diff --stat --cached main`) immediately before the commit, so that this file could contain it; saved in `git_diff_stat_main.txt`.

```
 exploratory/af_stratified/00_reproduce.py          |   97 +
 exploratory/af_stratified/01_af_audit.py           |  361 ++
 exploratory/af_stratified/02_analyses.py           |  315 ++
 exploratory/af_stratified/03_manifest.py           |  163 +
 exploratory/af_stratified/04_report.py             |  324 ++
 exploratory/af_stratified/A_af_only.csv            |    2 +
 exploratory/af_stratified/B_rare_1e-4.csv          |    5 +
 exploratory/af_stratified/C1_absent.csv            |    5 +
 exploratory/af_stratified/C2_rare_1e-5.csv         |    5 +
 exploratory/af_stratified/D_cv.csv                 |    3 +
 exploratory/af_stratified/D_models.csv             |    7 +
 exploratory/af_stratified/E_calibration_rare.csv   |   13 +
 exploratory/af_stratified/REPORT.md                |  264 ++
 exploratory/af_stratified/af_by_variant.csv        |  258 ++
 .../af_stratified/af_crosscheck_summary.csv        |    2 +
 exploratory/af_stratified/af_handcheck.csv         |    6 +
 exploratory/af_stratified/af_missingness.csv       |    6 +
 exploratory/af_stratified/af_multi_snv.csv         |   63 +
 exploratory/af_stratified/af_multi_snv_summary.csv |    2 +
 exploratory/af_stratified/decision.csv             |   14 +
 exploratory/af_stratified/git_diff_stat_main.txt   |   28 +
 .../gnomad_r4_CFTR_gene_variants_raw.json          |    1 +
 .../gnomad_r4_per_variant_crosscheck_raw.json      | 4055 ++++++++++++++++++++
 .../af_stratified/gnomad_retrieval_meta.json       |   13 +
 exploratory/af_stratified/inputs_manifest.csv      |   31 +
 exploratory/af_stratified/reproduce_check.csv      |    2 +
 exploratory/af_stratified/source_md_crosscheck.csv |    6 +
 27 files changed, 6051 insertions(+)
```
