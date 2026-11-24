#!/usr/bin/env python3
"""Step 1 gate: gnomAD v4 joint allele-frequency audit for the 257 benchmark variants.

Mapping (protein change -> hg38 SNV), same chain the paper used for its scores:
  1. results/phase1/benchmark_cohort_dedup.csv `variant` (three-letter, e.g. Ser13Phe)
  2. data/cftr2_results_annotated.csv `variant` -> `am_variant` (single-letter, e.g. S13F);
     this is the join that attached AlphaMissense scores to CFTR2 names.
  3. data/cftr_alphamissense.tsv `protein_variant` == am_variant -> CHROM, POS, REF, ALT
     (hg38). One protein change can be encoded by more than one SNV; AlphaMissense gives
     every such SNV the same score.
  4. Multi-SNV rule: take the SNV the paper scored, i.e. the hg38 coordinate stored in
     results/phase1/inputs_cadd_raw.json[`variant`]['coord'] (the coordinate the paper's
     CADD query used, from scripts/phase1_fetch_cadd.py). It must be one of the
     AlphaMissense-table SNVs for that protein change; otherwise the script aborts.
     No summing, no max. All candidates are listed in af_multi_snv.csv.

AF source: gnomAD GraphQL API, https://gnomad.broadinstitute.org/api, dataset gnomad_r4,
one gene-level query for CFTR (GRCh38). The API returns joint { ac an } and no joint AF
field, so AF is computed here as joint.ac / joint.an. exome/genome blocks are stored in
the raw column for hand-checking only and are never used as AF.
A second, per-variant query (variant(variantId:..., dataset: gnomad_r4)) is run for all
257 chosen SNVs as a cross-check of record presence and joint counts.

Missingness classes:
  a_no_record        variant_id absent from the gene-level list
  b_af_zero          record present, joint.an > 0, joint.ac == 0
  c_af_missing       record present, joint block null, or joint.ac/joint.an null, or an == 0
  observed           record present, joint.ac > 0, joint.an > 0

The SpliceAI column is not read: every read uses an explicit column list.

Writes (all in this folder):
  gnomad_r4_CFTR_gene_variants_raw.json, gnomad_r4_per_variant_crosscheck_raw.json,
  gnomad_retrieval_meta.json, af_by_variant.csv, af_multi_snv.csv, af_missingness.csv,
  af_handcheck.csv, af_crosscheck_summary.csv
Usage: python 01_af_audit.py            (reuses raw files if present)
       python 01_af_audit.py --refetch  (queries gnomAD again)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np
import pandas as pd
import requests

random.seed(42)
np.random.seed(42)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COHORT = ROOT / "results" / "phase1" / "benchmark_cohort_dedup.csv"
ANNOT = ROOT / "data" / "cftr2_results_annotated.csv"
AM_TSV = ROOT / "data" / "cftr_alphamissense.tsv"
CADD_RAW = ROOT / "results" / "phase1" / "inputs_cadd_raw.json"

RAW_GENE = HERE / "gnomad_r4_CFTR_gene_variants_raw.json"
RAW_PER = HERE / "gnomad_r4_per_variant_crosscheck_raw.json"
META = HERE / "gnomad_retrieval_meta.json"

API = "https://gnomad.broadinstitute.org/api"
HEADERS = {"Content-Type": "application/json", "User-Agent": "python-requests"}
GENE_QUERY = (
    '{gene(gene_symbol:"CFTR",reference_genome:GRCh38){gene_id symbol chrom start stop '
    "variants(dataset:gnomad_r4){variant_id joint{ac an homozygote_count filters} "
    "exome{ac an af filters} genome{ac an af filters}}}}"
)
PER_FIELDS = "{variant_id reference_genome joint{ac an homozygote_count filters} exome{ac an af} genome{ac an af}}"
BATCH = 15


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def post(query: str) -> requests.Response:
    """POST a GraphQL query, backing off on rate limiting."""
    for attempt in range(8):
        r = requests.post(API, headers=HEADERS, data=json.dumps({"query": query}), timeout=180)
        if r.status_code == 200:
            return r
        time.sleep(15 * (attempt + 1))
    r.raise_for_status()
    return r


def build_mapping() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (one row per benchmark variant with chosen SNV, all candidate SNVs)."""
    coh = pd.read_csv(COHORT, usecols=["variant", "determination_2026", "label", "am_pathogenicity", "included"])
    coh = coh[coh["included"]].reset_index(drop=True)
    ann = pd.read_csv(ANNOT, usecols=["variant", "am_variant"], dtype=str)
    ann = ann.dropna(subset=["am_variant"]).drop_duplicates("variant", keep="first")
    am = pd.read_csv(
        AM_TSV, sep="\t", dtype=str,
        usecols=["CHROM", "POS", "REF", "ALT", "genome", "transcript_id", "protein_variant", "am_pathogenicity"],
    )
    assert set(am["genome"]) == {"hg38"}
    with open(CADD_RAW) as f:
        cadd = json.load(f)

    m = coh.merge(ann, on="variant", how="left", validate="one_to_one")
    assert m["am_variant"].notna().all()

    chosen_rows, cand_rows = [], []
    for r in m.itertuples(index=False):
        cands = am[am["protein_variant"] == r.am_variant]
        assert len(cands) >= 1, r.variant
        assert cands["am_pathogenicity"].astype(float).nunique() == 1, r.variant
        assert float(cands["am_pathogenicity"].iloc[0]) == float(r.am_pathogenicity), r.variant
        c = cadd[r.variant]["coord"]
        key = ("chr" + str(c["chrom"]).replace("chr", ""), str(c["pos"]), c["ref"], c["alt"])
        hit = cands[(cands["CHROM"] == key[0]) & (cands["POS"] == key[1])
                    & (cands["REF"] == key[2]) & (cands["ALT"] == key[3])]
        if len(hit) != 1:
            sys.exit(f"ABORT: paper-scored coordinate for {r.variant} is not a unique AlphaMissense-table SNV")
        h = hit.iloc[0]
        vid = f"7-{h.POS}-{h.REF}-{h.ALT}"
        chosen_rows.append({
            "variant": r.variant, "am_variant": r.am_variant,
            "determination_2026": r.determination_2026, "label": int(r.label),
            "am_pathogenicity": float(r.am_pathogenicity),
            "hg38": f"{h.CHROM}:{h.POS}:{h.REF}:{h.ALT}", "gnomad_variant_id": vid,
            "n_candidate_snvs": len(cands),
        })
        for cnd in cands.itertuples(index=False):
            cand_rows.append({
                "variant": r.variant, "am_variant": r.am_variant, "label": int(r.label),
                "n_candidate_snvs": len(cands),
                "hg38": f"{cnd.CHROM}:{cnd.POS}:{cnd.REF}:{cnd.ALT}",
                "gnomad_variant_id": f"7-{cnd.POS}-{cnd.REF}-{cnd.ALT}",
                "am_pathogenicity": float(cnd.am_pathogenicity),
                "chosen": (cnd.POS == h.POS and cnd.REF == h.REF and cnd.ALT == h.ALT),
            })
    return pd.DataFrame(chosen_rows), pd.DataFrame(cand_rows)


def fetch(chosen_ids: list[str]) -> None:
    """Query gnomAD and save raw responses plus retrieval metadata."""
    t0 = datetime.now(timezone.utc)
    r = post(GENE_QUERY)
    RAW_GENE.write_bytes(r.content)
    t1 = datetime.now(timezone.utc)
    per: dict[str, object] = {}
    for i in range(0, len(chosen_ids), BATCH):
        ids = chosen_ids[i:i + BATCH]
        q = "{" + " ".join(
            f'v{j}: variant(variantId:"{v}",dataset:gnomad_r4){PER_FIELDS}' for j, v in enumerate(ids)
        ) + "}"
        d = post(q).json()
        # The API returns "Variant not found" errors without a path, so a batch is accepted
        # only if every error is exactly that message and the number of such errors equals
        # the number of null aliases in the batch.
        msgs = [e.get("message") for e in d.get("errors", [])]
        data = d.get("data")
        if data is None:
            sys.exit(f"ABORT: per-variant batch failed: {d.get('errors')}")
        n_null = sum(data.get(f"v{j}") is None for j in range(len(ids)))
        if any(m != "Variant not found" for m in msgs) or len(msgs) != n_null:
            sys.exit(f"ABORT: per-variant batch has unexplained errors: {msgs} (nulls={n_null})")
        for j, v in enumerate(ids):
            rec = data.get(f"v{j}")
            per[v] = {"data": rec, "error": None if rec is not None else "Variant not found"}
        time.sleep(2)
    RAW_PER.write_text(json.dumps(per, indent=1, sort_keys=True))
    t2 = datetime.now(timezone.utc)
    META.write_text(json.dumps({
        "endpoint": API, "dataset": "gnomad_r4", "reference_genome": "GRCh38",
        "gene_query": GENE_QUERY, "gene_query_http_status": r.status_code,
        "gene_query_started_utc": t0.isoformat(), "gene_query_finished_utc": t1.isoformat(),
        "per_variant_query_fields": PER_FIELDS, "per_variant_finished_utc": t2.isoformat(),
        "retrieval_date_utc": t1.strftime("%Y-%m-%d"),
        "version_note": (
            "The API exposes no version field. The gnomAD browser source "
            "(github.com/broadinstitute/gnomad-browser, dataset-metadata/metadata.ts line 21, "
            "main branch, last commit 266f1ee dated 2026-09-28, read 2026-11-24) labels dataset "
            "gnomad_r4 as 'gnomAD v4.1.2'."
        ),
    }, indent=1))


def classify(rec: dict | None) -> tuple[str, float]:
    if rec is None:
        return "a_no_record", float("nan")
    j = rec.get("joint")
    if j is None or j.get("ac") is None or j.get("an") is None or j["an"] == 0:
        return "c_af_missing", float("nan")
    if j["ac"] == 0:
        return "b_af_zero", 0.0
    return "observed", j["ac"] / j["an"]


def raw_str(rec: dict | None) -> str:
    if rec is None:
        return "NO RECORD (variant_id absent from gene-level variants list)"
    return json.dumps({k: rec.get(k) for k in ("joint", "exome", "genome")}, separators=(",", ":"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refetch", action="store_true")
    args = ap.parse_args()

    chosen, cands = build_mapping()
    assert len(chosen) == 257 and chosen["gnomad_variant_id"].is_unique

    if args.refetch or not (RAW_GENE.exists() and RAW_PER.exists() and META.exists()):
        fetch(chosen["gnomad_variant_id"].tolist())

    gene = json.loads(RAW_GENE.read_text())
    if gene.get("errors"):
        sys.exit(f"ABORT: gene query returned errors: {gene['errors']}")
    g = gene["data"]["gene"]
    recs = {v["variant_id"]: v for v in g["variants"]}
    assert len(recs) == len(g["variants"])
    per = json.loads(RAW_PER.read_text())
    meta = json.loads(META.read_text())

    # ---- af_by_variant.csv -------------------------------------------------
    rows = []
    for r in chosen.to_dict("records"):
        rec = recs.get(r["gnomad_variant_id"])
        cls, af = classify(rec)
        j = (rec or {}).get("joint") or {}
        p = per[r["gnomad_variant_id"]]
        pj = (p["data"] or {}).get("joint") or {}
        rows.append({
            **r,
            "missingness_class": cls,
            "joint_ac": j.get("ac", ""), "joint_an": j.get("an", ""),
            "joint_filters": "|".join(j.get("filters") or []),
            "af_joint_computed": af,
            "af_field": "joint.ac / joint.an (computed; API returns no joint AF field)",
            "raw_gene_query_record": raw_str(rec),
            "crosscheck_record_found": p["data"] is not None,
            "crosscheck_error": p["error"] or "",
            "crosscheck_joint_ac": pj.get("ac", ""), "crosscheck_joint_an": pj.get("an", ""),
            "crosscheck_raw": json.dumps(p, separators=(",", ":")),
            "gnomad_dataset": "gnomad_r4", "retrieval_date_utc": meta["retrieval_date_utc"],
        })
    out = pd.DataFrame(rows)
    out["crosscheck_agrees"] = [
        (c == "a_no_record" and not f) or (c != "a_no_record" and f and str(a) == str(ca) and str(n) == str(cn))
        for c, f, a, ca, n, cn in zip(out["missingness_class"], out["crosscheck_record_found"],
                                      out["joint_ac"], out["crosscheck_joint_ac"],
                                      out["joint_an"], out["crosscheck_joint_an"])
    ]
    out.to_csv(HERE / "af_by_variant.csv", index=False, quoting=csv.QUOTE_MINIMAL)

    pd.DataFrame([{
        "n_variants": len(out),
        "n_crosscheck_agrees": int(out["crosscheck_agrees"].sum()),
        "n_crosscheck_disagrees": int((~out["crosscheck_agrees"]).sum()),
        "disagreeing_variants": ";".join(out.loc[~out["crosscheck_agrees"], "variant"]),
        "gene_query_n_records": len(recs),
        "gene_id": g["gene_id"], "gene_chrom": g["chrom"], "gene_start": g["start"], "gene_stop": g["stop"],
    }]).to_csv(HERE / "af_crosscheck_summary.csv", index=False)

    # ---- af_multi_snv.csv --------------------------------------------------
    multi = cands[cands["n_candidate_snvs"] > 1].copy()
    cls_af = [classify(recs.get(v)) for v in multi["gnomad_variant_id"]]
    multi["missingness_class"] = [c for c, _ in cls_af]
    multi["joint_ac"] = [((recs.get(v) or {}).get("joint") or {}).get("ac", "") for v in multi["gnomad_variant_id"]]
    multi["joint_an"] = [((recs.get(v) or {}).get("joint") or {}).get("an", "") for v in multi["gnomad_variant_id"]]
    multi["af_joint_computed"] = [a for _, a in cls_af]
    multi["used_in_analysis"] = multi["chosen"]
    multi["rule"] = ("chosen = hg38 SNV in results/phase1/inputs_cadd_raw.json coord (the SNV the paper "
                     "scored with CADD); non-chosen rows are listed for transparency and not used")
    multi.to_csv(HERE / "af_multi_snv.csv", index=False)

    # Summary: how often the choice of SNV could matter (informational only).
    af0 = multi["af_joint_computed"].fillna(0.0)  # (a) and (b) -> 0; no (c) check needed here
    multi_s = multi.assign(_rare4=(af0 < 1e-4) & (multi["missingness_class"] != "c_af_missing"))
    grp = multi_s.groupby("variant")
    differs_class = grp["missingness_class"].nunique() > 1
    differs_rare4 = grp["_rare4"].nunique() > 1
    lab = grp["label"].first()
    pd.DataFrame([{
        "n_protein_changes_with_gt1_snv": int(len(lab)),
        "n_cf_causing": int((lab == 1).sum()), "n_non_cf_causing": int((lab == 0).sum()),
        "n_with_2_snvs": int((grp.size() == 2).sum()), "n_with_3_snvs": int((grp.size() == 3).sum()),
        "n_candidates_differ_in_missingness_class": int(differs_class.sum()),
        "n_candidates_differ_in_AF_lt_1e-4_membership": int(differs_rare4.sum()),
        "n_non_cf_causing_candidates_differ_in_AF_lt_1e-4_membership": int((differs_rare4 & (lab == 0)).sum()),
        "rule": "SNV in results/phase1/inputs_cadd_raw.json coord (the SNV the paper scored with CADD)",
    }]).to_csv(HERE / "af_multi_snv_summary.csv", index=False)

    # ---- af_missingness.csv ------------------------------------------------
    order = ["a_no_record", "b_af_zero", "c_af_missing", "observed"]
    desc = {
        "a_no_record": "(a) no gnomAD record",
        "b_af_zero": "(b) record present, joint AC = 0 (AF = 0)",
        "c_af_missing": "(c) record present, joint AF missing/NA (joint null or AN = 0)",
        "observed": "record present, joint AF > 0",
    }
    mrows = []
    for c in order:
        s = out[out["missingness_class"] == c]
        mrows.append({"missingness_class": c, "description": desc[c], "n": len(s),
                      "n_cf_causing": int((s["label"] == 1).sum()),
                      "n_non_cf_causing": int((s["label"] == 0).sum())})
    mrows.append({"missingness_class": "TOTAL", "description": "all benchmark variants", "n": len(out),
                  "n_cf_causing": int((out["label"] == 1).sum()),
                  "n_non_cf_causing": int((out["label"] == 0).sum())})
    pd.DataFrame(mrows).to_csv(HERE / "af_missingness.csv", index=False)

    # ---- af_handcheck.csv --------------------------------------------------
    # Deterministic picks: first row (cohort file order) of each of (a), (b), (c) that exists,
    # the variant with the highest joint AF ("common"), then the observed variant with the
    # lowest joint AF, then further observed rows by descending AF until there are five.
    picks: list[tuple[int, str]] = []
    for c in ("a_no_record", "b_af_zero", "c_af_missing"):
        s = out[out["missingness_class"] == c]
        if len(s):
            picks.append((s.index[0], f"first {c} in cohort order"))
    obs = out[out["missingness_class"] == "observed"].sort_values("af_joint_computed", ascending=False)
    if len(obs):
        picks.append((obs.index[0], "highest joint AF (common variant)"))
        picks.append((obs.index[-1], "lowest non-zero joint AF"))
    for i in obs.index[1:]:
        if len({p for p, _ in picks}) >= 5:
            break
        if i not in {p for p, _ in picks}:
            picks.append((i, "next-highest joint AF"))
    seen, hrows = set(), []
    for i, why in picks:
        if i in seen:
            continue
        seen.add(i)
        r = out.loc[i]
        hrows.append({
            "protein_change": f"{r['variant']} ({r['am_variant']})", "hg38_chrom_pos_ref_alt": r["hg38"],
            "label": r["determination_2026"], "raw_field_values_as_returned": r["raw_gene_query_record"],
            "parsed_af_joint_ac_over_an": r["af_joint_computed"], "missingness_class": r["missingness_class"],
            "why_picked": why,
        })
    pd.DataFrame(hrows[:5]).to_csv(HERE / "af_handcheck.csv", index=False)

    print(pd.DataFrame(mrows).to_string(index=False))
    print(pd.read_csv(HERE / "af_crosscheck_summary.csv").T.to_string())
    print(pd.DataFrame(hrows[:5]).to_string(index=False))
    print("multi-SNV protein changes:", multi["variant"].nunique())
    print("sha256 raw gene:", sha256(RAW_GENE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
