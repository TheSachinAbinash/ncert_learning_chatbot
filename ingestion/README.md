**Ingestion lab.** Native PDF inspection, sampled local OCR, correction overlays, and structured source candidates are implemented for the registered Drive samples. A durable job runner now adds bounded PDF, PNG/JPEG, and PPTX adapters, exercised with small original synthetic inputs. Neither route changes originals, approves answer evidence, or creates embeddings. Drive discovery remains connector-assisted, not a finished application integration.

Install the small baseline environment with `python -m pip install -r ingestion/requirements.txt`. Codex already has compatible bundled Python/PDF dependencies, so the initial experiment required no package installation. For tests, use `ingestion/requirements-test.txt`.

Run from the repository root:

```powershell
python -m ingestion.inspect_pdf tmp/ingestion/iupac.pdf --source-id 1UBQCiXCgaOeZ8IHl7lefquBjCPUrerJY --out output/ingestion/iupac
```

Add `--renderer C:/path/to/pdftoppm.exe` to include original-page JPEGs for pages 1, 2, 4, and 12. Without that option the report explicitly shows missing previews. The output directory must be new. The CLI refuses source files larger than 16 MiB, sources over 80 pages, and IDs not present in the authorized root's inventory. Limits protect this experiment's storage budget; they are not a complete production parser sandbox.

Outputs are `inspection.json`, a self-contained `index.html`, and at most four 1100-pixel page previews. Reports include source hash, extractor versions, page accounting, both native extraction results, words/characters with coordinates, image-region rectangles, candidate tables, and review flags. Original text is never lowercased or stripped of subject names. Every page remains unapproved, including apparently readable pages. Table candidates and word ordering are unverified, and image regions must not be treated as transcribed chemistry knowledge.

The generated files and source cache are ignored by git to avoid distributing source content accidentally. Small render previews are retained locally for review; temporary source originals should be removed after an experiment. These early baseline CLIs do not delete user originals. Optional slide rendering and common review are described later in this guide; document-level hard parser isolation and general layout reconstruction remain outstanding.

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

**Durable imports.** `ingestion.jobs` stores per-page/slide checkpoints and assets together in SQLite. Originals are referenced by path and SHA-256, never copied into the database. A job may resume with a restaged copy at another path only when the bytes match. The earlier `inspect_pdf` and `recover_pdf` experiment CLIs remain unchanged. Job units now project into a common source-review contract; overlays preserve the saved extraction.

```powershell
python -m ingestion.jobs create path/to/source.png --ocr windows --language en-US
python -m ingestion.jobs run JOB_ID --max-units 1
python -m ingestion.jobs status JOB_ID
python -m ingestion.jobs run JOB_ID
python -m ingestion.jobs run JOB_ID --retry-failed
python -m ingestion.jobs run JOB_ID --source-path path/to/the/same/original.png
```

Use `--ocr disabled` (the default) for native-only extraction or to inspect an image without transcribing it. This produces an explicit transcription gap, never an empty successful OCR result. `--units 1 3` on creation selects physical PDF pages or presentation-order slides. Registered Drive PDFs can be bound to the existing allowlist with `--drive-source-id`; the staged file must match its pinned hash and size. This CLI does not discover, download, or expand Drive access. Local imports are explicitly named files, not a directory scan.

Pause and cancel requests take effect between units, preserving the unit currently being processed. Cancelled jobs require an explicit resume:

```powershell
python -m ingestion.jobs pause JOB_ID
python -m ingestion.jobs cancel JOB_ID
python -m ingestion.jobs resume JOB_ID
```

`run` resumes paused/interrupted jobs and skips successful units. Failed units are retried only with `--retry-failed`. Changed originals or extraction signatures cannot silently reuse previous results. Package/code fingerprints and OCR options are part of the job identity. OS file locks prevent two workers from using the same job; SQLite transactions commit a unit result and its preview blobs together. The database defaults to `output/ingestion/jobs.sqlite3`; pass `--db PATH` before the subcommand for a separate store.

Images support PNG/JPEG, apply EXIF orientation once, record the oriented pixel dimensions, and render transparent pixels against white for the preview/OCR view. PPTX reads the presentation's relationship order, text runs including baseline metadata, table cells and raw merge attributes, hidden-slide state, and supported embedded-image previews. The native adapter does not render a full slide; a separate optional LibreOffice route is described below. Groups, inherited layout, drawings, charts, SmartArt, equations, notes, unsupported media, image cropping, and linked external content have explicit unresolved flags. No external relationship is fetched by the native adapter. `.ppt` and `.pptm` are rejected rather than treated as PPTX. See `docs/INGESTION_JOBS.md` for bounds and limitations.

**Inspect a job snapshot.** Both export routes require a new output folder:

```powershell
python -m ingestion.jobs export JOB_ID output/ingestion/job-export-new
python -m ingestion.job_workspace --jobs JOB_ID_A JOB_ID_B --out output/ingestion/job-view-new
```

The generated `index.html` is an offline workspace with saved/pending/failed units, source-bound text correction, separate unit-readiness checks, extraction flags, and a processing timeline. Extraction and recovery remain snapshots; the page never starts jobs or uploads data. Review decisions persist separately in browser storage and can be exported/imported. Regenerate into a new folder to inspect newer extraction progress. Exported raw job JSON does not embed preview pixels; keep its snapshot folder with it. Portable source packs do embed their preview assets. Existing generated outputs and originals are never overwritten. Browser visual/interaction acceptance is still pending under the previously recorded navigation restriction.

**Review and portable packs.** Render a PPTX separately before packaging the common editor. Rendering requires a locally installed LibreOffice, creates a temporary isolated profile, and checks physical slide count including hidden slides. It does not update extraction checkpoints. Both commands require new output folders:

```powershell
python -m ingestion.render_slides PPTX_JOB_ID --out output/ingestion/renders-new/PPTX_JOB_ID
python -m ingestion.job_workspace --jobs JOB_ID_A PPTX_JOB_ID --renderings output/ingestion/renders-new --out output/ingestion/review-new
```

Compare each region with the source, save text decisions, then review the whole unit's coverage, tables, visuals, and exclusions. Later text changes invalidate unit readiness. A reviewed pack requires every selected unit ready or explicitly excluded and at least one included reviewed unit. Drafts preserve unfinished work. Neither state grants answer eligibility. Export a review session from the browser for the CLI:

```powershell
python -m ingestion.content_pack build --jobs JOB_ID_A PPTX_JOB_ID --renderings output/ingestion/renders-new --session path/to/source-studio-job-review.json --title "My source pack" --version 0.1.0 --mode reviewed --out output/ingestion/my-pack-0.1.0.ncertpack.json
python -m ingestion.content_pack validate output/ingestion/my-pack-0.1.0.ncertpack.json
```

Use `--mode draft` and omit `--session` for an unreviewed source snapshot. Packs have an 8 MiB development limit and embed raw checkpoints, original previews, source identities, review histories, and explicit omissions. They are unsigned source-review artifacts, not student-installable textbook indexes. See [the review/pack contract and acceptance checklist](../docs/INGESTION_REVIEW_PACKS.md).

**Reproduce the small format demonstration.** Use a new root directory:

```powershell
python -m ingestion.demo_jobs prepare output/ingestion/demo-new
python -m ingestion.demo_jobs run output/ingestion/demo-new
```

The fixture builder needs the already documented test dependencies (ReportLab and Pillow). Its minimal OOXML packages are parser fixtures, not PowerPoint-rendered presentation deliverables. Preparation creates about 19 KB of original synthetic inputs; it never accesses Drive. The run deliberately stops after the first PDF checkpoint, resumes it, checks that its checksum/attempt count stayed unchanged, and packages three jobs. Pass `--image-ocr windows` to `prepare` to exercise the installed local Windows engine on the PNG. If the host blocks that adapter, the image unit is marked failed; retry that unit in an authorized environment instead of treating the failure as absent source content.

Pass `--render-slides` to `run` to include full-slide previews using installed LibreOffice. No renderer is downloaded. The fixture intentionally retains unsupported graphic and grouped-geometry flags even when the complete slide is visible.

Run all synthetic checks with the existing Python unittest command and:

```powershell
node --test ingestion/tests/review-store.test.cjs ingestion/tests/structure-view.test.cjs ingestion/tests/jobs-view.test.cjs ingestion/tests/unit-policy.test.cjs
```

**Measured diagnostics and local vision candidates.** The benchmark runner preserves separate native/OCR checkpoints, explicit errors, runtime configuration, timings, export bytes, source-scoped anchors, and the count of reused units. Reused checkpoints must not be presented as fresh extraction speed:

```powershell
python -m ingestion.benchmark path/to/source.pdf --units 2 4 --out output/ingestion/benchmark-new
python -m ingestion.benchmark path/to/source.pdf --units 2 4 --modes disabled --db output/ingestion/fresh-benchmark.sqlite3 --out output/ingestion/native-benchmark-new
```

Use `--drive-source-id ID` only for a matching registered/pinned source, `--challenge FILE` for a source-bound schema-1 `ingestion_anchor_challenge`, and `--retry-failed` for an explicit retry in another output folder. Inspect every run's state: an operationally complete benchmark can contain failed extraction units. An anchor's unit-wide literal match is separate from its source-rectangle match. Unverified OCR mapping is unavailable for spatial scoring rather than silently counted correct. Empty or sparse OCR is flagged even if the recognizer completed normally; it never approves source content.

The optional vision harness compares identical checksummed PNG crops with explicit manual references. Its schema-1 `vision_transcription_challenge` uses `split: development_diagnostic` and cases containing ID, relative image path, image SHA-256, expected text, and optional expected table grids. References are not sent to the model. It requires an explicitly running local vision model; it never downloads a model automatically:

```powershell
python -m ingestion.vision_benchmark path/to/challenge.json --windows --out output/ingestion/vision-windows-new
python -m ingestion.vision_benchmark path/to/challenge.json --model qwen3.5:2b-q8_0 --base http://127.0.0.1:11435 --out output/ingestion/vision-qwen-new
```

See [the actual Qwen/Gemma comparison](../docs/INGESTION_VISION_COMPARISON.md). Models and the portable runtime were explicitly authorized on E:; the experiment changed no global model-cache setting. The subsequent [staged vision integration](../docs/INGESTION_VISION_JOBS.md) now makes these candidates available in resumable PDF/image jobs. Outputs never replace native text or gain automatic review/answer approval. Test larger full-resolution samples and specialist OCR before choosing a production default.

**Optional vision jobs.** With a compatible local server and an already cached vision model:

```powershell
python -m ingestion.jobs create path/to/source.pdf --units 2 4 --vision-model gemma4:e2b-it-qat --vision-endpoint http://127.0.0.1:11436 --vision-policy gaps
python -m ingestion.jobs run JOB_ID --max-units 1
python -m ingestion.jobs run JOB_ID --retry-failed
```

Use `always` for a deliberate whole-unit comparison, or `--vision-regions FILE.json` for a list of `{unit_number, bbox}` normalized source rectangles. Explicit plans process only their specified units/regions; whole-unit gap routing is a heuristic, not a completeness check. Only PDF and PNG/JPEG vision jobs are supported in this step; use separate Windows OCR jobs for comparison. New jobs pin the model digest/runtime, and stores migrate transactionally to schema 2 for native, region, and response-attempt stages. Completed stages survive a failed crop or interrupted final checkpoint. Keep the same source and code/configuration when resuming; `--retry-failed` is explicit and does not repeat completed regions. Pause/cancel remain unit-boundary operations. See the guide for limits, source provenance, stage audits, migration, and the actual offline recovery result.

R2 preserves original region detail: crop oriented image pixels before resizing, or directly render a PDF rectangle at up to 6× scale. Model inputs remain bounded to 2400 pixels per edge and 2 MiB PNG; the 1100-pixel review thumbnail is separate. Version-2 request audits include source transforms, rounding, renderer/recipe, and exact PNG hash. Changed preparation fingerprints require matching old code or fresh jobs, while completed regions recover without preparing pixels/inference again. See [the region guide and fixed old/new comparison](../docs/INGESTION_REGION_INPUTS.md); hard worker time/memory limits are now available through the separate R4 document runner; the direct legacy route retains cooperative checks.

**Source-library compilation.** A reviewed pack plus an explicit source catalog can now compile into a read-only SQLite reference library:

```powershell
python -m ingestion.library_builder path/to/reviewed.ncertpack.json --catalog path/to/catalog.json --out output/ingestion/source-library-new.sqlite3
python -m study --library output/ingestion/source-library-new.sqlite3 search "electric current" --book-id BOOK_ID
python -m study --library output/ingestion/source-library-new.sqlite3 search "C≡N" --mode literal --book-id BOOK_ID
```

Use `python -m ingestion.demo_library NEW_FOLDER` for a complete original synthetic example, including citation resolution. The runtime requires no ingestion/ML dependencies, but this is not yet a native Android app. See [catalog, citation, source reading, and diagnostic details](../docs/SOURCE_LIBRARY.md). Reviewed transcription lookup remains distinct from approved textbook answers.

**Canonical content (R3).** A versioned canonical wrapper now preserves reviewed headings/paragraphs/lists, table cells/topology/headers, equations/context, exercises/examples, and original figures linked to captions/numbers. It adapts both durable source packs and earlier `structures.py` annotations. Run `python -m ingestion.demo_canonical NEW_FOLDER` for an original two-page end-to-end fixture with explicitly automated reviews. Use `python -m ingestion.canonical_content --help` for `draft`, `seal`, `regions`, and `build`; canonical pack validation uses the existing `content_pack validate` command. Region rendering uses original PDF, PNG/JPEG, or macro-free PPTX sources, not thumbnails. Canonical compilation uses the wrapper's content ID in the catalog. Lookup version 3 returns coherent table components with independent exact citations, and `study block` / `study bookmark` expose full structures and explicit update mapping. Existing version-2 packs/libraries remain supported. Read [the contract, CLI examples, evidence, and limits](../docs/CANONICAL_CONTENT.md); canonical editor/browser/device acceptance remains deferred.


## Bounded full-document runner (R4)

For new work use `python -m ingestion.documents --help` and [the bounded-document guide](../docs/BOUNDED_DOCUMENTS.md). It stages hash-checked originals on a configurable volume, supports up to 800 physical units/64 MiB with supervised per-unit workers, preserves numbering across batches, and publishes bounded review workspaces. Set both the audit database and staging root to E:. Historical `ingestion.jobs` databases/direct scripts remain reproduction paths with their old limits; they are not silently migrated. Full-document coverage, reference-aware source cleanup, immutable content-addressed audit storage and supervised original crops are available. No approval or curriculum accuracy is inferred from extraction success.
