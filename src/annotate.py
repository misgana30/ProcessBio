"""Interactive annotation viewer for GelMA papers."""
from __future__ import annotations

import csv
import json
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def extract_sections(xml_path: Path) -> dict[str, str]:
    """Extract text by section from full-text XML."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = {"jats": "http://jats.nlm.nih.gov"}

    sections = {}
    for sec in root.findall(".//jats:sec", ns) or root.findall(".//sec"):
        title_elem = sec.find("jats:title", ns) or sec.find("title")
        title = (title_elem.text or "Untitled").strip()
        title_lower = title.lower()

        text_parts = []
        for p in sec.findall(".//jats:p", ns) or sec.findall(".//p"):
            if p.text:
                text_parts.append(p.text.strip())
            for child in p:
                if child.tail:
                    text_parts.append(child.tail.strip())

        if text_parts:
            sections[title] = " ".join(text_parts)

    # Tables
    tables = {}
    for i, table in enumerate(root.findall(".//jats:table-wrap", ns) or root.findall(".//table-wrap")):
        caption = ""
        cap_elem = table.find("jats:caption", ns) or table.find("caption")
        if cap_elem is not None and cap_elem.text:
            caption = cap_elem.text.strip()

        rows_text = []
        for row in table.findall(".//jats:row", ns) or table.findall(".//row"):
            cells = []
            for cell in row.findall(".//jats:entry", ns) or row.findall(".//entry"):
                if cell.text:
                    cells.append(cell.text.strip())
            if cells:
                rows_text.append(" | ".join(cells))

        if rows_text:
            tables[f"Table {i+1}: {caption}"] = "\n".join(rows_text)

    return {"sections": sections, "tables": tables}


def load_template(template_path: Path) -> list[dict]:
    """Load annotation template with existing data."""
    if not template_path.exists():
        return []
    with open(template_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader)


def save_template(template_path: Path, records: list[dict]):
    """Save annotations to CSV template."""
    if not records:
        return
    fieldnames = list(records[0].keys())
    with open(template_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def print_wrapped(text: str, width: int = 100, indent: str = "  "):
    """Print text with word wrapping."""
    if not text:
        print(indent + "(empty)")
        return
    # Replace problematic Unicode chars for Windows console
    safe_text = text
    replacements = {
        '\u2010': '-', '\u2011': '-', '\u2012': '-', '\u2013': '-', '\u2014': '--',
        '\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2026': '...',
        '\u2264': '<=', '\u2265': '>=', '\u00b1': '+/-', '\u00d7': 'x', '\u00b0': 'deg',
        '\u03bc': 'u', '\u03b1': 'alpha', '\u03b2': 'beta', '\u03b3': 'gamma',
        '\u2212': '-', '\u221e': 'inf', '\u2248': '~', '\u2260': '!=',
        '\u207b': '-', '\u2070': '0', '\u2074': '4', '\u2075': '5', '\u2076': '6',
        '\u2077': '7', '\u2078': '8', '\u2079': '9', '\u2080': '0', '\u2081': '1',
        '\u2082': '2', '\u2083': '3', '\u2084': '4', '\u2085': '5', '\u2086': '6',
        '\u2087': '7', '\u2088': '8', '\u2089': '9', '\u22c5': '*', '\u00a0': ' ',
        '\u00e9': 'e', '\u00e8': 'e', '\u00ea': 'e', '\u00eb': 'e',
        '\u00e1': 'a', '\u00e0': 'a', '\u00e2': 'a', '\u00e4': 'a',
        '\u00ed': 'i', '\u00ec': 'i', '\u00ee': 'i', '\u00ef': 'i',
        '\u00f3': 'o', '\u00f2': 'o', '\u00f4': 'o', '\u00f6': 'o',
        '\u00fa': 'u', '\u00f9': 'u', '\u00fb': 'u', '\u00fc': 'u',
        '\u00f1': 'n', '\u00e7': 'c',
    }
    for k, v in replacements.items():
        safe_text = safe_text.replace(k, v)
    # Catch-all: replace any remaining non-ASCII
    safe_text = ''.join(c if ord(c) < 128 else '?' for c in safe_text)
    for line in safe_text.split("\n"):
        wrapped = textwrap.fill(line, width=width, initial_indent=indent, subsequent_indent=indent)
        print(wrapped)


def find_relevant_sections(sections: dict[str, str], keywords: list[str]) -> list[tuple[str, str]]:
    """Find sections containing keywords."""
    matches = []
    for title, text in sections.items():
        text_lower = text.lower()
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            matches.append((title, text[:2000] + ("..." if len(text) > 2000 else "")))
    matches.sort(key=lambda x: -sum(1 for kw in keywords if kw in x[1].lower()))
    return matches


def interactive_annotate(pmcid: str, root: Path):
    """Interactive annotation session for one paper."""
    xml_path = root / "data" / "fulltext_xml" / f"{pmcid}.xml"
    template_path = root / "data" / "annotations" / "article_annotation_template.csv"

    if not xml_path.exists():
        print(f"XML not found: {xml_path}")
        return

    print(f"\n{'='*80}")
    print(f"ANNOTATING: {pmcid}")
    print(f"{'='*80}")

    # Load article
    data = extract_sections(xml_path)
    sections = data["sections"]
    tables = data["tables"]

    # Load existing annotations
    records = load_template(template_path)
    existing_for_pmcid = [r for r in records if r.get("pmcid") == pmcid]

    if existing_for_pmcid:
        print(f"\nExisting records for {pmcid}: {len(existing_for_pmcid)}")
        for i, r in enumerate(existing_for_pmcid):
            print(f"  {i+1}. Formulation: {r.get('formulation_id', '?')}, "
                  f"Property: {r.get('property_name', '?')}, "
                  f"Value: {r.get('reported_value', '?')} {r.get('reported_unit', '?')}")

    # Show relevant sections
    keywords = ["gelma", "methacryl", "photoinitiator", "crosslink", "modulus",
                "swell", "mechanic", "rheolog", "concentration", "degree",
                "wavelength", "intensity", "exposure", "geometry", "thickness"]

    print(f"\n--- RELEVANT SECTIONS ---")
    matches = find_relevant_sections(sections, keywords)
    for title, preview in matches[:10]:
        print(f"\n### {title}")
        print_wrapped(preview, width=120)

    print(f"\n--- TABLES ---")
    for title, content in list(tables.items())[:5]:
        print(f"\n### {title}")
        print_wrapped(content[:3000], width=120)

    # Interactive entry
    print(f"\n{'='*80}")
    print("ENTER NEW RECORD (press Enter on formulation_id to finish)")
    print(f"{'='*80}")

    while True:
        print()
        formulation_id = input("Formulation ID (e.g., GelMA-1): ").strip()
        if not formulation_id:
            break

        # Auto-fill article info from existing or metadata
        doi = ""
        pmid = ""
        title = ""
        year = ""
        if existing_for_pmcid:
            doi = existing_for_pmcid[0].get("doi", "")
            pmid = existing_for_pmcid[0].get("pmid", "")
            title = existing_for_pmcid[0].get("title", "")
            year = existing_for_pmcid[0].get("year", "")

        print(f"DOI: {doi or '?'}")
        print(f"PMID: {pmid or '?'}")
        print(f"Title: {title[:80] if title else '?'}")
        print(f"Year: {year or '?'}")

        # Components
        print("\n--- COMPONENTS ---")
        gelma_conc = input("GelMA concentration (% w/v): ").strip()
        gelma_dom = input("Degree of methacrylation (%): ").strip()
        gelatin_source = input("Gelatin source: ").strip()
        photoinitiator = input("Photoinitiator: ").strip()
        pi_conc = input("Photoinitiator concentration (% w/v): ").strip()

        # Fabrication
        print("\n--- FABRICATION ---")
        solvent = input("Solvent/buffer: ").strip()
        mix_temp = input("Mixing temperature (°C): ").strip()
        wavelength = input("Light wavelength (nm): ").strip()
        intensity = input("Light intensity (mW/cm²): ").strip()
        exposure = input("Exposure time (s): ").strip()
        geometry = input("Sample geometry: ").strip()
        thickness = input("Sample thickness (mm): ").strip()

        # Test
        print("\n--- TEST CONDITIONS ---")
        prop_name = input("Property name (e.g., compressive modulus): ").strip()
        method = input("Test method: ").strip()
        test_temp = input("Test temperature (°C): ").strip()
        strain_rate = input("Strain rate: ").strip()
        frequency = input("Frequency (Hz): ").strip()
        strain_pct = input("Strain (%): ").strip()
        hydration = input("Hydration state: ").strip()

        # Outcome
        print("\n--- OUTCOME ---")
        value = input("Reported value: ").strip()
        unit = input("Reported unit: ").strip()
        norm_value = input("Normalized value (kPa): ").strip()
        norm_unit = input("Normalized unit (default kPa): ").strip() or "kPa"
        error_val = input("Error value (±): ").strip()
        error_type = input("Error type (SD/SEM/range): ").strip()
        n = input("Sample size (n): ").strip()

        # Provenance
        print("\n--- PROVENANCE ---")
        print("Source location (e.g., 'Methods > Photocrosslinking, para 2' or 'Table 2, row 3'):")
        source_loc = input("> ").strip()
        section = input("Section name: ").strip()
        table_id = input("Table ID (if applicable): ").strip()

        # Create record
        record = {
            "doi": doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "title": title,
            "year": year,
            "formulation_id": formulation_id,
            "gelma_concentration_percent_wv": gelma_conc,
            "degree_of_methacrylation_percent": gelma_dom,
            "gelatin_source": gelatin_source,
            "photoinitiator": photoinitiator,
            "photoinitiator_concentration_percent_wv": pi_conc,
            "additional_components": "",
            "solvent_or_buffer": solvent,
            "mixing_temperature_c": mix_temp,
            "light_wavelength_nm": wavelength,
            "light_intensity_mw_cm2": intensity,
            "exposure_time_s": exposure,
            "sample_geometry": geometry,
            "sample_thickness_mm": thickness,
            "property_name": prop_name,
            "test_method": method,
            "test_temperature_c": test_temp,
            "strain_rate": strain_rate,
            "frequency_hz": frequency,
            "strain_percent": strain_pct,
            "hydration_state": hydration,
            "reported_value": value,
            "reported_unit": unit,
            "normalized_value": norm_value,
            "normalized_unit": norm_unit,
            "error_value": error_val,
            "error_type": error_type,
            "n": n,
            "source_location": source_loc,
            "section": section,
            "table_id": table_id,
            "access_route": "europe_pmc_oa",
            "license": "",
            "verification_status": "unverified",
            "notes": "",
        }

        records.append(record)
        print(f"\nAdded record: {formulation_id} - {prop_name} = {value} {unit}")

    # Save
    save_template(template_path, records)
    print(f"\nSaved {len(records)} total records to {template_path}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Interactive annotation viewer")
    parser.add_argument("--pmcid", help="Single PMCID to annotate")
    parser.add_argument("--queue", default="data/annotations/annotation_queue.csv")
    parser.add_argument("--start", type=int, default=1, help="Start rank (1-indexed)")
    parser.add_argument("--count", type=int, default=1, help="Number of papers")
    args = parser.parse_args()

    root = Path(__file__).parent.parent

    if args.pmcid:
        interactive_annotate(args.pmcid, root)
    else:
        import csv
        with open(root / args.queue, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            pmcids = [row["pmcid"] for row in reader if row["status"] == "pending"]

        for i, pmcid in enumerate(pmcids[args.start-1:args.start-1+args.count], args.start):
            print(f"\n[{i}/{len(pmcids)}]")
            interactive_annotate(pmcid, root)


if __name__ == "__main__":
    main()