"""Evaluate LLM extraction against manual annotations."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np


FIELD_GROUPS = {
    "article": ["doi", "pmid", "pmcid", "title", "year"],
    "components": [
        "gelma_concentration_percent_wv",
        "gelma_degree_of_methacrylation_percent",
        "gelatin_source",
        "photoinitiator",
        "photoinitiator_concentration_percent_wv",
    ],
    "fabrication": [
        "solvent_or_buffer",
        "mixing_temperature_c",
        "light_wavelength_nm",
        "light_intensity_mw_cm2",
        "exposure_time_s",
        "sample_geometry",
        "sample_thickness_mm",
    ],
    "test": [
        "property_name",
        "method",
        "temperature_c",
        "strain_rate",
        "frequency_hz",
        "strain_percent",
        "hydration_state",
    ],
    "outcome": [
        "value",
        "unit",
        "normalized_value",
        "normalized_unit",
        "error_value",
        "error_type",
        "n",
    ],
    "provenance": [
        "source_location",
        "section",
        "table_id",
        "extraction_method",
        "confidence",
        "verification_status",
    ],
}

ALL_FIELDS = [f for group in FIELD_GROUPS.values() for f in group]


def load_manual_annotations(csv_path: Path) -> list[dict]:
    """Load manual annotations from CSV template."""
    records = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Convert empty strings to None, parse numbers
            rec = {}
            for k, v in row.items():
                if v == "" or v == "NR":
                    rec[k] = None
                elif k in ["gelma_concentration_percent_wv", "degree_of_methacrylation_percent",
                          "photoinitiator_concentration_percent_wv", "mixing_temperature_c",
                          "light_wavelength_nm", "light_intensity_mw_cm2", "exposure_time_s",
                          "sample_thickness_mm", "test_temperature_c", "strain_rate",
                          "frequency_hz", "strain_percent", "reported_value", "normalized_value",
                          "error_value", "n", "year"]:
                    try:
                        rec[k] = float(v) if "." in v else int(v)
                    except (ValueError, TypeError):
                        rec[k] = v
                else:
                    rec[k] = v
            records.append(rec)
    return records


def load_llm_extractions(extraction_dir: Path) -> dict[str, list[dict]]:
    """Load all LLM extractions, keyed by PMCID."""
    extractions = {}
    for json_file in extraction_dir.glob("*_extracted.json"):
        pmcid = json_file.stem.replace("_extracted", "")
        data = json.loads(json_file.read_text(encoding="utf-8"))
        extractions[pmcid] = data
    return extractions


def match_records(manual: list[dict], llm: list[dict]) -> list[tuple[dict, dict]]:
    """Match manual and LLM records by formulation_id and article identifiers."""
    # Group by article identifiers
    manual_by_key = defaultdict(list)
    for r in manual:
        key = (r.get("doi"), r.get("pmcid"), r.get("formulation_id"))
        manual_by_key[key].append(r)

    llm_by_key = defaultdict(list)
    for r in llm:
        key = (r.get("article", {}).get("doi"), r.get("article", {}).get("pmcid"), r.get("formulation_id"))
        llm_by_key[key].append(r)

    pairs = []
    for key, man_list in manual_by_key.items():
        llm_list = llm_by_key.get(key, [])
        # Simple 1:1 matching by order (assumes same formulation ordering)
        for i, man in enumerate(man_list):
            if i < len(llm_list):
                pairs.append((man, llm_list[i]))
            else:
                pairs.append((man, None))
    return pairs


def compare_values(manual_val: Any, llm_val: Any, field: str) -> dict:
    """Compare a single field value."""
    result = {
        "field": field,
        "manual": manual_val,
        "llm": llm_val,
        "match": False,
        "error": None,
    }

    if manual_val is None and llm_val is None:
        result["match"] = True
        return result

    if manual_val is None or llm_val is None:
        result["match"] = False
        return result

    # Numerical comparison
    if isinstance(manual_val, (int, float)) and isinstance(llm_val, (int, float)):
        if manual_val == 0:
            result["match"] = llm_val == 0
            result["error"] = abs(llm_val - manual_val) if not result["match"] else 0
        else:
            rel_error = abs(llm_val - manual_val) / abs(manual_val)
            result["error"] = rel_error
            result["match"] = rel_error < 0.05  # 5% tolerance
        return result

    # String comparison (case-insensitive, normalized)
    if isinstance(manual_val, str) and isinstance(llm_val, str):
        m = manual_val.strip().lower()
        l = llm_val.strip().lower()
        result["match"] = m == l
        return result

    # List comparison
    if isinstance(manual_val, list) and isinstance(llm_val, list):
        result["match"] = manual_val == llm_val
        return result

    result["match"] = manual_val == llm_val
    return result


def evaluate_field(field: str, manual_records: list[dict], llm_records: list[dict]) -> dict:
    """Evaluate a single field across all matched records."""
    pairs = match_records(manual_records, llm_records)

    tp = fp = fn = 0
    errors = []

    for man, llm in pairs:
        man_val = man.get(field) if man else None
        # Navigate LLM nested structure
        llm_val = None
        if llm:
            if field in llm:
                llm_val = llm[field]
            elif field in llm.get("components", {}):
                llm_val = llm["components"][field]
            elif field in llm.get("fabrication", {}):
                llm_val = llm["fabrication"][field]
            elif field in llm.get("test", {}):
                llm_val = llm["test"][field]
            elif field in llm.get("outcome", {}):
                llm_val = llm["outcome"][field]
            elif field in llm.get("provenance", {}):
                llm_val = llm["provenance"][field]
            elif field in llm.get("article", {}):
                llm_val = llm["article"][field]

        comp = compare_values(man_val, llm_val, field)

        if man_val is not None and llm_val is not None:
            if comp["match"]:
                tp += 1
            else:
                fp += 1
                fn += 1
            if comp["error"] is not None:
                errors.append(comp["error"])
        elif man_val is not None:
            fn += 1
        elif llm_val is not None:
            fp += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

    return {
        "field": field,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "mean_rel_error": np.mean(errors) if errors else None,
        "median_rel_error": np.median(errors) if errors else None,
    }


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Evaluate LLM extraction vs manual annotations")
    parser.add_argument("--manual", default="data/annotations/article_annotation_template.csv",
                        help="Manual annotations CSV")
    parser.add_argument("--extractions", default="data/extractions",
                        help="LLM extractions directory")
    parser.add_argument("--output", default="data/evaluation/results.json",
                        help="Output evaluation results")
    args = parser.parse_args()

    root = Path(__file__).parent.parent

    print("Loading manual annotations...")
    manual = load_manual_annotations(root / args.manual)
    print(f"  Loaded {len(manual)} manual records")

    print("Loading LLM extractions...")
    llm_by_pmcid = load_llm_extractions(root / args.extractions)
    print(f"  Loaded extractions for {len(llm_by_pmcid)} papers")

    # Combine all LLM records
    all_llm = []
    for pmcid, records in llm_by_pmcid.items():
        for r in records:
            if "article" not in r:
                r["article"] = {}
            r["article"]["pmcid"] = pmcid
            all_llm.append(r)

    # Filter manual to only papers with LLM extractions
    llm_pmcids = set(llm_by_pmcid.keys())
    manual_filtered = [r for r in manual if r.get("pmcid") in llm_pmcids]
    print(f"  Manual records for evaluated papers: {len(manual_filtered)}")

    print("\nEvaluating fields...")
    results = {}
    for field in ALL_FIELDS:
        res = evaluate_field(field, manual_filtered, all_llm)
        results[field] = res
        print(f"  {field}: P={res['precision']:.3f} R={res['recall']:.3f} F1={res['f1']:.3f} "
              f"(TP={res['tp']} FP={res['fp']} FN={res['fn']})"
              + (f" Err={res['mean_rel_error']:.3f}" if res['mean_rel_error'] else ""))

    # Summary by group
    print("\n=== Summary by Field Group ===")
    for group, fields in FIELD_GROUPS.items():
        group_results = [results[f] for f in fields if f in results]
        if group_results:
            avg_p = np.mean([r["precision"] for r in group_results])
            avg_r = np.mean([r["recall"] for r in group_results])
            avg_f1 = np.mean([r["f1"] for r in group_results])
            print(f"  {group}: P={avg_p:.3f} R={avg_r:.3f} F1={avg_f1:.3f}")

    # Overall
    all_results = [r for r in results.values() if r["tp"] + r["fp"] + r["fn"] > 0]
    if all_results:
        overall_p = np.mean([r["precision"] for r in all_results])
        overall_r = np.mean([r["recall"] for r in all_results])
        overall_f1 = np.mean([r["f1"] for r in all_results])
        print(f"\n=== Overall ===")
        print(f"  Macro-averaged: P={overall_p:.3f} R={overall_r:.3f} F1={overall_f1:.3f}")

    # Save detailed results
    out_path = root / args.output
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({
        "field_results": results,
        "summary": {
            "by_group": {g: {
                "precision": float(np.mean([results[f]["precision"] for f in fields if f in results])),
                "recall": float(np.mean([results[f]["recall"] for f in fields if f in results])),
                "f1": float(np.mean([results[f]["f1"] for f in fields if f in results])),
            } for g, fields in FIELD_GROUPS.items()},
            "overall": {
                "precision": float(overall_p) if all_results else 0,
                "recall": float(overall_r) if all_results else 0,
                "f1": float(overall_f1) if all_results else 0,
            }
        }
    }, indent=2), encoding="utf-8")
    print(f"\nSaved evaluation to {out_path}")


if __name__ == "__main__":
    main()