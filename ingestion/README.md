**Ingestion lab.** The native-text baseline and a sampled local OCR/layout experiment are implemented. Both use originals registered under the authorized `ingestion-engine` Drive root. Neither changes originals, approves answer evidence, or creates embeddings. Drive discovery remains connector-assisted, not a finished application integration.

Install the small baseline environment with `python -m pip install -r ingestion/requirements.txt`. Codex already has compatible bundled Python/PDF dependencies, so the initial experiment required no package installation. For tests, use `ingestion/requirements-test.txt`.

Run from the repository root:

```powershell
python -m ingestion.inspect_pdf tmp/ingestion/iupac.pdf --source-id 1UBQCiXCgaOeZ8IHl7lefquBjCPUrerJY --out output/ingestion/iupac
```

Add `--renderer C:/path/to/pdftoppm.exe` to include original-page JPEGs for pages 1, 2, 4, and 12. Without that option the report explicitly shows missing previews. The output directory must be new. The CLI refuses source files larger than 16 MiB, sources over 80 pages, and IDs not present in the authorized root's inventory. Limits protect this experiment's storage budget; they are not a complete production parser sandbox.

Outputs are `inspection.json`, a self-contained `index.html`, and at most four 1100-pixel page previews. Reports include source hash, extractor versions, page accounting, both native extraction results, words/characters with coordinates, image-region rectangles, candidate tables, and review flags. Original text is never lowercased or stripped of subject names. Every page remains unapproved, including apparently readable pages. Table candidates and word ordering are unverified, and image regions must not be treated as transcribed chemistry knowledge.

The generated files and source cache are ignored by git to avoid distributing source content accidentally. Small render previews are retained locally for review; temporary source originals should be removed after an experiment. The code itself never deletes user files. Document-level hard time/memory limits, general layout reconstruction, resumable jobs, images, and presentations remain subsequent work.

Run meaningful synthetic checks without private PDFs or network access:

```powershell
python -m unittest discover -s ingestion/tests -v
```

The checks cover an image page containing only a selectable footer, table/text preservation, blank pages, per-page failures, source identity and scope, corrupt/encrypted input, output escaping, preview failure, and storage/page limits.

**Local OCR and table candidates.** `requirements-ocr.txt` adds Pillow and pypdfium2 for source rendering and image crops. They were already bundled in the development environment; no model or new package was installed. The current OCR adapter uses Windows PowerShell 5.1 and the installed `Windows.Media.Ocr` English recognizer. It is a diagnostic Windows backend, not the eventual Android implementation. A missing language or unavailable engine is recorded explicitly.

```powershell
python -m ingestion.recover_pdf tmp/ingestion-ocr/sources/SOURCE_ID.pdf --source-id SOURCE_ID --pages 2 4 --out output/ingestion/phase2/chemistry
```

The experiment accepts at most two pages per source, 96 OCR candidates across those pages, 16 MiB of temporary crop images, and 8 MiB of retained output per experiment. Native text, whole-page OCR, image-region OCR, and cell-crop OCR remain separate. All candidates remain unapproved. Coordinate transforms retain the source crop; OCR word positions at nonzero text angle are explicitly unverified. The grid detector handles simple ruled-table candidates, not general table semantics or chemical-structure recognition.

`stage_source.ps1` can consume a fresh authenticated `file_uri.download_url` from the Drive connector. It checks the inventory allowlist and source size, streams with a 16 MiB cap, verifies a recorded hash when available, stages one source at a time, and retries transient HTTP errors. It never obtains OAuth credentials or changes sharing. Signed URLs expire and must not be stored in repository files. A 403 requires a fresh connector file reference, not broader permissions.

**Offline review workspace.** After the three sampled experiments exist, package them with:

```powershell
python -m ingestion.build_workspace output/ingestion/phase2
```

Open `output/ingestion/phase2/index.html` directly in a browser. No server, CDN, or runtime network request is needed. The workspace includes source selection, method tabs, crop highlights, Chemistry diagnostic checks, page-specific draft notes, local saving, and JSON note export. Region corrections and review decisions are described below. Saving a note is never an ingestion approval. Notes are browser-local; export them for portability. UI behavior and visual layout still require a browser acceptance pass: automated Browser Use rejected local-file navigation during development, so only packaging/data-contract checks and JavaScript syntax checks were completed.

The three main experiments cover Chemistry PDF pages 2/4, Physics pages 2/3, and Biology pages 7/9. Biology's preliminary cover/Hindi-front-matter sample is retained separately and excluded from the main content comparison. OCR language selection and front-matter detection must become explicit import steps; neither is automatically solved yet.

See `docs/INGESTION_OCR_COMPARISON.md` for results and limitations. Native parser, OCR, and workspace checks run together with the unittest command above; they use synthetic fixtures and mocked OCR, not private documents or network access.

**Correction overlays and text review.** The same workspace now provides an editable transcription below the unchanged raw extraction. Save a correction, flag a problem, exclude a region with a reason, or explicitly verify its text after comparing the source. Verification needs a reviewer and both source checks. Editing the transcription, review note, or reviewer clears those checks. Saved revisions remain available in the history; unsaved region drafts survive navigation within the open tab. Page notes remain separate.

Export corrections before moving browser/device, rebuilding into a different directory, or clearing browser data. Local-file browser storage behavior varies; if saving fails or an incompatible cache is found, the UI keeps new decisions in memory, preserves the previous cache, and asks you to export. Export includes **saved decisions only**, not unsaved drafts or page notes. Import validates the entire file before merging; divergent histories, stale extractions, unknown sources, and invalid states leave local decisions unchanged. Imports can extend an identical history but cannot silently roll it back. No automatic multi-tab synchronization is implemented; use one review tab per workspace.

The schema binds each revision chain to a source SHA-256, page, region, original-text hash, and geometry/method fingerprint. Raw `recovery.json` and source previews never change. Reviewer names are self-reported, and the local JSON is unsigned; this is a review audit trail, not authenticated proof of correctness. `verified_text` never sets `eligible_for_answer_index` to true. Scientific structure, source authority, page readiness, and indexing are separate future gates.

Validate an exported correction file against the registered measured reports:

```powershell
python -m ingestion.review path/to/source-studio-corrections.json --workspace output/ingestion/phase2
node --test ingestion/tests/review-store.test.cjs
```

The validator is read-only. It accepts only the known schema, at most 2 MiB, 250 region records, 50 revisions per region, 20,000 characters per transcription, 2,000 per reason, and 80 per reviewer. It checks every revision, not just the latest. It does not promote any record into an answer index. See `docs/INGESTION_CORRECTION_WORKFLOW.md` for the phase-three result and manual acceptance checklist.

**Tables and source figures.** The workspace now includes a separate structure inspector. Native table candidates preserve unresolved `null` values, empty strings, and missing row slots distinctly. OCR grids retain row/column positions, source boxes, failure flags, and links to the existing region-correction editor. Unextracted slots stay visible rather than being filled with guesses. Headers and merged-cell spans are `null` because they have not been established. A verified text cell never verifies table topology.

Embedded PDF images start with an unclassified role; a raster may be decoration, a page background, a scan, a table, or a figure. `samples/structure_annotations.json` registers three manually selected figures against source fingerprints, including a Physics vector diagram missed by raster extraction. Biology's caption is recovered only from its explicitly selected source rectangle. These are developer annotations, not automatic diagram detection, scientific interpretation, or an end-user region drawing tool. Manual and raw regions coexist so the original detector output is preserved.

Packaging writes `structures.json` and embeds the same records without a runtime fetch. The structure export contains raw candidates only; export corrections separately. In the inspector, clicking an OCR cell opens its transcription review. Native tables lack individual cell geometry and cannot use that cell-level correction action yet. Crop previews display retained page pixels, not regenerated diagrams.

To generate a separate structure artifact without overwriting an existing file:

```powershell
python -m ingestion.structures --workspace output/ingestion/phase2 --out tmp/structures-export.json
```

The default annotation file matches the registered six-page experiments. Supply `--annotations path/to/annotations.json` for a different sample; unknown sources, stale fingerprints, invalid boxes, and duplicate IDs fail. `build_workspace` can omit annotations with the Python API's `annotations_path=None` for synthetic packaging checks. Structural output has a 2 MiB budget; annotation input has a 128 KiB cap. Table dimensions are capped at 64 rows and 32 columns. These checks do not replace the future parser process sandbox.

**Source-scoped fidelity diagnostics.** A bounded runner checks exact case-sensitive cell text (whitespace collapsed only), literal scientific symbols in a specific cell, table dimensions, caption associations, and figure-region registration. It does not accept a correct word elsewhere on the page as a replacement. It reports separate check kinds and always labels this development set as non-held-out. Supplied private check records and reports remain under ignored `output/ingestion/`.

```powershell
python -m ingestion.evaluate_structures --manifest output/ingestion/phase2/structures.json --checks output/ingestion/phase2/structure-checks.json
node --test ingestion/tests/review-store.test.cjs ingestion/tests/structure-view.test.cjs
```

Add `--out NEW_FILE.json` for a new diagnostic artifact. Packaging automatically re-evaluates `structure-checks.json` when it is present in the workspace and embeds the results in a separate diagnostic panel. Checks run on raw extraction, so saved corrections do not silently improve the baseline score. The CLI result is operational success even when checks fail; inspect `summary.unmatched` rather than interpreting process exit 0 as extraction correctness.

See `docs/INGESTION_STRUCTURES.md` for measured observations, schema limits, and remaining acceptance work. The full Python suite and both Node test files run without private originals, downloads, or network access.

Baseline documentation: [pdfplumber](https://github.com/jsvine/pdfplumber), [pypdf text-extraction limitations](https://pypdf.readthedocs.io/en/stable/user/extract-text.html).
