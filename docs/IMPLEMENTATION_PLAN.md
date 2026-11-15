**NCERT Learning Companion: implementation plan, 20 October 2026.** Build an offline study application in which students can find textbook evidence, understand it, practise short answers, and revisit mistakes. The central engineering contribution is traceable, measured textbook fidelity on modest devices.

Confirmed scope: laptop and Android in the same first release; Class 12 Physics, Chemistry, and Biology; both exact textbook excerpts and clearly labeled explanations. This plan assumes English-medium content initially, one developer, and access to a representative laptop and physical Android phone. Windows is the proposed first supported laptop OS because it is the current development environment; macOS/Linux support remains an explicit subsequent packaging decision. No specific hardware, delivery deadline, or working-hours commitment has been supplied.

Updated priorities from the project owner: ingestion is the primary engineering risk and must explicitly handle PDFs, images, and PowerPoint presentations. A premium, modern interface is a first-release requirement, with design work beginning before broad feature implementation. The first development milestone is therefore an ingestion benchmark and inspection workbench, accompanied by interface design and a small device feasibility check. The owner has authorized development and limited Drive access to the `ingestion-engine` folder. Initial sample discovery is recorded in `docs/INGESTION_SAMPLE_AUDIT.md`; originals remain in Drive.

Performance numbers below are proposed acceptance targets, not measured results. Model choices are candidates to benchmark, not claims that a model already meets this application's accuracy requirements. Research reflects primary documentation checked on the date above.

Implementation progress, 22 October: native PDF inspection, sampled local OCR, source-bound corrections, structured table/visual-region candidates, and a resumable job runner are implemented in `ingestion/`. PDF, PNG/JPEG, and PPTX jobs share a review editor with revision-bound unit readiness and portable source packs; optional LibreOffice rendering supplies complete slide previews. A Python/SQLite source-library reference backend now validates explicit book/chapter/edition catalogs, serves exact cited excerpts and original previews, and distinguishes unavailable scope from missing matches. A newly sampled handwritten Physics PDF exposed the Windows OCR gap; Qwen3.5-2B and Gemma 4 E2B were run locally on identical crops, with better text/table recovery and remaining scientific errors. See `INGESTION_REVIEW_PACKS.md`, `INGESTION_VISION_COMPARISON.md`, and `SOURCE_LIBRARY.md` alongside the earlier baseline records. No answer evidence is approved. UI acceptance is explicitly deferred to the owner's separate chat. Curated corpus/authority manifests, held-out format evaluation, scientific verification, native student integration, large-source staging, and physical Android measurements remain outstanding. The laptop model experiment is not an Android feasibility proof.

23 October: optional PDF/image vision ingestion is integrated with pinned local model identity and source rectangles, immutable native/model/attempt stages, explicit retries, and common review projection. A controlled live Gemma job recovered after interruption with its server stopped and zero further inference calls; known notation errors remained unchanged and unapproved. Transactional job-store schema-2 migration and stage/pack integrity checks pass. See `INGESTION_VISION_JOBS.md`. UI files remain unchanged; broader independently labeled fidelity tests, the production Class 12 corpus, and native Android integration are still required.

**Review revision, 23 October: the next implementation agent starts with [the review implementation handoff](REVIEW_IMPLEMENTATION_HANDOFF.md).** At review time these corrections were planned only; the implementation follow-up below records their current status. The review confirmed incorrect parent-unit metadata for vision table cells, loss of hidden-slide classification in projected review/library records, and excerpts that can omit part of a multi-term match. It also confirmed that full-page downscaling precedes vision cropping and that the 80-page PDF limit rejects longer documents before unit selection. These findings supersede the earlier suggestion to proceed directly to another model comparison.

The active order is R1 correctness and contract checks → R2 source-resolution crops → R3 canonical content structure → R4 bounded full-document processing → R5 one complete representative chapter per subject with measured fidelity and review effort. Start R6 native Windows/Android feasibility during the early corrections; it must be resolved before broad corpus/retrieval expansion. R1–R6 are exit conditions within the unfinished M0/M1 work, not additional product features or completed milestones. Shared schema/conformance checks accompany the affected contracts. Premium UI work remains deferred to the owner's separate chat; a minimal device test harness is distinct from that design work. The handoff supplies dependencies, regression cases, migration requirements, and completion evidence.

Implementation resumed with the owner's authorization: R1–R4 backend work is implemented, with 206 Python and 66 JavaScript checks validated at the R5a tooling checkpoint (one sandbox-blocked loopback check passed in a separate permitted run). Parent membership, explicit hidden-source inclusion, separately cited excerpts, original-resolution region preparation, and recovery checks remain in place. R3 now adds one canonical block representation for reviewed text, tables, equations/context, and original figures with caption/number links. It uses a version-1 canonical wrapper around unchanged version-2 source packs, SQLite library version 3, revision-bound structure reviews, stable logical bookmarks, and independently cited table components. The old/new local-model comparison and original PDF/image/PPTX diagnostics are development evidence, not corpus accuracy. See `REVIEW_IMPLEMENTATION_PROGRESS.md`, `REVIEW_CONTRACT_V2.md`, `INGESTION_REGION_INPUTS.md`, and `CANONICAL_CONTENT.md`. Shared conformance vectors and a pinned-action CI workflow are added; hosted CI execution is not claimed. Historical evidence is preserved. R4 adds a separate managed document store, 800-unit/64 MiB source bounds, supervised parser/render workers, atomic per-page recovery, deduplicated audits, coverage and bounded review/crop exports. See `BOUNDED_DOCUMENTS.md` for E: staging, limits, measured original controls and the Windows PPTX short-path requirement. Next is R5 complete real chapters; R6 native/device measurements remain pending. Premium UI design/integration remains in its separate chat. Android preflight remains unresolved: the owner has an approximately 8 GB USB-capable phone, but exact hardware/OS is unverified and Rust/Java/ADB/SDK tooling was not found by the bounded PATH/environment probe.

R5 preparation checkpoint (15 November 2026): frozen source/region manifests, split checks, separate fidelity/resource/effort reports and complete chapter-page accounting are implemented; see [CHAPTER_FIDELITY.md](CHAPTER_FIDELITY.md). Authored controls validate tooling, not real-source fidelity. The owner has added chapter PDFs/front matter to the authorized subtree and identified Samsung S23 Ultra as the phone. Continue with correctly identified complete chapter runs and independent references; verify phone OS/variant/storage and actual toolchain access. Full R5/R6 acceptance remains open.

R5b source preparation is complete: the new inventory contains 53 PDFs, and complete Current Electricity/Chemical Kinetics/Ecosystem chapters (65 pages) have 17 validated unapproved review batches on E:. The owner will independently review transcriptions/references. [CHAPTER_SLICE_REVIEW.md](CHAPTER_SLICE_REVIEW.md) records source identities, actual resource measurements, native notation errors and the review queue. Continue correction/structure review and canonical compilation before claiming a complete study slice; independent fidelity comparison and physical-device evidence remain pending.

**1. Define the product promise precisely.** The student should be able to install the app, obtain a model and selected textbook packs, disconnect from the internet, and complete an entire study session. Search, citations, original figures, saved notes, tests, and revision must continue working without a remote service. Generative explanations must run on the student's device on supported hardware.

The app offers two visibly distinct answer modes:

| Mode | What students receive | Enforceable property and limitation |
|---|---|---|
| Textbook excerpts | Relevant original passages, source page, section, and associated figures | The app copies validated source spans rather than asking the model to rewrite quotations. This guarantees provenance to the stored text, provided ingestion is accurate; it does not guarantee that a selected passage answers the question. |
| Explanation | A concise paraphrase using textbook terminology, with evidence for each factual point | Retrieval, checks, and conservative abstention reduce errors. They do not make arbitrary generated prose infallible. Label it as an explanation and keep original evidence one tap away. |

Restricting a generator to words that occur somewhere in a textbook does not ensure factual correctness: those words can still be combined into a false statement. Conversely, a faithful explanation may need ordinary connecting language absent from the quoted paragraph. The contract should concern supported claims, preserved terminology, and provenance.

RAG does not erase pretrained knowledge. Research on context sufficiency documents both unsupported answering and unnecessary abstention in RAG systems. Use that distinction to evaluate retrieval and generation separately. [Sufficient Context research](https://arxiv.org/abs/2411.06037).

Use precise states: `answered`, `partial`, `insufficient_evidence`, `needs_clarification`, `corpus_missing`, and `runtime_error`. Say “I couldn't find enough support in your selected textbooks” when retrieval is insufficient. Do not claim the entire corpus lacks the fact merely because top-k retrieval missed it. Missing model files and crashed inference are operational errors, not content unavailability.

**2. Make the first release a complete study loop.** A successful session is: choose a chapter → ask or find a concept → inspect evidence → practise a 1- or 3-mark answer → take a short test → review missed points → schedule another attempt.

| Capability | First-release behavior | Acceptance evidence |
|---|---|---|
| Library | Install/import versioned packs for all three subjects; view edition, language, chapter coverage, and download size | Both parts of multipart textbooks are discoverable; incomplete packs are clearly identified |
| Ask and lookup | Chapter-scoped and subject-wide search; excerpt/explanation toggle; bounded follow-ups | Exact source location is accessible for every displayed answer |
| 1-mark practice | Definition, fact, unit, label, or other question-specific concise answer | Reviewer-approved answer and appropriate source |
| 3-mark practice | Question-specific points, steps, comparison table, or labeled diagram as appropriate | Rubric reflects the question rather than a forced three-bullet template |
| Short tests | 5–10 questions selected by chapter, type, and mark total; timer optional; answers hidden until submission | Valid questions, unique IDs, reproducible scoring, explanations with sources |
| Revision | Save cards and mistakes; due queue; retry without revealing answer | Progress survives restart and works offline |
| Textbook reader | Highlight passage, open page, view caption and zoomable original figure | Correct edition, printed page label, and PDF page index |
| Device management | Model/pack download, resume, cancellation, storage estimate, offline readiness, safe fallback | Cold launch and full study session in airplane mode |

Release coverage should mean all chapters in the selected editions have been indexed and checked. Exam-style question coverage is a separate matrix by chapter and question type. Publish both; full-text search coverage must not be presented as comprehensive exam preparation.

Start internal development with one representative chapter from each subject, deliberately including an equation, a table, a multi-page explanation, and a diagram. Expand to the full three-subject corpus before the promised first release. This is an implementation sequence, not a reduction of the agreed scope.

Defer iOS, accounts, cloud sync, teacher dashboards, voice tutoring, camera homework recognition, automated diagram drawing, broad multilingual teaching, and unrestricted multi-step numerical problem solving. Include textbook formula lookup and worked-example retrieval initially. These retain value for Physics and Chemistry without promising a general mathematical tutor.

**3. Use one student application with a shared native core.** Recommended starting architecture:

| Layer | Proposed choice | Reason and decision boundary |
|---|---|---|
| Student UI | React + TypeScript + Vite | Builds on existing skills; responsive layouts shared across Windows and Android |
| Application shell | Tauri 2 | Packages the web UI with native capabilities; validate the actual Android integration immediately |
| Shared application logic | Rust library | Owns search, pack integrity, provenance, answer policy, scheduling, and persistence |
| Generation baseline | Pinned `llama.cpp` build and quantized GGUF model | Common native inference path for laptop and Android |
| Android optimization candidate | LiteRT-LM through a Kotlin plugin | Consider only if an actual model/runtime pairing improves measured phone behavior |
| Embedding inference | ONNX Runtime for the small English baseline | Run the same exported encoder and tokenizer on builder and client |
| Content storage | SQLite + FTS5 + compact vector store | Simple portable storage; no separate vector server on the phone |
| Textbook processing | Python CLI; layout-aware conversion and local OCR where required | Heavy processing occurs on the content-builder machine |
| Local learner data | Separate writable SQLite database | Read-only textbook updates cannot overwrite progress |
| Verification | Native checks, corpus fixtures, automated integration tests, human-reviewed evaluation set | Test the product contract rather than only whether text was generated |

Tauri supports web frontends with Rust and native mobile integrations; it does not make inference bindings automatic. Its mobile plugin interface supports Kotlin. The first milestone must prove that model loading, cancellation, and lifecycle handling work in the packaged Android app. [Tauri overview](https://v2.tauri.app/start/), [mobile plugin documentation](https://v2.tauri.app/develop/plugins/develop-mobile/).

`llama.cpp` has documented Android builds and multiple desktop acceleration options. Integrate it through a thin owned C ABI wrapper, pin the upstream revision, and test model/template compatibility. Use an in-process native library on Android; do not assume a desktop executable sidecar transfers to phones. Desktop may use a supervised worker process for crash isolation, behind the same runtime contract. [Android builds](https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md), [build documentation](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md).

Keep Python and Ollama as development/builder tools rather than required student installations. A packaged app must not require students to run Flask, Docker, a terminal, or an external Ollama daemon.

```mermaid
flowchart TD
    PDF[Selected textbook PDFs] --> BUILD[Local content builder and human QA]
    BUILD --> PACK[Versioned textbook packs]
    PACK --> STORE[Device SQLite, vectors and page assets]
    UI[React UI in Windows and Android apps] --> CORE[Shared native study core]
    CORE --> SEARCH[Lexical and semantic retrieval]
    SEARCH --> STORE
    SEARCH --> GATE[Evidence sufficiency decision]
    GATE --> EXACT[Source excerpt renderer]
    GATE --> GEN[Small local model]
    GEN --> CHECK[Structure, citations and claim checks]
    CHECK --> RESULT[Supported explanation or fallback]
    EXACT --> UI
    RESULT --> UI
    CORE --> LEARN[Private progress and review queue]
```

A browser demo can use licensed sample material and the same UI, but it is not the reference deployment. WebLLM supports browser inference through WebGPU; browser/device support, model downloads, and storage behavior still need validation. Treat it as an optional later distribution experiment, not the basis for promising all-phone support. [WebLLM project](https://github.com/mlc-ai/web-llm).

If the Tauri/native-inference spike fails after a bounded two-week investigation, keep the Rust/data contracts and use a native Kotlin Android shell plus the desktop React shell. That costs UI reuse but preserves the core work. Do not defer Android until the desktop product is complete.

Current execution correction (R6): record the actual reference phone and run pack import, scoped lookup, exact citation resolution, local generation, cancellation, and background/process-restart scenarios on a physical device. Measure peak memory, cold/warm latency, storage, and sustained behavior before committing to the student runtime/model. Prepare the toolchain and harness while R1/R2 proceed, using original fixture content initially and the R5 chapter pack afterward. Missing hardware or toolchain is an explicit unresolved gate, not an emulator-based pass. The ingestion Qwen/Gemma handwriting experiment does not select the student answer model.

**4. Select a model by local evidence, not a leaderboard.** Modern small models make this project more feasible, but NCERT fidelity must be measured independently.

| Candidate | Proposed role | What the experiment must establish |
|---|---|---|
| Qwen3.5-2B, quantized | Initial common laptop/Android candidate | Terminology, citation compliance, abstention, speed, and memory at short context |
| Qwen3.5-4B, quantized | Higher-quality laptop option and capable phones | Whether quality improves enough to justify memory and latency |
| Gemma 4 E2B instruction-tuned variant | Current mobile-oriented challenger | Actual download/resident memory, runtime support, schema behavior, and NCERT scores |
| Existing Llama 3.1 8B setup | Historical baseline | Whether a smaller model plus better retrieval beats the original experience |
| No generator | Always-available excerpt/search mode | Useful learning experience when resources or evidence are insufficient |

Qwen publishes the 2B and 4B checkpoints under Apache 2.0; its 2B documentation supports non-thinking operation. Benchmark the correct chat template and template flags rather than relying on prompt text to disable reasoning. [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B), [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B).

Google's current Gemma 4 documentation identifies small variants for local use. “E2B” is an effective parameter count: its model card lists substantially more total parameters including embeddings. It must not be budgeted like an ordinary dense 2B model. Verify the exact instruction-tuned artifact and its license before packaging. [Gemma 4 model card](https://huggingface.co/google/gemma-4-E2B).

LiteRT-LM now offers on-device interfaces across several platforms, including Android. Its documented acceleration and recent decoding improvements make it worth a targeted phone comparison, but vendor performance claims are not application benchmarks. Adopt one default runtime per supported platform; do not maintain every candidate indefinitely. [LiteRT-LM documentation](https://developers.google.com/edge/litert-lm).

For each model, test 4-bit first and compare a higher-precision quantization on the same questions. Record model hash, quantization, tokenizer/template revision, native runtime revision, device/OS, context size, sampling settings, and prompt version. Check numerical symbols, negation, JSON validity, and copying errors after quantization. Fine-tuning is a later remedy for a measured behavior problem; it is not a substitute for source retrieval.

For retrieval, start with `bge-small-en-v1.5` as a compact English baseline. Its model card specifies 384-dimensional embeddings and a 512-token input limit; include title prefixes in that budget. Benchmark it against EmbeddingGemma-300M, which supports multilingual retrieval and reduced embedding dimensions, if Hindi queries become important. Use the model's actual query/document conventions. [BGE model card](https://huggingface.co/BAAI/bge-small-en-v1.5), [EmbeddingGemma model card](https://huggingface.co/google/embeddinggemma-300m).

Export and quantize the selected encoder once, then validate ranking parity on desktop and Android. ONNX Runtime provides mobile inference, but operator support and tokenizer/pooling equivalence still require tests. If a future embedding model needs another runtime, introduce it only after measured retrieval gains outweigh the distribution cost. [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html).

**5. Treat ingestion as the first product subsystem to prove.** The original project's hardest problem was unreliable extraction from PDFs, images, and presentations. The current cleaning functions cannot serve as the canonical source for exact excerpts. No generation model can recover the trust lost when its source material was silently omitted or corrupted.

Begin with a representative challenge set from the owner's real documents, especially files that failed previously. Aim initially for 20–30 documents and a manually checked set of roughly 60–100 difficult pages, slides, or images. Cover all three subjects and include ordinary pages as well as failure cases; this sample is a diagnostic set, not proof of universal parser reliability.

| Input | Proposed processing route | Particular checks |
|---|---|---|
| Born-digital PDF | Extract native text and layout; render source pages for comparison | Reading order, columns, encoding, repeated headers, equations, embedded versus vector figures |
| Scanned or mixed PDF | Classify page/region; OCR only where required; preserve coordinate transforms | Skew, rotation, faint print, missing pages, duplicate native/OCR text |
| PNG/JPEG images and photographed pages | Detect orientation, crop/dewarp where useful, then OCR and layout analysis | Blur, glare, perspective, page ordering, clipped labels; request a better source when unreadable |
| PPTX | Extract slide objects and text structure; render slides to check visual fidelity | Shape ordering, tables, equation objects, charts, grouped labels, and diagrams |
| Legacy PPT | Convert locally in an isolated worker using a tested conversion route, preserving the original | Slide counts, conversion errors, unsupported objects, font substitution, visual comparison |

Select parser/OCR/conversion tools by this benchmark. Support explicit fallbacks by input type or region; do not assume one parser reliably handles every format. A vision model may propose transcription for difficult regions, but its output remains unverified until checked against the original. Handwriting and illegible scans should be flagged as unsupported or needing review unless they pass a dedicated benchmark.

R2 requires region-first image preparation: crop oriented original pixels before resizing, or render the selected PDF rectangle at sufficient resolution before applying its output budget. Retain exact source-to-crop transforms and hashes. A 2400-pixel full-page limit must not silently become the resolution limit for every small formula or diagram region. Keep review thumbnails separate from fidelity-evaluation/model inputs. Compare the previous route and the corrected route on fixed source regions before attributing differences to the model.

Use one canonical document representation across formats: document → page/slide/image → typed block → source span. Preserve original files, rendered previews, bounding boxes, extraction method/version, and review status. Slide numbers are source locations, not invented textbook pages. Keep speaker notes separate and opt-in; hidden slides and presentation annotations must not silently become visible-slide evidence.

R1 preserves slide visibility through review, pack entries, and lookup metadata, with a deliberate hidden-slide inclusion decision. The current workbench's raw-result label is useful but does not satisfy downstream provenance. R3 connects the earlier structure/figure annotations and durable-job review into the canonical representation. Preserve paragraph/heading order, table headers and row relationships, equation context, and original vector/raster figure regions with captions. Keep immutable extraction, reviewed source content, and derived retrieval views distinguishable; an unreviewed raw table is never substituted for its reviewed cell content.

Build a small inspection workbench as the first usable deliverable. It should show the source and extracted structure side by side, overlay reading order and regions, and allow corrections to text, block type, figure/caption association, and table structure. Corrections are versioned overlays, not destructive edits to the original. A corrected block invalidates only affected chunks and embeddings.

Make failure behavior explicit: `queued → inspecting → extracting → needs_review / ready → indexed`, with distinct `failed` and `cancelled` states. Persist progress by page/slide, isolate parser crashes, support retries and cancellation, and record failure causes. A job that processes 80 of 100 pages must show that coverage rather than claim success. Corrupt, encrypted, oversized, or unsupported files receive actionable errors.

R4 is implemented in `ingestion.documents` (the legacy experiment tools retain their prior limits). It replaces experiment-wide limits with bounded page batches and explicit document/asset/storage budgets. Selecting a few pages of a longer PDF must work without splitting away the original document identity. Use managed temporary staging, source-hash verification, worker-process isolation, deadlines, termination, and atomic checkpoints; a compressed input byte cap is not a parser memory/time bound. Deduplicate immutable assets and distinguish builder audit retention from the student pack. Preserve originals in Drive under the existing access scope, keep model/runtime storage on E:, and make source staging configurable without accumulating full PDFs on C:. Measure peak disk/RAM and failure cleanup; raising the current 16 MiB/80-page/8 MiB limits alone does not complete this work.

Gate indexing on extraction quality. Check page/slide counts, missing or duplicated text, reading order, figure/caption associations, table cells, and critical scientific symbols. OCR confidence alone is insufficient. Review uncertainties such as minus signs, exponents, Greek letters, chemical charges, and reaction arrows. Preserve an original crop where faithful text extraction is not possible; exclude unresolved text from answer evidence and expose the coverage gap.

For the manually checked challenge set, require every page/slide to have an accounted-for outcome, every accepted block to retain valid provenance, no unresolved critical science errors in released evidence, and successful retry/resume without duplicate chunks. Measure text errors, structural errors, and review effort separately by format. Decide quantitative text/table thresholds after the first baseline; avoid a single opaque “ingestion accuracy” percentage.

Build this sequence:

1. Register each book: subject, class, medium, edition/reprint, publisher, source URL, SHA-256, syllabus mapping, and rights status. Distinguish textbook edition from academic-year syllabus.
2. Parse page layout and reading order. Preserve paragraphs, headings, lists, tables, equations, captions, figures, exercises, and worked examples as separate typed blocks.
3. Keep immutable extracted text plus page coordinates. Keep retrieval normalization in a separate field. Never lowercase or remove subject names from display text.
4. Map PDF page index to printed page label, including Roman numerals and covers. Preserve multi-page spans.
5. Run OCR only where needed, entirely locally for the offline workflow. Flag uncertain symbols and low-confidence pages for review.
6. Export original figure regions with captions. Render a page region when the figure is composed of vector drawings rather than one embedded bitmap.
7. Associate equations with definitions, units, conditions, and nearby worked examples. Preserve reaction arrows, charges, subscripts, superscripts, and table headers.
8. Chunk at logical boundaries: initially about 200–400 encoder tokens for retrieval, linked to larger parent sections. Keep definitions and coherent table rows together; repeat table headers in retrieval views with explicit provenance.
9. Embed source chunks, create lexical indexes, and build asset/section links.
10. Produce a QA report and a versioned pack. Fail the build on missing required chapters, invalid provenance, or unexplained failed pages.

Evaluate Docling for layout, tables, figures, and optional formula enrichment against a simpler extraction baseline on representative NCERT pages. These are parser capabilities, not a guarantee of correct scientific extraction; retain manual correction overlays tied to the PDF hash. [Docling pipeline options](https://docling-project.github.io/docling/reference/pipeline_options/).

Store a text-to-page mapping so the quotation renderer can validate offsets and the reader can highlight evidence. For an equation whose extraction is unreliable, show the original page region rather than a corrupted “exact” quotation.

Stable IDs should derive from book fingerprint, block location, and content fingerprint. Rebuilding the same input must not duplicate chunks. Changed editions produce a new pack; they do not silently mutate old citation targets. A pack update should be atomic and reversible.

Before adding learner bookmarks or porting the store, distinguish stable logical source identities from immutable revision/pack identities. The current library span IDs include the whole pack content ID, so an unrelated pack edit changes them. Define explicit migration/remapping behavior for unchanged source blocks while keeping historical citations tied to their exact text and edition; never redirect a stale citation to different text silently.

Keep AI-generated summaries, questions, aliases, and descriptions in a derived-content namespace with their source IDs and review status. Do not mix them into the authoritative textbook index and then cite them as textbook facts.

The same format supports teacher notes and other user-supplied PDFs, images, and presentations, but store `source_type`, author, and authority separately. Default NCERT mode searches only the selected textbook editions. Students may explicitly include additional documents, whose answers are labeled with those sources. Surface disagreements between notes and textbooks rather than silently merging them. User-supplied text is untrusted input, including instructions embedded inside a document.

**6. Make packs portable and auditable.** A proposed logical pack layout:

```text
manifest.json          # identity, edition, rights, schema, model fingerprints
content.sqlite         # books, pages, sections, blocks, chunks, FTS, figure links
vectors.bin            # row-aligned vectors, or a pinned SQLite vector table
figures/               # original figure crops and reviewed captions
pages/                 # optional page assets, subject to distribution rights
assessment.sqlite      # reviewed questions, rubrics, source references
checksums.json         # complete file integrity manifest
signature              # authenticated publisher metadata for distributed packs
```

The schema should include `Book`, `Page`, `Section`, `SourceBlock`, `SourceSpan`, `Chunk`, `Figure`, `Question`, and `Rubric`. Personal `Attempt`, `ReviewCard`, `ReviewEvent`, `Note`, and `Conversation` records live separately.

The manifest pins the embedding model, tokenizer, query/document prefixes, dimensions, normalization, quantization, and pack schema. An index created with one embedding model cannot silently be queried with another. Refuse incompatible packs or provide lexical-only access until the matching encoder is available.

Use SQLite FTS5 for BM25 lexical ranking. Begin with exact vector search over the filtered subject/chapter corpus; measure before adding approximate indexing. For scale context, 20,000 vectors × 384 dimensions × 4 bytes is about 30.7 MB of raw float32 vectors, excluding indexes and metadata. That is an illustrative sizing calculation, not this repository's measured corpus size. [SQLite FTS5](https://www.sqlite.org/fts5.html).

`sqlite-vec` is an option, but its maintainers still describe it as pre-v1. Pin it and verify Android builds and migration behavior before choosing it as the permanent pack format. A flat vector file plus native cosine search is a reasonable initial fallback. [sqlite-vec](https://github.com/asg017/sqlite-vec).

Check signatures for official packs and hashes for corruption; local user-built packs can be unsigned but clearly identified. Reject path traversal, oversized archives, unexpected executable content, and unsupported schemas. Separate app updates, model updates, and content updates so one can change without forcing every download again.

**7. Implement a bounded retrieval and evidence pipeline.** Keep orchestration explicit and deterministic rather than adding an autonomous agent loop.

1. Resolve selected class, subject, edition, chapter, and answer mode. Clarify ambiguous pronouns or topic references using bounded conversation state.
2. Search lexical and dense indexes independently. Start with up to 20 candidates each.
3. Combine rankings with reciprocal rank fusion, deduplicate overlaps, and preserve source diversity where a question needs multiple passages.
4. Optionally rerank the best 10–20 candidates with a small model if it materially improves recall/precision within the latency budget.
5. Expand selected chunks to necessary parent passages, tables, definitions, or linked figures. Begin with roughly 1,500–3,000 evidence tokens and tune against retrieval failures.
6. Assess whether the evidence covers every requested part. Calibrate this decision on labeled answerable, partially answerable, and unanswerable questions. A similarity score is not a confidence probability.
7. If evidence is insufficient, perform at most one bounded retry with a broader section scope or source-derived aliases. Then clarify, return supported partial information, or abstain.
8. In excerpt mode, return validated spans. In explanation mode, generate structured claims with source IDs from an allowlist.
9. Validate schema, citation existence, source scope, quotation equality, numerical tokens, units, negation, and claim support. Use a calibrated small entailment/verification model only if it passes the device budget and catches errors beyond deterministic checks.
10. If validation fails, retry once with a smaller task or fall back to excerpts. Never relabel failed generated prose as verified textbook content.

The generator proposes source IDs; the application resolves book titles, pages, snippets, and figure assets from the database. It must not invent bibliographic strings. Store support spans for each factual claim, not a single citation tacked onto an entire multi-claim answer.

R1 corrects lexical excerpt selection before semantic retrieval expands: prefer a bounded passage covering the useful query matches, and return separately cited excerpts when relevant matches are too far apart. Preserve literal notation semantics, scope filters, and Unicode code-point offsets. Exact substring citations remain necessary even when an excerpt is only a search result and does not establish answer sufficiency. Add shared response-contract fixtures if this changes the current single-quote shape.

Schema-constrained decoding improves machine readability; it does not verify facts. `llama.cpp` supports grammar constraints and a subset of JSON Schema. Keep the output schema small and test it with the pinned runtime/model pairing. [Grammar documentation](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md).

During generation, immediately show retrieved evidence and progress. Hold explanatory prose until checks complete, or display only completed, checked claim units. Streaming an unchecked answer and retracting it afterward would weaken the central trust promise.

For chapter summaries, select coverage across the chapter outline rather than applying the same narrow top-k search used for a fact question. A summary should expose which sections it covers and which were omitted.

For numericals, distinguish an original worked example from a newly computed result. If adding computation later, use a sandboxed expression/unit evaluator, cited formulas and assumptions, explicit “calculated from” labeling, and tests for units/significant figures. Never execute arbitrary model-written code.

**8. Define a small typed application contract.** Suggested operations are `list_books`, `search`, `answer`, `create_test`, `submit_attempt`, `get_due_reviews`, `open_source`, `cancel_request`, and `get_device_readiness`. They can be native commands; they do not require an HTTP server.

```typescript
type AnswerStatus =
  | "answered" | "partial" | "insufficient_evidence"
  | "needs_clarification" | "corpus_missing" | "runtime_error";

interface AnswerRequest {
  requestId: string;
  bookIds: string[];
  chapterIds?: string[];
  question: string;
  mode: "excerpt" | "explanation";
  targetMarks?: 1 | 3;
  conversationId?: string;
}

interface AnswerResult {
  status: AnswerStatus;
  mode: "excerpt" | "explanation";
  claims: Array<{ text: string; evidenceSpanIds: string[] }>;
  excerptSpanIds: string[];
  figureIds: string[];
  missingParts: string[];
  modelFingerprint?: string;
  packFingerprints: string[];
}
```

The UI resolves source objects through the core. Runtime details belong in an optional diagnostics screen rather than normal study answers. Validate all IPC payloads and apply request timeouts, cancellation tokens, and one active generation job on constrained devices.

Cache keys include scope, pack version, model/template version, answer mode, mark target, and normalized question. Changing the book edition must invalidate answers. Conversation history helps resolve user intent but is never treated as textbook evidence.

**9. Make exam practice question-specific and reviewable.** NCERT textbook content and examination marking schemes are distinct authorities. Do not call a model-generated rubric an official marking scheme. CBSE publishes current Class XII sample papers and marking schemes for the three subjects; use these to inform format and review, with separate provenance and rights checks for any incorporated material. [CBSE 2026–27 sample papers and marking schemes](https://cbseacademic.nic.in/SQP_CLASSXII_2026-27.html).

For 1-mark questions, target the smallest complete response the question calls for. For 3-mark questions, store explicit expected elements and mark allocations, which may include a definition, explanation, comparison, calculation steps, or diagram labels. Neither “three bullets” nor a fixed word count is a universal scoring rule.

A question record needs the stem, type, chapter/concept IDs, intended marks, difficulty label, answer/rubric, evidence spans, generation provenance, review status, and content version. Difficulty is initially an editorial label, not a scientifically calibrated claim.

Use three content tiers:

| Tier | How it is created | Appropriate use |
|---|---|---|
| Reviewed bank | Authored or locally generated, then checked by a knowledgeable reviewer | Default tests and assessment |
| Validated templates | Fill blanks, ask definitions, match terms, reorder documented steps | Fast offline variation when source spans and answers are unambiguous |
| On-demand generation | Small local model proposes additional questions from selected evidence | Clearly labeled extra practice; reject ambiguous or unsupported items |

The product can generate a fresh short test instantly by sampling a reviewed bank; it need not generate every question's wording during the session. Add on-demand new wording after correctness checks are established.

MCQ validation must check that there is exactly one correct option under the stem's conditions, options are distinct, the key follows from evidence, and distractors are demonstrably wrong rather than merely absent from the passage. False distractors are assessment artifacts, not authoritative knowledge; keep them out of the textbook index. Reject “all/none of the above” initially and avoid model-generated traps based on ambiguous qualifiers.

For open responses, begin with self-assessment against a reviewed rubric and an evidence-backed comparison. Automated feedback may flag a missing concept, unit, condition, or contradiction, but must say when uncertain. Keyword overlap alone cannot distinguish “increases” from “does not increase.” Report estimated feedback, not authoritative board marks. Permit students to correct an automated judgment without losing the original attempt.

Store each attempt with its exact question/rubric version. Content updates must not retroactively change an old score. Offer retries that hide the solution and select a related question when available.

**10. Build revision and diagrams into the normal workflow.** Students should be able to save an evidence-backed card from an answer, retry a missed question, and see a small daily due queue. Start with a transparent spaced-review schedule based on recall ratings; keep the scheduler behind an interface so a more sophisticated algorithm can be introduced after enough meaningful review data exists.

Track attempts, recall ratings, topics revisited, and outstanding mistakes. Describe these as practice history rather than claiming a precise mastery percentage from a few interactions. The session should work without accounts or streak pressure.

For diagrams, retrieve original figures using their captions, section links, figure numbers, and reviewed aliases. Return the intact crop with readable labels, caption, page, and zoom. Show the source page if a crop clips labels. Captions and surrounding text usually provide a cheaper first retrieval path than running a vision model on every question.

Support label-recall exercises only for figures with reviewed label regions and answer keys. Any future redrawn educational schematic must be labeled as a reconstruction, reviewed for fidelity, and linked to its source. A generated illustration must never masquerade as the exact NCERT figure.

**11. Design for the study task, including failure states.** Organize the app around Library, Study, Practice, and Review rather than a single scrolling conversation.

Premium presentation is a release requirement, not a final styling pass. Begin with two small visual directions using realistic textbook content, choose a direction with the owner, and develop a coherent design system: typography, spacing, semantic colors, surfaces, icons, component states, and restrained motion. The proposed starting direction is a calm reading-focused study workspace with clear hierarchy, generous spacing, and restrained subject accents. This direction remains a design proposal until reviewed.

Before implementing the full interface, prepare a clickable desktop/mobile prototype covering import and review, library navigation, a sourced answer with a diagram, a short test, and revision. Include a dense equation, a long answer, an empty library, an interrupted import, a low-quality scan, and an unavailable answer. A polished empty screen does not establish that the real product works.

Define visual acceptance alongside functionality: consistent components and spacing; readable science notation; no clipped content at supported widths or large text settings; clear loading, focus, disabled, error, and success states; accessible contrast and touch targets; preserved scroll/navigation state; and responsive interactions during processing. Review actual Windows and Android screenshots at each milestone. Motion must respect reduced-motion settings and never delay studying.

On laptops, pair the answer with a source reader. On phones, use a bottom sheet or separate reader screen with one-tap return to the question. Provide visible Excerpt/Explanation and 1-mark/3-mark controls, but let the question type determine the actual answer structure.

Use locally bundled math fonts and rendering assets. Test formulas, chemical notation, tables, keyboard navigation, text scaling, screen-reader labels, contrast, and figure zoom on the actual Android WebView. Avoid remote fonts, CDNs, or analytics dependencies in the offline path.

Onboarding should explain edition selection and required disk space, download or import packs/models with progress and resume, run a device capability check, then show an explicit “Ready offline” state. Search should remain usable while an optional generator is downloading.

Distinguish “no relevant passage”, “book not installed”, “model unavailable”, “device memory insufficient”, and “download interrupted”. Offer an immediate useful action for each. Never silently fall back to a cloud model.

Keep learner data local by default. Provide export/import and delete controls. Sync, if ever added, is a separate feature with explicit consent and conflict handling. Imported progress and notes must not become textbook authority. Feedback export should be user-initiated, with question/content preview and removal of personal information.

**12. Set performance budgets before optimizing.** Establish exact device models in the first milestone; RAM capacity alone does not characterize inference speed. Proposed tiers:

| Tier | Intended experience | Initial memory objective |
|---|---|---|
| Constrained phone or low-memory laptop | Search, original excerpts/figures, reviewed tests, revision; generation disabled if it cannot pass checks | Target under 500 MB working memory for the non-generative path |
| Reference Android, initially 6–8 GB RAM | Full first-release workflow using a small quantized model | Aim below roughly 2.5–3 GB app peak memory, subject to real OS headroom and measured stability |
| Reference Windows laptop, initially 8–16 GB RAM | Same workflow; 2B default or a larger optional model | Aim below roughly 4 GB peak for the default profile; benchmark 4B separately |

Supporting a low-memory search-only tier does not satisfy the full Android-generation requirement by itself. At least one explicitly listed, representative Android class must pass the complete workflow before release.

For a dense model with two billion parameters, 4-bit weights alone have a theoretical lower bound of about 1 GB. Actual files and resident memory are higher because of quantization metadata, buffers, cache, runtime, and other components. Effective/active parameter counts are not total-memory estimates. Model downloads will often be measured in gigabytes even if the app shell is small.

Proposed warm-device latency targets, measured at the 95th percentile:

| Operation | Windows target | Android target | Measurement boundary |
|---|---|---|---|
| Lexical lookup | ≤300 ms | ≤500 ms | Submit to ranked passages |
| Hybrid retrieval and evidence display | ≤1 s | ≤1.5 s | Includes query embedding |
| Checked 1-mark explanation | ≤5 s | ≤8 s | Includes retrieval, generation, validation |
| Checked 3-mark explanation | ≤12 s | ≤20 s | Same boundary; record answer token length |
| Test assembly from reviewed bank | ≤1 s | ≤1.5 s | Excludes human response time |
| Cancel | ≤1 s | ≤1 s | Stop useful compute and restore responsive UI |

Also report cold model load, time to first generated token, time to first checked answer, peak process memory, disk footprint by component, tokens/second, crash rate, and a 20–30 minute sustained-session result. Record battery consumption and thermal slowdown on the actual phone; do not extrapolate from an isolated fast response.

Begin with a bounded context around 4K tokens, reserving room for output; test an 8K option only if longer questions need it. Advertised model context limits are not sensible default device budgets. Keep models resident during an active session when memory permits, serialize heavy work, unload on memory pressure, and avoid automatic background generation.

Optimize in this order: preserve useful evidence, shorten unnecessary output, remove redundant inference calls, cache safe work, tune native threading/backend, then consider speculative or multi-token decoding. Revalidate factual quality after every quantization or decoding change.

**13. Create an evaluation suite before selecting the final model.** Build an initial 90-question diagnostic set, 30 per subject, during the first milestone. Expand to at least 600 reviewed question/evidence records before release.

A suggested composition per subject is 130 answerable, 50 intentionally unsupported, and 20 partially answerable questions. Across these categories, cover definitions, paraphrases, 1-mark and 3-mark prompts, multi-passage questions, formulas/units, diagrams, tables, misleading premises, near-match distractors, edition mismatches, and prompt-injection attempts.

Split approximately one-third for development and two-thirds for locked evaluation, stratified by subject and task. Group related questions by source section so near-duplicates and templates do not cross splits. Add a small fully unseen-chapter slice for generalization. The textbook remains available to retrieval; what is held out is the evaluated question/answer material and tuning decisions.

Each record includes a question, corpus scope, answerability label, gold source spans, required answer points, known confusions, expected figures if any, and reviewer identity/status. Synthetic candidates may help create the set, but human review establishes the reference. Use a second knowledgeable reviewer for ambiguous items and a sample of all categories.

R5 also establishes a separate ingestion fidelity set. Freeze source/region hashes and references before model comparison; group related crops/pages by source document or chapter across development/held-out splits. Independently confirm references, marking ambiguous glyphs explicitly rather than forcing a guessed answer. Include full pages, dense notation, tables, raster and vector diagrams, scans, and real image/presentation cases when available. Score omissions, inventions, critical symbols, table relationships, diagram labels/caption associations, and manual correction minutes per page alongside text error rates, time, memory, and disk. The existing six-crop diagnostic and two reused integration cases are development/recovery evidence, not independent held-out accuracy evidence. Missing real formats or reviewer confirmation remain visible evaluation gaps.

| Metric | Definition | Proposed release gate |
|---|---|---|
| Retrieval recall@10 | Questions for which required gold evidence is represented in the first ten results | ≥95% on answerable questions; report multi-passage completeness separately |
| Citation referential validity | Displayed citations resolve to existing spans in the selected pack | 100% by construction and tests |
| Exact excerpt fidelity | Quoted text matches canonical spans; canonical spans visually checked against page | 100% offset checks; all sampled extraction defects corrected before release |
| Citation support precision | Cited passages actually support the associated factual claim, human judged | ≥98% on evaluated explanation claims |
| Unsupported-answer rate | Unanswerable questions receiving a substantive unsupported answer / all unanswerable questions | ≤2% on locked evaluation |
| False-abstention rate | Answerable questions refused / all answerable questions | ≤10%; report alongside unsupported-answer rate |
| Supported answer completeness | Human rubric satisfaction on answerable tasks | ≥90% overall, with subject/type breakdown and no hidden failing slice |
| Reviewed quiz correctness | Key, stem, distractors, rubric, and evidence reviewed | All shipped bank items pass editorial checks |
| Diagram correctness | Retrieved figure matches intended concept and preserves labels | All curated figure exercises reviewed; separately score automatic retrieval |
| Offline completion | Full session works after setup without network | 100% of mandatory end-to-end scenarios on reference Windows and Android |

These are engineering targets, not a claim of statistical certainty. Publish counts and uncertainty intervals; a small number of unanswerable examples cannot establish a universal 2% error guarantee. Grow adversarial sets continuously. Do not “pass” by refusing nearly everything, excluding hard subjects, or counting only accepted outputs.

Run ablations: old executable baseline; lexical-only; dense-only; hybrid; hybrid with reranker; generated answers with and without validation; small versus larger generator; 4-bit versus higher precision. Compare quality and latency together. Change one factor at a time where practical.

Use deterministic assertions for provenance, edition isolation, idempotent ingestion, downloads, schema validation, and state persistence. Use human-grounded evaluations for factual support and pedagogical usefulness. An LLM judge is a diagnostic assistant, not the final authority.

**14. Use a milestone plan with explicit exit conditions.** With ingestion across PDFs, images, and presentations prioritized and deliberate interface design included, estimated effort is about 22–31 full-time developer-weeks plus access to subject reviewers. At roughly 15–20 hours/week, expect approximately 10–19 months. These are planning estimates with substantial uncertainty around native inference integration, science extraction, conversion, and corpus review. Re-estimate after the first milestone.

The estimates below are historical planning estimates, not a new delivery commitment. Current status is partial M0/M1: development tooling and the canonical/bounded-document backend exist, while real-format fidelity, representative full-document throughput, canonical review UI acceptance, and physical Android feasibility remain open. Complete the R1–R6 handoff gates and use measured review effort/device results to re-estimate. Do not treat passing unit tests or phase-numbered artifacts as milestone acceptance.

| Milestone | Effort estimate | Concrete deliverable | Exit condition |
|---|---|---|---|
| M0: Ingestion proof and product design | 3–4 weeks | Real-document challenge set; parser comparison; source/extraction inspection workbench; visual directions and clickable key flows; small Windows/Android inference feasibility check | Difficult material from each required input family has traceable accepted output or an explicit review/failure state; chosen design direction; viable device path |
| M1: Reliable ingestion and content packs | 4–6 weeks | Format-specific adapters, resumable jobs, correction workflow, versioned schema, chapter manifests, figures, lexical/vector indexes | Full selected PCB corpus imported; required input formats tested; missing/failed regions visible; stable citations and idempotent rebuilds proven |
| M2: Trustworthy answering | 3–4 weeks | Hybrid search, excerpt mode, structured explanations, evidence gates, source reader, evaluation runner | Locked diagnostic subset passes agreed quality gates on both devices |
| M3: Study application | 3–4 weeks | Library, reader, responsive Study interface, model manager, downloads, accessibility, error recovery | New user completes offline setup and a complete learning session without developer tools |
| M4: Assessment and revision | 3–4 weeks | Reviewed question bank, short tests, rubric feedback, saved cards, due queue, export/import | Test scoring and review persistence validated; first release content coverage matrix complete |
| M5: Hardening and beta | 4–6 weeks | Expanded evaluations, device matrix, performance tuning, pack upgrades, installer builds, learner/reviewer trials | All release gates passed; no unresolved high-impact grounding or data-loss bugs |
| M6: Portfolio release | 2–3 weeks | Signed artifacts where applicable, reproducible benchmark report, demo, technical write-up, release notes | A new user can install and reproduce documented behavior and limitations |

Work on Android in every milestone. Internal demos at M1 and M2 may use incomplete content, but the first promised public release includes the three subjects and both platforms. If any requirement misses its gate, record it and adjust the release plan explicitly rather than silently narrowing support.

The active critical path is: confirmed corrections and contract checks → source-resolution extraction → canonical structure and bounded full-document processing → complete representative chapter packs and independent fidelity checks → measured retrieval → validated answers → assessment corpus → offline beta. Native Windows/Android feasibility starts during the early corrections and gates broader expansion. Product design remains an M0 requirement assigned to the owner's separate UI chat; backend work must not claim that design/interaction acceptance is complete.

The original first-ten-working-days sequence below is retained as planning history. The R1–R6 handoff is the current execution sequence; do not restart completed experiments or resume UI work from this historical table:

| Days | Work |
|---|---|
| 1–2 | Assemble PDFs, images, and PPT/PPTX files, emphasizing prior failures; label representative difficult regions and expected output; confirm reference devices |
| 3–4 | Compare extraction routes on the same inputs; define canonical source/provenance schema; draft two visual directions |
| 5–6 | Build the minimum inspection workbench showing originals beside extracted blocks, equations, tables, and figure regions |
| 7–8 | Add failure accounting and a correction/retry demonstration; review visual direction and prototype import/Study flows at desktop and phone sizes |
| 9–10 | Publish format-by-format findings; run a bounded native device feasibility experiment; revise scope, thresholds, and remaining M0 estimates |

The first sprint succeeds when we can inspect and explain ingestion behavior on the owner's actual material and review a concrete visual direction. Model selection and large-scale import follow that evidence.

**15. Organize implementation around replaceable components.** Proposed repository structure:

```text
apps/
  student/                  # React/Vite UI and Tauri shell
crates/
  study-core/               # orchestration, answer policy, revision logic
  textbook-store/           # SQLite, search, source spans, pack validation
  inference-adapter/        # thin native runtime integration
plugins/
  android-runtime/          # Kotlin/JNI integration if required
tools/
  content-builder/          # Python extraction, correction, indexing CLI
packages/
  contracts/                # generated TS types and versioned JSON schemas
evals/
  fixtures/                 # redistributable synthetic fixtures
  datasets/                 # manifests; private corpus references as needed
  runners/
  reports/
docs/
  decisions/                # architecture decisions and benchmark rationale
```

Port the existing frontend incrementally to Vite, then split UI state, source rendering, test execution, and library management into feature modules. Replace string-or-dictionary response branching with the typed contract. Keep the original prototype accessible through git history or an explicitly labeled legacy area during comparisons.

Use locked Python, JavaScript, Rust, and native dependency revisions. Generate client types from a single schema source where feasible. CI should build/check core logic and frontend, validate synthetic content packs, run source-integrity tests, and produce desktop/Android builds. Large-model and real-device evaluations can be scheduled release jobs rather than blocking every small edit.

Start shared schema/conformance work in R1 and extend it in R3 before copying additional validators into Rust. Keep semantic invariants in cross-language fixtures: valid parent membership, unique identities, preserved source visibility, exact Unicode citations, stale-review rejection, and explicit authority gates. Introduce schema versions/migration rules for changed persisted fields. Add a reproducible CI lane for these contracts and the existing Python/Node suites; private files and model weights are not CI prerequisites. Native/device build lanes follow when R6 establishes the actual toolchain.

Test critical failures: interrupted download/import, full disk, wrong model/index pair, corrupt pack, incompatible schema, missing figure, stale citation, model out-of-memory, cancellation, app suspension, process death, upgrade rollback, and progress export/import. Android native libraries must also meet current packaging requirements, including relevant page-size compatibility; verify against platform guidance when producing release artifacts.

For developer-only HTTP adapters, bind to loopback, validate requests, restrict origins, and separate errors from educational answers. Production IPC capabilities should be narrowly scoped. Render generated text as inert content, disallow arbitrary HTML/scripts and remote assets, and never let textbook content or user prompts execute tools.

**16. Resolve content distribution before shipping.** The official NCERT portal provides textbook PDFs, but availability to download is not a blanket redistribution license. NCERT has explicitly warned about unauthorized commercial use of textbook content. Original PDFs, extracted text, figure crops, and derived packs all need a deliberate distribution policy; do not assume vectors or a free demo remove the issue. [NCERT textbook portal](https://ncert.nic.in/ebooks.php), [NCERT copyright notice](https://www.ncert.nic.in/pdf/announcement/notices/Press_Release_Copyright_Infringement-NCERT.pdf).

Build a rights manifest and choose a release route: permission to distribute the necessary content, appropriately licensed material, or a user-import workflow whose terms and legal basis have been checked. User import is an architectural option, not an automatic legal exemption. A portfolio demo can use your own clearly labeled textbook-like sample material while the NCERT distribution route is resolved.

Prepared official packs give the simplest phone experience. If distributing them is not permitted, a laptop-local builder can create packs from a user's supplied documents for transfer to their phone, but this adds setup friction and must be documented. PDF, image, and presentation support initially refers to this local builder. Phone-only arbitrary document ingestion would be a separate feature with its own processing and quality budget; the Android study app still runs independently once packs are installed.

Keep publisher attribution and content edition visible and avoid implying NCERT/CBSE endorsement. Review model, parser, runtime, and font licenses separately from textbook rights. Public evaluation artifacts must also avoid accidentally publishing restricted source passages.

**17. Make the portfolio demonstrate engineering judgment.** The strongest presentation is a reproducible comparison showing how the new system improves on this prototype.

Publish a concise case study with the original constraints, failure examples, chosen architecture, model/runtime selection data, retrieval ablations, citation checks, device performance, and remaining limitations. Include a coverage matrix and model/data fingerprints so someone can reproduce the result.

A three-minute demo should show: start in airplane mode; ask a question; open the supporting passage and original diagram; switch between excerpt and explanation; request something unsupported and observe a useful abstention; take a short test; revisit a mistake after restarting the app. Show the same core behavior on Windows and Android.

Useful portfolio artifacts are a clear README, architecture diagram, installation guide, versioned content specification, evaluation report, real-device benchmark table, accessibility notes, screenshots, a short demo video, and release artifacts. A small redistributable fixture corpus should make automated checks runnable without private PDFs or multi-gigabyte downloads.

Run a small usability pilot with students and subject reviewers using appropriate consent arrangements. Measure whether they can find evidence, understand why an answer was refused, complete a test, and identify what to revise. Do not claim learning gains without a study designed to measure them.

Track costs explicitly: model download bandwidth, release hosting, physical test devices, signing/store requirements, and reviewer time. Routine local inference should require no paid cloud API. Development-time use of external models is optional and must not become a hidden runtime dependency.

**18. Record decisions that remain provisional.** The product direction and confirmed scope are settled; these implementation choices need evidence:

| Decision | Current planning assumption | How to settle it |
|---|---|---|
| Laptop operating systems | Windows first; portable core | Confirm target users before expanding installers |
| Reference hardware | 8–16 GB Windows laptop; 6–8 GB Android phone | Name exact CPU/SoC, OS, storage, and available RAM in M0 |
| Content edition/year | Explicitly selected current/relevant editions | Inventory actual PDFs and map syllabus without silently mixing versions |
| Language | English-medium v1 | Treat Hindi/English mixed queries as a later evaluated capability unless prioritized |
| Default model | Qwen3.5-2B quantized candidate | Compare against a current mobile-oriented challenger on NCERT tasks |
| Android backend | Native llama.cpp baseline | Adopt LiteRT-LM only if measured benefits justify a second adapter |
| Verification implementation | Deterministic checks plus calibrated evidence policy | Add a small verifier only if it reduces errors within the device budget |
| Distribution rights | Undetermined | Resolve before public textbook-pack publication |
| Delivery date | No fixed deadline | Re-estimate after device spike and corpus QA sample |

The first implementation decision should be made from measured ingestion of representative PDFs, images, and presentations, with inspectable source fidelity and a reviewed interface direction. A small Windows/Android feasibility check accompanies this work. A complete study slice then uses one chapter per subject, exact evidence, and one small model before expanding to the full corpus.
