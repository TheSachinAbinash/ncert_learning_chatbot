# Implementation handoff from the 23 October 2026 review

Status, updated after the owner authorized implementation: **R1–R4 backend work implemented and locally validated; R5 preparation/chapter extraction implemented, independent review/comparison pending; R6 preflight started, physical-device testing pending**. See [the progress record](REVIEW_IMPLEMENTATION_PROGRESS.md), [canonical content contracts/evidence](CANONICAL_CONTENT.md), [R2 evidence and limits](INGESTION_REGION_INPUTS.md), and [version-2 migration rules](REVIEW_CONTRACT_V2.md). The requirements below remain the current execution supplement to [the implementation plan](IMPLEMENTATION_PLAN.md). They supersede the suggestion to proceed directly from phase eight to another model benchmark. Synthetic/reprojection results do not establish corpus accuracy or device feasibility.

## Scope and constraints

- Preserve the agreed release: Windows laptop and Android together; Class 12 Physics, Chemistry, and Biology; exact excerpts plus clearly labeled explanations; premium UI.
- UI design and visual/interaction acceptance remain assigned to the separate UI chat. Backend contracts and a minimal device feasibility harness are in scope for the future implementation agent. Coordinate any required review-control changes with that handoff; do not silently omit a backend policy because UI work is deferred.
- Drive access remains limited to `ingestion-engine` and descendants. Do not expand discovery outside that subtree or write to Drive. Reuse the registered inventory before requesting information already available there.
- Retain model/runtime storage on E:. Avoid persistent full-source copies on C:. Original documents remain in Drive; parsing still requires source bytes, so record a bounded staging/cleanup strategy rather than claiming zero local processing storage.
- Preserve immutable source/extraction history, native text, exact citations, and explicit review/authority boundaries. No existing model proposal or sample is approved educational evidence.
- Continue local checkpoint commits. Inspect current status and preserve another agent's work. Do not modify private benchmark artifacts or existing reviews in place to make a regression pass.
- No new model, runtime, parser, or cloud service is selected by this review. Benchmark alternatives against the corrected pipeline; keep heavy builder vision inference separate from student answer generation.

## Starting evidence

The review inspected the code and saved phase-eight artifacts and ran read-only/in-memory probes. It did not rerun the full suites, modify the codebase, run models, access Drive, or certify UI behavior. The preceding implementation checkpoint reported 124 Python and 21 Node tests passing; treat those as historical results and rerun appropriate checks after changes.

| Finding | Reproduced evidence | Relevant implementation |
|---|---|---|
| Incorrect table parent metadata | 17 of 18 `vision_table_cell` targets in the saved phase-eight draft have a `unit_key` that is not a bundle unit key | `ingestion/unit_review.py`: `key=target(...)` overwrites the enclosing unit key used by the target closure |
| Visibility lost downstream | A fixture with `raw.hidden=true` projects to a review unit without visibility metadata and can pass ordinary scope review with a source render | `ingestion/pptx.py`, `ingestion/unit_review.py`, `ingestion/content_pack.py`, `ingestion/library_builder.py` |
| Incomplete displayed match | A span containing separated `voltage` and `resistance` matches both terms, but its 800-character quote contains only the first | `study/library.py`: excerpt begins near the first matching token |
| Crop detail discarded early | A 4800×3000 image is reduced to 2400×1500 before a 10% region is cropped, reducing 480×300 original pixels to 240×150 | `ingestion/adapters.py`: `vision_pixels`; `ingestion/vision_adapter.py`: `recognize` |
| Longer documents rejected before selection | An original 81-page PDF of 37,520 bytes fails the adapter's 80-page limit | `ingestion/adapters.py`: `PdfAdapter.__init__`; `ingestion/jobs.py`: adapter opens before units are selected |

Nuances: the current editor uses a separate unit-to-target list, so the parent-key defect does not establish that it displays the wrong page. The workbench already labels hidden slides from raw extraction; the defect is the missing classification/policy in the shared review and lookup records. Search citations in the probe were valid; evidence selection was incomplete. The original raw snapshots retain hidden-slide data. The resource limits are documented development limits, not undisclosed claims of full-book support.

## Execution order and dependencies

| Work item | Dependency and timing | Required exit evidence |
|---|---|---|
| R1: Correct contracts and lookup | First implementation checkpoint | Regression cases for all three confirmed defects; Python/JS contract parity for changed fields; historical review/migration behavior documented |
| R2: Preserve region resolution | After R1; before another model-quality comparison | Original-resolution image crops and PDF region rendering with verified transforms, pixel budgets, provenance, and retry compatibility |
| R3: Canonical content and review | Build on R1/R2 | Paragraphs, coherent reviewed tables, equations/context, and original figures/captions survive review → pack → lookup |
| R4: Bounded full-document processing | Use R3 identities; source discovery/worker isolation can be developed earlier | Longer-document selection/batching, stable identity, interruption recovery, accountable coverage, and measured resource limits |
| R5: Three complete chapter slices and fidelity benchmark | Uses R2–R4 | One complete representative chapter per subject, independently checked evaluation references, correction-effort and fidelity reports; gaps explicitly recorded |
| R6: Native Windows/Android feasibility | Begin environment/device preparation during R1/R2; use original fixtures first and R5 packs later | Physical-phone and Windows evidence for pack/search/citations, candidate generation, cancellation/lifecycle, memory/storage, and sustained use |

R6 must not be postponed until the backend or premium UI is complete. If hardware/reviewer/source availability prevents a gate, finish independent work and report the exact missing evidence. Do not fabricate a pass or silently narrow the agreed devices/subjects. Broad corpus expansion and new hybrid/generation features follow the chapter and device evidence; initial runtime feasibility requests are part of R6.

## R1 — Correct existing behavior and establish contract checks

The R1 sequence was R1a with original fixtures and parent-membership regression assertions, followed by R1b/R1c as separately reviewable changes. These are now implemented; preserve the requirements below as regression/compatibility obligations. The existing phase-eight artifact can be inspected read-only, but the regression suite must run without it, Drive access, or a model server. Do not make unavailable phone hardware or reviewer input a prerequisite for these corrections.

**R1a: Table membership.** Give the enclosing unit key and returned target key separate names. Assert that each target's parent exists and agrees with the unit listing that target; each reference resolves exactly once. Exercise multiple cells, multiple tables, a later crop after a table, multiple units, and multiple jobs. Validate the invariant on import/projection as well as construction. A count-only table test is insufficient. Keep row/column/source geometry and unapproved status intact.

**R1b: Hidden slides.** Carry an explicit visibility classification from extraction through the common bundle, pack entries, compiled library, and source/citation metadata. Define legacy missing-field handling explicitly; missing must not automatically mean visible. Keep hidden source pages available for audit/render alignment, but require an explicit source-scope inclusion decision before hidden material enters lookup. The existing generic four scope checkboxes do not encode this choice. Reject or withhold an inclusion that lacks the required decision. Ensure ordinary slides and opt-in hidden slides preserve their source numbering. Speaker notes remain separate and opt-in.

Regression cases: hidden content withheld by default; explicit inclusion retains its classification; visible slides remain unaffected; rendering does not change visibility; old records follow a documented compatibility rule. Use original fixture content, never fabricated approvals for the owner's material. Document the minimum review-control/API change for the UI agent if visual work remains deferred.

**R1c: Search excerpts.** Choose a bounded useful window around query matches. When important matches are too distant, return independently cited excerpts rather than concatenating noncontiguous text under a single start/end citation. Preserve exact source text, literal scientific-notation behavior, edition/chapter filters, deterministic ordering, and Unicode code-point offsets. A search match must not acquire answer-support approval. Decide and version the result shape before changing consumers; preserve the existing single-quote API or provide an explicit transition.

Regression cases: terms far apart, repeated common terms, a better later match cluster, literal notation, Unicode including non-BMP characters, end-of-span matches, correct citation resolution for every excerpt, and unchanged no-match/missing-scope behavior.

**Shared contracts.** Begin with the changed review/source/lookup fields, then extend during R3. Define a schema source and shared positive/negative fixtures across Python and JavaScript; add Rust conformance when the native core exists. Structural schema validation does not replace semantic graph checks, provenance hashes, or review policy. Establish a reproducible CI lane for the existing suites and contract fixtures without private PDFs or model downloads. Avoid an unrelated repository-wide rewrite.

**Migration and saved evidence.** The phase-eight export is a historical reproduction of the bug. Preserve it; generate a new corrected artifact. Version changed persisted contracts, reject stale decisions when source/region/content identity changes, and explain compatibility for unaffected data. Runtime fingerprints already prevent processing old jobs under changed extraction code: choose explicit reprocessing or a validated migration path, never forge the old fingerprint or silently bless old stages. Keep checkpoint commits small enough to review.

## R2 — Source-resolution region inputs

Implemented; preserve these requirements as regression obligations. The [R2 report](INGESTION_REGION_INPUTS.md) records transforms, bounds, retry behavior, the fixed old/new Qwen/Gemma diagnostic, and the remaining R4/R5/R6 limits. The subsequent R3 implementation is recorded below; R4 is implemented below; R5 is next.

For images, apply the established orientation/alpha transform, crop original pixels, then resize only that region to the chosen input budget. For PDFs, render the chosen source rectangle directly at the selected resolution, or use an equivalent bounded method that preserves its detail. Do not render an enormous full page just to retain one small equation. Keep review thumbnails separate from model/evaluation inputs.

Record original dimensions, requested and actual source rectangles, orientation/rotation/crop-box transforms, render scale, output dimensions, rounding behavior, renderer identity, and exact input hash. Source highlights must map to the same region. Apply pixel, encoded-byte, memory, and timing budgets before expensive work where possible. Preserve the existing native stage, raw-attempt diagnostics, and completed-region recovery.

Acceptance cases include a high-resolution scan with small notation, an edge region, rotated/oriented images, PDF rotation/crop-box offsets, a vector equation, and an oversized region. Verify deterministic crop bytes where the pinned renderer supports them, correct source geometry, explicit errors, and no repeated inference for unchanged saved regions. A changed input recipe must not reuse an incompatible model stage.

Compare the old preparation route and the new route on fixed regions with the same model/settings. Distinguish gains from extra source pixels from gains attributable to model choice. Do not use an upscaled 1100-pixel preview as a substitute for a full-resolution source.

## R3 — Canonical content through review and lookup

Implemented as backend/CLI/shared validation contracts; preserve the requirements below as regression obligations. [The canonical guide](CANONICAL_CONTENT.md) records the wrapper/source-pack/library/lookup versions, original PDF/image/PPTX evidence, review/coverage/identity rules, and UI integration requirements. Existing version-2 readers remain supported; canonical editing and visual acceptance remain in the UI workstream. R4 now uses logical source/block identities without resetting physical page numbers or silently reusing stale extraction/review fingerprints.

Connect the earlier `structures.py` annotation workflow and durable-job review through explicit adapters into one versioned representation. Preserve source identity, geometry, extraction method, and review state for headings, paragraphs, lists, equations, tables, captions, figures, exercises, and worked examples. Represent unresolved structures explicitly; do not guess relationships to satisfy the schema.

- Paragraphs/sections: preserve reading order, source offsets, headings, and cross-page links. Separate retrieval normalization from display text.
- Tables: retain reviewed cell values, row/column headers, merged/empty/missing-cell distinctions, and topology decisions. Build coherent row/parent retrieval views with traceable cell references. Keep raw candidates as audit data; do not expose an uncorrected raw table as the reviewed table.
- Equations: preserve exact notation or an original source crop when transcription is unresolved; link definitions, units, conditions, and nearby worked-example context. Mark excluded text coverage explicitly.
- Figures: support original raster and rendered vector regions, caption/figure-number links, clipping checks, and source transforms. Allow reviewed region annotations when automatic detection is insufficient. Preserve original diagrams; model-proposed labels/relationships remain separately reviewed candidates.
- Identity: define stable logical block IDs alongside immutable revision/pack identities. The existing span ID incorporates the global pack content ID. Specify how unchanged content/bookmarks map across a pack update without making an old citation resolve to different text or an edition silently change.

Exit checks: reviewed corrections survive pack compilation; lookup can retrieve a coherent table row with its headers; exact citations resolve to source spans; a vector figure and caption are accessible together; source edits invalidate the affected decisions; unchanged rebuilds do not duplicate blocks. Use shared fixtures for Python/JS/native contracts. No automatic authority promotion is introduced.

## R4 — Full documents with bounded processing

Implemented as a separate bounded document runner and store; preserve these requirements as regression obligations. [The R4 guide](BOUNDED_DOCUMENTS.md) records staging, process/memory/deadline enforcement, atomic checkpoints, coverage, content-addressed audit storage, bounded review/crop exports, migration and measured configuration limits. The legacy job store remains a historical reproduction path. Source/review/pack/library versions remain unchanged. The new builder coverage report is version 1. Local full-suite validation is 188 Python/66 Node tests, with authored full-document and actual supervised PPTX evidence; no real-chapter or device acceptance is implied. R5 is next, alongside unresolved R6 toolchain/physical-phone work.

Replace the current whole-document/page-count experiment ceiling with a deliberately bounded processing design. Preserve the original document hash and physical page numbers across page batches; logical batching must not invent separate books or reset page numbering. Support selecting pages from documents longer than 80 pages. Keep an explicit resource ceiling with actionable errors; unlimited input is not required.

Provide managed source staging with configurable location, hash verification, disk estimates, cleanup/recovery, and references back to the authorized original. Account for parser random-access requirements. Do not promise direct Drive parsing without temporary bytes or re-download a source unnecessarily between batches.

Run risky parsing/rendering in supervised worker processes with hard deadlines, bounded concurrency, cancellation/termination, and documented memory enforcement or measurement limits. Preserve atomic committed units after a worker crash or timeout. A PDF's compressed file size does not bound decompressed content or parser work. Use harmless fixtures or simulated stalls/crashes for verification rather than exhausting the host.

Deduplicate immutable assets and avoid retaining repeated large raw results in every stage/export. Keep detailed builder audit history separately from the compact student distribution artifact. Maintain source-hash checks and a coverage manifest accounting for selected, unselected, completed, failed, reviewed, and excluded pages. Distinguish an intentionally selected chapter from a claim of full-book coverage.

Exit checks: a >80-page original fixture permits selected-page processing and multiple batches under one source identity; interrupted work preserves completed hashes; retries do not duplicate content; a full-document run records every page outcome; disk-full/timeout/cancel tests preserve readable prior checkpoints; peak RAM/disk and cleanup behavior are reported. Re-estimate budgets from representative real material before choosing production values.

## R5 — Complete chapter slices and independent fidelity evidence

Preparation tooling is implemented in `ingestion.fidelity`; see [the guide](CHAPTER_FIDELITY.md) and latest progress record. It does not close this phase. The owner added chapter PDFs/front matter on 15 November and identified Samsung S23 Ultra for R6. Continue source registration and chapter runs; independent review and measured comparisons remain required.

R5b now has three complete real chapter extractions (65 pages) and 17 unapproved review batches. The owner volunteered as the independent reviewer. See [CHAPTER_SLICE_REVIEW.md](CHAPTER_SLICE_REVIEW.md) before doing further source work; preserve those frozen provisional development proposals and do not repeat transfers or infer approvals. Correction/structure review, canonical pack/lookup evidence and locked independent comparisons remain pending.

Choose one representative chapter from each confirmed Class 12 subject, collectively covering equations, a difficult table, multi-page context, and diagrams. Confirm actual class/edition/chapter/source authority from evidence; do not relabel the existing Class 11 or supplementary samples as Class 12 textbooks. Start with the authorized inventory. If a required chapter or a real image/PPTX failure sample is absent, record the gap and request that specific input through the approved scope while continuing independent fixtures/work.

Run each available chapter end to end: source registration → extraction/routing → correction/structure review → pack → scoped lookup → exact citation/original-figure access. Report selected and omitted content explicitly. Complete chapter processing is separate from publisher authority, scientific review, and readiness for generated answers.

Create a frozen evaluation manifest before tuning: source/region hashes, reference provenance, reviewer status, expected content/structure, ambiguous regions, and development/held-out split. Group related pages/crops by document or chapter to prevent near-duplicate leakage. Independent knowledgeable review establishes held-out references; assistant/model transcriptions alone remain provisional. Keep the six existing model crops and reused phase-eight cases in development/recovery evidence. Synthetic controls are useful but cannot replace real-format coverage.

Compare native extraction, the existing OCR route, a justified specialist OCR baseline, and the cached local vision candidates on identical corrected inputs. Research current primary documentation and record runtime/model/license requirements before adding a new dependency; this handoff does not preselect that specialist engine. Do not send documents to a cloud service or download alternative weights merely to populate a comparison table.

Report per-format/per-content-type results: omissions, invented content, critical scientific-symbol errors, text error rates, table values and relationships, figure labels/caption links, failed/abstained cases, reviewer edits and minutes per page, latency, peak memory, and temporary/retained disk. Include cold/warm boundaries and sample counts. Do not average incompatible text/table representations into a misleading overall accuracy score or drop failed cases. Freeze proposed thresholds before the locked run; report uncertainty and unresolved slices.

Use measured reviewer effort to re-estimate full PCB corpus work. Reference confirmation, real-format coverage, and source authority are distinct gates. A limited diagnostic can finish with declared gaps; it must not be reported as full corpus or held-out acceptance.

## R6 — Native device feasibility, started early

Record the available Windows reference hardware and identify an actual Android phone/SoC, OS, RAM, and storage headroom. Inspect toolchain availability before installs. Missing phone access or native tooling is a concrete dependency to resolve with the owner, while source/contracts work continues. Premium UI design is not required for a minimal harness.

Use the same versioned pack/citation contract on both devices. Demonstrate local pack import, selected-scope lookup, exact Unicode citation resolution, and source preview access without Python or an external Ollama server on the phone. Add a candidate native generation runtime and a bounded source-backed request to test loading, cancellation, and lifecycle behavior. This tests feasibility; it does not certify explanation accuracy or approve the input corpus.

Measure cold load, warm response, time to cancellation, peak app/native memory, storage, and a sustained 20–30 minute session. Test background/resume, process death/restart, airplane-mode operation after setup, and missing/corrupt pack/model behavior. Record battery/thermal observations with their measurement method. Use original fixture content first, then the R5 chapter pack. An emulator or laptop Ollama result cannot replace the physical-phone evidence.

Keep the planned Tauri/native integration investigation bounded; if it fails its time budget, document the failing boundary and evaluate the already-planned native Kotlin alternative while preserving the shared contracts. Choose a student runtime/model using device measurements and later answer-quality evaluation, independently of which builder model transcribes handwriting best. A search-only fallback remains useful but does not fulfill the agreed Android-generation release requirement.

## Completion and next handoff

For each completed R item, record the change, relevant passing checks, actual evidence, remaining limits, migration implications, and local commit. Run targeted regression tests while implementing, then the existing Python and Node suites at the completed integration checkpoint. Do not claim full-suite success from the historical 124/21 count. Keep private files, generated audits, databases, and weights out of Git.

Existing integration checks, from the repository root with the documented Python environment/dependencies:

```powershell
python -m unittest discover -s ingestion/tests -v
node --test ingestion/tests/review-store.test.cjs ingestion/tests/structure-view.test.cjs ingestion/tests/jobs-view.test.cjs ingestion/tests/unit-policy.test.cjs ingestion/tests/contracts.test.cjs
git diff --check
```

These commands verify existing automated contracts; new semantic, fidelity, and device acceptance checks above are additional evidence. Documentation-only changes do not require running models or regenerating source artifacts.

Update the implementation plan and UI handoff when contracts or statuses change. The final handoff must distinguish implemented behavior, synthetic test evidence, real-source fidelity evidence, independently reviewed references, and physical-device evidence. R1–R6 gates precede broader corpus/hybrid retrieval work; answer generation, quizzes, revision, and premium UI remain subsequent product work under the agreed plan.
