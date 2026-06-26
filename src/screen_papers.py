"""Screen papers for GelMA formulation/property experiments."""
from __future__ import annotations

import json
from pathlib import Path


def screen_papers(metadata_path: Path, top_n: int = 50) -> list[dict]:
    """Score papers by relevance to GelMA formulation-property extraction."""
    data = json.loads(metadata_path.read_text())

    scored = []
    for r in data:
        title = (r.get("title") or "").lower()
        abstract = (r.get("abstractText") or "").lower()
        text = title + " " + abstract

        score = 0

        # High-value terms
        if "gelma" in text:
            score += 5
        if "gelatin methacryloyl" in text:
            score += 5
        if "degree of methacrylation" in text or "dom" in text:
            score += 3
        if "photoinitiator" in text:
            score += 3
        if any(t in text for t in ["compressive modulus", "storage modulus", "young's modulus", "elastic modulus"]):
            score += 4
        if "swelling" in text:
            score += 3
        if "crosslink" in text or "photocrosslink" in text:
            score += 2
        if any(t in text for t in ["concentration", "wt%", "w/v", "% gelma"]):
            score += 2
        if any(t in text for t in ["mechanical", "rheolog", "tensile", "compression test"]):
            score += 2

        # Negative terms
        if any(t in text for t in ["review", "perspective", "protocol", "methodology"]):
            score -= 5
        if "cell" in text and "hydrogel" in text and "property" not in text and "modulus" not in text:
            score -= 2  # likely cell study, not material property

        if score > 0:
            scored.append({**r, "relevance_score": score})

    scored.sort(key=lambda x: x["relevance_score"], reverse=True)
    return scored[:top_n]


def main():
    root = Path(__file__).parent.parent
    metadata_path = root / "data" / "raw_metadata" / "europe_pmc_gelma_metadata.json"

    print("Screening papers for GelMA formulation-property experiments...")
    top = screen_papers(metadata_path, top_n=50)

    print(f"\nTop {len(top)} candidates:")
    for i, r in enumerate(top, 1):
        title = r.get('title', 'N/A')[:100].encode('ascii', 'replace').decode('ascii')
        print(f"\n{i}. Score: {r['relevance_score']}")
        print(f"   PMCID: {r.get('pmcid', 'N/A')}")
        print(f"   DOI: {r.get('doi', 'N/A')}")
        print(f"   Year: {r.get('pubYear', 'N/A')}")
        print(f"   Title: {title}")

    # Save screening results
    out_path = root / "data" / "annotations" / "screening_results.json"
    out_path.write_text(json.dumps(top, indent=2), encoding="utf-8")
    print(f"\nSaved screening results to {out_path}")

    # Create annotation queue CSV
    csv_path = root / "data" / "annotations" / "annotation_queue.csv"
    import csv
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "pmcid", "doi", "title", "year", "relevance_score", "status"])
        for i, r in enumerate(top, 1):
            w.writerow([i, r.get("pmcid", ""), r.get("doi", ""), r.get("title", ""), r.get("pubYear", ""), r["relevance_score"], "pending"])
    print(f"Created annotation queue: {csv_path}")


if __name__ == "__main__":
    main()