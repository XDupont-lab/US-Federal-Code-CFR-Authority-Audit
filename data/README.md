# Source Data Provenance & Integrity

Raw source files (`data/raw/*`) are excluded from Git via `.gitignore` and reproduced locally by running `scripts/01_download_bron.py`.

## Upstream Sources

1. **United States Code (USLM XML)**
   - **Publisher:** Office of the Law Revision Counsel (OLRC), U.S. House of Representatives
   - **Release Point:** `119-154` (58 XML files, `698,020,603` bytes uncompressed)
   - **URL:** `https://uscode.house.gov/download/releasepoints/us/pl/119/154/xml_uscAll@119-154.zip`
   - **Archive Size:** `108,735,664` bytes
   - **SHA-256:** `c86f7ded723834e42a5daad41b7f1d30d93435d83587e8dbdf309b33b00c2b4e`
   - **Note:** As of `2026-12-28`, `uscode.house.gov/download/download.shtml` returned HTTP 404 while the site operated in a temporary format; the direct release-point ZIP URL above returned HTTP 200.

2. **Electronic Code of Federal Regulations (eCFR Bulk XML)**
   - **Publisher:** U.S. Government Publishing Office (GPO) / GovInfo & Office of the Federal Register
   - **Coverage:** All 49 active CFR titles (`Title 1`–`Title 50`, excluding `Title 35`, which is `Reserved`)
   - **Total Size:** `824,115,889` bytes across 49 XML files
   - **URL Pattern:** `https://www.govinfo.gov/bulkdata/ECFR/title-{n}/ECFR-title{n}.xml` (fallback: `ecfr.gov/api/versioner/v1/full/{date}/title-{n}.xml`)
   - **Metadata Index:** `https://www.ecfr.gov/api/versioner/v1/titles.json` (titles current through `2026-12-22`)

3. **Manifest & Verification**
   - `data/MANIFEST_SHA256.json` records exact byte sizes, URLs, `up_to_date_as_of` dates, and SHA-256 checksums for all 50 upstream files (`932,851,553` bytes combined).
   - Run `python scripts/01_download_bron.py --strict-snapshots` to enforce byte-for-byte integrity against the `2026-12-28` snapshot.

## Licensing

U.S. Code and eCFR XML publications are works of the U.S. Federal Government and are not protected by domestic copyright under `17 U.S.C. 105`.
