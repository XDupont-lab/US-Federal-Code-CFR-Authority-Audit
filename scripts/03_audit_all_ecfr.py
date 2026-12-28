#!/usr/bin/env python3
"""
03_audit_all_ecfr.py — Full 50-title eCFR vs U.S. Code 119-154 authority audit.

Incorporates all five filter rules and all parser fixes:
- Fix 1: USLM '...' range expansion + natural-key range_spans fallback.
- Fix 2: appendix_meta (incl. Title 5 Appendix recodification under Pub. L. 117-286).
- Fix 3: Act-section stop boundaries + exact subsection boundary matching.
- Fix 4 (final): '&' treated as citation separator (e.g., 36 CFR 230: "2103(d) & 2109(e)").
- Fix 5 (final): double-hyphenated range splitting (e.g., 7 CFR 1470: "3839aa-21-3839aa-25")
  + tracks resolved_kind so hyphenated ranges are never miscounted as literal single citations.
- Rule 5: repealed-by-reenactment ('repealed_recodified') routed to Editorial-Drift, not Zero-Basis.
- Extra: captures full Editorial-Drift overlay without discarding citation rot.
"""
from __future__ import annotations

import gc
import json
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ECFR_DIR = REPO_ROOT / "data" / "raw" / "ecfr_xml"
DB_PATH = REPO_ROOT / "intermediate" / "usc_index_v2.sqlite"
OUT_JSON = REPO_ROOT / "intermediate" / "ecfr50_audit_result.json"

DASH_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
WS_RE = re.compile(r"\s+")

STRICT_HOUSEKEEPING = {("5", "301")}
BROAD_PROCEDURAL = {
    ("5", "301"),
    ("5", "551"), ("5", "552"), ("5", "552a"), ("5", "553"),
    ("5", "554"), ("5", "555"), ("5", "556"), ("5", "557"),
    ("5", "558"), ("5", "559"),
    ("5", "701"), ("5", "702"), ("5", "703"), ("5", "704"),
    ("5", "705"), ("5", "706"),
    ("28", "509"), ("28", "510"), ("28", "534"), ("28", "2461"),
    ("31", "3717"), ("31", "9701"),
    *(("44", str(x)) for x in range(3501, 3522)),
}

NON_USC_PAT = re.compile(
    r"\b(?:Pub\.?\s*L\.?|Public\s+Law|P\.?L\.?\s+\d|"
    r"Stat\.?\s+\d|\d+\s+Stat\.?|"
    r"Reorganization\s+Plan|Reorg\.?\s+Plan|"
    r"E\.?O\.?\s+\d{4,5}|Executive\s+Order\s+\d{4,5}|"
    r"Pres\.?\s*Proc\.?|Proclamation\s+\d+|"
    r"Pres\.?\s*Mem\.?|Memorandum\s+of|"
    r"Act\s+of\s+(?:18|19|20)\d\d|"
    r"Clean\s+Air\s+Act|Clean\s+Water\s+Act|"
    r"Federal\s+Water\s+Pollution|Safe\s+Drinking\s+Water|"
    r"Solid\s+Waste\s+Disposal|Resource\s+Conservation|"
    r"CERCLA|FIFRA|TSCA|FWPCA|CAA|CWA|RCRA|SDWA|FFDCA|FACA|"
    r"Atomic\s+Energy\s+Act|Noise\s+Control\s+Act|Marine\s+Protection|"
    r"Comprehensive\s+Environmental|Uniform\s+Relocation|"
    r"National\s+Environmental\s+Policy|Social\s+Security\s+Act|"
    r"Immigration\s+and\s+Nationality|Internal\s+Revenue\s+Code|"
    r"Merchant\s+Marine\s+Act|Tariff\s+Act)\b",
    re.I,
)

SAVINGS_PAT = re.compile(
    r"\b(?:savings?\s+clause|grandfather\w*|prior\s+to|"
    r"as\s+in\s+effect|formerly|former\s+(?:part|section|title)|"
    r"transition\w*|legacy|sunset|phase[d-]?\s*out|"
    r"issued\s+before|approved\s+before|effective\s+before|"
    r"existing\s+permits?\s+issued|no\s+longer\s+in\s+effect|"
    r"repealed\s+(?:statute|section|act|law)|savings\s+provision)\b",
    re.I,
)

USC_START_RE = re.compile(r"\b(\d{1,2})\s*U\.?\s*S\.?\s*C\.?(?:A\.?)?\s*", re.I)

SEG_STOP_RE = re.compile(
    r"(?:\b(?:unless\s+otherwise|as\s+amended|Pub\.?\s*L\.?|Public\s+Law|P\.?L\.?\s+\d|"
    r"E\.?O\.?|Executive\s+Order|Reorg(?:anization)?\.?\s*Plan|"
    r"Pres\.?\s*(?:Proc|Mem)|Proclamation|"
    r"also\s+\d+\s+CFR|\d+\s+CFR|\d+\s+Stat\.?|\d+\s+FR\s|"
    r"secs?\.?\s+\d|sections?\s+\d|"
    r"of\s+the\s+[A-Z]|"
    r"effective\s+date|see\s+also|implemented\s+at)\b)",
    re.I,
)


def norm(s: str) -> str:
    return WS_RE.sub(" ", DASH_RE.sub("-", s)).strip()


def sec_sort_key(sec_norm: str) -> tuple[int, str, int, str]:
    s = DASH_RE.sub("-", sec_norm.strip().lower())
    m = re.match(r"^(\d+)([a-z]*)(?:-(\d+))?(.*)$", s)
    if not m:
        return (10**9, s, 0, "")
    return (int(m.group(1)), m.group(2) or "", int(m.group(3)) if m.group(3) else -1, m.group(4) or "")


def load_usc_index():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    by_title: dict[str, list[dict]] = defaultdict(list)
    for row in con.execute("SELECT * FROM sections ORDER BY title, ord"):
        d = dict(row)
        by_key[(d["title"], d["sec_norm"])].append(d)
        if d["is_range_member"] == 0:
            by_title[d["title"]].append(d)

    spans_by_title: dict[str, list[tuple]] = defaultdict(list)
    for row in con.execute("SELECT * FROM range_spans"):
        d = dict(row)
        ka = (d["a_n"], d["a_alpha"], d["a_sub"], d["a_rest"])
        kb = (d["b_n"], d["b_alpha"], d["b_sub"], d["b_rest"])
        spans_by_title[d["title"]].append((ka, kb, d))

    sub_by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in con.execute("SELECT * FROM sub_statuses"):
        sub_by_key[(row["title"], row["sec_norm"])].append(dict(row))

    app_meta: dict[str, dict] = {}
    for row in con.execute("SELECT * FROM appendix_meta"):
        d = dict(row)
        code = d["title_code"].lstrip("0") or d["title_code"]
        app_meta[code.lower()] = d

    con.close()
    return by_key, by_title, spans_by_title, sub_by_key, app_meta


def parse_usc_citations(raw_auth: str) -> tuple[list[dict], list[str], bool, bool]:
    txt = norm(raw_auth)
    txt = re.sub(r"^Authority\s*:\s*", "", txt, flags=re.I)
    non_usc = sorted(set(m.group(0) for m in NON_USC_PAT.finditer(txt)))
    citations: list[dict] = []
    has_app = False
    has_skipped_chapter = False

    matches = list(USC_START_RE.finditer(txt))
    for i, m in enumerate(matches):
        title = m.group(1).lstrip("0") or "0"
        t_int = int(title)
        if t_int < 1 or t_int > 54:
            continue
        seg_start = m.end()
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(txt)
        seg = txt[seg_start:seg_end]

        if ";" in seg:
            seg = seg.split(";", 1)[0]
        # Skip chapter-level citations (e.g., "47 U.S.C. chs. 1, 2, 3, 5, 9, 13" or "49 U.S.C. chapter 401")
        if re.match(r"^(?:chs?\.?|chapters?)\b", seg, flags=re.I):
            has_skipped_chapter = True
            continue
        # Stop at an unmatched ')' when the citation sat inside parentheses, e.g., "(68A Stat. 917, 26 U.S.C. 7805) IRC..."
        depth = 0
        cut_idx = None
        for idx_ch, ch in enumerate(seg):
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    cut_idx = idx_ch
                    break
                depth -= 1
        if cut_idx is not None:
            seg = seg[:cut_idx]
        lead_sec = re.match(r"^(?:sections?|secs?\.?|§§?)\s*", seg, flags=re.I)
        prefix_len = lead_sec.end() if lead_sec else 0
        stop_m = SEG_STOP_RE.search(seg[prefix_len:])
        if stop_m:
            seg = seg[: prefix_len + stop_m.start()]
        seg = re.sub(r"\.\s+[A-Z].*$", "", seg)
        # Drop parenthetical prose (e.g., "(formerly sec. 165 ...)") without touching subsections "(a)(1)"
        seg = re.sub(r"\((?![0-9a-zA-Z]{1,4}\))[^)]*(?:\)|$)", "", seg)
        seg = seg.strip(" ,.;:()")
        if not seg:
            continue

        if re.match(r"^app\.?\b", seg, flags=re.I):
            has_app = True
            ma = re.match(r"^app\.?(?:\s*(?:§+\s*)?(\d+[a-zA-Z0-9-]*))?", seg, flags=re.I)
            sec_a = ma.group(1).lower() if ma and ma.group(1) else None
            citations.append({
                "kind": "app", "title": f"{title}a", "start": sec_a, "end": None,
                "start_sub": None, "is_note": False, "et_seq": False,
                "raw": f"{title} U.S.C. {seg[:60]}",
            })
            continue

        # Fix 4: split on comma, 'and', AND ampersand '&' (e.g. "2103(d) & 2109(e)")
        parts = re.split(r"\s*,\s*|\s+\band\b\s+|\s*&\s*", seg)
        merged: list[str] = []
        for p in parts:
            ps = p.strip(" .")
            if not ps:
                continue
            if re.match(r"^(?:note|notes|nt\.?|et\.?\s*seq\.?)$", ps, flags=re.I) and merged:
                merged[-1] = merged[-1] + " " + ps
            elif re.match(r"^\([a-zA-Z0-9]{1,4}\)$", ps) and merged:
                merged[-1] = merged[-1] + ps
            else:
                merged.append(ps)

        for tok in merged:
            if re.match(r"^(?:chs?\.?|chapters?)\b", tok, flags=re.I):
                has_skipped_chapter = True
                continue
            tok_clean = re.sub(r"^(?:sections?|secs?\.?|§§?)\s*", "", tok, flags=re.I).strip().rstrip("). ")
            if tok_clean.count("(") > tok_clean.count(")"):
                tok_clean += ")" * (tok_clean.count("(") - tok_clean.count(")"))
            if not re.match(r"^\d", tok_clean):
                continue

            # Explicit 'to' / 'through' range
            im = re.match(
                r"^(?P<s1>\d+[a-zA-Z0-9-]*?)(?P<sub1>(?:\([a-zA-Z0-9]+\))*)"
                r"(?:\s*(?P<note>nt\.?|notes?))?"
                r"(?:\s+(?P<kw>to|through)\s+(?P<s2>\d+[a-zA-Z0-9-]*)(?P<sub2>(?:\([a-zA-Z0-9]+\))*))?"
                r"(?:\s*(?P<etseq>et\.?\s*seq\.?))?$",
                tok_clean,
                flags=re.I,
            )
            if im:
                s1 = im.group("s1").lower()
                s2 = im.group("s2").lower() if im.group("s2") else None
                sub1 = im.group("sub1") or None
                is_note = bool(im.group("note"))
                et_seq = bool(im.group("etseq"))
                kind = "range" if s2 else ("et_seq" if et_seq else "single")
                citations.append({
                    "kind": kind, "title": title, "start": s1, "end": s2,
                    "start_sub": sub1, "is_note": is_note, "et_seq": et_seq,
                    "raw": f"{title} U.S.C. {tok_clean[:70]}",
                })
                continue

            fm = re.match(r"^(?P<s1>\d+[a-zA-Z0-9-]*)(?P<sub1>(?:\([a-zA-Z0-9]+\))*)", tok_clean)
            if fm:
                rest = tok_clean[fm.end():]
                et_s = bool(re.search(r"et\.?\s*seq", rest, re.I))
                is_nt = bool(re.search(r"\b(?:notes?|nt\.?)\b", rest, re.I))
                if len(rest.strip()) <= 25:
                    citations.append({
                        "kind": "et_seq" if et_s else "single", "title": title,
                        "start": fm.group("s1").lower(), "end": None,
                        "start_sub": fm.group("sub1") or None, "is_note": is_nt,
                        "et_seq": et_s, "raw": f"{title} U.S.C. {tok_clean[:70]}",
                    })

    return citations, non_usc, has_app, has_skipped_chapter


def lookup_single_or_span(t: str, s: str, by_key: dict, spans_by_title: dict) -> list[dict]:
    rows = by_key.get((t, s))
    if rows:
        # Prefer standalone section elements (is_range_member == 0) over expanded range members
        # (prevents repealed prior ranges such as 26:4220...4225 overriding live 26:4221-4225).
        standalone = [r for r in rows if r.get("is_range_member", 0) == 0]
        return list(standalone if standalone else rows)
    m_nt = re.match(r"^([0-9a-z-]+?)nt$", s)
    if m_nt and (t, m_nt.group(1)) in by_key:
        rows_nt = by_key[(t, m_nt.group(1))]
        standalone_nt = [r for r in rows_nt if r.get("is_range_member", 0) == 0]
        return list(standalone_nt if standalone_nt else rows_nt)
    k = sec_sort_key(s)
    hits = []
    for ka, kb, d in spans_by_title.get(t, []):
        if ka <= k <= kb:
            hits.append({
                "title": d["title"], "sec_norm": s, "identifier": d["identifier"],
                "status": d["status"], "repeal_kind": d["repeal_kind"],
                "recod_target": d["recod_target"], "heading": d["heading"],
                "is_positive_law": d["is_positive_law"], "chapter_id": None, "ord": -1,
            })
    return hits


def resolve_citation(cit: dict, by_key, by_title, spans_by_title, sub_by_key, app_meta) -> dict:
    t = cit["title"]
    s1 = cit["start"]
    s2 = cit["end"]
    kind = cit["kind"]

    if kind == "app":
        if s1 and (t, s1) in by_key:
            return {"cit": cit, "resolution": "resolved", "resolved_kind": "app", "sections": by_key[(t, s1)], "sub_hits": [], "approx": False}
        am = app_meta.get(t)
        if am:
            return {
                "cit": cit, "resolution": "appendix_meta", "resolved_kind": "app",
                "sections": [{
                    "title": t, "sec_norm": "app", "identifier": f"/us/usc/t{t}",
                    "status": "recodified_appendix" if am["title_status"] == "repealed" else "appendix_active",
                    "repeal_kind": "repealed_recodified" if am["title_status"] == "repealed" else None,
                    "recod_target": f"Appendix {am['source_file']} status={am['title_status']}",
                    "heading": f"Title {t} Appendix ({am['note']})",
                    "is_positive_law": 1 if t == "5a" else 0,
                }],
                "sub_hits": [], "approx": False,
            }
        return {"cit": cit, "resolution": "missing", "resolved_kind": "app", "sections": [], "sub_hits": [], "approx": False}

    # Fix 5: robust split of hyphenated ranges including double-hyphenated IDs like '3839aa-21-3839aa-25'.
    # Check ALL '-' split points in order of quality:
    # (1) exact key match on BOTH left and right;
    # (2) span/key match on BOTH left and right (preferring longer/balanced splits where right starts with same digit prefix or >= 2 digits);
    # (3) single-side match with >= 2 digit right side.
    if kind in ("single", "et_seq") and s1 and "-" in s1 and (t, s1) not in by_key:
        idxs = [i for i, ch in enumerate(s1) if ch == "-"]
        best_pair = None
        # Pass 1: exact by_key on both sides
        for idx in idxs:
            left, right = s1[:idx], s1[idx + 1:]
            if (t, left) in by_key and (t, right) in by_key:
                best_pair = (left, right)
                break
        # Pass 2: lookup_single_or_span on both sides
        if best_pair is None:
            for idx in idxs:
                left, right = s1[:idx], s1[idx + 1:]
                if left and right and re.match(r"^\d", right):
                    if lookup_single_or_span(t, left, by_key, spans_by_title) and lookup_single_or_span(t, right, by_key, spans_by_title):
                        best_pair = (left, right)
                        break
        # Pass 3: avoid trapping "3839aa-21-3839aa-25" on partial left — only split if neither side contains a redundant trailing hyphen-number range
        if best_pair is None and not lookup_single_or_span(t, s1, by_key, spans_by_title):
            for idx in idxs:
                left, right = s1[:idx], s1[idx + 1:]
                if left and right and len(right) >= 2 and re.match(r"^\d", right) and "-" not in right:
                    if lookup_single_or_span(t, left, by_key, spans_by_title) or lookup_single_or_span(t, right, by_key, spans_by_title):
                        best_pair = (left, right)
                        break
        if best_pair:
            s1, s2 = best_pair
            kind = "range"

    sub_hits = []
    approx = False
    secs: list[dict] = []

    if kind == "range" and s1 and s2:
        lrows = lookup_single_or_span(t, s1, by_key, spans_by_title)
        rrows = lookup_single_or_span(t, s2, by_key, spans_by_title)
        l_ord = [r["ord"] for r in lrows if r.get("ord", -1) >= 0]
        r_ord = [r["ord"] for r in rrows if r.get("ord", -1) >= 0]
        if l_ord and r_ord:
            lo, hi = min(l_ord[0], r_ord[-1]), max(l_ord[0], r_ord[-1])
            secs = [r for r in by_title.get(t, []) if lo <= r["ord"] <= hi]
        else:
            approx = True
            m1, m2 = re.match(r"^(\d+)", s1), re.match(r"^(\d+)", s2)
            if m1 and m2:
                lo_n, hi_n = min(int(m1.group(1)), int(m2.group(1))), max(int(m1.group(1)), int(m2.group(1)))
                for r in by_title.get(t, []):
                    mr = re.match(r"^(\d+)", r["sec_norm"])
                    if mr and lo_n <= int(mr.group(1)) <= hi_n:
                        secs.append(r)
            if not secs:
                secs = lrows + rrows

    elif kind == "et_seq" and s1:
        rows = lookup_single_or_span(t, s1, by_key, spans_by_title)
        if rows:
            start_r = rows[0]
            cid = start_r.get("chapter_id")
            if cid and start_r.get("ord", -1) >= 0:
                secs = [r for r in by_title.get(t, []) if r["chapter_id"] == cid and r["ord"] >= start_r["ord"]]
            else:
                secs = rows
                approx = True
        else:
            approx = True

    elif s1:
        secs = lookup_single_or_span(t, s1, by_key, spans_by_title)
        if cit.get("start_sub") and secs:
            sub_str = cit["start_sub"].lower()
            for sh in sub_by_key.get((t, s1), []):
                marker = f"/s{s1}/"
                if marker not in sh["sub_identifier"].lower():
                    continue
                sub_part = sh["sub_identifier"].lower().split(marker, 1)[1]
                norm_sub = "(" + ")(".join(p for p in sub_part.split("/") if p) + ")"
                if norm_sub == sub_str or norm_sub.startswith(sub_str + "("):
                    sub_hits.append(sh)

    if not secs:
        return {"cit": cit, "resolution": "missing", "resolved_kind": kind, "sections": [], "sub_hits": sub_hits, "approx": approx}

    return {"cit": cit, "resolution": "resolved", "resolved_kind": kind, "sections": secs, "sub_hits": sub_hits, "approx": approx}


def classify_auth_block(auth_text: str, by_key, by_title, spans_by_title, sub_by_key, app_meta) -> dict[str, Any]:
    citations, non_usc, has_app, has_skipped_chapter = parse_usc_citations(auth_text)
    resolved = [resolve_citation(c, by_key, by_title, spans_by_title, sub_by_key, app_meta) for c in citations]

    seen_secs: dict[tuple[str, str], dict] = {}
    literal_single_subst_rep = []
    literal_single_recod = []
    missing_cits = []
    note_cits = []
    sub_repealed = []
    approx_count = 0
    has_appendix_recod = False

    for res in resolved:
        cit = res["cit"]
        rkind = res["resolved_kind"]
        if res["approx"]:
            approx_count += 1
        if res["resolution"] == "missing":
            missing_cits.append(cit["raw"])
            continue
        if res["resolution"] == "appendix_meta":
            s = res["sections"][0]
            if s["status"] == "recodified_appendix":
                has_appendix_recod = True
            seen_secs[(s["title"], s["sec_norm"])] = s
            continue
        if cit["is_note"]:
            note_cits.append(cit["raw"])
        for sh in res["sub_hits"]:
            if sh["sub_status"] == "repealed":
                sub_repealed.append(sh)
        for s in res["sections"]:
            seen_secs[(s["title"], s["sec_norm"])] = s
        # Fix 5: check resolved_kind == 'single' (NOT cit['kind']) so hyphen ranges are excluded!
        if rkind == "single" and not cit["is_note"]:
            for s in res["sections"]:
                if s["status"] == "repealed":
                    item = [
                        s["title"], s["sec_norm"], s["is_positive_law"],
                        s.get("repeal_kind"), (s.get("recod_target") or "")[:120],
                        (s.get("heading") or "")[:120],
                    ]
                    if s.get("repeal_kind") == "repealed_recodified":
                        if item not in literal_single_recod:
                            literal_single_recod.append(item)
                    else:
                        if item not in literal_single_subst_rep:
                            literal_single_subst_rep.append(item)

    living_subst, living_strict_hk, living_broad_proc = [], [], []
    rep_subst, rep_recod, editorial_secs = [], [], []

    for (t, s), info in seen_secs.items():
        st = info["status"]
        if st in ("operational", "appendix_active"):
            if (t, s) in STRICT_HOUSEKEEPING:
                living_strict_hk.append(info)
            elif (t, s) in BROAD_PROCEDURAL:
                living_broad_proc.append(info)
            else:
                living_subst.append(info)
        elif st == "repealed":
            if info.get("repeal_kind") == "repealed_recodified":
                rep_recod.append(info)
            else:
                rep_subst.append(info)
        else:
            editorial_secs.append(info)

    has_liv_sub = bool(living_subst)
    has_liv_hk = bool(living_strict_hk or living_broad_proc)
    has_rs = bool(rep_subst)
    has_rr = bool(rep_recod)
    has_ed = bool(editorial_secs) or has_appendix_recod
    has_miss = bool(missing_cits)

    if not citations:
        if has_skipped_chapter:
            bucket = "No-USC-ChapterLevel"
        else:
            bucket = "No-USC-OtherAuth" if non_usc else "No-USC-Unparsed"
    elif not has_liv_sub and not has_liv_hk:
        if has_rs and not has_rr and not has_ed and not has_miss:
            bucket = "Zero-Basis_Substantive" if not non_usc else "Zero-Basis_Substantive_WithOtherAuth"
        elif has_rs:
            bucket = "Zero-Basis_Substantive_PlusOther"
        elif has_skipped_chapter and has_miss:
            bucket = "Chapter-Level_WithDrift"
        elif has_rr and not has_ed and not has_miss:
            bucket = "Editorial-Drift_RecodifiedOnly"
        elif has_rr or has_ed:
            bucket = "Editorial-Drift_StatusOnly"
        elif has_miss:
            bucket = "Editorial-Drift_UnresolvedOnly"
        else:
            bucket = "Other-Edge"
    elif not has_liv_sub and has_liv_hk:
        if has_rs:
            bucket = "Housekeeping-Only_WithSubstRepealed"
        elif has_skipped_chapter:
            bucket = "Chapter-Level_WithHousekeeping"
        elif has_rr or has_ed or has_miss:
            bucket = "Housekeeping-Only_WithDrift"
        else:
            bucket = "Housekeeping-Only_PureAdmin"
    else:
        if has_rs:
            bucket = "Mixed_SubstRepealedWithLiving"
        elif has_rr or has_ed or has_miss:
            bucket = "Editorial-Drift_WithLiving"
        else:
            bucket = "Clean-Active"

    npl_rep = sum(1 for x in rep_subst if not x["is_positive_law"])
    pl_rep = sum(1 for x in rep_subst if x["is_positive_law"])

    return {
        "bucket": bucket,
        "auth_text": norm(auth_text),
        "citations_parsed": len(citations),
        "non_usc_authorities": non_usc,
        "has_app_ref": has_app,
        "approx_ranges": approx_count,
        "living_subst_count": len(living_subst),
        "living_strict_hk": [[s["title"], s["sec_norm"]] for s in living_strict_hk],
        "living_broad_proc": [[s["title"], s["sec_norm"]] for s in living_broad_proc],
        "rep_subst_count": len(rep_subst),
        "rep_subst_pos_vs_nonpos": [pl_rep, npl_rep],
        "rep_subst_sample": [[s["title"], s["sec_norm"], s["is_positive_law"], (s.get("heading") or "")[:120]] for s in rep_subst[:8]],
        "rep_recod_count": len(rep_recod),
        "rep_recod_sample": [[s["title"], s["sec_norm"], s["is_positive_law"], (s.get("recod_target") or "")[:120]] for s in rep_recod[:6]],
        "editorial_count": len(editorial_secs),
        "editorial_statuses": dict(Counter(s["status"] for s in editorial_secs)),
        "editorial_sample": [[s["title"], s["sec_norm"], s["status"], s["is_positive_law"]] for s in editorial_secs[:6]],
        "literal_single_subst_rep": literal_single_subst_rep[:10],
        "literal_single_recod": literal_single_recod[:10],
        "missing_cits": missing_cits[:10],
        "note_cits": note_cits[:8],
        "sub_repealed": [[x["title"], x["sec_norm"], x["sub_identifier"]] for x in sub_repealed[:6]],
    }


def check_savings(part_el: ET.Element, head_txt: str, auth_txt: str) -> dict[str, Any]:
    strong_hits = []
    def scan(label: str, text: str) -> None:
        m = SAVINGS_PAT.search(text)
        if m:
            strong_hits.append(f"{label}:{m.group(0)}")
    scan("HEAD", head_txt)
    scan("AUTH", auth_txt)
    for tag in ("SOURCE", "EDNOTE", "EFFDNOT", "NOTE"):
        for el in part_el.findall(tag):
            scan(tag, norm("".join(el.itertext()))[:600])
    for s in part_el.findall(".//DIV8")[:2]:
        sh = s.find("HEAD")
        if sh is not None:
            scan("SEC1_HEAD", norm("".join(sh.itertext())))
        for p in s.findall("P")[:3]:
            scan("SEC1_P", norm("".join(p.itertext()))[:500])
    return {"strong_savings_flag": bool(strong_hits), "strong_hits": sorted(set(strong_hits))[:8]}


def main() -> None:
    t0 = time.time()
    by_key, by_title, spans_by_title, sub_by_key, app_meta = load_usc_index()
    xml_files = sorted(ECFR_DIR.glob("ECFR-title*.xml"), key=lambda p: int(re.search(r"title(\d+)", p.name).group(1)))

    total_div5 = total_sub_auth = total_sections = 0
    div5_buckets, sub_buckets = Counter(), Counter()
    per_title_summary = {}

    high_interest_div5, high_interest_sub = [], []
    drift_rows_div5 = []
    sub_repealed_hits = []

    zb_buckets = {
        "Zero-Basis_Substantive", "Zero-Basis_Substantive_WithOtherAuth",
        "Zero-Basis_Substantive_PlusOther", "Housekeeping-Only_WithSubstRepealed",
    }
    drift_primary_buckets = {
        "Editorial-Drift_RecodifiedOnly", "Editorial-Drift_StatusOnly",
        "Editorial-Drift_UnresolvedOnly", "Editorial-Drift_WithLiving",
        "Housekeeping-Only_WithDrift",
    }

    for xf in xml_files:
        tnum = int(re.search(r"title(\d+)", xf.name).group(1))
        t_start = time.time()
        root = ET.parse(xf).getroot()
        pmap = {c: pr for pr in root.iter() for c in pr}
        t_div5_counts, t_sub_counts = Counter(), Counter()
        t_secs = t_lit_subst = t_lit_recod = 0

        for pt in root.iter("DIV5"):
            if pt.attrib.get("TYPE") != "PART":
                continue
            total_div5 += 1
            pnum = pt.attrib.get("N", "")
            hd_el = pt.find("HEAD")
            head_txt = norm("".join(hd_el.itertext())) if hd_el is not None else ""
            sec_count = len(pt.findall(".//DIV8"))
            t_secs += sec_count
            total_sections += sec_count

            is_reserved = bool(re.search(r"\[?\breserved\b\]?", head_txt, re.I) and sec_count == 0)
            is_continued = "continued" in head_txt.lower()
            auth_el = pt.find("AUTH")

            if is_reserved:
                b = "Reserved-Part"
                div5_buckets[b] += 1
                t_div5_counts[b] += 1
                continue
            if auth_el is None:
                b = "Continuation-NoAUTH" if is_continued else "Active-NoDIV5AUTH"
                div5_buckets[b] += 1
                t_div5_counts[b] += 1
                continue

            auth_txt = norm("".join(auth_el.itertext()))
            cls = classify_auth_block(auth_txt, by_key, by_title, spans_by_title, sub_by_key, app_meta)
            sav = check_savings(pt, head_txt, auth_txt)
            cls.update({"title": tnum, "part": pnum, "head": head_txt[:160], "sec_count": sec_count, "savings": sav, "level": "DIV5"})
            b = cls["bucket"]
            div5_buckets[b] += 1
            t_div5_counts[b] += 1

            if cls["sub_repealed"]:
                sub_repealed_hits.append([tnum, pnum, cls["head"][:80], cls["sub_repealed"]])
            if b in zb_buckets:
                high_interest_div5.append(cls)
            if b in drift_primary_buckets:
                drift_rows_div5.append({
                    "title": tnum, "part": pnum, "level": "DIV5", "bucket": b,
                    "sec_count": sec_count, "head": cls["head"],
                    "auth_text": cls["auth_text"][:500],
                    "savings_strong": sav["strong_savings_flag"],
                    "living_subst_count": cls["living_subst_count"],
                    "rep_recod_sample": cls["rep_recod_sample"][:3],
                    "editorial_statuses": cls["editorial_statuses"],
                    "editorial_sample": cls["editorial_sample"][:3],
                    "missing_cits": cls["missing_cits"][:4],
                    "literal_single_subst_rep": cls["literal_single_subst_rep"][:4],
                    "literal_single_recod": cls["literal_single_recod"][:4],
                })
            elif b == "Mixed_SubstRepealedWithLiving" and (cls["literal_single_subst_rep"] or cls["literal_single_recod"]):
                if cls["literal_single_subst_rep"]:
                    t_lit_subst += 1
                if cls["literal_single_recod"]:
                    t_lit_recod += 1
                drift_rows_div5.append({
                    "title": tnum, "part": pnum, "level": "DIV5",
                    "bucket": "Mixed_WithLiteralSingleRepealed" if cls["literal_single_subst_rep"] else "Mixed_WithLiteralSingleRecodified",
                    "sec_count": sec_count, "head": cls["head"],
                    "auth_text": cls["auth_text"][:500],
                    "savings_strong": sav["strong_savings_flag"],
                    "living_subst_count": cls["living_subst_count"],
                    "rep_recod_sample": cls["rep_recod_sample"][:3],
                    "editorial_statuses": cls["editorial_statuses"],
                    "editorial_sample": cls["editorial_sample"][:3],
                    "missing_cits": cls["missing_cits"][:4],
                    "literal_single_subst_rep": cls["literal_single_subst_rep"][:4],
                    "literal_single_recod": cls["literal_single_recod"][:4],
                })

            if b == "Editorial-Drift_WithLiving" and cls["literal_single_recod"]:
                t_lit_recod += 1

        for a in root.iter("AUTH"):
            par = pmap[a]
            if par.tag == "DIV5" and par.attrib.get("TYPE") == "PART":
                continue
            total_sub_auth += 1
            anc = par
            while anc in pmap and anc.tag != "DIV5":
                anc = pmap[anc]
            pnum = anc.attrib.get("N", "?") if anc is not None else "?"
            snum = par.attrib.get("N", "?")
            sh_el = par.find("HEAD")
            shead = norm("".join(sh_el.itertext())) if sh_el is not None else ""
            auth_txt = norm("".join(a.itertext()))
            cls = classify_auth_block(auth_txt, by_key, by_title, spans_by_title, sub_by_key, app_meta)
            cls.update({"title": tnum, "part": pnum, "level": par.tag, "sub_n": snum, "head": shead[:140], "sec_count": len(par.findall(".//DIV8"))})
            sb = cls["bucket"]
            sub_buckets[sb] += 1
            t_sub_counts[sb] += 1
            if sb in zb_buckets:
                high_interest_sub.append(cls)

        per_title_summary[str(tnum)] = {
            "bytes": xf.stat().st_size,
            "sections": t_secs,
            "div5_counts": dict(t_div5_counts),
            "sub_auth_counts": dict(t_sub_counts),
            "mixed_lit_subst_parts": t_lit_subst,
            "mixed_lit_recod_parts": t_lit_recod,
            "elapsed_s": round(time.time() - t_start, 2),
        }
        root.clear()
        del pmap, root
        gc.collect()

    elapsed = round(time.time() - t0, 2)
    mixed_lit_subst_exact = sum(1 for r in drift_rows_div5 if r["bucket"] == "Mixed_WithLiteralSingleRepealed")
    mixed_lit_recod_only = sum(1 for r in drift_rows_div5 if r["bucket"] == "Mixed_WithLiteralSingleRecodified")
    result = {
        "meta": {
            "usc_release_point": "119-154",
            "titles_scanned": len(xml_files),
            "total_div5_parts": total_div5,
            "total_ecfr_sections": total_sections,
            "total_sub_auth_blocks": total_sub_auth,
            "elapsed_s": elapsed,
            "parser_fixes": [
                "range_expansion_and_range_spans",
                "appendix_meta_5a_pub_l_117_286",
                "act_section_stop_boundary_and_exact_subsection_match",
                "ampersand_separator",
                "double_hyphen_range_split_and_resolved_kind_literal_check",
            ],
        },
        "div5_bucket_counts": div5_buckets.most_common(),
        "sub_auth_bucket_counts": sub_buckets.most_common(),
        "editorial_drift_overlay": {
            "div5_recodified_only": div5_buckets.get("Editorial-Drift_RecodifiedOnly", 0),
            "div5_status_only": div5_buckets.get("Editorial-Drift_StatusOnly", 0),
            "div5_unresolved_only": div5_buckets.get("Editorial-Drift_UnresolvedOnly", 0),
            "div5_living_with_editorial_or_missing": div5_buckets.get("Editorial-Drift_WithLiving", 0),
            "div5_housekeeping_with_drift": div5_buckets.get("Housekeeping-Only_WithDrift", 0),
            "div5_mixed_with_true_literal_single_subst_repealed": mixed_lit_subst_exact,
            "div5_mixed_with_true_literal_single_recodified_only": mixed_lit_recod_only,
            "total_drift_rows_exported": len(drift_rows_div5),
        },
        "high_interest_div5": high_interest_div5,
        "high_interest_sub": high_interest_sub,
        "drift_rows_div5": drift_rows_div5,
        "sub_repealed_hits": sub_repealed_hits,
        "per_title_summary": per_title_summary,
    }
    OUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"DONE in {elapsed}s -> {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"HIGH-INTEREST DIV5={len(high_interest_div5)} | SUB={len(high_interest_sub)}")
    print("EDITORIAL-DRIFT OVERLAY:", json.dumps(result["editorial_drift_overlay"], indent=2))
    print("DIV5 BUCKETS:", div5_buckets.most_common())
    print("SUB BUCKETS:", sub_buckets.most_common())


if __name__ == "__main__":
    main()
