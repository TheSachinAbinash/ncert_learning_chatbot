# Canonical source content — R3, 23 October 2026

R3 adds reviewed content blocks between source extraction and student lookup. The implementation checkpoint is `30ae211`. It preserves headings, paragraphs, lists, equations, tables, captions, figures, exercises, and worked examples. Automatic adapters produce proposals; source comparison and explicit structure review are still required. No content gains answer authority.

## Contracts and compatibility

| Record | Version and behavior |
|---|---|
| Existing jobs, review sessions, and source packs | Unchanged; source/review packs remain version 2 |
| Canonical proposals | `canonical_source_content`, version 1 |
| Structure reviews | `canonical_structure_reviews`, version 1 |
| Canonical builder pack | `ncert_canonical_source_pack`, version 1, wrapping the immutable version-2 source pack |
| Compiled canonical library | SQLite `user_version=3`; existing version-2 libraries remain readable |
| Canonical lookup response | Version 3, with independently cited structure components |

The wrapper retains original extraction history, raw table candidates, source review, and canonical decisions as builder audit data. The student library contains included reviewed blocks, exact atomic text, selected original crops, source metadata, and coverage. It does not install uncorrected raw table candidates as reviewed tables. A catalog for canonical compilation must name the **wrapper's** `content_id`, not the underlying source pack's ID. Draft source/canonical packs cannot enter lookup.

`contracts/canonical-v1.schema.json` supplies shared field lists/enums and structural documentation. Python and JavaScript semantic validators also check fingerprints, parent membership, geometry, table topology, relationships, and revision-bound decisions. Twenty-eight original shared policy vectors plus a numeric/Unicode hash vector run in both languages. Generic JSON Schema execution is not a runtime dependency. `lookup-v3.schema.json` documents the new response shape. Native code must consume the same fixtures when implemented; no native conformance run is claimed yet.

## Source adapters and review

`ingestion.canonical_content.from_pack` adapts durable-job source packs. Reviewed transcriptions become paragraph proposals; native/PPTX/vision table candidates retain their cell values with unresolved topology; selected visuals require original crops. Classification, ordering, headers, merges, and caption associations are not inferred to satisfy readiness.

`from_structures` adapts earlier `structures.py` manifests. It requires matching source fingerprint and physical page, checks each legacy record hash, retains the complete original record under `origin`, and marks its structure/transcription unresolved. Null, blank, and unavailable legacy cell values remain distinguishable. Legacy MediaBox annotations are accepted only when an explicitly recorded identity viewport matches; rotated/offset/CropBox cases need a deliberate coordinate rebase or fresh annotations. Missing transforms are not treated as identity. Legacy raw records stay in the builder audit and are omitted from compiled student blocks.

Each block has an owner unit, stable author-assigned `anchor`, explicit reading order, source bounds or an explicit unavailable geometry value, extraction/annotation method, source ranges, unresolved issues, and typed links. Source ranges retain reviewed-transcription target identity, Unicode code-point offsets, and exact text hash. Display text stays exact. FTS case/token handling and assembled row search text are retrieval mechanisms; they never rewrite displayed science.

Review records bind the block's revision **and the current revisions of its linked blocks**. Changing a caption/example can invalidate a relationship review even when the referring block's own text is unchanged. Explicit checks cover source comparison, geometry, structure, and coverage. Exclusions require a reviewer/reason and cannot claim verification. Partial review can be saved as a draft, but reviewed packs require every proposed block included or excluded, no included links to excluded blocks, and complete accounting of reviewed source text. Coverage records retain included/excluded ranges, exclusion reasons, and unassigned gaps. Already excluded source targets remain recorded in the underlying source pack; they cannot silently reappear as canonical source ranges.

Included text blocks must contain nonblank text; deleting the text while retaining its source range does not satisfy coverage review. Empty source areas can be explicitly excluded, while reviewed empty table cells and crop-only equations retain their distinct representations.

Edits are made to a new proposal file, then sealed into a new file; sealing computes fingerprints and creates no approvals. CLI output files use exclusive creation. Historical packs/review files are not rewritten automatically. The legacy CLI below still creates its two region output files independently; it can leave a readable partial output if publication fails. For new work use the R4 document runner, which supervises crops and publishes their content/assets together in a new folder (see `BOUNDED_DOCUMENTS.md`).

## Tables, equations, and source figures

Tables account for every slot, with explicit row/column headers, spans, merge ownership, cell text, and available geometry. `value`, `empty`, `missing`, `covered`, and `unresolved` are distinct states. Merge owners cannot overlap; covered slots must point back to the correct owner. Cells with available geometry must lie inside their table. Zero-dimensional failed detections can be retained as draft proposals but cannot be included. Current limits are 64 rows, 32 columns, and four header rows/columns, within the overall content byte limit.

The compiler indexes coherent row views containing column headers, row headers, body values, and merged owners. Components follow row/column coordinates even if the input cell array is reordered. Search returns individual components with independent exact cell citations; empty/missing/covered slots remain explicit without invented quotes. Parent tables remain accessible by block ID. When only a parent-table rectangle is known, `geometry_precision: parent_table` prevents that highlight from claiming individual cell geometry. Caption/section/example links remain available with the parent block.

Equations preserve exact reviewed notation, with explicit links to definitions, units, conditions, and worked examples. An unresolved transcription can be included as an **original source crop** with `text=null` and the specific `transcription_unresolved` issue; it contributes no guessed equation text to search. Other unresolved structures must be resolved or excluded.

Figures carry original raster or rendered-vector crops, source transforms, clipping bounds, image hash, and explicit caption and figure-number links. Figure-number labels are separate source text blocks, not guessed numbers. Models never redraw diagrams here. The source crop remains a reproduction of the source, with its bounded render/downscale recipe recorded; it is not necessarily an unscaled embedded-file export.

`attach_regions` / the `regions` CLI hashes the original PDF, PNG/JPEG, or macro-free PPTX before processing. PDFs/images reuse the R2 original-region path. PPTX uses the installed LibreOffice converter, verifies full slide count/hidden-slide alignment and aspect ratio, then renders selected rectangles directly from the converted PDF. It records the original PPTX hash, source slide/EMU size, converter engine, converted PDF hash, and R2 crop transforms. The 1100-pixel review preview is never the input to these crops. Fonts/layout can differ from PowerPoint; count/aspect checks are not visual-equivalence approval. Conversion metadata can change across rerenders, requiring another review. All original/crop comparisons remain explicit.

## Identity, citations, and bookmarks

Logical block identity hashes source ID, immutable document fingerprint, physical unit number, and anchor. It excludes global pack content ID and job ID. Reusing an anchor for unrelated content is an authoring error; revisions disclose content changes. A different document/edition fingerprint creates another namespace; no text-similarity migration or edition fallback occurs.

Revisions bind block content, geometry, links, method/origin, source ranges, crop provenance, and source checkpoint/transcription binding. Atomic span/view IDs bind logical block and revision. Unchanged content survives repackaging without duplicate logical blocks. A changed extraction variant or source binding can conservatively require another review.

Canonical fingerprints use a versioned typed encoding before SHA-256: null/boolean/string/array/object values have distinct tags; numbers use finite IEEE-754 binary64 big-endian hexadecimal with negative zero normalized and integer-valued numbers within the safe integer range. Object keys sort by Unicode code point. Thus Python `1.0` and JavaScript `1`, and different exponent spellings, agree without collisions between number encodings and source strings. The shared numeric/Unicode vector tests this policy.

Citations retain library ID, pack ID, atomic span ID/hash, and exact code-point offsets. An old citation requires its original installed library, even when a new pack contains unchanged text. `resolve_bookmark` is the explicit update path: `{source_id, document_id, block_id, revision_id}` returns `unchanged`, `revised`, or `not_installed`, along with current source content when available. It never silently changes an old citation.

Canonical lookup version 3 retains `quote`/`citation` as aliases of the first excerpt. `components` preserve source row/column/merge state and their own `excerpts`; a component's `excerpt` aliases its first excerpt, or is null when unavailable/withheld. Query terms spread across a paragraph remain separately cited. Literal matching requires an actual atomic span match and cannot match a string invented by joining adjacent cells. Distinct matching terms get display budget before long/repeated context. Each quote is at most 800 code points; each result has at most 96 excerpts, 12,000 quoted code points, and 192 component slots. `complete_text_shown` and `full_content_requires_read_block` make truncation explicit. Use `read_block` for the full table or related figure/caption content.

## CLI workflow

Start with an existing reviewed version-2 source pack. Draft source packs can be inspected, but a reviewed canonical pack requires the underlying source review to be complete.

```powershell
python -m ingestion.canonical_content draft path/to/source-pack.json --out output/canonical-proposals.json
# Optionally adapt an old structures.py manifest:
python -m ingestion.canonical_content draft path/to/source-pack.json --structures path/to/structures.json --out output/canonical-legacy-proposals.json
# Edit a NEW proposal file: classify/order/split blocks, keep source ranges, resolve topology/links.
python -m ingestion.canonical_content seal path/to/edited-proposals.json --out output/canonical-sealed.json
python -m ingestion.canonical_content regions output/canonical-sealed.json --sources path/to/source-paths.json --assets-out output/canonical-assets.json --out output/canonical-with-regions.json
# Review against originals; write explicit decisions using current block and linked revisions.
python -m ingestion.canonical_content build path/to/source-pack.json --content output/canonical-with-regions.json --reviews path/to/structure-reviews.json --assets output/canonical-assets.json --mode reviewed --out output/canonical-pack.json
python -m ingestion.content_pack validate output/canonical-pack.json
python -m ingestion.library_builder output/canonical-pack.json --catalog path/to/canonical-catalog.json --out output/canonical-library.sqlite3
python -m study --library output/canonical-library.sqlite3 search "Iron Resistance" --book-id original-canonical
python -m study --library output/canonical-library.sqlite3 block BLOCK_ID
python -m study --library output/canonical-library.sqlite3 bookmark path/to/bookmark.json
```

The sources file maps unit keys to original local paths. It never searches/downloads Drive. Use `--assets-existing FILE` to retain already staged crops when rendering additional units. PPTX conversion accepts at most sixteen source regions per conversion. Original sources remain subject to the current 16 MiB/80-page and adapter limits; region PNGs remain capped at 2400 pixels per edge and 2 MiB. Canonical content is capped at 500 blocks/2 MiB, crop payloads at 4 MiB, wrapped packs at 8 MiB, and compiled libraries at 32 MiB. Reused crops deduplicate by content-addressed PNG path. Those limits describe the legacy direct commands. R4 now supplies a separate managed document runner for E: staging, larger-document batches, supervised process limits, deduplicated audits and atomic region publication; see `BOUNDED_DOCUMENTS.md`. Its source/review/pack output remains compatible with the contracts in this guide.

The JSON structure-review envelope is version 1, kind `canonical_structure_reviews`, with `records`. Each record contains `block_id`, `block_revision`, `linked_revisions`, `state`, `reviewer`, `reason`, `checks`, UTC `updated_at`, and `eligible_for_answer_index:false`. Use `linked_revisions(content, block)` to obtain the relationship snapshot; it grants no approval. Included records require all four checks; excluded records require all false. The demo supplies complete explicitly automated examples. A richer editor is deferred to the UI chat.

## Actual evidence and remaining gates

`python -m ingestion.demo_canonical NEW_DIRECTORY` authors an original two-page PDF, retains all nine block kinds, performs explicitly labeled automated fixture reviews, stages an original vector crop, compiles a library, and verifies table citations and figure/caption access. The final local run is `output/ingestion/phase11-r3/checkpoint-demo/`: **17 blocks, nine kinds, two source units, a 262,144-byte library**. Three table-text lines are explicitly excluded in favor of the reviewed cell representation. All remaining reviewed text is accounted for. The `cli-checkpoint/` run independently reproduces the same canonical pack using draft/seal/regions/build/validate/compile commands, then checks citation/bookmark resolution.

A separate actual original PPTX run under `pptx-original/` used **LibreOffice 26.8.1.1**, preserved the two-slide source count including its hidden slide, and rendered the selected visible table region at **2399×413** pixels. Visual inspection found its header labels, merged body text, and borders present. Raw conversion/region metadata and source hashes are retained. This is a format diagnostic, not PowerPoint equivalence, textbook accuracy, or hidden-slide inclusion approval. Mocked tests separately reject missing slides and mismatched source-slide provenance. No real user documents were processed.

Full local validation passed: **170 Python tests and 65 Node tests**, including 28 shared canonical vectors. Additional checks cover reviewed cell correction, original image EXIF/crop installation, vector caption/figure-number access, equation context and crop-only equations, cross-page links, missing/empty/merged cells, distant Unicode excerpts, exact citations, literal boundaries, partial drafts, stale linked reviews, source/asset tampering, coverage gaps, repackaged bookmarks, and unchanged-build deduplication. Hosted CI, premium UI/browser acceptance, independently reviewed Class 12 chapters, and physical Android/native measurements remain unverified.

There were no model calls, model/dependency downloads, Drive access, or curriculum approvals in R3. At the R3 checkpoint, R4 supervised bounded full-document processing was next; it is now implemented in the separate document runner. R5 real complete chapter fidelity and R6 native Windows/Android feasibility remain separate release gates.
