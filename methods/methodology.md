# Methodology

This audit deterministically cross-references `<AUTH>` citation blocks in the Electronic Code of Federal Regulations (eCFR) against the statutory status metadata of the United States Code (USLM XML, OLRC release `119-154`).

## 1. U.S. Code Indexing (`scripts/02_build_usc_index.py`)

- Parses all 58 USLM XML files (`usc01.xml`–`usc54.xml`, including appendix files `usc05A.xml`, `usc11a.xml`, `usc18a.xml`, `usc28a.xml`, `usc50A.xml`).
- Excludes `<quotedContent>` elements so quoted example sections inside statutory notes are never indexed (`371` section elements skipped directly outside `<section>` nodes, and `<quotedContent>` nested inside `<section>` nodes is also bypassed).
- Normalizes Unicode hyphens/dashes (`\u2010`–`\u2015`, `\u2212`) to ASCII `-`.
- Splits space-separated multi-identifier attributes (e.g., `/us/usc/t2/s3 /us/usc/t2/s4`).
- Expands `1,753` range-collapsed USLM identifiers containing `...` (e.g., `/us/usc/t15/s2004...2010`, `/us/usc/t19/s1362...1365`) into `11,228` searchable member rows while retaining natural-key `range_spans` fallback lookups.
- Indexes appendix container statuses in `appendix_meta` (capturing `usc05A.xml` `<title status="repealed">` from Pub. L. 117-286).
- Flags OLRC's 27 enacted positive-law titles (`1, 3, 4, 5, 9, 10, 11, 13, 14, 17, 18, 23, 28, 31, 32, 35, 36, 37, 38, 39, 40, 41, 44, 46, 49, 51, 54`). Non-positive-law titles serve as *prima facie* evidence; the *Statutes at Large* govern.
- Yields `72,364` indexed rows (`50,983` operational, `5,630` repealed, `2,172` omitted, `1,949` transferred, `373` renumbered, `20` vacant, `16` reserved, `1` unknown).

## 2. Five Hard Filter Rules (`scripts/03_audit_all_ecfr.py`)

1. **Three-bucket classification on `DIV5` `<AUTH>` (plus all `828` `DIV6`/`DIV7`/`DIV8` `<AUTH>` blocks):**
   - *Zero-Basis*: zero living substantive or housekeeping U.S.C. sections survive (sub-split by presence of non-U.S.C. authorities such as `Pub. L.`, `Stat.`, `E.O.`, or `Reorganization Plan`, and by editorial/missing companions).
   - *Housekeeping-Only*: zero living substantive U.S.C. sections survive; only strict housekeeping (`5 U.S.C. 301`) or broad procedural provisions (`5 U.S.C. 551–559, 701–706`; `28 U.S.C. 509, 510, 534, 2461`; `31 U.S.C. 3717, 9701`; `44 U.S.C. 3501–3521`) survive. Kept strictly split between `PureAdmin` (no repealed statute) and `WithSubstRepealed`.
   - *Mixed*: at least one `repealed_substantive_candidate` alongside at least one living substantive U.S.C. section; excluded from headline Zero-Basis claims, while true literal single repealed citations (not coming from ranges or `et seq.`) are surfaced in `bucket4_editorial_drift.csv`.
2. **Hard status separation:** only `@status="repealed"` enters the repeal analysis; `transferred`, `renumbered`, `omitted`, `reserved`, `vacant`, and `recodified_appendix` go to editorial hold.
3. **Savings-clause signals:** checks Part `<HEAD>`, `<AUTH>`, `<SOURCE>`, `<EDNOTE>`, `<EFFDNOT>`, `<NOTE>`, and the first two `<DIV8>` section headers/opening paragraphs for transitional/legacy terms (`prior to`, `grandfather`, `savings`, `formerly`, `transition`, `legacy`, `sunset`, etc.). External *statutory* savings clauses outside CFR text are verified manually into Bucket 2.
4. **CRS Table of Laws Held Unconstitutional parked:** excluded from automated execution because `constitution.congress.gov/resources/unconstitutional-laws/` returned HTTP 403 on automated HEAD checks and offers no bulk CSV/JSON/XML export.
5. **Repealed-by-reenactment (`repealed_recodified`):** derived from the Title 40 EPA pilot (`40 CFR Part 610` citing `15 U.S.C. 2011`, repealed in 1994 solely due to positive-law recodification at `49 U.S.C. 32918`). Any `@status="repealed"` USLM element whose own note points to `See section X of Title Y / this title`, `reenacted`, `restated`, `now covered by`, `incorporated in`, `revised and codified`, or `transferred to section` is tagged `repealed_recodified` (`1,323` elements) vs. `repealed_substantive_candidate` (`3,809` elements) and routed to `Editorial-Drift`, not `Zero-Basis`.

## 3. Parser Hardening (v1.0.0)

Five parser fixes were verified between the Title 40 pilot and the 50-title release:
1. USLM `...` range expansion and `range_spans` fallback.
2. `appendix_meta` normalization for `t5a` (Pub. L. 117-286).
3. Stop boundaries before Act-section clauses (`secs. 104(g), 109 of the Clean Water Act`, eliminating the `40 CFR Part 45` leak) and exact subsection boundary matching (eliminating the `40 CFR Part 1600` false hit on `5 U.S.C. 552(a)(4)(D)`).
4. Ampersand `&` citation separator (correctly rescuing `36 CFR Part 230`: `16 U.S.C. 2103(d) & 2109(e)`).
5. Multi-pass splitting of double-hyphenated ranges (correctly rescuing `7 CFR Part 1470`: `16 U.S.C. 3839aa-21-3839aa-25`) plus tracking `resolved_kind` so hyphenated ranges are never miscounted as literal single repealed citations in `Mixed`.
6. Post-audit hardening (Rounds 1–2): tracks chapter-level citations (`U.S.C. ch.` / `chs.` / `chapter`) instead of reading chapter numbers as sections or dropping them silently into `Housekeeping-Only_PureAdmin` (eliminating `47 CFR Part 1` false hits on `47 U.S.C. 2, 3, 5` and separating `6` chapter-backed Parts like `32 CFR 199` TRICARE into `Chapter-Level_WithHousekeeping` plus `2` into `Chapter-Level_WithDrift` and `36` into `No-USC-ChapterLevel`); permits zero-whitespace `41U.S.C.701` (`32 CFR Part 26`); cuts segments at unmatched `)` and parenthetical prose (`26 CFR Part 305`, `49 CFR Part 661`); and prefers standalone USLM section rows (`is_range_member == 0`) over expanded range members (resolving 6 conflicting duplicates including live `26 U.S.C. 4221-4225` vs. repealed 1958 `4220...4225`).

## 4. Curated Four-Bucket Export (`scripts/04_export_four_buckets.py`)

Every one of the `69` automated `Zero-Basis` / `Housekeeping-Only_WithSubstRepealed` hits (`62` `DIV5` + `7` `DIV6`/`DIV8`) is manually audited against USLM source XML and enacting statutes and asserted 1:1 into:
- `results/bucket1_verified_orphans.csv` (`10` rows: `10` `DIV5`, `0` `DIV6`)
- `results/bucket2_statutory_savings.csv` (`8` rows: `5` `DIV5`, `3` `DIV6`)
- `results/bucket3_silent_recodification.csv` (`51` rows: `47` `DIV5`, `3` `DIV6`, `1` `DIV8`)
- `results/bucket4_editorial_drift.csv` (`1,319` `DIV5` XML-element rows — `1,259` unique `(cfr_title, @N)` pairs — capturing all editorial, recodified, unresolved, housekeeping-with-drift, and true literal-single repealed/recodified `Mixed` rows)
