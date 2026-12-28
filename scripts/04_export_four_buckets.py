#!/usr/bin/env python3
"""
04_export_four_buckets.py — Exports the four-bucket CSVs, per-title summary CSV,
and aggregated results/summary_50titles.json from intermediate/ecfr50_audit_result.json.

Asserts complete 1:1 coverage of all 62 high-interest DIV5 Parts + 7 non-DIV5 blocks (69 total)
so no candidate is silently dropped or misclassified.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IN_JSON = REPO_ROOT / "intermediate" / "ecfr50_audit_result.json"
META_PATH = REPO_ROOT / "data" / "raw" / "titles_meta.json"
MANIFEST_PATH = REPO_ROOT / "data" / "MANIFEST_SHA256.json"
RESULTS_DIR = REPO_ROOT / "results"

# Verified classification for all 69 automated Zero-Basis / HK-WithSubstRepealed entries.
# Tuple: (bucket, repeal_statute_and_date, verification_note, successor_or_savings_ref)
CURATED: dict[tuple[int, str, str, str], tuple[str, str, str, str]] = {
    # --- BUCKET 1: VERIFIED ORPHANS (12 DIV5 + 1 DIV6 = 13) ---
    (7, "8", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 116-260, div. O, title X, §1002(3) (2020-12-27)",
        "4-H Club emblem criminal statute 18 U.S.C. 707 repealed (Clean Up the Code Act); AUTH leaves only 5 U.S.C. 301. Body cites Smith-Lever (7 U.S.C. 341/3221) for general Extension authority, not exclusive emblem control.",
        "5 U.S.C. 301 in AUTH (general Extension: 7 U.S.C. 341/3221)",
    ),
    (7, "623", "DIV5", ""): (
        "bucket2_statutory_savings",
        "Pub. L. 113-79, title II, §2703(a)-(b)(1) (2014-02-07)",
        "WRP/EWRP (16 U.S.C. 3837-3837f) repealed by 2014 Farm Bill (consolidated into ACEP); §2703(b)(1) preserves pre-Feb 7, 2014 easements/contracts.",
        "Pub. L. 113-79 §2703(b)(1) transitional savings provision (ACEP consolidation)",
    ),
    (7, "631", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 104-127, title III, §336(b)(1) (1996-04-04)",
        "Great Plains Conservation Program 16 U.S.C. 590p(b) repealed in 1996 Farm Bill (30 years ago); program replaced by EQIP; transitional pre-1996 contracts have expired.",
        "None (replaced by EQIP under separate authority; legacy contracts expired)",
    ),
    (7, "782", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 116-113, title VI, §601 (2020-01-29)",
        "NAFTA End-Use Certificate Program 19 U.S.C. 3391(f) repealed by USMCA Implementation Act.",
        "None",
    ),
    (28, "7", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 107-273, div. A, title III, §301(c)(2) (2002-11-02)",
        "Rewards for capture of escaped federal prisoners 18 U.S.C. 3059 repealed; only 5 U.S.C. 301 housekeeping remains.",
        "5 U.S.C. 301 only",
    ),
    (29, "1924", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 93-112, title V, §500(a) (1973-09-26)",
        "Vocational Rehabilitation Act §§12-13 (29 U.S.C. 41a, 41b) repealed 53 years ago.",
        "None",
    ),
    (36, "271", "DIV5", ""): (
        "bucket3_silent_recodification",
        "Pub. L. 116-260, div. O, title X, §1002(5) (2020-12-27)",
        "Criminal penalty 18 U.S.C. 711 (66 Stat. 92) repealed in Clean Up the Code Act, but parallel civil/licensing/injunction statutes for Smokey Bear remain fully operational outside the stale 1962 AUTH line.",
        "16 U.S.C. 580p to 580p-4 (operational)",
    ),
    (43, "32", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 97-300, title I, §184(a)(1) (1982-10-13)",
        "Young Adult Conservation Corps (CETA, 29 U.S.C. 801) repealed 44 years ago.",
        "None",
    ),
    (45, "1700", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 111-340, title IV, §401(a) (2010-12-22)",
        "National Commission on Libraries and Information Science (20 U.S.C. 1501-1506) repealed; agency terminated.",
        "None (only 5 U.S.C. 552 FOIA cited)",
    ),
    (45, "1701", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 111-340, title IV, §401(a) (2010-12-22)",
        "NCLIS FOIA procedures (20 U.S.C. 1501-1506 repealed; agency terminated; 5 U.S.C. 552 remains).",
        "5 U.S.C. 552 only (agency terminated)",
    ),
    (46, "47", "DIV5", ""): (
        "bucket3_silent_recodification",
        "Pub. L. 101-595, title VI, §603(5)(A) (1990-11-16)",
        "Former 46 U.S.C. 5115 (chapter-specific rulemaking) repealed as redundant; Title 46 Subtitle II rulemaking centralized in 46 U.S.C. 2103.",
        "46 U.S.C. 2103; ch. 51 (5101-5114, 5116 operational)",
    ),
    (49, "262", "DIV5", ""): (
        "bucket1_verified_orphans",
        "Pub. L. 114-94, div. A, title XI, §11301(c)(1) (2015-12-04)",
        "Rail Line Relocation Capital Grants 49 U.S.C. 20154 repealed in FAST Act (positive law Title 49); no recodification of Part 262.",
        "New separate program CRISI (49 U.S.C. 22907); 49 CFR 1.49 is internal delegation",
    ),
    (7, "6", "DIV6", "A"): (
        "bucket3_silent_recodification",
        "Pub. L. 87-794, title II, §257(e)(1) (1962-10-11)",
        "AUTH cites solely repealed 19 U.S.C. 1365 (inside USLM range s1362...1365), but Subpart A body implements Section 22 of the Agricultural Adjustment Act, which remains fully operational at 7 U.S.C. 624. (Subpart B dairy TRQ is separate and active.)",
        "7 U.S.C. 624 (operational, omitted from AUTH)",
    ),

    # --- BUCKET 2: STATUTORY SAVINGS / CONGRESSIONAL EXTENSIONS (4 DIV5 + 3 DIV6 = 7) ---
    (7, "636", "DIV5", ""): (
        "bucket2_statutory_savings",
        "Pub. L. 113-79, title II, §2707(a) (2014-02-07)",
        "WHIP (16 U.S.C. 3839bb-1) repealed by 2014 Farm Bill with explicit savings clause for pre-2014 contracts.",
        "Pub. L. 113-79 transitional savings provision",
    ),
    (7, "1415", "DIV5", ""): (
        "bucket2_statutory_savings",
        "Pub. L. 113-79, title II, §2705(a) (2014-02-07)",
        "GRP (16 U.S.C. 3838n-3838q) repealed by 2014 Farm Bill with explicit savings clause for pre-2014 contracts/easements.",
        "Pub. L. 113-79 transitional savings provision",
    ),
    (7, "1491", "DIV5", ""): (
        "bucket2_statutory_savings",
        "Pub. L. 113-79, title II, §2704(a) (2014-02-07)",
        "FRPP (16 U.S.C. 3838h-3838i) repealed by 2014 Farm Bill with explicit savings clause for pre-2014 agreements/easements.",
        "Pub. L. 113-79 transitional savings provision",
    ),
    (28, "2", "DIV5", ""): (
        "bucket2_statutory_savings",
        "Pub. L. 98-473, title II, §218(a)(5) (1984-10-12)",
        "U.S. Parole Commission (18 U.S.C. 4203, 4204) repealed by Sentencing Reform Act 1984 but repeatedly extended for pre-1987 offenders.",
        "Congressional Parole Commission extensions (statutory transition)",
    ),
    (33, "151", "DIV6", "C"): (
        "bucket2_statutory_savings",
        "Pub. L. 115-282, title IX, §903(a)(2)(A)(i) (2018-12-04)",
        "Ballast Water (Great Lakes/Hudson, 16 U.S.C. 4711) repealed by VIDA; existing USCG rules stay in force until EPA/USCG replacement.",
        "VIDA interim continuation (33 U.S.C. 1322)",
    ),
    (33, "151", "DIV6", "D"): (
        "bucket2_statutory_savings",
        "Pub. L. 115-282, title IX, §903(a)(2)(A)(i) (2018-12-04)",
        "Ballast Water (Waters of US, 16 U.S.C. 4711) repealed by VIDA; existing USCG rules stay in force until EPA/USCG replacement.",
        "VIDA interim continuation (33 U.S.C. 1322)",
    ),
    (46, "162", "DIV6", "162.060"): (
        "bucket2_statutory_savings",
        "Pub. L. 115-282, title IX, §903(a)(2)(A)(i) (2018-12-04)",
        "Ballast Water Management Systems (16 U.S.C. 4711) repealed by VIDA; existing USCG rules stay in force until replacement.",
        "VIDA interim continuation (33 U.S.C. 1322)",
    ),
}

# --- BUCKET 3: SILENT RECODIFICATION / RECLASSIFICATION WITHOUT USLM 'See...' (46 DIV5 + 2 DIV6 + 1 DIV8 = 49) ---
# Title 22 (10 Parts) & Title 48 (13 Parts) -> 22 U.S.C. 2658 -> 2651a (+ 40:486(c) -> 121(c))
for _p in ["1", "3a", "9b", "16", "19", "21", "91", "101", "133", "191"]:
    if _p == "101":
        CURATED[(22, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Pub. L. 96-465, title II, §2205(1) (1980-10-17)",
            "Foreign Service Act of 1946 §302 (22 U.S.C. 842) repealed and superseded by Foreign Service Act of 1980.",
            "22 U.S.C. ch. 52 (Foreign Service Act of 1980)",
        )
    elif _p == "133":
        CURATED[(22, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Pub. L. 103-236, §162(a) (1994-04-30)",
            "State Dept rule citation 22 U.S.C. 2658 repealed/reorganized; Drug-Free Workplace 41 U.S.C. 701+ recodified in positive law Title 41.",
            "22 U.S.C. 2651a; 41 U.S.C. ch. 81",
        )
    elif _p == "16":
        CURATED[(22, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Pub. L. 103-236, §162(a) (1994) & Pub. L. 96-465, §2205(1) (1980)",
            "Former 22 U.S.C. 2658 (State Dept rulemaking) and former 22 U.S.C. 1037 (Foreign Service grievances) repealed in 1994/1980 reorganizations.",
            "22 U.S.C. 2651a; 22 U.S.C. 4131 et seq. (operational)",
        )
    elif _p == "3a":
        CURATED[(22, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Pub. L. 103-236, §162(a) (1994) & Pub. L. 103-355, §6001(a)(1) (1994)",
            "Cites 22 U.S.C. 2658 (reorganized) and 37 U.S.C. 801 note (base section repealed 1994; standalone Sec. 509, 91 Stat. 859 cited).",
            "22 U.S.C. 2651a; Sec. 509, 91 Stat. 859",
        )
    else:
        CURATED[(22, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Pub. L. 103-236, title I, §162(a) (1994-04-30)",
            "State Dept general rulemaking/delegation 22 U.S.C. 2658 repealed in 1994 reorganization without USLM 'See' link.",
            "22 U.S.C. 2651a",
        )

for _p in ["602", "611", "614", "624", "625", "629", "634", "639", "641", "643", "648", "651", "653"]:
    CURATED[(48, _p, "DIV5", "")] = (
        "bucket3_silent_recodification",
        "Pub. L. 103-236, §162(a) (1994) & Pub. L. 107-217 (2002)",
        "State Dept acquisition Part cites former 22 U.S.C. 2658 and former 40 U.S.C. 486(c).",
        "22 U.S.C. 2651a; 40 U.S.C. 121(c)",
    )

# Title 36 (7 Parts) -> Pub. L. 113-287 (Title 54 positive-law recodification, 2014)
for _p in ["8", "25", "60", "61", "68", "72", "78"]:
    CURATED[(36, _p, "DIV5", "")] = (
        "bucket3_silent_recodification",
        "Pub. L. 113-287, §7 (2014-12-19)",
        "Title 54 positive-law recodification; neighboring sections carry USLM 'See Title 54' links, but cited stubs (9a/470a/h-5/o/w/x/2514) omit it.",
        "Title 54 U.S.C. (positive law)",
    )

# Title 28 (7 DIV5 + 2 DIV6) -> Title 34 editorial reclassification (2017)
for _p in ["18", "20", "22", "33", "34", "81", "91", "92"]:
    if _p == "81":
        CURATED[(28, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Title 34 reclass. (2017) & Pub. L. 110-401, §501(b)(1) (2008-10-13)",
            "42 U.S.C. 13031 transferred to Title 34 (child abuse reporting); 42 U.S.C. 13032 repealed in 2008 and replaced by provider reporting statute in Title 18.",
            "34 U.S.C. 20341; 18 U.S.C. 2258A (operational)",
        )
    elif _p == "92":
        CURATED[(28, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Editorial reclassification to Title 34 (2017)",
            "42 U.S.C. 13811-13812 and 14091-14102 transferred/omitted to Title 34; two repealed stubs (14100, 14102) sit inside the range.",
            "Title 34 U.S.C. (incl. 34 U.S.C. 10381 COPS)",
        )
    else:
        CURATED[(28, _p, "DIV5", "")] = (
            "bucket3_silent_recodification",
            "Editorial reclassification to Title 34 (2017)",
            "Former Title 42 crime/justice provisions (3701+, 5601+, 13701+) transferred to Title 34; broad et seq./range caught older repealed stubs.",
            "Title 34 U.S.C.",
        )
CURATED[(28, "42", "DIV6", "D")] = (
    "bucket3_silent_recodification",
    "Editorial reclassification to Title 34 (2017)",
    "Subpart D cites 42 U.S.C. 3701 et seq., editorially reclassified to Title 34.",
    "Title 34 U.S.C.",
)
CURATED[(28, "91", "DIV6", "C")] = (
    "bucket3_silent_recodification",
    "Editorial reclassification to Title 34 (2017)",
    "Subpart C cites 42 U.S.C. 13701 et seq., editorially reclassified to Title 34.",
    "Title 34 U.S.C.",
)

# Tribal Self-Governance (2 Parts) -> transferred inside Title 25 (ch. 46, §5301+)
CURATED[(25, "900", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Editorial reclassification within Title 25 (2016)",
    "25 U.S.C. 450f et seq. transferred within Title 25; repealed hits came from surrounding legacy range.",
    "25 U.S.C. 5301 et seq.",
)
CURATED[(42, "137", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Editorial reclassification within Title 25 (2016)",
    "25 U.S.C. 458 et seq. transferred within Title 25; repealed hits came from surrounding legacy range.",
    "25 U.S.C. 5301 et seq.",
)

# Remaining singletons in Bucket 3
CURATED[(5, "9302", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Pub. L. 116-283, div. A, title XVIII, §1806(d) (2021-01-01)",
    "Cites 10 U.S.C. 2302 note (plus Pub. L. 110-181 §§842, 1229); Title 10 acquisition reorganized in FY2021 NDAA.",
    "Pub. L. 110-181 §§842/1229; Title 10 reorganized",
)
CURATED[(25, "122", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Pub. L. 106-462, §106(a)(1) (2000-11-07)",
    "Cites 25 U.S.C. 331 note (General Allotment Act repealed 2000); actual Osage statutes are standalone 86 Stat. 1295, 98 Stat. 3103.",
    "86 Stat. 1295; 98 Stat. 3103",
)
CURATED[(25, "158", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Pub. L. 106-462, §106(a)(1) (2000-11-07)",
    "Cites 25 U.S.C. 331 note alongside 62 Stat. 18 (standalone Osage Act) and 5 U.S.C. 301.",
    "62 Stat. 18; 5 U.S.C. 301",
)
CURATED[(32, "142", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Pub. L. 114-328, div. A, title IX, §901(a)(1) (2016-12-23)",
    "Former 10 U.S.C. 133 (USD AT&L) repealed when role split into 10 U.S.C. 133a and 133b.",
    "10 U.S.C. 133a / 133b",
)
CURATED[(36, "704", "DIV8", "§ 704.1")] = (
    "bucket3_silent_recodification",
    "Pub. L. 104-285, title I, §114 (1996-10-11)",
    "National Film Registry former 2 U.S.C. 179 replaced by National Film Preservation Act of 1996.",
    "2 U.S.C. 179l et seq.",
)
CURATED[(42, "2a", "DIV5", "")] = (
    "bucket3_silent_recodification",
    "Pub. L. 106-310, div. B, title XXXII, §3201(b)(1) (2000-10-17)",
    "Former 42 U.S.C. 242a(a) repealed; research-subject confidentiality certificates live under 42 U.S.C. 241(d).",
    "42 U.S.C. 241(d)",
)
CURATED[(42, "64a", "DIV5", "")] = (
    "bucket1_verified_orphans",
    "Pub. L. 106-310, div. B, title XXXII, §3201(b)(1) (2000-10-17)",
    "Clinical mental-health traineeship service-payback program (42 U.S.C. 242a, Pub. L. 96-398) repealed by Children's Health Act of 2000; unlike 42 CFR 2a confidentiality certificates (moved to 42 U.S.C. 241(d)), traineeship payback was terminated.",
    "None (no payback successor found; legacy 1980s-2000 obligations expired)",
)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(path: Path, headers: list[str], rows: list[list]) -> dict:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)
    return {"file": path.name, "rows": len(rows), "bytes": path.stat().st_size, "sha256": sha256_file(path)}


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(IN_JSON.read_text(encoding="utf-8"))
    titles_meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    title_names = {int(t["number"]): t["name"] for t in titles_meta["titles"]}
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}

    all_hi = []
    for r in data["high_interest_div5"]:
        all_hi.append((r, (int(r["title"]), str(r["part"]), "DIV5", "")))
    for r in data["high_interest_sub"]:
        all_hi.append((r, (int(r["title"]), str(r["part"]), str(r["level"]), str(r.get("sub_n", "")))))

    # Strict 1:1 assertion: no unclassified hit, no stale curated key!
    seen_keys = {k for _, k in all_hi}
    missing = sorted(seen_keys - set(CURATED.keys()))
    extra = sorted(set(CURATED.keys()) - seen_keys)
    if missing or extra:
        raise RuntimeError(f"CURATED mismatch! missing={missing} | extra={extra}")

    buckets: dict[str, list[list]] = {
        "bucket1_verified_orphans": [],
        "bucket2_statutory_savings": [],
        "bucket3_silent_recodification": [],
    }
    common_headers = [
        "cfr_title", "cfr_title_name", "cfr_part", "xml_level", "sub_id",
        "section_count", "heading", "auto_bucket", "auth_text",
        "repealed_subst_count", "positive_law_count", "non_positive_law_count",
        "savings_flag_in_cfr", "repeal_statute_and_date", "verification_note",
        "successor_or_savings_ref",
    ]
    for r, key in sorted(all_hi, key=lambda x: (x[1][0], x[1][1].zfill(5), x[1][2], x[1][3])):
        bname, stat_dt, note, succ = CURATED[key]
        pl, npl = r["rep_subst_pos_vs_nonpos"]
        sav_flag = r.get("savings", {}).get("strong_savings_flag", False)
        buckets[bname].append([
            key[0], title_names.get(key[0], ""), key[1], key[2], key[3],
            r.get("sec_count", 0), r.get("head", ""), r["bucket"], r["auth_text"],
            r["rep_subst_count"], pl, npl, sav_flag, stat_dt, note, succ,
        ])

    # Bucket 4: Editorial-Drift (all 1,366 DIV5 rows)
    b4_headers = [
        "cfr_title", "cfr_title_name", "cfr_part", "section_count", "heading",
        "drift_bucket", "living_subst_count", "savings_flag_in_cfr",
        "rep_recod_examples", "editorial_statuses", "missing_cits",
        "literal_single_subst_repealed", "literal_single_recodified", "auth_text_snippet",
    ]
    b4_rows = []
    for r in sorted(data["drift_rows_div5"], key=lambda x: (int(x["title"]), str(x["part"]).zfill(5), x["bucket"])):
        b4_rows.append([
            r["title"], title_names.get(int(r["title"]), ""), r["part"],
            r["sec_count"], r["head"], r["bucket"], r["living_subst_count"],
            r["savings_strong"],
            json.dumps(r["rep_recod_sample"], ensure_ascii=False),
            json.dumps(r["editorial_statuses"], ensure_ascii=False),
            json.dumps(r["missing_cits"], ensure_ascii=False),
            json.dumps(r["literal_single_subst_rep"], ensure_ascii=False),
            json.dumps(r["literal_single_recod"], ensure_ascii=False),
            r["auth_text"],
        ])

    # Per-title summary CSV (all 50 CFR titles)
    pt_headers = [
        "cfr_title", "cfr_title_name", "reserved", "xml_bytes", "sections",
        "clean_active", "reserved_parts", "mixed_parts",
        "editorial_drift_recod_only", "editorial_drift_status_only",
        "editorial_drift_unresolved_only", "editorial_drift_with_living",
        "housekeeping_pure_admin", "housekeeping_with_drift",
        "housekeeping_with_subst_repealed", "zero_basis_raw",
        "no_usc_other_auth", "no_usc_chapter_level", "no_usc_unparsed",
        "chapter_level_with_housekeeping", "chapter_level_with_drift",
        "active_no_div5_auth", "continuation_no_auth",
        "mixed_true_literal_subst_repealed",
        "verified_bucket1_orphans_div5", "verified_bucket2_savings_div5",
        "verified_bucket3_silent_recod_div5",
    ]
    b_div5_by_t = {}
    for (_, (t, part_num, lvl, _)) in all_hi:
        if lvl != "DIV5":
            continue
        bn = CURATED[(t, part_num, lvl, "")][0]
        b_div5_by_t.setdefault(t, {"bucket1_verified_orphans": 0, "bucket2_statutory_savings": 0, "bucket3_silent_recodification": 0})
        b_div5_by_t[t][bn] += 1

    pt_rows = []
    for t in range(1, 51):
        name = title_names.get(t, "")
        s = data["per_title_summary"].get(str(t))
        if not s:
            pt_rows.append([t, name, True, 0, 0] + [0] * (len(pt_headers) - 5))
            continue
        dc = s["div5_counts"]
        zb_raw = (
            dc.get("Zero-Basis_Substantive", 0)
            + dc.get("Zero-Basis_Substantive_WithOtherAuth", 0)
            + dc.get("Zero-Basis_Substantive_PlusOther", 0)
        )
        bt = b_div5_by_t.get(t, {})
        pt_rows.append([
            t, name, False, s["bytes"], s["sections"],
            dc.get("Clean-Active", 0), dc.get("Reserved-Part", 0),
            dc.get("Mixed_SubstRepealedWithLiving", 0),
            dc.get("Editorial-Drift_RecodifiedOnly", 0),
            dc.get("Editorial-Drift_StatusOnly", 0),
            dc.get("Editorial-Drift_UnresolvedOnly", 0),
            dc.get("Editorial-Drift_WithLiving", 0),
            dc.get("Housekeeping-Only_PureAdmin", 0),
            dc.get("Housekeeping-Only_WithDrift", 0),
            dc.get("Housekeeping-Only_WithSubstRepealed", 0),
            zb_raw,
            dc.get("No-USC-OtherAuth", 0),
            dc.get("No-USC-ChapterLevel", 0),
            dc.get("No-USC-Unparsed", 0),
            dc.get("Chapter-Level_WithHousekeeping", 0),
            dc.get("Chapter-Level_WithDrift", 0),
            dc.get("Active-NoDIV5AUTH", 0),
            dc.get("Continuation-NoAUTH", 0),
            s.get("mixed_lit_subst_parts", 0),
            bt.get("bucket1_verified_orphans", 0),
            bt.get("bucket2_statutory_savings", 0),
            bt.get("bucket3_silent_recodification", 0),
        ])

    csv_manifest = [
        write_csv(RESULTS_DIR / "bucket1_verified_orphans.csv", common_headers, buckets["bucket1_verified_orphans"]),
        write_csv(RESULTS_DIR / "bucket2_statutory_savings.csv", common_headers, buckets["bucket2_statutory_savings"]),
        write_csv(RESULTS_DIR / "bucket3_silent_recodification.csv", common_headers, buckets["bucket3_silent_recodification"]),
        write_csv(RESULTS_DIR / "bucket4_editorial_drift.csv", b4_headers, b4_rows),
        write_csv(RESULTS_DIR / "per_title_summary.csv", pt_headers, pt_rows),
    ]

    summary = {
        "meta": data["meta"],
        "source_manifest_summary": {
            "usc_release_point": manifest.get("usc_release_point"),
            "ecfr_reserved_titles": manifest.get("ecfr_reserved_titles"),
            "file_count": manifest.get("file_count"),
            "total_bytes": manifest.get("total_bytes"),
        },
        "div5_bucket_counts": data["div5_bucket_counts"],
        "sub_auth_bucket_counts": data["sub_auth_bucket_counts"],
        "editorial_drift_overlay": data["editorial_drift_overlay"],
        "verified_four_buckets": {
            "bucket1_verified_orphans_total": len(buckets["bucket1_verified_orphans"]),
            "bucket1_div5": sum(1 for r in buckets["bucket1_verified_orphans"] if r[3] == "DIV5"),
            "bucket1_sub": sum(1 for r in buckets["bucket1_verified_orphans"] if r[3] != "DIV5"),
            "bucket2_statutory_savings_total": len(buckets["bucket2_statutory_savings"]),
            "bucket2_div5": sum(1 for r in buckets["bucket2_statutory_savings"] if r[3] == "DIV5"),
            "bucket2_sub": sum(1 for r in buckets["bucket2_statutory_savings"] if r[3] != "DIV5"),
            "bucket3_silent_recodification_total": len(buckets["bucket3_silent_recodification"]),
            "bucket3_div5": sum(1 for r in buckets["bucket3_silent_recodification"] if r[3] == "DIV5"),
            "bucket3_sub": sum(1 for r in buckets["bucket3_silent_recodification"] if r[3] != "DIV5"),
            "bucket4_editorial_drift_div5_rows": len(b4_rows),
        },
        "sub_repealed_hits_count": len(data["sub_repealed_hits"]),
        "output_csv_checksums": csv_manifest,
    }
    (RESULTS_DIR / "summary_50titles.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    # Also retain compact auditable JSON of all 69 raw candidate hits
    (RESULTS_DIR / "raw_69_candidates.json").write_text(
        json.dumps({"high_interest_div5": data["high_interest_div5"], "high_interest_sub": data["high_interest_sub"]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("EXPORTED FOUR-BUCKET CSVs + SUMMARY:")
    for cm in csv_manifest:
        print(f"  {cm['file']}: {cm['rows']} rows ({cm['bytes']:,} bytes) sha256={cm['sha256'][:16]}...")
    print("VERIFIED FOUR BUCKETS:", json.dumps(summary["verified_four_buckets"], indent=2))


if __name__ == "__main__":
    main()
