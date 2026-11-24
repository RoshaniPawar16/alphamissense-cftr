#!/usr/bin/env python3
"""Write inputs_manifest.csv and source_md_crosscheck.csv.

inputs_manifest.csv columns (exact): file_path, source, version, retrieval_date, sha256,
how_date_was_determined.

Date rules
  tracked repo file  : committer date of the last commit touching the file
                       (`git log -1 --format=%cI -- <file>`).
  gitignored data/   : `git log` returns nothing (data/* is in .gitignore). Fallback is the
                       filesystem modification time, stated as such, plus the fact that the
                       file's sha256 equals the hash committed in results/phase1/SOURCE.md.
  gnomAD responses   : UTC timestamp written by 01_af_audit.py at query time
                       (gnomad_retrieval_meta.json).

No file content is read here except SOURCE.md (hash table) and gnomad_retrieval_meta.json;
other files are only hashed.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REL = "exploratory/af_stratified/"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def git_date(rel: str) -> tuple[str, str]:
    out = subprocess.run(["git", "log", "-1", "--format=%h %cI", "--", rel], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.strip()
    if not out:
        return "", ""
    h, d = out.split(" ", 1)
    return h, d


# (path, source, version, role)
TRACKED = [
    ("results/phase1/benchmark_cohort_dedup.csv", "repo; written by scripts/phase1_build_cohort.py",
     "deduplicated benchmark, 257 rows", "benchmark set (Step 0, analyses)"),
    ("results/phase1/inputs_cadd_raw.json", "repo; CADD REST API responses saved by scripts/phase1_fetch_cadd.py",
     "CADD GRCh38-v1.7", "hg38 coordinate per benchmark variant (multi-SNV rule); CADD values not re-read"),
    ("results/phase1/SOURCE.md", "repo; written by scripts/phase1_build_cohort.py",
     "as committed", "upstream input hashes (cross-check)"),
    ("results/gnomad_cftr_lookup.csv", "repo; no generating script (docs/paper/OPEN_ITEMS.md B1)",
     "labelled gnomad_r4 in audit docs; exome/genome/max AF columns, no joint AF",
     "inspected for Step 1.1 only; NOT used (different variant set, no joint field)"),
    ("results/paper/auc_ci.csv", "repo; written by scripts/paper/p3a_auc_ci.py",
     "as committed", "viewed to compare with reproduce_check.csv; not an input to any script"),
    ("scripts/paper/p3a_auc_ci.py", "repo", "as committed", "paper CI method; bootstrap_ci imported"),
    ("scripts/paper/p3b_calibration.py", "repo", "as committed", "paper calibration binning (lines 41-43, 63-66 copied)"),
    ("scripts/phase1_utils_delong.py", "repo", "as committed", "DeLong implementation; delong_test imported"),
    ("scripts/phase1_build_cohort.py", "repo", "as committed", "dedup logic (Step 4b) and SIFT inversion (line 136); read only"),
    ("scripts/phase1_fetch_cadd.py", "repo", "as committed", "how the paper's hg38 coordinates were derived; read only"),
    ("scripts/phase1_delong.py", "repo", "as committed", "paper's DeLong driver; read only"),
    ("scripts/alphamissense_analysis.py", "repo", "as committed", "grep for the AlphaMissense merge description; read only"),
    ("audit/COHORT_PROVENANCE.md", "repo", "as committed", "grep for gnomAD provenance of the existing lookup; read only"),
    ("audit/checks/CHECK_4_REPORT.md", "repo", "as committed", "grep for gnomAD provenance; read only"),
    ("audit/checks/CHECK_10_REPORT.md", "repo", "as committed", "grep for gnomAD provenance; read only"),
    ("audit/AUDIT_REPORT.md", "repo", "as committed", "grep for gnomAD provenance; read only"),
    ("docs/paper/OPEN_ITEMS.md", "repo", "as committed", "grep for gnomAD provenance; read only"),
    ("docs/paper/02_methods.md", "repo", "as committed", "grep hit lines only; read only"),
    ("docs/paper/manuscript.md", "repo", "as committed", "grep hit lines only (source comments); read only, not edited"),
    ("docs/paper/tables/Table1_data_sources.md", "repo", "as committed", "grep for source versions; read only"),
    ("docs/paper/tables/S1_Table_concordant_set.md", "repo", "as committed", "grep hit lines only; read only"),
    ("scripts/paper/p3c_concordant_set.py", "repo", "as committed", "grep hit lines only; read only"),
    ("scripts/paper/p3f_class_and_domain.py", "repo", "as committed", "grep hit lines only; read only"),
    ("scripts/paper/p4_tables.py", "repo", "as committed", "grep hit lines only; read only"),
    (".gitignore", "repo", "as committed", "read to establish why data/ has no git log date"),
]
IGNORED = [
    ("data/cftr2_results_annotated.csv", "local, gitignored; CFTR2 labels merged with AlphaMissense scores",
     "CFTR2 Jan 2026 release (per results/phase1/SOURCE.md)",
     "variant -> am_variant mapping (columns variant, am_variant only)"),
    ("data/cftr_alphamissense.tsv", "local, gitignored; CFTR extract of AlphaMissense_hg38.tsv.gz",
     "AlphaMissense hg38, Zenodo record 8208688 (per results/phase1/SOURCE.md); no version string in repo",
     "protein change -> hg38 SNV(s)"),
]


def main() -> int:
    src_md = (ROOT / "results/phase1/SOURCE.md").read_text()
    md_hashes = dict(re.findall(r"\|\s*(\S+)\s*\|\s*([0-9a-f]{64})\s*\|", src_md))
    md_commit, md_date = git_date("results/phase1/SOURCE.md")
    meta = json.loads((HERE / "gnomad_retrieval_meta.json").read_text())

    rows, xrows = [], []
    for rel, source, version, role in TRACKED:
        h, d = git_date(rel)
        if not d:
            sys.exit(f"ABORT: no git log date for tracked file {rel}")
        rows.append({"file_path": rel, "source": f"{source} [{role}]", "version": version,
                     "retrieval_date": d, "sha256": sha256(ROOT / rel),
                     "how_date_was_determined": f"git log -1 --format=%cI -- {rel} (committer date of last commit touching the file, {h})"})
    for rel, source, version, role in IGNORED:
        p = ROOT / rel
        digest = sha256(p)
        h, d = git_date(rel)
        assert not d
        mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        match = md_hashes.get(rel) == digest
        rows.append({"file_path": rel, "source": f"{source} [{role}]", "version": version,
                     "retrieval_date": mtime, "sha256": digest,
                     "how_date_was_determined": (
                         f"git log returns no commit (data/* is gitignored), so no git date exists. "
                         f"Value is the filesystem modification time (UTC) read with os.stat on 2026-11-24; "
                         f"this is the last local write, not a verified download date. sha256 "
                         f"{'matches' if match else 'DOES NOT MATCH'} the hash in results/phase1/SOURCE.md "
                         f"(commit {md_commit}, {md_date}), so this content existed by that commit date.")})
    for rel in ("results/phase1/inputs_cadd_raw.json", *[r[0] for r in IGNORED]):
        digest = sha256(ROOT / rel)
        xrows.append({"file_path": rel, "sha256_now": digest, "sha256_in_SOURCE_md": md_hashes.get(rel, ""),
                      "match": md_hashes.get(rel) == digest, "used_by_this_analysis": True})
    for rel in sorted(set(md_hashes) - {x["file_path"] for x in xrows}):
        xrows.append({"file_path": rel, "sha256_now": "not hashed (file not touched by this analysis)",
                      "sha256_in_SOURCE_md": md_hashes[rel], "match": "", "used_by_this_analysis": False})

    ver = "gnomAD dataset gnomad_r4, GRCh38; API exposes no version field; gnomAD browser source labels gnomad_r4 as 'gnomAD v4.1.2' (see gnomad_retrieval_meta.json)"
    rows.append({"file_path": REL + "gnomad_r4_CFTR_gene_variants_raw.json",
                 "source": f"gnomAD GraphQL API {meta['endpoint']}; gene-level query for CFTR [AF FILE: joint.ac, joint.an]",
                 "version": ver, "retrieval_date": meta["gene_query_finished_utc"],
                 "sha256": sha256(HERE / "gnomad_r4_CFTR_gene_variants_raw.json"),
                 "how_date_was_determined": "UTC clock at the moment the HTTP response was written to disk by 01_af_audit.py (gnomad_retrieval_meta.json gene_query_finished_utc)"})
    rows.append({"file_path": REL + "gnomad_r4_per_variant_crosscheck_raw.json",
                 "source": f"gnomAD GraphQL API {meta['endpoint']}; per-variant queries for the 257 chosen SNVs [cross-check only]",
                 "version": ver, "retrieval_date": meta["per_variant_finished_utc"],
                 "sha256": sha256(HERE / "gnomad_r4_per_variant_crosscheck_raw.json"),
                 "how_date_was_determined": "UTC clock when the last per-variant batch returned, written by 01_af_audit.py (gnomad_retrieval_meta.json per_variant_finished_utc)"})
    rows.append({"file_path": "https://raw.githubusercontent.com/broadinstitute/gnomad-browser/main/dataset-metadata/metadata.ts",
                 "source": "gnomAD browser source code (GitHub) [read once for the gnomad_r4 version label, line 21]",
                 "version": "main branch; last commit touching the file 266f1ee (committer date 2026-09-28T14:25:21Z)",
                 "retrieval_date": "2026-11-24",
                 "sha256": "not stored: file was read from a temporary download and not kept in the repo",
                 "how_date_was_determined": "date of the curl request in this session (system date 2026-11-24); commit date from the GitHub commits API for that path"})

    cols = ["file_path", "source", "version", "retrieval_date", "sha256", "how_date_was_determined"]
    pd.DataFrame(rows)[cols].to_csv(HERE / "inputs_manifest.csv", index=False)
    pd.DataFrame(xrows).to_csv(HERE / "source_md_crosscheck.csv", index=False)
    print(pd.DataFrame(rows)[["file_path", "retrieval_date"]].to_string(index=False))
    print(pd.DataFrame(xrows).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
