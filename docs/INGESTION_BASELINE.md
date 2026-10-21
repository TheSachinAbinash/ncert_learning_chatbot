**First native PDF extraction baseline — 20 October 2026.** The first executable ingestion experiment is complete. This is a diagnostic baseline, not an approved textbook pack or a finished import system.

The source was the [small Chemistry IUPAC PDF](https://drive.google.com/file/d/1UBQCiXCgaOeZ8IHl7lefquBjCPUrerJY/view) inside the authorized `ingestion-engine/Chemistry` folder. Its 1,373,670 bytes were temporarily staged locally, processed, and then removed. No other source originals were downloaded. The local report retains four reduced page renders and extracted diagnostic data, about 1.33 MB total. Drive originals were not modified.

Run details: Python 3.12.14; pdfplumber 0.11.9; pypdf 6.10.0; original-page previews rendered with bundled Poppler. Source SHA-256: `5b39bf0eecb34604837499016258985d4d327298b598d143e91fda925c216c7d`.

| Observation | Result | Interpretation |
|---|---:|---|
| Pages accounted for | 15 / 15 | All source pages have a result record |
| Page extraction exceptions | 0 | Parsing completed; this is not evidence of content completeness |
| Sparse native body text | 11 pages | Fewer than 25 extracted words outside the lower 10% band; review heuristic, not an OCR accuracy measure |
| Pages with raster regions | 12 | Images may contain essential prose, tables, and chemical structures |
| Pages with table candidates | 5 | Candidate structure is unverified |
| Native extractor disagreement | 3 pages | Whitespace-normalized outputs differ; investigate rather than choose automatically |
| Unmapped glyph signal | 1 page | A `(cid:...)` token needs review |
| Pages approved for answer index | 0 | This baseline intentionally never automatically approves extraction |

The rendered originals of pages 2 and 4 were visually inspected. Page 2 combines selectable text with a substantial image-based functional-group table. Page 4 contains a table with chemical rules and structures, while both native extractors return essentially its footer. These cases establish a concrete need for image-region OCR and structure-aware reconstruction. They do not establish which OCR/layout model will perform best.

`ingestion/inspect_pdf.py` now produces page-level text from two native extractors, candidate tables, image-region rectangles, character/word bounding boxes, a stable source fingerprint, and explicit review flags. `ingestion/report.py` creates the local HTML comparison report. The initial report's narrow layout was inspected in the browser; this is not a completed product design or a full responsive UI acceptance pass.

The report is generated locally at `output/ingestion/iupac/index.html`, with machine-readable records in `inspection.json`. Outputs remain ignored by git because they contain source material. The tool has no Drive credentials or networking: source retrieval currently remains a connector-assisted step. No third-party inference service or new package installation was needed.

Thirteen automated checks pass using synthetic PDFs, without private source data. They cover original case and subject words, table candidates, a footer-only image page, blank-page accounting, a recoverable page-level parser error, corrupt and encrypted inputs, registered source scope, byte/page limits, unchanged originals and repeatable fingerprints, output escaping, image-area overlap, missing renderers, and unmapped glyph detection.

The next extraction experiment should compare OCR/layout recovery on page 2's image table and page 4's rule table, preserving source coordinates and visually checking scientific symbols. Add difficult examples from Physics and Biology after this focused comparison. Reconstructing chemical diagrams requires separate fidelity checks; readable OCR alone cannot establish a correct molecular structure.

Next product-design work is a choice of visual directions for the import/review workspace, using these actual failure cases. The static report is evidence for that design, not its final specification. Resumable import, correction overlays, OCR, image/PPT adapters, and complete device packaging remain outstanding milestones.
