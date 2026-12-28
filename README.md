# US-Federal-Code-CFR-Authority-Audit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25701965.svg)](https://doi.org/10.5281/zenodo.25701965)

> Deterministic, reproducible audit of statutory `<AUTH>` citations across all 49 active titles of the Electronic Code of Federal Regulations (eCFR) against the U.S. Code (USLM XML, OLRC release `119-154`).

*Release status:* `v1.0.0` published on GitHub and archived on Zenodo ([`10.5281/zenodo.25701965`](https://doi.org/10.5281/zenodo.25701965); concept DOI `10.5281/zenodo.25701964`).

## Overview

Claims that automated cross-referencing of the eCFR against the U.S. Code exposes widespread "zombie regulations" frequently conflate outdated citations, positive-law recodifications, and statutory transition clauses with repealed substantive authority. This repository applies five explicit filter rules plus manual source-XML verification across **9,708 `DIV5` Parts**, **227,294 regulatory sections**, and **828 non-`DIV5` `<AUTH>` blocks** (`Title 35` is Reserved).

A prior pilot on **Title 40 (EPA)** (`391` `DIV5` Parts, `24,688` sections) yielded **0** materially dead regulations after catching the 1994 positive-law recodification trap (`40 CFR Part 610` citing `15 U.S.C. 2011` → `49 U.S.C. 32918`). Scaling that hardened pipeline to all 49 active titles — followed by three adversarial code, index, and statutory audit rounds — separates a tiny core of orphaned rules from a much larger wave of editorial citation drift.

*Counting unit note:* Counts of `9,708` (`DIV5`) and `1,319` (`bucket4_editorial_drift.csv`) measure `DIV5 TYPE="PART"` XML elements (`9,525` and `1,259` unique `(cfr_title, @N)` pairs, respectively), because GPO splits multi-volume Parts (e.g., `26 CFR Part 1`, `15` elements) and truncates dashed sub-part suffixes from `@N` in Title 41 (e.g., `PART 101-1`, `PART 101-3`, … all share `@N="101"`).

## Key Findings (U.S. Code `119-154` vs. eCFR `2026-12-22`)

| Bucket | File | Count | Summary |
| --- | --- | ---: | --- |
| 1. Verified Orphans | `results/bucket1_verified_orphans.csv` | **10** (`10` `DIV5`, `0` `DIV6`) | Repealed underlying U.S.C. provision with no recodification link, parallel live statute, or ongoing statutory continuation found (`45 CFR 1700/1701` NCLIS, `43 CFR 32` YACC, `49 CFR 262` Rail Line Relocation [new separate CRISI program at `49 U.S.C. 22907`], `42 CFR 64a` mental-health traineeship payback, `7 CFR 631/782/8` [`7 CFR 8` body also mentions general Smith-Lever `7 U.S.C. 341/3221`], `28 CFR 7`, `29 CFR 1924`). |
| 2. Statutory Savings | `results/bucket2_statutory_savings.csv` | **8** (`5` `DIV5`, `3` `DIV6`) | Repealed U.S.C. section kept legally effective via external statutory transition/extension (2014 Farm Bill `Pub. L. 113-79` preserving `7 CFR 623/636/1415/1491`, VIDA `Pub. L. 115-282` keeping Coast Guard ballast-water rules effective, Congressional extensions of U.S. Parole Commission `28 CFR 2`). |
| 3. Silent Recodification / Parallel Statute | `results/bucket3_silent_recodification.csv` | **51** (`47` `DIV5`, `3` `DIV6`, `1` `DIV8`) | Moved/recodified, superseded by centralized rulemaking authority, or backed by a parallel operative statute missing from `<AUTH>` (`22 U.S.C. 2658` → `2651a`, Title 54 `Pub. L. 113-287`, Title 42 → Title 34, `25 U.S.C. 450f/458` → `5301+`, `46 U.S.C. 5115` → `2103` [`46 CFR 47`], `18 U.S.C. 711` → `16 U.S.C. 580p`–`580p-4` [`36 CFR 271`], `7 CFR 6 Sub A` [`19 U.S.C. 1365` → live `7 U.S.C. 624`], `10 U.S.C. 133` → `133a/133b`, `2 U.S.C. 179` → `179l`). |
| 4. Editorial & Citation Drift | `results/bucket4_editorial_drift.csv` | **1,319** `DIV5` rows | `17` RecodifiedOnly + `66` StatusOnly + `209` UnresolvedOnly + `730` LivingWithDrift + `187` HousekeepingWithDrift + `100` Mixed with true literal single `repealed_substantive_candidate` + `10` Mixed with true literal single `repealed_recodified`. |

### Full `DIV5` Primary Distribution (`9,708` Parts, Mutually Exclusive)

- `Clean-Active`: `5,283`
- `Reserved-Part`: `1,351`
- `Mixed_SubstRepealedWithLiving`: `1,131`
- `Editorial-Drift_WithLiving`: `730`
- `Housekeeping-Only_PureAdmin`: `227`
- `Editorial-Drift_UnresolvedOnly`: `209`
- `No-USC-OtherAuth`: `206`
- `Housekeeping-Only_WithDrift`: `187`
- `Active-NoDIV5AUTH`: `174` (`78` with subpart/section `<AUTH>`, `96` with no `<AUTH>` anywhere)
- `Editorial-Drift_StatusOnly`: `66`
- `No-USC-ChapterLevel`: `36` (chapter-only `U.S.C. ch. N` citations parked outside section-level matching)
- `Zero-Basis_Substantive_PlusOther`: `28`
- `No-USC-Unparsed`: `19` (`46 App. U.S.C.`, OCR/text quirks like `42 CFR 494` `l302`, and `48 CFR 5416` `Authority:Fixed Price Contracts`)
- `Editorial-Drift_RecodifiedOnly`: `17`
- `Zero-Basis_Substantive_WithOtherAuth`: `13`
- `Zero-Basis_Substantive`: `11`
- `Housekeeping-Only_WithSubstRepealed`: `10`
- `Chapter-Level_WithHousekeeping`: `6` (e.g., `32 CFR 199` TRICARE citing `10 U.S.C. chapter 55` + `5 U.S.C. 301`)
- `Chapter-Level_WithDrift`: `2`
- `Continuation-NoAUTH`: `2` (`29 CFR 1910` and `40 CFR 52` continued)

*(The `62` raw `DIV5` `Zero-Basis` / `Housekeeping-Only_WithSubstRepealed` rows plus `7` non-`DIV5` rows = `69` total candidates mapped 1:1 into Buckets 1–3.)*

### Top Titles by Direct Editorial Drift (`RecodifiedOnly + StatusOnly + UnresolvedOnly + LivingWithDrift`)

| CFR Title | Direct Drift | Housekeeping + Drift | Mixed (Literal Single Repealed) | Verified Bucket 1 Orphans (`DIV5`) |
| --- | ---: | ---: | ---: | ---: |
| 48 — Federal Acquisition Regulations System | 180 | 140 | 0 | 0 |
| 30 — Mineral Resources | 94 | 0 | 0 | 0 |
| 5 — Administrative Personnel | 71 | 5 | 0 | 0 |
| 32 — National Defense | 51 | 11 | 2 | 0 |
| 41 — Public Contracts and Property Management | 49 | 4 | 0 | 0 |
| 40 — Protection of Environment | 42 | 0 | 1 | 0 |
| 46 — Shipping | 36 | 0 | 6 | 0 |
| 43 — Public Lands: Interior | 35 | 0 | 2 | 1 |
| 7 — Agriculture | 31 | 5 | 9 | 3 |
| 25 — Indians | 29 | 0 | 2 | 0 |
| 33 — Navigation and Navigable Waters | 29 | 0 | 0 | 0 |
| 36 — Parks, Forests, and Public Property | 27 | 1 | 3 | 0 |

## Repository Structure

```text
US-Federal-Code-CFR-Authority-Audit/
├── README.md
├── REPRODUCIBILITY.md
├── LICENSE
├── CITATION.cff
├── .zenodo.json
├── requirements.txt
├── .gitignore
├── data/
│   ├── README.md
│   └── MANIFEST_SHA256.json
├── scripts/
│   ├── 01_download_bron.py
│   ├── 02_build_usc_index.py
│   ├── 03_audit_all_ecfr.py
│   └── 04_export_four_buckets.py
├── results/
│   ├── bucket1_verified_orphans.csv
│   ├── bucket2_statutory_savings.csv
│   ├── bucket3_silent_recodification.csv
│   ├── bucket4_editorial_drift.csv
│   ├── per_title_summary.csv
│   ├── summary_50titles.json
│   └── raw_69_candidates.json
├── methods/
│   └── methodology.md
└── docs/
    └── limitations.md
```

## Quick Start

See [`REPRODUCIBILITY.md`](REPRODUCIBILITY.md) for checksums, release notes, and expected runtime (`~1 min` download, `~21 s` full index + 50-title audit).

```bash
python scripts/01_download_bron.py --strict-snapshots
python scripts/02_build_usc_index.py
python scripts/03_audit_all_ecfr.py
python scripts/04_export_four_buckets.py
```

## Citation & Licensing

- **Archived Release (`v1.0.0`):** Zenodo DOI [`10.5281/zenodo.25701965`](https://doi.org/10.5281/zenodo.25701965) (concept DOI `10.5281/zenodo.25701964`). See [`CITATION.cff`](CITATION.cff).
- **Release Archive:** `US-Federal-Code-CFR-Authority-Audit-v1.0.0.zip` (`22` files, `146,703` bytes, SHA-256 `8b32a6c366298db4f1e6f0b4c587e51098470bf9755f2690c89c80c32026db8e`).
- **Code (`scripts/`):** MIT License.
- **Documentation & Outputs (`README.md`, `methods/`, `docs/`, `results/`):** CC BY 4.0.
- **Upstream U.S. Code & eCFR XML:** U.S. Government public domain (`17 U.S.C. 105`), not redistributed in Git.
