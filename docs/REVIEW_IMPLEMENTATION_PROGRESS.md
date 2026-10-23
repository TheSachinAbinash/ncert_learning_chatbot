# Review implementation progress — 23 October 2026

Execution follows [the review handoff](REVIEW_IMPLEMENTATION_HANDOFF.md). Product/UI scope and source-authority gates remain as recorded there.

## R1a: parent membership

The vision-table loop now keeps returned cell keys separate from the enclosing unit key. Both Python projection/review validation and JavaScript readiness validation enforce unique unit/target identities, reciprocal parent membership, and table links belonging to the same unit. Tests exercise multiple tables, a later crop, multiple units/jobs, and invalid imported graph references. Targeted validation passed: 30 Python tests and 7 Node tests. Integration-suite results will be recorded after the rest of R1.

Local correction checkpoint: `d1ffb38`.

Historical phase-eight artifacts are preserved. A saved pack whose projected bundle contains the old invalid parent fields fails source-bundle reconstruction under the corrected projector; it is not silently repaired or approved. Reproject saved checkpoints into a new artifact and validate review compatibility explicitly. Source hashes/native checkpoints remain unchanged; vision job fingerprints include the changed projector, so processing old jobs still requires their pinned code or a fresh extraction job. R1b schema/migration work remains pending at this checkpoint.

## R6: early device preparation

The owner reports a physical Android phone with approximately 8 GB RAM and USB connection available. Exact model/SoC, Android version, and storage headroom remain unverified; “latest Android” is not a pinned OS version. Environment preflight checks PATH and explicitly declared directories only. Missing toolchain/physical-device measurements remain open gates and do not block R1 corrections. No device, SDK, model download, or native feasibility pass is claimed.

The fresh PATH/environment preflight found Node, CMake, Ollama, and SQLite FTS5; Rust, Cargo, Java, and ADB were not on PATH, and SDK/NDK/JAVA_HOME directories were not declared. This does not prove those tools are absent from all disks.

## R1b: explicit source visibility

Version-2 review/pack contracts preserve visible/hidden/unknown slide classification through source review, compiled library, search, and resolved citations. Hidden-source inclusion is a separate explicit decision; missing legacy visibility remains unknown and cannot become ready. The minimum editor control is implemented without design/style work. See [the version-2 migration guide](REVIEW_CONTRACT_V2.md) for rebuild rules and preserved historical artifacts. The changed-field JSON schema is shared by Python, Node, and generated browser contract data. Tests verify default withholding, explicit inclusion, unknown values, exclusions, downstream metadata, legacy rejection, and browser/Python pack equality. Full checkpoint validation: 130 Python and 22 Node tests passed. R1c and the shared conformance/CI lane remain next.

Local visibility checkpoint: `e2d2159`. The following entry records the subsequently completed R1c/contract work.

## R1c and shared conformance: complete

Lookup response version 2 includes separately cited `excerpts`, retaining `quote`/`citation` as primary aliases. Window selection prefers distinct matched terms and a compact cluster; distant matches get additional exact ranges. Each result is bounded to twelve excerpts, 800 code points each, and 2400 total. Scientific notation stays literal/case-sensitive; every citation retains original code-point offsets. Diagnostics resolve all excerpts. Tests cover distant matches, a better later cluster, twelve terms, end boundaries, non-BMP text, JavaScript slicing, and existing edition/scope/no-match behavior.

Fourteen shared positive/negative policy vectors now run in both Python and Node. The changed-field schemas and generated browser data have conformance checks. The Windows CI workflow uses pinned action revisions and the existing direct dependency pins; it runs both complete suites without private sources or models. It has been added locally, with no hosted CI run claimed. Full local validation passed: **137 Python tests and 36 Node tests**, plus whitespace checks. Generic JSON Schema execution is not a runtime dependency; schemas document structure and semantic validators/fixtures enforce the affected policies. See `contracts/README.md`.

Actual historical reprojection is under ignored `output/ingestion/phase9-r1/`: `verification.json` and `vision-draft-v2.ncertpack.json`. Twenty targets now have zero invalid parents (previously seventeen). Source checkpoints and the original phase-eight pack are preserved; the output is an unapproved draft with zero reviews and zero additional model calls. This verifies projection, not new extraction accuracy. A fresh original-fixture source-library demonstration in `source-lookup/` validates version-2 pack/library/citation behavior; its library is 126,976 bytes and full demo folder 436,754 bytes. Synthetic automated reviews are identified as such.

At the R1 checkpoint, R2 was next. No Drive access, new weights, source authority approval, premium design acceptance, or phone performance result occurred in R1.

## R2: source-resolution regions — complete

Image preparation now crops oriented original pixels before resizing. PDF preparation renders only the selected region at up to 6× scale, with output/virtual-size/encoded-byte guards and cooperative preparation timing. PDF native extraction and preview highlights share the displayed CropBox viewport, including rotations and MediaBox offsets. Full geometry, affine mappings, actual rounding, renderer identity, and input hashes survive into version-2 requests and audits. Changed recipes invalidate processing reuse; unchanged completed candidates/attempts skip preparation and inference. The original native stage and failed-attempt diagnostics survive preparation failures. Historical jobs/artifacts are preserved; matching pinned code or fresh jobs are required for further processing after fingerprint changes.

The [R2 report](INGESTION_REGION_INPUTS.md) records implementation, bounds, renderer precision, and actual comparisons. Eleven new region tests cover high-resolution notation, all eight EXIF transforms, alpha, edges, fractional PDF dimensions, four PDF rotations, CropBox/MediaBox alignment, vector rendering, real bitmap allocation, deterministic hashes, unsupported UserUnit, and budget failures. Additional job regressions cover preparation failure/retry and changed recipe settings; offline completed-attempt recovery also rejects repeated pixel preparation. Full local validation: **150 Python and 36 Node tests**, plus whitespace checks. Hosted CI execution remains unverified.

Local source-region implementation checkpoint: `217ca3e`.

Both cached local models ran the same fixed old/new authored controls on portable Ollama 0.40.8. Inputs retained 2× linear image detail and 3× PDF detail. Qwen's PDF CER fell from 11.11% to 0%; Gemma's from 40.74% to 7.41% (remaining spaces before punctuation). Qwen preserved image notation on both routes; Gemma hit the output limit on both. Both preserved blank controls. Failed responses remain failures. Single-request timings, isolated preparation working-set measurements, source/font/input hashes, and excluded invalid-font pilot evidence are recorded separately; no aggregate corpus/model-ranking claim is made. No Drive access, private-original staging, new weights, automatic reviews, or UI changes occurred. The owned model server/runner were stopped; model/runtime storage remains on E:.

At the R2 checkpoint, R3 canonical content/review was next. R2's cooperative checks and bounded bitmap sizes are not hard process-memory/time guarantees.

## R3: canonical content through review and lookup — backend complete

The [canonical guide](CANONICAL_CONTENT.md) documents the implementation and migration boundaries. Durable-job source packs and earlier `structures.py` annotations now have explicit adapters into a shared version-1 block representation. Paragraph/source offsets, reading order and cross-page links, all nine block kinds, table topology/cell states, equation context, and source figure/caption/number links survive the reviewed wrapper and SQLite compilation. Original raw source packs remain version 2; canonical libraries and component lookup use version 3. Version-2 libraries and their lookup behavior remain supported.

Canonical reviews pin own-block and linked-block revisions, require explicit source/geometry/structure/coverage checks, and preserve exclusion reasons. Unresolved proposals remain drafts; crop-only equations contribute no invented searchable text. Reviewed wrappers require complete source-text accounting. Corrected table cells compile into coherent indexed rows with headers, coordinate-ordered components, and independently exact citations. Raw table candidates stay in the builder audit. Source crop hashes, transforms, clipping bounds, and geometry precision survive; unavailable cell geometry is explicitly a parent-table highlight. Logical block bookmarks map unchanged/revised content across repackaging while old citations remain pinned to their original libraries.

Original PDF/image crops reuse R2. Original PPTX region conversion preserves the source fingerprint, all-slide count/hidden-slide alignment, aspect ratio, converter version, converted PDF digest, native EMU dimensions, and direct PDF region preparation. The new path does not upscale review previews. Actual installed LibreOffice 26.8.1.1 rendered an authored table region at 2399×413; visual inspection found its labels, merged body text, and borders present. Mocked tests cover mismatch rejection. This does not certify PowerPoint equivalence or textbook material.

The final original two-page demonstration under ignored `output/ingestion/phase11-r3/checkpoint-demo/` contains 17 blocks, all nine kinds, explicit table-text exclusions, linked original vector content, and a 262,144-byte library. The source is original fixture content with explicitly automated author reviews and unknown curriculum class; no NCERT approval is implied. The independent `cli-checkpoint/` workflow reproduces the same canonical pack and resolves exact table citations and a stable bookmark. `pptx-original/` retains actual converter evidence. Earlier development outputs remain separate, not overwritten or treated as current contracts.

Validation: **170 Python tests and 65 Node tests**, including 28 shared canonical policy vectors and typed numeric/Unicode fingerprint parity. Checks cover edits/corrections, multi-page context, table geometry/merges/missingness and cell order, original raster EXIF and vector crops, linked-review staleness, draft/reviewed gates, coverage gaps, immutable citations, bookmarks, corruption, and unchanged rebuilds. New CLI/policy modules are available to the separate UI agent; no existing editor interaction/design was changed or browser acceptance claimed. No models, downloads, new dependencies, Drive access, private-source staging, or curriculum reviews occurred in R3. Native/Rust conformance and hosted CI execution remain unverified.

Primary implementation checkpoint: `30ae211`; the following checkpoint includes coordinate-ordered table components, the blank-text inclusion guard, and final handoff documentation.

**Next:** R4 bounded source discovery/staging, >80-page selection/batching, supervised parser/render workers with hard deadlines/cancellation, coverage/recovery, and measured RAM/disk cleanup. Preserve R3 logical identities and explicit physical page numbers across batches. Continue R6 environment/device preparation alongside that work: exact Android hardware/OS/storage, native tools, and physical Windows/phone measurements remain open. R5 independently checked complete Class 12 chapter slices, generated study features, and premium UI acceptance remain later gates.
