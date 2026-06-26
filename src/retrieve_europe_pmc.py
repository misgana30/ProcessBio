"""Retrieve metadata and full-text XML from Europe PMC for the GelMA pilot.

This script saves bibliographic metadata and downloads full-text XML for OA articles.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import requests

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
FULLTEXT_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
QUERY = (
    '("gelatin methacryloyl" OR "gelatin methacrylate" OR GelMA) '
    'AND (hydrogel OR scaffold) '
    'AND ("compressive modulus" OR "compression modulus" OR "storage modulus" OR swelling) '
    'AND OPEN_ACCESS:Y AND HAS_FT:Y '
    'AND FIRST_PDATE:[2018-01-01 TO 2025-12-31]'
)


def fetch_page(cursor_mark: str = "*", page_size: int = 100) -> dict[str, Any]:
    params = {
        "query": QUERY,
        "format": "json",
        "pageSize": page_size,
        "cursorMark": cursor_mark,
        "resultType": "core",
    }
    response = requests.get(BASE, params=params, timeout=60)
    response.raise_for_status()
    return response.json()


def fetch_fulltext_xml(pmcid: str) -> str | None:
    """Download full-text XML for an OA article."""
    url = f"{FULLTEXT_BASE}/{pmcid}/fullTextXML"
    response = requests.get(url, timeout=60)
    if response.status_code == 200:
        return response.text
    return None


def main(max_records: int = 250, root: Path = Path(__file__).parent.parent, download_xml: bool = True) -> None:
    OUT = root / "data" / "raw_metadata" / "europe_pmc_gelma_metadata.json"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    cursor = "*"

    while len(records) < max_records:
        payload = fetch_page(cursor)
        batch = payload.get("resultList", {}).get("result", [])
        if not batch:
            break

        records.extend(batch)
        next_cursor = payload.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        time.sleep(0.5)

    records = records[:max_records]
    OUT.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Saved {len(records)} records to {OUT}")

    if download_xml:
        xml_dir = root / "data" / "fulltext_xml"
        xml_dir.mkdir(parents=True, exist_ok=True)

        oa_records = [r for r in records if r.get("isOpenAccess") and r.get("pmcid")]
        print(f"Downloading full-text XML for {len(oa_records)} OA articles...")

        for i, record in enumerate(oa_records, 1):
            pmcid = record["pmcid"]
            xml_path = xml_dir / f"{pmcid}.xml"

            if xml_path.exists():
                print(f"  [{i}/{len(oa_records)}] {pmcid} - already exists")
                continue

            xml = fetch_fulltext_xml(pmcid)
            if xml:
                xml_path.write_text(xml, encoding="utf-8")
                print(f"  [{i}/{len(oa_records)}] {pmcid} - saved")
            else:
                print(f"  [{i}/{len(oa_records)}] {pmcid} - failed")
            time.sleep(0.5)

        print(f"Full-text XML saved to {xml_dir}")


if __name__ == "__main__":
    main()