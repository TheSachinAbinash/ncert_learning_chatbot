# Bounded original-document ingestion (R4)

Use `python -m ingestion.documents` for new full-document work. The historical `ingestion.jobs` store and direct adapter/region scripts remain available for reproducing earlier experiments, with their existing limits. They do **not** acquire process isolation just because this runner exists. The new controller never parses source documents itself. It stages verified originals, supervises discovery/extraction/crop workers, and publishes bounded review batches. No educational authority or answer eligibility is granted.

## Commands and storage

Use the existing Windows Python environment with the pinned ingestion dependencies. Set both the database and staging root to E:. There is no default source cache on C:. `--stage-root` or `NCERT_STAGING_ROOT` is required; the root and database are pinned to one another. Do not point a historical jobs database at this CLI. Example PowerShell commands (replace the original path and returned job ID):

```powershell
$env:NCERT_STAGING_ROOT = 'E:/NCERTLearningCompanion/ingestion/staging'
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 create E:/incoming/original.pdf --units 2 81 84
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 run JOB_ID --max-units 16
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 status JOB_ID
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 coverage JOB_ID
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 workspace JOB_ID --units 81 84 --out E:/reviews/batch-81-84
```

Omit `--units` at creation to select the full original. Each run processes at most 80 pending physical pages/slides (default 16); repeat runs to finish. The job retains its original source ID, SHA-256 document ID, source page count, selection and extraction signature. Exports retain original numbering. Separate chapter selections have different job IDs but the R3 logical block namespace remains source/document/physical-page/anchor; old citations stay pinned to their original checkpoints and packs.

`workspace` uses the existing source-review controls and exports a full-document `coverage.json` alongside the selected batch. Its resume commands use the document runner and correct staging root. `export JOB_ID OUT --units ...` produces a smaller raw snapshot folder for scripted consumers. Both publish a new folder only after all files are written. Review batches remain at most 80 pages and 8 MiB, with the existing source-pack asset/portable limits applying afterward. Choose smaller batches when needed; raising the full-document ceiling does not make giant browser packs safe.

A validated reviewed source/canonical pack can overlay source-review status:

```powershell
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 coverage JOB_ID --reviewed-pack E:/reviews/chapter-a.json E:/reviews/chapter-b.json
```

Up to 50 packs may contribute nonconflicting decisions. Checkpoint/source/signature identity must match. Drafts cannot create reviewed coverage. Every physical page records selected/unselected, processing state, checkpoint hash, source-review status, review reason and originating pack. Explicitly excluded failed pages remain extraction failures with a separate source exclusion decision. `extraction_complete` means the selected set succeeded; `full_document_extraction_complete` additionally requires every page selected. Source review is separate from canonical structure review, independent fidelity, publisher authority and answer approval.

## Managed staging and recovery

Random-access parsers need local bytes. This runner accepts an already available original path; it does not implement a new Drive downloader or read PDFs directly from a remote stream. Any authorized connector transfer must land on E:. `--drive-source-id` verifies the existing `ingestion-engine` inventory, source size and pinned hash before parsing or copying. It never broadens Drive scope or writes to Drive.

The original is copied once to a source-hash filename, checked after streaming, flushed, and atomically renamed from `.partial`. Batches reuse that cache after hash verification; the original path can become unavailable without losing progress. Registered Drive sources keep their authorized source ID/URL/name. Local source records retain their original path and unverified authority. Repeating `create` with matching bytes/selection/runtime returns the same job and can restage released bytes without replacing checkpoints. A changed source/runtime requires a fresh job, never a forged old fingerprint. OCR and converter temporary files use the worker directory on the chosen staging volume.

`release-source JOB_ID` releases that job's cache reference; bytes remain while another job still references them. Audit/checkpoints remain. `cleanup` removes owned orphan source-cache files and abandoned partial/worker folders under the root lock, preserving referenced sources and unrelated filenames. It does not delete the audit database. A failed discovery may leave an unreferenced verified source; `cleanup` removes it explicitly. One controller lock per root permits one worker and prevents cleanup racing active work. The OS releases this lock after a controller crash. Windows Job Objects terminate owned worker descendants when the controller closes/dies; Linux workers additionally request a parent-death signal. Other POSIX controller-death/descendant behavior is not certified by the Windows evidence.

## Resource envelope and enforcement

| Resource | Development ceiling / behavior |
|---|---|
| Original bytes | 64 MiB, streamed size/hash checks before parsers |
| Physical PDF pages / PPTX slides | 800; longer originals fail with an explicit bound |
| Processing batch | 1–80 units, default 16; one worker at a time |
| Worker wall time | Default 60 s including startup, configurable up to 900 s; parent polls and terminates the worker tree |
| Worker memory | Default 1536 MiB, configurable 256–4096 MiB; Windows process + job committed-memory limits; POSIX per-process address-space limit |
| Worker response | 8 MiB; unit/stage JSON 2 MiB; unit result plus assets 4 MiB |
| Worker temporary files | 160 MiB controller polling budget; 50 ms file-size samples, **not** an OS disk quota |
| Unique retained audit blobs | 256 MiB **per store**; asset and long-string content addressed |
| SQLite file | 1 GiB page ceiling; rollback journal needs additional headroom |
| Staging admission | Conservative `2 × source + 160 MiB worker + 2 × 256 MiB audit/journal + 64 MiB reserve`; estimate recorded in creation event |
| Run admission | Recheck at least 160 MiB worker headroom + 64 MiB reserve before each unit |

The source-byte/page caps are not decompression limits. PDFium/pdfplumber/pypdf parsing and rendering occur only in the supervised worker on this path. Existing image pixel/region geometry/PNG limits and PPTX ZIP expansion/entry/XML/compression-ratio checks remain enforced; the ZIP budget can reject a deck below 800 slides. On Windows the new PPTX crop path requires a staging root of at most 50 characters as conservative converter profile/cache headroom. Native slide extraction remains available from longer roots. The same authored conversion failed from a long root and passed from `E:/NCERTLearningCompanion/r4-render-check/stage` with unchanged worker limits; this is a measured configuration restriction, not a universal Windows path-limit claim. Source-region preparation still follows the R2 crop-before-resize/direct-PDF-region recipe. Hard deadline enforcement has polling/OS scheduling and controller-I/O latency; it is not a real-time guarantee. Windows startup is gated until Job Object assignment succeeds; failure to enforce the job fails closed. Killing a worker cannot forcibly unload or cap a separately running Ollama server/GPU allocation. Cancellation closes its request; server-side teardown is a separate inference-runtime concern.

Windows measurements report Job Object peak **committed memory**, including descendants, rather than pretending this is resident RAM. POSIX metrics report `ru_maxrss` for the worker only; they are not directly comparable to Windows committed bytes. POSIX limits apply per descendant process, not a group-wide cgroup cap. The controller, page cache, external model server/GPU and other applications are outside these worker limits. Temporary-byte sampling can miss short peaks. These are provisional development values; representative scans/textbooks/decks and native-device measurements must establish production budgets.

Implementation references: [Microsoft's extended Job Object memory fields](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information), [Job Object limit flags](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information), and [Python resource limits](https://docs.python.org/3/library/resource.html).

## Checkpoints, audit and portable content

Unit result, asset references and completion hash commit in one SQLite transaction with `synchronous=FULL`. A failed write rolls back the entire unit. Prior successful unit hashes remain readable after timeout, crash, cancellation and simulated disk-full. Interrupted claims reset to pending on restart; failed units retry only with `run --retry-failed`. Pause/cancel may stop an active worker; its incomplete unit remains pending. Resume explicitly after cancellation or a user-requested pause. A hard timeout/crash is a recorded failure, not success with empty text.

The new store is SQLite application ID `0x4E434434`, user version 1. Historical job stores remain independent, with no migration or rewriting of previous extraction/review history. Typed internal JSON references and assets use SHA-256 blobs. Repeated long native text/raw-response strings and shared assets occupy one blob even when referenced by native stages, vision attempts/candidates and final results. Every read verifies hashes; stages remain immutable. New portable review snapshots omit repeated `stage_audit` payloads; complete raw diagnostic stages remain accessible in the builder store (`read_stage`/`list_stages`). Candidates still retain the raw response required by the existing source-review contract. The compiled student library remains the compact distribution artifact; neither its read path nor its model-free contracts acquire a builder dependency.

## Original figure/equation crops

Use the supervised path for new work:

```powershell
python -m ingestion.documents --db E:/NCERTLearningCompanion/ingestion/audit.sqlite3 regions JOB_ID --content E:/reviews/content.json --out E:/reviews/original-crops
```

The new folder contains `content.json` and `assets.json` published together. Up to 16 explicit figure/equation regions are rendered individually in bounded workers, using the original physical page numbers. Immutable crops cache by job/page/rectangle and share asset blobs. R3 block IDs survive, while changed assets/transforms update block revisions and invalidate prior structure reviews. Original PDF/image geometry and PPTX conversion provenance remain intact. The PPTX path reuses the existing macro/external-resource checks, hidden-slide alignment and original converted-PDF region rendering within the supervisor; it does not upscale a review preview. LibreOffice remains an optional installed dependency and has no PowerPoint-equivalence guarantee. Existing region assets from other jobs must be retained/merged explicitly before building a wrapper; this command emits the assets it renders.

## Exit evidence and remaining gates

Tests use harmless authored documents, simulated storage failures, a deliberate short stall/crash and a fake loopback vision-protocol server. No model weights or Drive originals are needed. The full suite records an 81-page original processed in multiple batches, all page outcomes, unchanged checkpoints after retry, per-worker memory/time/temporary-byte measurements, retained database/blob/source bytes, and source-release cleanup. A separate 84-page control selects pages 2/81/84 and projects pages 81/84 into the unchanged review/canonical contracts. Recovery tests cover partial staging, active cancel, interrupted controller, corrupt cache/blobs, atomic export, transaction rollback, reference-aware release and no repeated fake inference after a final write failure.

Current Windows evidence is recorded under `E:/NCERTLearningCompanion/ingestion-evidence/phase12-r4/` (ignored local artifacts, outside Git). The progress record supplies the verified counts and measurements. `checkpoint/` pins the full-suite evidence to implementation commit `3c9a872`; the following local checkpoint adds the short-path guard and its regression check; `final/` records the complete passing rerun after that change. A supervised original PPTX table crop was also produced at `E:/NCERTLearningCompanion/r4-render-check/table.png` (2399×501). Short native-text fixtures do not prove scanned-book speed, real-format fidelity, held-out accuracy, full-corpus review effort, peak resident RAM, Android feasibility or UI visual quality. R5 needs complete confirmed Class 12 chapters and independently checked references. R6 still needs the exact physical Android device and native toolchain setup; PATH/environment probes are preparation evidence only.
