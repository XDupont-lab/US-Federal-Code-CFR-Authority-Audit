#!/usr/bin/env python3
"""
02_build_usc_index.py — Builds intermediate/usc_index_v2.sqlite from all 58 USLM XML
files of U.S. Code release 119-154.

Key design guarantees:
- Excludes <quotedContent> (prevents indexing 5,236 quoted example sections inside notes).
- Normalizes Unicode dashes (\u2010-\u2015, \u2212) to ASCII '-'.
- Splits space-separated multi-identifier attributes (678 sections).
- Expands 1,753 range-collapsed USLM identifiers ('...') and preserves range_spans
  with natural alphanumeric sort keys.
- Tracks appendix title metadata (usc05A.xml, usc11a.xml, usc18a.xml, usc28a.xml, usc50A.xml).
- Tags each @status='repealed' element as 'repealed_recodified' or
  'repealed_substantive_candidate' based on explicit cross-references inside USLM text
  (Rule 5: repealed-by-reenactment).
- Encodes OLRC's 27 positive-law titles.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
USC_DIR = REPO_ROOT / "data" / "raw" / "usc_xml"
INTER_DIR = REPO_ROOT / "intermediate"
DB_PATH = INTER_DIR / "usc_index_v2.sqlite"

NS = "{http://xml.house.gov/schemas/uslm/1.0}"
CONTAINER_TAGS = {
    "title", "subtitle", "chapter", "subchapter",
    "part", "subpart", "division", "subdivision", "appendix",
}
SUB_TAGS = {"subsection", "paragraph", "subparagraph", "clause", "subclause"}

# Official OLRC list of 27 titles enacted into positive law (uscode.house.gov)
POSITIVE_LAW_TITLES = {
    "1", "3", "4", "5", "9", "10", "11", "13", "14", "17", "18",
    "23", "28", "31", "32", "35", "36", "37", "38", "39", "40",
    "41", "44", "46", "49", "51", "54",
}

DASH_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
WS_RE = re.compile(r"\s+")
ID_RE = re.compile(r"^/us/usc/t([0-9]+[a-zA-Z]?)/s([^/\s]+)$")

RECOD_RE = re.compile(
    r"(?:"
    r"(?:See\s+(?:generally\s+)?(?:sections?|§§?|chapters?|subchapters?|parts?|title)\s+[^.;]{1,90}?\s+(?:of\s+[Tt]itle\s+\d+|of\s+this\s+title))"
    r"|(?:reenacted\s+(?:in|as|by|without\s+substantive))"
    r"|(?:recodif\w+)"
    r"|(?:restated\s+(?:in|as|by)\s+(?:section|§|chapter|title|this\s+title))"
    r"|(?:now\s+covered\s+by\s+(?:section|§|chapter|title|subchapter))"
    r"|(?:incorporated\s+(?:in|into)\s+(?:section|§|chapter|title|this\s+title))"
    r"|(?:revised\s+and\s+(?:codified|reenacted))"
    r"|(?:for\s+disposition\s+of\s+former\s+section)"
    r"|(?:transferred\s+to\s+(?:section|§|chapter|title)\s+[0-9])"
    r"|(?:similar\s+provisions\s+(?:are|were)\s+(?:contained|set\s+out|reenacted)\s+in\s+(?:section|§|chapter|title))"
    r")",
    re.I,
)


def norm_dash(s: str) -> str:
    return DASH_RE.sub("-", s)


def clean_text(el: ET.Element | None, max_len: int = 300) -> str:
    if el is None:
        return ""
    return WS_RE.sub(" ", "".join(el.itertext())).strip()[:max_len]


def sec_sort_key(sec_norm: str) -> tuple[int, str, int, str]:
    s = norm_dash(sec_norm.strip().lower())
    m = re.match(r"^(\d+)([a-z]*)(?:-(\d+))?(.*)$", s)
    if not m:
        return (10**9, s, 0, "")
    return (int(m.group(1)), m.group(2) or "", int(m.group(3)) if m.group(3) else -1, m.group(4) or "")


def expand_range_pair(a: str, b: str) -> list[str]:
    a, b = norm_dash(a.lower()), norm_dash(b.lower())
    out = [a, b]
    ma, mb = re.match(r"^(\d+)$", a), re.match(r"^(\d+)$", b)
    if ma and mb and 0 < int(mb.group(1)) - int(ma.group(1)) <= 200:
        return [str(k) for k in range(int(ma.group(1)), int(mb.group(1)) + 1)]
    ma, mb = re.match(r"^(\d+)([a-z])$", a), re.match(r"^(\d+)([a-z])$", b)
    if ma and mb and ma.group(1) == mb.group(1) and 0 < ord(mb.group(2)) - ord(ma.group(2)) <= 25:
        return [f"{ma.group(1)}{chr(c)}" for c in range(ord(ma.group(2)), ord(mb.group(2)) + 1)]
    ma, mb = re.match(r"^(\d+)$", a), re.match(r"^(\d+)([a-z])$", b)
    if ma and mb and ma.group(1) == mb.group(1):
        return [a] + [f"{ma.group(1)}{chr(c)}" for c in range(ord("a"), ord(mb.group(2)) + 1)]
    ma, mb = re.match(r"^(\d+[a-z]*)$", a), re.match(r"^(\d+[a-z]*)-(\d+)$", b)
    if ma and mb and ma.group(1) == mb.group(1) and 0 < int(mb.group(2)) <= 50:
        return [a] + [f"{ma.group(1)}-{k}" for k in range(1, int(mb.group(2)) + 1)]
    ma, mb = re.match(r"^(\d+[a-z]*)-(\d+)$", a), re.match(r"^(\d+[a-z]*)-(\d+)$", b)
    if ma and mb and ma.group(1) == mb.group(1) and 0 < int(mb.group(2)) - int(ma.group(2)) <= 100:
        return [f"{ma.group(1)}-{k}" for k in range(int(ma.group(2)), int(mb.group(2)) + 1)]
    return sorted(set(out))


def classify_repeal_note(full_text: str) -> tuple[str, str]:
    m = RECOD_RE.search(full_text)
    if m:
        return ("repealed_recodified", m.group(0).strip()[:180])
    return ("repealed_substantive_candidate", "")


def main() -> None:
    t0 = time.time()
    INTER_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("PRAGMA journal_mode=OFF")
    cur.execute("PRAGMA synchronous=OFF")
    cur.executescript(
        """
        CREATE TABLE sections (
            title TEXT NOT NULL,
            sec_norm TEXT NOT NULL,
            sec_raw TEXT NOT NULL,
            identifier TEXT NOT NULL,
            status TEXT NOT NULL,
            repeal_kind TEXT,
            recod_target TEXT,
            own_status TEXT,
            inherited_status TEXT,
            heading TEXT,
            chapter_id TEXT,
            subchapter_id TEXT,
            is_positive_law INTEGER NOT NULL,
            is_range_member INTEGER NOT NULL,
            source_file TEXT NOT NULL,
            ord INTEGER NOT NULL,
            PRIMARY KEY (title, sec_norm, identifier)
        );
        CREATE INDEX idx_sec_lookup ON sections(title, sec_norm);
        CREATE INDEX idx_sec_ord ON sections(title, ord);
        CREATE INDEX idx_sec_chap ON sections(title, chapter_id);

        CREATE TABLE range_spans (
            title TEXT NOT NULL,
            a_norm TEXT NOT NULL,
            b_norm TEXT NOT NULL,
            a_n INTEGER NOT NULL, a_alpha TEXT NOT NULL, a_sub INTEGER NOT NULL, a_rest TEXT NOT NULL,
            b_n INTEGER NOT NULL, b_alpha TEXT NOT NULL, b_sub INTEGER NOT NULL, b_rest TEXT NOT NULL,
            status TEXT NOT NULL,
            repeal_kind TEXT,
            recod_target TEXT,
            identifier TEXT NOT NULL,
            heading TEXT,
            is_positive_law INTEGER NOT NULL
        );
        CREATE INDEX idx_rspan_t ON range_spans(title, a_n, b_n);

        CREATE TABLE sub_statuses (
            title TEXT NOT NULL,
            sec_norm TEXT NOT NULL,
            sub_identifier TEXT NOT NULL,
            sub_status TEXT NOT NULL,
            sub_heading TEXT
        );
        CREATE INDEX idx_sub_lookup ON sub_statuses(title, sec_norm);

        CREATE TABLE appendix_meta (
            title_code TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            title_status TEXT,
            note TEXT
        );

        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )

    files = sorted(USC_DIR.glob("*.xml"))
    status_counts = Counter()
    repeal_kind_counts = Counter()
    rows_batch, span_batch, sub_batch, app_batch = [], [], [], []
    quoted_skipped = 0

    for f in files:
        root = ET.parse(f).getroot()
        if re.search(r"[aA]\.xml$", f.name):
            t_el = root.find(f".//{NS}title")
            ap_el = root.find(f".//{NS}appendix")
            tcode = f.stem.replace("usc", "").lower()
            tst = (
                (t_el.attrib.get("status") if t_el is not None else None)
                or (ap_el.attrib.get("status") if ap_el is not None else None)
                or "appendix"
            )
            ntxt = clean_text(root.find(f".//{NS}note"), 220) if root.find(f".//{NS}note") is not None else ""
            if not ntxt:
                ntxt = clean_text(t_el, 220) if t_el is not None else ""
            app_batch.append((tcode, f.name, tst, ntxt))

        ord_by_title: dict[str, int] = Counter()

        def walk(el: ET.Element, parent_status: str | None = None, chapter_id: str | None = None, subchapter_id: str | None = None) -> None:
            nonlocal quoted_skipped
            tag = el.tag.replace(NS, "")
            if tag == "quotedContent":
                quoted_skipped += sum(1 for _ in el.iter(f"{NS}section"))
                return

            st = el.attrib.get("status")
            cur_chap, cur_subchap, eff_st = chapter_id, subchapter_id, parent_status
            if tag in CONTAINER_TAGS:
                if st:
                    eff_st = st
                ident_c = el.attrib.get("identifier", "")
                if tag == "chapter" and ident_c:
                    cur_chap = norm_dash(ident_c)
                elif tag == "subchapter" and ident_c:
                    cur_subchap = norm_dash(ident_c)

            if tag == "section":
                raw_ident = el.attrib.get("identifier", "").strip()
                if not raw_ident:
                    return
                own_st = el.attrib.get("status")
                final_st = own_st if own_st else (parent_status if parent_status else "operational")
                heading = clean_text(el.find(f"{NS}heading"), 260)

                rep_kind, recod_tgt = None, None
                if final_st == "repealed":
                    full_sec_txt = WS_RE.sub(" ", "".join(el.itertext())).strip()[:2500]
                    rep_kind, recod_tgt = classify_repeal_note(full_sec_txt)
                    repeal_kind_counts[rep_kind] += 1

                for ident in norm_dash(raw_ident).split():
                    m = ID_RE.match(ident)
                    if not m:
                        continue
                    t_str, s_raw = m.group(1).lower(), m.group(2)
                    is_pos = 1 if t_str in POSITIVE_LAW_TITLES else 0

                    if "..." in s_raw:
                        a_norm, b_norm = (p.lower() for p in s_raw.split("...", 1))
                        ka, kb = sec_sort_key(a_norm), sec_sort_key(b_norm)
                        if kb < ka:
                            ka, kb = kb, ka
                            a_norm, b_norm = b_norm, a_norm
                        span_batch.append((
                            t_str, a_norm, b_norm,
                            ka[0], ka[1], ka[2], ka[3],
                            kb[0], kb[1], kb[2], kb[3],
                            final_st, rep_kind, recod_tgt, ident, heading, is_pos,
                        ))
                        ord_by_title[t_str] += 1
                        cur_ord = ord_by_title[t_str]
                        rows_batch.append((
                            t_str, s_raw.lower(), s_raw, ident, final_st, rep_kind, recod_tgt,
                            own_st, parent_status, heading, cur_chap, cur_subchap,
                            is_pos, 0, f.name, cur_ord,
                        ))
                        for mem in expand_range_pair(a_norm, b_norm):
                            rows_batch.append((
                                t_str, mem, mem, ident, final_st, rep_kind, recod_tgt,
                                own_st, parent_status, heading, cur_chap, cur_subchap,
                                is_pos, 1, f.name, cur_ord,
                            ))
                        status_counts[final_st] += 1
                    else:
                        s_norm = norm_dash(s_raw.strip().rstrip(".,;:")).lower()
                        ord_by_title[t_str] += 1
                        rows_batch.append((
                            t_str, s_norm, s_raw, ident, final_st, rep_kind, recod_tgt,
                            own_st, parent_status, heading, cur_chap, cur_subchap,
                            is_pos, 0, f.name, ord_by_title[t_str],
                        ))
                        status_counts[final_st] += 1
                        if final_st == "operational":
                            for desc in el.iter():
                                dtag = desc.tag.replace(NS, "")
                                if dtag == "quotedContent":
                                    continue
                                dst, dident = desc.attrib.get("status"), desc.attrib.get("identifier")
                                if dtag in SUB_TAGS and dst and dident:
                                    sub_batch.append((t_str, s_norm, norm_dash(dident), dst, clean_text(desc.find(f"{NS}heading"), 180)))
                return

            for ch in el:
                walk(ch, eff_st, cur_chap, cur_subchap)

        walk(root)

    cur.executemany("INSERT OR REPLACE INTO sections VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_batch)
    cur.executemany("INSERT INTO range_spans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", span_batch)
    cur.executemany("INSERT INTO sub_statuses VALUES (?,?,?,?,?)", sub_batch)
    cur.executemany("INSERT OR REPLACE INTO appendix_meta VALUES (?,?,?,?)", app_batch)
    cur.execute("INSERT INTO meta VALUES (?,?)", ("release_point", "119-154"))
    cur.execute("INSERT INTO meta VALUES (?,?)", ("quoted_sections_skipped", str(quoted_skipped)))
    cur.execute("INSERT INTO meta VALUES (?,?)", ("status_counts", json.dumps(status_counts.most_common())))
    cur.execute("INSERT INTO meta VALUES (?,?)", ("repeal_kind_counts", json.dumps(repeal_kind_counts.most_common())))
    con.commit()

    tot_sec = cur.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
    exp_mem = cur.execute("SELECT COUNT(*) FROM sections WHERE is_range_member=1").fetchone()[0]
    tot_spans = cur.execute("SELECT COUNT(*) FROM range_spans").fetchone()[0]
    con.close()

    print(f"DONE in {time.time()-t0:.1f}s -> {DB_PATH} ({DB_PATH.stat().st_size:,} bytes)")
    print(f"SECTION ROWS: {tot_sec} (expanded range members: {exp_mem}) | RANGE_SPANS: {tot_spans} | QUOTED SKIPPED: {quoted_skipped}")
    print(f"STATUS COUNTS: {status_counts.most_common()}")
    print(f"REPEAL KINDS: {repeal_kind_counts.most_common()}")


if __name__ == "__main__":
    main()
