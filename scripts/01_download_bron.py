#!/usr/bin/env python3
"""
01_download_bron.py — Download and SHA-256 verify U.S. Code (USLM XML) release 119-154
and all 49 active eCFR titles (Title 35 is Reserved) into data/raw/.

Supports --strict-snapshots to enforce exact byte-for-byte SHA-256 matches against
data/MANIFEST_SHA256.json (mirroring the AlphaFold-Kinome-Network-Analysis template).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys
import time
import urllib.request
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
USC_ZIP_PATH = RAW_DIR / "xml_uscAll@119-154.zip"
USC_XML_DIR = RAW_DIR / "usc_xml"
ECFR_DIR = RAW_DIR / "ecfr_xml"
MANIFEST_PATH = REPO_ROOT / "data" / "MANIFEST_SHA256.json"

USC_URL = "https://uscode.house.gov/download/releasepoints/us/pl/119/154/xml_uscAll@119-154.zip"
ECFR_TITLES_API = "https://www.ecfr.gov/api/versioner/v1/titles.json"
GOVINFO_ECFR_TMPL = "https://www.govinfo.gov/bulkdata/ECFR/title-{n}/ECFR-title{n}.xml"


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_url(url: str, dst: pathlib.Path, timeout: int = 180) -> tuple[bool, str]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run(
            ["curl.exe" if sys.platform == "win32" else "curl", "-sSL", "-f", "-o", str(dst), url],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if p.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
            return True, "curl"
    except Exception:
        pass
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, dst.open("wb") as out:
            while True:
                buf = resp.read(1 << 20)
                if not buf:
                    break
                out.write(buf)
        return True, "urllib"
    except Exception as exc:
        return False, str(exc)


def fetch_ecfr_title(item: dict) -> tuple[int, str, int]:
    num = int(item["number"])
    dst = ECFR_DIR / f"ECFR-title{num}.xml"
    if dst.exists() and dst.stat().st_size > 1000:
        return num, "CACHED", dst.stat().st_size
    ok, msg = download_url(GOVINFO_ECFR_TMPL.format(n=num), dst)
    if not ok and item.get("up_to_date_as_of"):
        fallback = f"https://www.ecfr.gov/api/versioner/v1/full/{item['up_to_date_as_of']}/title-{num}.xml"
        ok, msg = download_url(fallback, dst)
    return num, "OK" if ok else f"ERR:{msg}", dst.stat().st_size if dst.exists() else 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict-snapshots", action="store_true", help="Abort on missing or mismatched SHA-256 checksums.")
    ap.add_argument("--write-manifest", action="store_true", help="Write/refresh data/MANIFEST_SHA256.json from files in data/raw/.")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ECFR_DIR.mkdir(parents=True, exist_ok=True)
    USC_XML_DIR.mkdir(parents=True, exist_ok=True)

    if not USC_ZIP_PATH.exists():
        print(f"Downloading {USC_URL} ...")
        ok, msg = download_url(USC_URL, USC_ZIP_PATH, timeout=300)
        if not ok:
            sys.exit(f"ERROR downloading U.S. Code ZIP: {msg}")
    else:
        print(f"Cached U.S. Code ZIP: {USC_ZIP_PATH.name} ({USC_ZIP_PATH.stat().st_size:,} bytes)")

    if not list(USC_XML_DIR.glob("*.xml")):
        with zipfile.ZipFile(USC_ZIP_PATH) as zf:
            zf.extractall(USC_XML_DIR)
        print(f"Extracted {len(list(USC_XML_DIR.glob('*.xml')))} USLM XML files.")

    titles_meta_path = RAW_DIR / "titles_meta.json"
    if not titles_meta_path.exists():
        ok, msg = download_url(ECFR_TITLES_API, titles_meta_path, timeout=30)
        if not ok:
            sys.exit(f"ERROR downloading eCFR titles.json: {msg}")
    titles_meta = json.loads(titles_meta_path.read_text(encoding="utf-8"))
    active_titles = [t for t in titles_meta["titles"] if not t.get("reserved")]

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        results = list(ex.map(fetch_ecfr_title, active_titles))
    bad = [r for r in results if r[1] not in ("OK", "CACHED")]
    if bad:
        sys.exit(f"ERROR downloading eCFR titles: {bad}")
    print(f"All {len(results)} active eCFR titles present in {ECFR_DIR}.")

    if args.write_manifest:
        files_entry = []
        usc_entry = {
            "local_name": f"xml_uscAll@119-154.zip",
            "url": USC_URL,
            "bytes": USC_ZIP_PATH.stat().st_size,
            "sha256": sha256_file(USC_ZIP_PATH),
        }
        files_entry.append(usc_entry)
        for t in sorted(active_titles, key=lambda x: int(x["number"])):
            n = int(t["number"])
            p = ECFR_DIR / f"ECFR-title{n}.xml"
            files_entry.append({
                "local_name": f"ecfr_xml/ECFR-title{n}.xml",
                "title_number": n,
                "title_name": t["name"],
                "up_to_date_as_of": t.get("up_to_date_as_of"),
                "url": GOVINFO_ECFR_TMPL.format(n=n),
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            })
        manifest = {
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "usc_release_point": "119-154",
            "ecfr_reserved_titles": [int(t["number"]) for t in titles_meta["titles"] if t.get("reserved")],
            "license": "U.S. Federal Government Work (public domain under 17 U.S.C. 105)",
            "file_count": len(files_entry),
            "total_bytes": sum(x["bytes"] for x in files_entry),
            "files": files_entry,
        }
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Wrote {MANIFEST_PATH} ({len(files_entry)} files, {manifest['total_bytes']:,} bytes).")
        return

    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        mismatches = []
        for entry in manifest["files"]:
            fp = RAW_DIR / entry["local_name"]
            if not fp.exists():
                mismatches.append((entry["local_name"], "MISSING"))
                continue
            actual_sz = fp.stat().st_size
            actual_sha = sha256_file(fp)
            if actual_sz != entry["bytes"] or actual_sha != entry["sha256"]:
                mismatches.append((entry["local_name"], f"HASH/SIZE MISMATCH ({actual_sz} vs {entry['bytes']})"))
        if mismatches:
            msg = f"Snapshot differences vs 2026-12-28 reference manifest: {len(mismatches)} file(s): {mismatches[:5]}"
            if args.strict_snapshots:
                sys.exit(f"STRICT SNAPSHOT FAILURE: {msg}")
            print(f"WARNING: {msg}")
        else:
            print(f"SHA-256 VERIFIED: all {len(manifest['files'])} files match {MANIFEST_PATH.name}.")


if __name__ == "__main__":
    main()
