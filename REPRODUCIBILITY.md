# Reproducibility Guide

This repository uses only the Python 3.12 standard library (zero third-party runtime packages).

## 1. Software Environment

- **Tested Python:** `3.12` (Windows x64, 7800X3D, 32 GB RAM)
- **Optional CLI tool:** `curl` (falls back automatically to `urllib.request`)
- **Dependencies:** none (`requirements.txt` contains comments only)
- **Determinism:** verified across `PYTHONHASHSEED=111` vs `999` (all 5 CSVs byte-identical; JSON outputs identical excluding `elapsed_s`).

## 2. Reference Snapshot (`data/MANIFEST_SHA256.json`)

- **U.S. Code USLM XML (`119-154`):** `xml_uscAll@119-154.zip`, `108,735,664` bytes, SHA-256 `c86f7ded723834e42a5daad41b7f1d30d93435d83587e8dbdf309b33b00c2b4e`
- **eCFR Bulk XML:** 49 active titles (`Title 1`–`Title 50`, excluding `Title 35` Reserved), `824,115,889` bytes total
- **Combined upstream total:** 50 files, `932,851,553` bytes

## 3. Exact Execution Order

Run all scripts sequentially from the repository root:

```bash
# 1. Download and SHA-256 verify U.S. Code 119-154 ZIP + all 49 active eCFR XMLs (~1 min)
python scripts/01_download_bron.py --strict-snapshots

# 2. Build SQLite index from all 58 USLM XML files (~11 s)
python scripts/02_build_usc_index.py

# 3. Run full 50-title eCFR vs U.S. Code audit (~10 s)
python scripts/03_audit_all_ecfr.py

# 4. Assert 1:1 curated mapping and export four-bucket CSVs + summary JSON (<1 s)
python scripts/04_export_four_buckets.py
```

Note: Passing `--write-manifest` to `scripts/01_download_bron.py` regenerates `data/MANIFEST_SHA256.json` from whatever live release sits in `data/raw/`. Use `--strict-snapshots` to enforce exact matching against the `2026-12-28` reference manifest.

## 4. Expected Outputs (`results/`)

1. `results/bucket1_verified_orphans.csv` (`10` rows: `10` `DIV5`, `0` `DIV6`)
2. `results/bucket2_statutory_savings.csv` (`8` rows: `5` `DIV5`, `3` `DIV6`)
3. `results/bucket3_silent_recodification.csv` (`51` rows: `47` `DIV5`, `3` `DIV6`, `1` `DIV8`)
4. `results/bucket4_editorial_drift.csv` (`1,319` `DIV5` XML-element rows; `1,259` unique `(cfr_title, @N)` pairs)
5. `results/per_title_summary.csv` (`50` rows: Titles `1`–`50`, `Title 35` Reserved)
6. `results/summary_50titles.json` (aggregate counts + exact SHA-256 checksums of all CSVs)
7. `results/raw_69_candidates.json` (raw machine-extracted records for all 69 curated entries)

`elapsed_s` fields reflect local wall-clock time; all counts, classifications, and CSV contents are deterministic given identical input snapshots.
