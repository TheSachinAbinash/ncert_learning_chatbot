# R5b: three complete chapters prepared for independent review

15 November 2026. R5a tooling checkpoint: `bbae1bf`. This checkpoint registers the
new uploads, processes one complete chapter per subject and prepares unapproved
source comparisons. **R5 fidelity acceptance remains pending.** The owner has
volunteered to independently review the transcriptions and benchmark references;
no completed review or approval is inferred from that offer.

Start at the [local review queue](/mnt/e/NCERTLearningCompanion/ingestion-evidence/phase13-r5/REVIEW_START_HERE.md).
It links every batch and describes how to save/export source-bound corrections.
Open the existing HTML workspaces manually in a browser. The first batches are
[Physics](/mnt/e/NCERTLearningCompanion/ingestion-evidence/phase13-r5/physics/batch-001/review/index.html),
[Chemistry](/mnt/e/NCERTLearningCompanion/ingestion-evidence/phase13-r5/chemistry/batch-001/review/index.html), and
[Biology](/mnt/e/NCERTLearningCompanion/ingestion-evidence/phase13-r5/biology/batch-001/review/index.html).
These are generated local artifacts, not public hosting or premium UI acceptance.

## Source identity and selection

Direct reads of the authorized root and three verified subject folders found
**53 PDFs, 446,440,056 source bytes**: 16 Biology, 17 Chemistry and 20 Physics.
Each folder listing was below the connector's 100-child cap; no nested folder,
standalone image or presentation was observed. This is inventory size, not a
local mirror. The six original older samples remain historical development input.
Only three new chapter PDFs and their three companion front-matter PDFs were
downloaded, totaling 14,604,549 bytes, using authenticated connector references.
Signed transfer URLs are absent from repository files and saved registrations.

| Subject | Selected original | Chapter | Complete physical pages | Printed chapter pages | Draft review batches |
|---|---|---|---:|---|---:|
| Physics | [leph103.pdf](https://drive.google.com/file/d/1Cicb3JP16Zr6iM3CSb87c-B3iSOXturf/view) | 3: Current Electricity | 1–26 | 81–106 | 7 |
| Chemistry | [lech103.pdf](https://drive.google.com/file/d/1zhEOqmFMhHbmAC7OAsVVHu0S9N0uiWLl/view) | Unit 3: Chemical Kinetics | 1–28 | 61–88 | 7 |
| Biology | [lebo112.pdf](https://drive.google.com/file/d/162gXL7HpTmLm9MQJ54p6OUHOXmHE82x-/view) | 12: Ecosystem | 1–11 | 205–215 | 3 |

Rendered companion front matter (`leph1ps.pdf`, `lech1ps.pdf`, `lebo1ps.pdf`)
identifies Class XII, NCERT, the revised 2022 editions and reprint 2026–27.
Chapter headings, reprint footers and final exercise/answer pages match the
selected slices. Chemistry front-matter contents physical page 13 identifies
Chemical Kinetics starting at printed page 61. The title of its front-matter
physical page 1 is largely absent from native text but visible in the rendering;
identity confirmation therefore used the source image as well as extracted text.
These are assistant observations from supplied originals. They do not authenticate
publisher distribution rights, scientific accuracy or answer authority.

Chapter source hashes:

```text
Physics   a00ff04c376523c1e368ee80ef8338b615afceade4f5b293d5bb5849bb3cd894
Chemistry 7c822864c114aa805cc63b1e44a028d16d0d4704afc3ad304d4dc4054945f320
Biology   6d73b01f7ad5492d08a67b695ae8c05230631f20b1b40c791ab7435b39d0e59e
```

The registered IDs, verified subject parents, sizes, hashes and unapproved status
are in `ingestion/samples/drive_inventory.json`. Unknown metadata for uninspected
chapters remains unknown. No older Class 11/supplementary file was relabeled.

## Actual processing and outputs

The existing supervised R4 runner processed **all 65 selected chapter pages**, in
five-page controller batches, retaining original hashes and physical numbers.
All 65 units succeeded and remain `awaiting_review`. Seventeen draft source packs
and matching four-page-or-smaller review workspaces cover every chapter page
exactly once. All packs pass the existing semantic validator; their text-review
and unit-decision records are empty. All 65 native text targets remain unapproved.
No chapter unit was silently dropped or excluded. Extraction completion does not
establish that all visible source content was recovered.

No OCR/model was run, source correction approved, canonical chapter pack compiled,
or real-source lookup/answer gate passed. Those later steps require source and
structure review; authored R3 library checks cannot substitute for them.

The evidence root is
`E:/NCERTLearningCompanion/ingestion-evidence/phase13-r5/`:

- `source-registration.json`: initial six transfers, verified parent IDs, sizes and hashes.
- `chapters.sqlite3`, `staging/`: supervised builder audit and three retained managed chapter sources.
- Subject folders: coverage/status, draft packs and read-only processing snapshots with the existing correction editor.
- `identity/front-matter.png`: rendered identity comparison; front-matter originals remain under `originals/`.
- `reference-candidates/` within subjects: five full-resolution source page PNGs and R2 preparation metadata, including source transforms/hashes.
- `proposed-manifest.json`, `frozen-development-proposals.json`: three provisional reference cases, proposed thresholds, source/region hashes and leakage groups.
- `chapter-coverage-assessment.json`, `verification.json`, `duplicate-cleanup.json`: complete page accounting, semantic checks and exact duplicate cleanup.

The frozen development proposal digest is
`b6a9cf5835ce60f50ea5c1164e764c108100b28888014e1897b8c3eb37fd003b`.
References are assistant proposals for Physics equation 3.1, Chemistry Example 3.1
data and Biology Figure 12.1. Every reference is provisional with explicit
ambiguity/review notes. These full-page inputs identify a specific target, not a
whole-page transcription reference. Approximate figure geometry and linearized
equation notation need confirmation. No model comparison or accuracy score was
run against these proposals. They are development material and cannot later be
reclassified as untouched held-out examples. Preserve this frozen draft when
creating corrected/reviewed references and freeze a new digest before comparisons.

The complete-chapter coverage assessment reports processing complete for all three
subjects and source-review incomplete for all three. It does not imply complete
paragraph/table/figure fidelity from three reference cases.

## Measurements and observed fidelity gaps

Linux Python 3.12.3 used the repository's pinned direct test dependencies, one
supervised worker at a time, 60-second per-worker deadlines and a 1536 MiB
per-process address-space budget. No new extraction dependency or weights were
added. Memory is the worker's `ru_maxrss` resident-memory peak; it excludes the
controller, exports and any external model server. Temporary storage is sampled
at 50 ms and can miss brief peaks. These are single runs on this host, with
uncontrolled filesystem caches, not cold/warm statistical benchmarks.

| Chapter | Discovery/run/review-export seconds | Peak unit worker RSS | Peak sampled worker temporary bytes |
|---|---:|---:|---:|
| Current Electricity | 60.105 | 146,534,400 | 711,984 |
| Chemical Kinetics | 64.094 | 139,100,160 | 588,917 |
| Ecosystem | 76.362 | 670,576,640 | 637,059 |

Times include discovery, repeated bounded controller runs, draft generation and
review-workspace export, excluding downloads, subsequent reference rendering and
human review. Per-unit metrics are retained in the status/audit. No confidence
interval, Android claim or corpus-throughput estimate follows from three runs.

Before the additional reference crops, the database measured 33,955,840 bytes,
with 33,542,994 unique blob bytes, 8,564,690 staged chapter-source bytes and zero
remaining worker temporary bytes. These numbers exclude separate review exports,
front matter, filesystem overhead and later reference crops. The three redundant
downloaded chapter copies were hash-checked against the managed originals and
removed, saving 8,564,690 bytes. The initial transfer record is preserved;
`duplicate-cleanup.json` records the new retained paths. Sources remain on E:
for review/recovery. No private original was staged on C: or committed.

Source inspection found important remaining errors:

- Physics physical page 2, printed 82: native text changes delta symbols to `D`
  and corrupts the limit expression. The original source-resolution page remains
  readable; review thumbnails alone are insufficient for mathematical checking.
- Chemistry physical page 3, printed 63: Example 3.1 has time/concentration data,
  units/subscripts and a reaction formula beside Fig. 3.1. Its relationship to
  Table 3.1 on the next page must remain explicit. Native text is not a reviewed table.
- Biology physical page 4, printed 208: Figure 12.1 contains internal labels,
  arrows and a caption requiring source/structure review. Keeping a page image
  does not mean those relationships have been recovered correctly.

These are concrete review findings, not adjudicated error rates. No transcription
correction minutes have yet been measured, so corpus-effort estimates remain unknown.

## Checkpoint evaluation and next work

Source availability is now resolved for representative PDF chapters. The bounded
runner can process these 65 pages within its current limits, but the larger
Biology memory observation shows that tiny authored pages underestimate real
processing costs. Keep current bounds and measure additional representative
pages before expanding the corpus or selecting production budgets.

The owner now reviews source text and reference proposals. Record actual minutes,
edits, exclusions and unresolved symbols; export review sessions instead of
informal whole-chapter approval. Confirm/correct the proposed table/figure cases
separately. The existing editor supports text/unit decisions; canonical topology,
equation context and figure-caption decisions still use R3's separate contracts.
The premium structure editor remains with the separate UI workstream.

After that review, incorporate corrections without altering old extraction or
frozen evidence, compile reviewed canonical chapter packs, verify scoped lookup
and every exact citation/original figure, add multi-page reference coverage, and
freeze independently checked development/held-out sets. Group all related chapter
PDFs from one book/edition together. Compare native extraction, the existing OCR
route, cached vision candidates and a justified specialist baseline on identical
inputs, preserving failed/unavailable routes. Independent references, real image/
presentation samples and full comparison evidence still gate R5 acceptance.

R6 target: the owner's **Samsung S23 Ultra**, with OS/build, variant, storage and
USB access still unverified. A fresh native Windows preflight succeeded with
Python 3.12.14 and SQLite FTS5: Node/CMake/Ollama are on PATH; Rust/Cargo/Java/ADB
are not, and Android SDK/NDK/JAVA_HOME directories are undeclared. The initial
sandboxed Windows launch was blocked by interoperability permissions; the permitted
read-only probe distinguishes that from tool absence. This bounded probe does not
search all disks, install tooling or establish phone performance. Preserve the
Windows/Android release requirement while R5 review proceeds.
