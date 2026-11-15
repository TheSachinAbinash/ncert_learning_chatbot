# NCERT Learning Companion

An offline study companion in development for Class 12 Physics, Chemistry, and Biology, targeting laptops and Android together. The intended study loop combines textbook lookup, cited excerpts, clearly labeled explanations, short-answer practice, tests, and revision.

The current rebuild focuses on ingestion: preserving the source, exposing extraction failures, and reviewing content before it can become answer evidence. The student application and portable model runtime are not implemented yet. The older Flask/React/RAG prototype remains in the repository for comparison.

## Repository layout

| Path | Contents |
|---|---|
| `ingestion/` | Content builder, review workspaces, local model experiments, and synthetic tests |
| `study/` | Offline source lookup and exact citation resolution |
| `contracts/` | Versioned source contracts and shared conformance fixtures |
| `docs/` | [Documentation index](docs/README.md), implementation plan, and handoffs |
| `.github/workflows/` | Automated ingestion and contract checks |
| `frontend/` | [Original React prototype](frontend/README.md), retained for comparison |
| `server.py`, `agent_new.py`, `process_textbook.py`, `config.yaml` | Original Flask/RAG pipeline and configuration |

Generated artifacts live in ignored `output/` and `tmp/` directories. Keep source documents, local databases, models, and environment secrets out of commits.

## Implemented development tools

- Bounded PDF inspection, local OCR experiments, and explicit source coordinates.
- Source Studio: original-page comparison, correction overlays, revision history, import/export, and separate text-review states.
- Structured table/visual-region candidates with missing cells, unverified topology, and source-linked figure/caption annotations.
- Durable PDF, PNG/JPEG, and PPTX import jobs with unit checkpoints, pause/cancel, interruption recovery, and explicit retries.
- Offline job snapshots showing saved, pending, and failed units, extraction flags, previews, and processing history.
- A common review editor for PDF pages, images, slide text, and slide table cells, with source-bound revision history and explicit unit readiness.
- Optional local LibreOffice slide rendering, plus versioned portable source packs with embedded previews and Python validation.
- Offline SQLite source libraries with explicit book/chapter/edition catalogs, lexical/literal lookup, exact citations, and original preview/figure access.
- Source-scoped ingestion diagnostics and a local Qwen/Gemma vision-transcription benchmark.
- Optional vision ingestion for PDFs/images, with pinned models, per-region recovery, raw diagnostics, and source-review targets.

Every extracted unit remains unapproved for answers. RAG alone cannot guarantee correctness; source fidelity, authority, retrieval quality, and answer support require separate evaluation.

## Run the ingestion lab

Use Python 3.12 and the pinned dependencies in [ingestion/requirements-test.txt](ingestion/requirements-test.txt) for the full synthetic demo and tests. Windows OCR is optional and uses an installed Windows recognizer; no model or language pack is downloaded by the code.

```powershell
python -m unittest discover -s ingestion/tests -v
node --test ingestion/tests/review-store.test.cjs ingestion/tests/structure-view.test.cjs ingestion/tests/jobs-view.test.cjs ingestion/tests/unit-policy.test.cjs ingestion/tests/contracts.test.cjs
python -m ingestion.demo_jobs prepare output/ingestion/demo-new
python -m ingestion.demo_jobs run output/ingestion/demo-new
```

Use a new output directory. Open the generated `workspace/index.html` manually in a browser. The demo uses about 19 KB of original synthetic inputs and does not access Drive. It deliberately pauses/resumes a PDF and keeps its completed checkpoint unchanged. OCR defaults to disabled, with missing image transcription clearly labeled; use `prepare ... --image-ocr windows` to exercise local image OCR.

For full-slide previews, pass `--render-slides` to the demo's `run` command. This requires an installed LibreOffice; it does not install one. Without a complete slide preview, slide text cannot be verified in the common editor. The [review and pack guide](docs/INGESTION_REVIEW_PACKS.md) covers source comparison, review-session transfer, draft/reviewed pack export, and CLI validation.

See the [ingestion guide](ingestion/README.md) for import, retry, source restaging, export, and snapshot commands. Generated source content, job databases, previews, and temporary files are ignored by Git. Private Drive material is not included in the repository.

## Run source lookup

```powershell
python -m ingestion.demo_library output/ingestion/lookup-demo-new
python -m study --library output/ingestion/lookup-demo-new/library.sqlite3 contents
python -m study --library output/ingestion/lookup-demo-new/library.sqlite3 search "voltage difference" --book-id original-demo --chapter-id electricity
python -m study --library output/ingestion/lookup-demo-new/library.sqlite3 resolve output/ingestion/lookup-demo-new/example-citation.json
```

This uses original, explicitly automated demo material and no Drive access, model, or network. Runtime lookup uses only Python's standard library; the builder uses the existing ingestion dependencies. The [source-library guide](docs/SOURCE_LIBRARY.md) documents catalogs, literal notation search, citation integrity, and limits. It is a backend reference implementation, not the packaged Windows/Android student app.

## Scope and current limits

The adapters are bounded development tools, not full-book production ingestion. PPTX supports native inspection and a separate optional renderer; scientific notation, reading order, table topology, chart meaning, and omissions still require source review. Legacy PPT and macro-enabled PPTM are unsupported. Windows OCR is not an Android backend. The common job editor reuses the correction contract; earlier sampled-region structure annotations remain in their separate experiment. Browser interaction/visual acceptance and physical-device benchmarks remain pending.

Reviewed source packs and lookup results remain unapproved for answers. Local Qwen3.5/Gemma 4 experiments improved handwriting recovery over the current Windows OCR adapter but exposed notation and diagram-interpretation errors; see [the measured comparison](docs/INGESTION_VISION_COMPARISON.md). The [staged vision job guide](docs/INGESTION_VISION_JOBS.md) describes the now-integrated optional extraction path and its verified offline recovery. The next gates are the [deferred UI acceptance](docs/UI_ACCEPTANCE_HANDOFF.md), broader real/held-out format samples, curated edition/chapter coverage and publisher authority, scientific verification, native student integration, and Android measurements.

Project records: [implementation plan](docs/IMPLEMENTATION_PLAN.md), [original audit](docs/PROJECT_REVIEW.md), [OCR findings](docs/INGESTION_OCR_COMPARISON.md), [correction workflow](docs/INGESTION_CORRECTION_WORKFLOW.md), [table/figure records](docs/INGESTION_STRUCTURES.md), and [durable jobs](docs/INGESTION_JOBS.md).

The review's R1 corrections are implemented: validated target parents, explicit hidden-slide inclusion, and separately cited search excerpts. See [current progress](docs/REVIEW_IMPLEMENTATION_PROGRESS.md), [version-2 compatibility](docs/REVIEW_CONTRACT_V2.md), and [shared contracts/CI](contracts/README.md). Existing schema-1 packs/libraries require a deliberate rebuild; historical artifacts are preserved. R1–R4 backend work is complete. [R5 fidelity preparation](docs/CHAPTER_FIDELITY.md) is implemented; real chapter review/benchmarks and native Windows/Android evidence remain pending.
