"""LLM-based extraction of GelMA formulation-property records from full-text XML."""
from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import jsonschema
import requests
from pydantic import BaseModel, Field


class ExtractionConfig(BaseModel):
    provider: str = "openai"  # openai, anthropic, ollama
    model: str = "gpt-4o-mini"
    api_key: str | None = None
    base_url: str | None = None
    temperature: float = 0.0
    max_tokens: int = 4000


def load_prompt(prompt_path: Path) -> str:
    return prompt_path.read_text(encoding="utf-8")


def load_schema(schema_path: Path) -> dict:
    return json.loads(schema_path.read_text(encoding="utf-8"))


def extract_xml_text(xml_path: Path) -> str:
    """Extract readable text from full-text XML, focusing on relevant sections."""
    tree = ET.parse(xml_path)
    root = tree.getroot()

    # Namespace handling for JATS/NLM DTD
    ns = {"jats": "http://jats.nlm.nih.gov"}

    sections = []
    for sec in root.findall(".//jats:sec", ns) or root.findall(".//sec"):
        title_elem = sec.find("jats:title", ns) or sec.find("title")
        title = title_elem.text if title_elem is not None else ""
        title_lower = title.lower()

        # Prioritize methods, materials, results, characterization sections
        if any(kw in title_lower for kw in ["method", "material", "fabric", "crosslink", "photo", "mechan", "rheolog", "swell", "result", "character", "discussion"]):
            text_parts = []
            for p in sec.findall(".//jats:p", ns) or sec.findall(".//p"):
                if p.text:
                    text_parts.append(p.text)
                for child in p:
                    if child.tail:
                        text_parts.append(child.tail)
            if text_parts:
                sections.append(f"## {title}\n" + " ".join(text_parts))

    # Also capture tables
    for table in root.findall(".//jats:table-wrap", ns) or root.findall(".//table-wrap"):
        caption = ""
        cap_elem = table.find("jats:caption", ns) or table.find("caption")
        if cap_elem is not None and cap_elem.text:
            caption = cap_elem.text
        table_text = f"## Table: {caption}\n"
        for row in table.findall(".//jats:row", ns) or table.findall(".//row"):
            cells = []
            for cell in row.findall(".//jats:entry", ns) or row.findall(".//entry"):
                if cell.text:
                    cells.append(cell.text)
            if cells:
                table_text += " | ".join(cells) + "\n"
        sections.append(table_text)

    return "\n\n".join(sections)


def call_llm(config: ExtractionConfig, prompt: str, article_text: str) -> str:
    """Call LLM API and return response text."""
    system_prompt = prompt
    user_prompt = f"Article text:\n{article_text}\n\nExtract records as JSON array."

    if config.provider == "openai":
        api_key = config.api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not set")
        url = (config.base_url or "https://api.openai.com/v1") + "/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    elif config.provider == "anthropic":
        api_key = config.api_key or os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not set")
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": api_key, "Content-Type": "application/json", "anthropic-version": "2023-06-01"}
        payload = {
            "model": config.model,
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json()["content"][0]["text"]

    elif config.provider == "ollama":
        url = (config.base_url or "http://localhost:11434") + "/api/chat"
        payload = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {"temperature": config.temperature, "num_predict": config.max_tokens},
            "stream": False,
        }
        resp = requests.post(url, json=payload, timeout=180)
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    else:
        raise ValueError(f"Unknown provider: {config.provider}")


def parse_llm_json(response: str) -> list[dict]:
    """Extract JSON array from LLM response."""
    # Try to find JSON array in response
    match = re.search(r"\[.*\]", response, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    # Try whole response
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        return []


def validate_records(records: list[dict], schema: dict) -> list[dict]:
    """Validate records against schema, return valid ones with errors noted."""
    valid = []
    for i, rec in enumerate(records):
        try:
            jsonschema.validate(rec, schema)
            valid.append(rec)
        except jsonschema.ValidationError as e:
            print(f"  Record {i} validation error: {e.message}")
            rec["_validation_error"] = str(e)
            valid.append(rec)
    return valid


def extract_from_pmcid(pmcid: str, config: ExtractionConfig, root: Path) -> list[dict]:
    """Run full extraction pipeline for one PMCID."""
    xml_path = root / "data" / "fulltext_xml" / f"{pmcid}.xml"
    if not xml_path.exists():
        raise FileNotFoundError(f"XML not found: {xml_path}")

    prompt = load_prompt(root / "config" / "extraction_prompt.txt")
    schema = load_schema(root / "config" / "gelma_record_schema.json")

    print(f"Extracting text from {pmcid}...")
    article_text = extract_xml_text(xml_path)
    print(f"  Text length: {len(article_text)} chars")

    print(f"Calling LLM ({config.provider}/{config.model})...")
    response = call_llm(config, prompt, article_text)

    print("Parsing response...")
    records = parse_llm_json(response)
    print(f"  Found {len(records)} records")

    print("Validating against schema...")
    records = validate_records(records, schema)

    return records


def main():
    import argparse

    parser = argparse.ArgumentParser(description="LLM extraction for GelMA papers")
    parser.add_argument("--pmcid", help="Single PMCID to process")
    parser.add_argument("--queue", help="CSV queue file", default="data/annotations/annotation_queue.csv")
    parser.add_argument("--provider", default="openai", choices=["openai", "anthropic", "ollama"])
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument("--api-key", help="API key (or set env var)")
    parser.add_argument("--base-url", help="Custom base URL for API")
    parser.add_argument("--max-papers", type=int, default=5, help="Max papers from queue")
    parser.add_argument("--output-dir", default="data/extractions", help="Output directory")
    args = parser.parse_args()

    root = Path(__file__).parent.parent
    out_dir = root / args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    config = ExtractionConfig(
        provider=args.provider,
        model=args.model,
        api_key=args.api_key,
        base_url=args.base_url,
    )

    pmcids = []
    if args.pmcid:
        pmcids = [args.pmcid]
    else:
        import csv
        with open(root / args.queue, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row["status"] == "pending" and len(pmcids) < args.max_papers:
                    pmcids.append(row["pmcid"])

    print(f"Processing {len(pmcids)} papers...")
    for pmcid in pmcids:
        try:
            records = extract_from_pmcid(pmcid, config, root)
            out_file = out_dir / f"{pmcid}_extracted.json"
            out_file.write_text(json.dumps(records, indent=2), encoding="utf-8")
            print(f"  Saved {len(records)} records to {out_file}")
        except Exception as e:
            print(f"  ERROR on {pmcid}: {e}")


if __name__ == "__main__":
    main()