**Structured tables and source figures — 21 October 2026.** This phase keeps candidate table relationships and visual regions inspectable without converting them into approved textbook evidence. It reuses the six sampled content pages and their retained extraction records; no Drive files were fetched, no originals staged, and no model or dependency installed.

The workspace now has a Tables, images & figures inspector. OCR table cells open the existing correction editor. Saved corrections appear in the table view with their text-review state; raw cell text and the exported raw structure manifest stay unchanged. Source-location actions highlight the table, image, or caption on the original page. Figure previews display a selected area of the retained page image, preserving the original drawing rather than generating a replacement. Browser visual and interaction acceptance is still pending because of the previously recorded local-file navigation restriction; no workaround was attempted.

**Measured scope.** The registered samples produce the following candidates, not confirmed tables or automatically understood figures:

| Source | Table candidates | Embedded image regions | Manually selected figures |
|---|---:|---:|---:|
| Chemistry, PDF pages 2/4 | 4 | 2 | 0 |
| Physics, PDF pages 2/3 | 1 | 2 | 1 |
| Biology, PDF pages 7/9 | 2 | 4 | 2 |

There are seven table candidates and eleven visual-region records, counting the three manual figure selections. Raw and manually selected regions intentionally coexist. Zero records are approved for answers. These six pages are diagnostic stress fixtures, not a complete or validated Class 12 corpus.

The records expose concrete failure cases:

- Biology page 7 contains a cell illustration, but line detection produces grid candidates inside it. One candidate has 77 row/column slots and only 15 extracted cells; 62 slots remain explicitly unextracted. A second candidate has two slots with no cell extraction. Both receive sparse-grid and incomplete-coverage warnings. This does not prove a universal diagram/table classifier works.
- Physics page 3 contains a vector diagram of a spherical shell. The raster extractor registers a small unrelated image region and misses the diagram. A manual source rectangle now retains that diagram as a figure candidate. General vector-figure detection remains unimplemented.
- Physics page 3 also has a native table candidate in the footer. It is preserved with a possible-footer warning rather than silently treated as subject matter.
- Biology's page-sized images are retained with a warning that they may be backgrounds or scans. The smaller illustrations are separately registered; an image object alone does not establish a semantic figure.
- A manually selected caption rectangle on Biology page 9 recovers the native caption for the inheritance illustration. Its association and text still require review; nearby prose is not attached automatically.

**Record contract.** `structures.json` uses `schema_version: 1`, kind `source_structure_candidates`. Each document carries its source ID, original SHA-256, and source metadata. Pages retain physical PDF number, dimensions, preview, and top-left PDF-point coordinates. Table and visual records have deterministic IDs within their source page, a record SHA-256, provenance method, review status, and `eligible_for_answer_index: false`.

Native table cells preserve `null`, `""`, and absent row slots as separate states. The parser supplied a table bounding box but not cell boxes; no cell geometry is invented. Headers, row spans, and column spans are unresolved. Native cell-level corrections therefore remain unsupported; the existing full-page text review is still available.

OCR grid cells retain row and column, crop box, raw text, flags, and a source/page/region review-target key. Failed OCR and missing extraction slots remain distinct. The table's candidate positions never imply that a missing slot is blank or a merged cell. Open-border flags survive into the view. Duplicate cell claims, wrong parents, orphan cell extractions, invalid positions, out-of-page boxes, and unordered grid lines fail rather than silently losing data.

Visual records distinguish unclassified raster objects from manually selected source regions. Manual annotations are bounded, source-fingerprint checked, and stored separately from raw extraction. The three checked-in selections contain coordinates and descriptive labels, not copies of the source drawings. Caption text is recovered from native words only inside the explicitly selected caption box. No figure labels, graph values, molecular relationships, or scientific semantics are certified by this phase. There is no interactive region-drawing editor yet.

The format is a candidate manifest, not a final textbook content pack. Scientific verification, source authority, syllabus mapping, page readiness, and answer eligibility remain separate work. Review records are local assertions; neither record hashes nor a reviewer badge authenticate correctness.

**Development diagnostics.** A new runner checks source-scoped cell text, symbols, table dimensions, figure registration, and linked captions. Text comparison preserves case and notation and collapses whitespace only. Checks bind to the source SHA-256 and page, and a correct symbol in a different table cannot hide a local extraction failure. These examples were inspected during development and are explicitly not held out.

The current private eight-check set reports:

| Check kind | Matched | Interpretation |
|---|---:|---|
| Cell text | 4 / 4 | Four selected native/OCR cell transcriptions agree with the inspected source |
| Scientific symbol | 0 / 1 | The triple bond in the raster nitrile cell remains absent from its OCR transcription |
| Table dimensions | 1 / 1 | One selected native table has the expected candidate dimensions; merged-cell semantics remain unresolved |
| Linked caption | 1 / 1 | Native text in the selected Biology caption region matches the check |
| Manual region registration | 1 / 1 | The selected Physics rectangle survives packaging; this does not measure automatic figure detection |

Do not convert these counts into an OCR accuracy percentage or compare them directly with the earlier seven-anchor experiment: the checks and target regions differ. The structured tests add cell-position and association constraints. They do not demonstrate reliable full-page extraction, diagram understanding, or generalization. Real check records remain in ignored output; public tests use original synthetic content.

The evaluator reports unsuccessful checks as data rather than crashing. Operational exit status 0 means the evaluation ran; callers must inspect its unmatched count. A malformed check set, stale source identity, or unsupported check kind is an operational error. Packaging re-evaluates the optional local check file and embeds the same raw-extraction result in the workspace; user corrections cannot silently alter those baseline counts.

**Validation and remaining work.** The synthetic checks cover symbol substitution, case changes, swapped cells, unrelated words, incorrect figure roles/crops, missing captions, failed OCR with leftover text, null/empty/missing cell distinctions, orphan and conflicting associations, manual annotation scope, original-report preservation, and text-review states that never approve a table. Packaging verifies that the JSON sidecar and embedded manifest agree. Node checks exercise the pure table projection without pretending to test browser behavior.

All 51 Python tests and 12 Node tests pass, together with JavaScript syntax and Git whitespace checks. Rebuilding the actual workspace preserved the hashes of all four retained measured recovery reports, including the preliminary Biology sample. The phase-two directory now contains 2,696,046 bytes (about 2.70 MB), including the new manifests and diagnostics; the OCR temporary-source area contains zero file bytes. Private check records, generated previews, and source content remain ignored by Git.

Before accepting the interface, manually check horizontal table scrolling, keyboard cell selection, focus transfer into the transcription editor, source highlights, crop visibility, document switching, exported records, and saved correction states at laptop and Android widths. Source previews and CLI checks have been inspected; no browser interaction or phone runtime test has passed yet.

The next ingestion work is resumable job orchestration and direct-image/PPTX adapters exercised with redistributable synthetic files. General OCR/layout backend comparison, merged-cell repair, a region/caption editing workflow, held-out source labeling, and actual laptop/Android performance checks remain necessary before scaling to books or building answer indexes.
