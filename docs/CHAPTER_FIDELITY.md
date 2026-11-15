# Chapter fidelity diagnostics (R5 preparation)

`ingestion.fidelity` freezes source/region inputs and proposed thresholds, evaluates
separately recorded engine observations, and accounts for chapter pages using R4
coverage exports. These are version-1 **builder diagnostics**, separate from the
unchanged source/review/pack/library/lookup contracts. They cannot grant R5 acceptance
or answer eligibility. Existing benchmark artifacts remain unchanged.

## Reproduce the authored control

Use the existing Python test dependencies; no additional engine or model is needed:

```powershell
python -m ingestion.demo_fidelity output/ingestion/fidelity-control-new
python -m ingestion.fidelity freeze output/ingestion/fidelity-control-new/manifest.json --input-root output/ingestion/fidelity-control-new --out output/ingestion/fidelity-control-new/refrozen.json
python -m ingestion.fidelity evaluate output/ingestion/fidelity-control-new/frozen.json output/ingestion/fidelity-control-new/run.json --out output/ingestion/fidelity-control-new/recomputed-report.json
python -m ingestion.fidelity coverage output/ingestion/fidelity-control-new/frozen.json output/ingestion/fidelity-control-new/coverage.json --out output/ingestion/fidelity-control-new/recomputed-coverage.json
```

Use new output paths. The demo generates an original two-page PDF, processes every
page with the supervised R4 runner, renders hash-bound page inputs, freezes the
diagnostic, compiles the authored R3 canonical pack and reads its content. It checks
scoped table lookup, exact component citations, original figure bytes and caption
access. This is a library round trip, **not an OCR/model comparison**. References
are explicitly provisional author controls. Class is unknown; independent review
and curriculum approval are absent. R4 extraction coverage remains unreviewed;
the separate R3 fixture's automated decisions are not transplanted to the R4 job.
The builder staging copy is released; the tiny authored source remains reproducible.

`manifest.json`, `run.json`, `region-provenance.json`, and the two report files form
a complete editable example. Tests use additional byte-only authored scorer inputs;
those are policy tests, not rendered PDF fidelity evidence.

## Freeze before tuning

The manifest contains `sources`, `chapters`, `cases`, `thresholds`, a name, version,
kind and `eligible_for_answer_index: false`. All fields are required, including
unknown/empty fields demonstrated by the control. `freeze` verifies the original
files (at most 64 MiB each) and region files (at most 8 MiB each), then binds the
manifest using SHA-256. Files must resolve below the explicit input root; traversal
and symlink escapes are rejected. The frozen envelope contains a deep copy and its
digest. Evaluation rejects edited envelopes and runs bound to a different digest.
Outputs refuse overwrites. This is reproducible integrity, not authenticated time
stamping or a mechanism that prevents someone from creating a new manifest later.
Retain the first frozen artifact in the audit before collecting engine outputs.

For each source, record its actual R4 `source.id`, original SHA, relative path,
format, subject, class, edition, publisher, identity status and physical-page
identity evidence. A filename alone is insufficient confirmation. A chapter has a
source, inclusive physical first/last pages, boundary evidence, explicit
`complete_chapter` declaration, split and leakage group. Printed page labels remain
in the source catalog; these diagnostics use physical pages throughout.

Related chapters from one original document must share a split. Explicit leakage
groups enforce grouping across separate chapter PDFs from the same book/edition;
use the same group for those files. Identical input hashes cannot cross splits.
Known development/recovery crops must retain `prior_use: development` or `recovery`;
they are rejected in held-out chapters. The tool cannot discover an unrecorded
prior use or perceptual near duplicates. Assign groups from the source inventory,
including the six older model crops and reused phase-eight cases, before freezing.

Every case pins its chapter, content kind, ordered physical page/region rectangles,
input paths/hashes, expected payload, reference provenance and ambiguity notes.
Original source-to-region transforms still require the R2/R3 preparation audit;
hashing arbitrary image bytes does not establish the correct crop.

Reference status is `provisional` or `independent`. The latter requires distinct
author/reviewer names plus explicit knowledgeable/source-compared attestations.
An assistant transcription remains provisional. Unresolved ambiguities, synthetic
content, unconfirmed Class 12 identities or development splits cannot satisfy the
held-out reference gate. Identities and attestations are supplied evidence, not
authenticated by this CLI. Publisher/source authority and scientific answer support
remain separate decisions even when a diagnostic meets thresholds.

## Observations and scoring

Each run pins one engine/runtime, configuration SHA and optional model SHA. Record
one explicit observation for every case, using exactly the frozen region hashes
in order. Missing records remain `missing`; failures and abstentions require a
reason and receive no fabricated output. Extra/duplicate cases and mismatched
inputs are rejected. Adapters must label malformed/truncated engine output as
failed, preserving raw diagnostics in the builder audit. This scorer does not load
or execute any extraction engine.

| Content | Expected/output representation | Report |
|---|---|---|
| Text/equation | Literal Unicode text, critical tokens, page order | Code-point edit distance, insert/delete/substitute counts, CER/WER, literal match, critical-token count differences, blank invention |
| Multi-page context | Text plus ordered physical pages and matching regions | Separate text scores and page-order match |
| Table | R3 canonical table slots/states/merges/headers | Exact cell values, relationships, shape/headers, extra slots; never flattened into prose CER |
| Figure | Normalized box, labels, caption and link presence | Region IoU, missing/extra labels, caption/link match |

Table slots use the existing canonical semantic validator, including explicit
covered/empty/missing states. Serialization order is irrelevant. Supplied source
coordinates are not scored as table topology. Figure labels preserve duplicate
counts; source rectangles use the existing top-left normalized coordinates.

Whitespace, case, subscripts, minus signs and non-BMP characters remain literal.
The edit alignment uses deterministic substitute/delete/insert tie priority.
Insertion/deletion counts and token counts flag possible problems; they do not
adjudicate scientific omissions/inventions, and reordered symbols can preserve
counts. An independent reviewer must classify critical scientific errors.

Reports group **subject × format × kind × split**, preserve every case, show
failure/abstention/missing denominators, and explicitly label CER calculated on
completed observations. A failure prevents that group's proposed threshold pass.
There is no blended overall accuracy. The manifest freezes minimum exact fraction,
maximum CER, maximum critical-token count errors and figure IoU before the run;
the control's strict thresholds are diagnostic examples, not adopted corpus gates.
JSON is bounded to 8 MiB, 64 sources/chapters and 500 cases. Literal text is bounded
to 4000 code points; a run permits at most 16 million character-alignment cells.
Use smaller separately frozen batches if that work budget is exceeded.

Resources are nullable, preserving unknown measurements. Separate cold/warm/unknown
boundaries and measurement methods are summarized with sample counts, latency
median/max, and peak measured memory/temp/retained bytes. Raw per-case measurements
remain available, including failures. Record whether memory means resident,
committed or address space, and whether model load/server/GPU resources are counted.
Do not label filesystem-cache timings as cold device latency.

Optional correction records contain reviewer, actual minutes, edit count, distinct
physical pages and measurement method. Sum disjoint work intervals; do not repeat
one session's total in several cases. Minutes/page deduplicates document/page
denominators but does not establish representativeness. Unknown effort stays
unknown; corpus extrapolation remains null until representative human timing,
page counts and uncertainty are available.

## Complete chapter accounting

`coverage` accepts R4 version-1 coverage exports matching frozen source IDs/hashes.
Every physical source page must be accounted for in each export. It reports every
page in the declared chapter interval, processing completion, reviewed/excluded
status and explicit exclusion reasons. Pages outside the chapter do not become
required chapter content. Missing pages and contradictory overlapping jobs cannot
silently pass. Exclusions remain visible and do not imply complete fidelity.

Use exports from the validated R4 store with its reviewed-pack overlay. Hashes of
these reports bind the supplied evidence but do not authenticate it. Full review,
canonical structure fidelity, compiled scoped lookup, exact citation round trips,
original figures and the actual chapter boundary still require their own evidence.
Neither this page report nor a perfect region score changes `r5_accepted: false`.

## Specialist baseline research and next plan

Primary documentation checked on 15 November 2026 identifies local PaddleOCR
PP-StructureV3 as a reasonable **candidate to evaluate** for layout/table/formula
extraction alongside native extraction, Windows OCR and the cached vision models.
Its [pipeline documentation](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PP-StructureV3.html)
describes distinct model modules and local model paths; the
[installation guide](https://www.paddleocr.ai/latest/en/quick_start.html) requires
an inference engine and the relevant optional pipeline dependencies. CPU/GPU and
platform support must be checked for the exact pinned versions.
The [repository code license](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE)
is Apache 2.0. Audit the exact model artifacts' terms, hashes, dependencies and
offline cache paths separately before adding them. Default model acquisition must
not be triggered during a diagnostic by surprise. No Paddle dependencies or weights
were installed, no engine was selected for production, and no cloud documents were
sent. Pipeline capabilities in documentation are not measured NCERT accuracy.

**Checkpoint evaluation:** the tooling separates input integrity, supplied reference
quality, processing coverage and actual fidelity. Authored controls cover the
contract but cannot close R5. The owner has now added chapter PDFs to the authorized
Drive subtree. Next: register their metadata, inspect edition/front matter and
chapter boundaries, select one chapter per subject, stage originals on E:, and run
extraction into explicitly unapproved review artifacts. Freeze provisional
development references first; arrange independent review before locking a held-out
comparison. Keep real image/PPTX gaps visible. R6's target phone is the owner's
Samsung S23 Ultra; OS/build, hardware variant, free storage, USB access and actual
native measurements remain unverified.
