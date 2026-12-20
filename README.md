# NCERT Learning Companion

An **offline-first curriculum ingestion, human-review studio, and exact-citation lookup pipeline** designed for Class 12 Physics, Chemistry, and Biology.

Naive RAG breaks down on dense science textbooks—equations, multi-column layouts, tables, and diagrams get silently mangled during extraction. This project separates **durable source ingestion**, **human-in-the-loop verification**, and **offline cited lookup** so every returned excerpt traces back to an exact page, region, and revision-tracked source unit.

---

## Architecture

```mermaid
flowchart LR
  Input["PDF / PNG / JPEG / PPTX"] --> Jobs["Resumable Checkpointed Ingestion\n(SQLite · Pause / Cancel / Retry)"]
  Jobs --> Vision["Optional Local VLM Extraction\n(Qwen / Gemma · Per-Region Recovery)"]
  Jobs --> Studio["Source Studio\n(Side-by-Side Review & Revision History)"]
  Vision --> Studio
  Studio --> Pack["Portable Source Pack\n(.ncertpack.json)"]
  Pack --> Lib["Offline SQLite Library\n(Exact-Citation Lookup CLI)"]
```

---

## Key Engineering Highlights

- **Resumable Checkpointed Ingestion (`ingestion/jobs.py`)**: Per-page/slide SQLite checkpoints for PDF, image, and PPTX inputs with SHA-256 source fingerprinting, pause/cancel/resume, and interruption recovery.
- **Source Studio Review Workspace**: Self-contained offline browser workspace featuring original-page previews, crop overlays, structured table/figure region annotations, and cryptographic source-bound revision history.
- **Local VLM Transcription Benchmarks (`Qwen` & `Gemma`)**: Staged vision ingestion and benchmark harness comparing local `qwen3.5` and `gemma4` models against native PDF parsing and Windows OCR on handwritten and notation-heavy regions.
- **Exact-Citation Offline Lookup (`study/`)**: Zero-dependency Python standard library CLI querying compiled SQLite libraries with literal scientific symbol search (`C≡N`, formulas), table component lookup, and exact source citations.
- **Cross-Language Contracts & CI (`contracts/`)**: Versioned JSON schemas and conformance fixtures tested across Python `unittest` and Node `node --test` via GitHub Actions.

---

## Quick Start (Zero Network / Synthetic Demo)

Requires **Python 3.12** (and **Node.js** for contract/UI unit tests). All commands below run offline using small built-in synthetic inputs—no textbook PDFs, Drive access, or model downloads required.

### 1. Run Test Suites

```powershell
python -m pip install -r ingestion/requirements-test.txt
python -m unittest discover -s ingestion/tests -v
node --test ingestion/tests/review-store.test.cjs ingestion/tests/structure-view.test.cjs ingestion/tests/jobs-view.test.cjs ingestion/tests/unit-policy.test.cjs ingestion/tests/contracts.test.cjs
```

### 2. Run the Resumable Ingestion Demo

```powershell
python -m ingestion.demo_jobs prepare output/ingestion/demo-run
python -m ingestion.demo_jobs run output/ingestion/demo-run
```

Open the generated `output/ingestion/demo-run/workspace/index.html` in a browser to inspect the offline Source Studio review workspace. *(Pass `--image-ocr windows` to `prepare` on Windows to exercise local OCR, or `--render-slides` to `run` if LibreOffice is installed.)*

### 3. Run Offline Exact-Citation Lookup

```powershell
python -m ingestion.demo_library output/ingestion/lookup-demo
python -m study --library output/ingestion/lookup-demo/library.sqlite3 contents
python -m study --library output/ingestion/lookup-demo/library.sqlite3 search "voltage difference" --book-id original-demo --chapter-id electricity
python -m study --library output/ingestion/lookup-demo/library.sqlite3 resolve output/ingestion/lookup-demo/example-citation.json
```

---

## Repository Layout

| Path | Contents |
| :--- | :--- |
| `ingestion/` | Checkpointed PDF/image/PPTX ingestion, Source Studio generator, local VLM benchmarks & tests |
| `study/` | Pure-stdlib offline SQLite source library & exact-citation resolver CLI |
| `contracts/` | Versioned source/lookup schemas and cross-language conformance fixtures |
| `docs/` | Technical guides, architecture specs & local Qwen/Gemma evaluation reports |
| `.github/workflows/` | Automated Python & Node contract checks |
| `frontend/`, `server.py`, `agent_new.py` | Earlier Flask/React/RAG prototype retained for reference |

---

## Documentation

| Guide | Topic |
| :--- | :--- |
| [Documentation Index](docs/README.md) | Full architecture & handoff documentation map |
| [Ingestion CLI Guide](ingestion/README.md) | Import, retry, review workspace, pack & library CLI commands |
| [Durable Jobs](docs/INGESTION_JOBS.md) | Checkpoints, source SHA-256 identity & recovery semantics |
| [Local Qwen / Gemma Comparison](docs/INGESTION_VISION_COMPARISON.md) | Measured VLM vs. OCR transcription results |
| [Staged Vision Jobs](docs/INGESTION_VISION_JOBS.md) | Per-region local VLM extraction & offline recovery |
| [Source Library](docs/SOURCE_LIBRARY.md) | SQLite compilation, literal symbol search & exact citations |
| [Shared Contracts](contracts/README.md) | Cross-language fixtures & conformance rules |
