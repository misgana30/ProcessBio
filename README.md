# ProcessBio-GelMA Starter

## Working title
**ProcessBio-GelMA: A Provenance-Grounded LLM Framework for Extracting Photocrosslinked Hydrogel Fabrication–Property Relationships**

## Primary scientific question
Does adding fabrication and testing metadata improve prediction of GelMA hydrogel mechanical properties beyond composition-only information?

## Initial scope
- Material: photocrosslinked gelatin methacryloyl (GelMA) hydrogels
- Article type: primary research
- Access: Europe PMC Open Access full text first
- Primary outcome: compressive modulus (kPa)
- Secondary outcomes: storage modulus, swelling ratio, gelation/crosslinking time
- Initial pilot: 25 manually reviewed papers
- Benchmark target: 75–100 manually annotated papers
- Full database target: 200–400 papers, subject to usable data availability

## Phase 1: pilot
1. Retrieve article metadata using the Europe PMC REST API.
2. Download full-text XML only for articles in the OA subset.
3. Screen titles and abstracts for GelMA formulation/property experiments.
4. Manually annotate 25 papers using `data/annotations/article_annotation_template.csv`.
5. Refine the ontology after the first 10 papers.
6. Test a structured LLM extraction prompt against the manual annotations.
7. Evaluate field-level precision, recall, F1, numerical error, unit normalization, and source-location accuracy.

## Inclusion criteria
- Experimental GelMA hydrogel fabrication.
- Reports at least one quantitative material property.
- Provides enough fabrication detail to associate a formulation with an outcome.
- Full text is lawfully accessible for analysis.
- English-language article for the first benchmark.

## Exclusion criteria
- Review, perspective, conference abstract, or protocol without original measurements.
- GelMA used only as a commercial substrate with no formulation information.
- Outcome reported only graphically in Phase 1.
- Composite material where the GelMA-specific formulation cannot be resolved.
- No identifiable relation between formulation and measured property.

## Repository rule
Do not commit PDFs, full article text, figures, or long quotations. Store only article identifiers, normalized facts, source locations, confidence, and verification status.