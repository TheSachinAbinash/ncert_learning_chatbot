# Documentation index

Start with the current implementation and handoff records. Dated experiment reports preserve earlier results and limitations; their version numbers, test counts, and suggested next steps describe those historical checkpoints.

## Current execution

| Document | Purpose |
|---|---|
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Product scope, architecture, milestones, and current execution order |
| [Review implementation handoff](REVIEW_IMPLEMENTATION_HANDOFF.md) | R1–R6 tasks, regression cases, dependencies, and exit conditions |
| [Implementation progress](REVIEW_IMPLEMENTATION_PROGRESS.md) | Completed R1–R3 backend work, measured evidence, and remaining work |
| [Review contract version 2](REVIEW_CONTRACT_V2.md) | Source visibility, hidden-slide decisions, and legacy rebuild rules |
| [UI acceptance handoff](UI_ACCEPTANCE_HANDOFF.md) | Separate UI work, required flows, and deferred acceptance checks |
| [Shared contracts](../contracts/README.md) | Cross-language fixtures, lookup responses, and CI scope |

## Tool guides

| Document | Purpose |
|---|---|
| [Ingestion CLI](../ingestion/README.md) | Import, inspect, retry, export, and benchmark commands |
| [Durable jobs](INGESTION_JOBS.md) | Source fingerprints, checkpoints, pause/cancel, and recovery |
| [Review and source packs](INGESTION_REVIEW_PACKS.md) | Common review workflow and pack construction; use version-2 rules above |
| [Staged vision jobs](INGESTION_VISION_JOBS.md) | Optional local model extraction and per-region recovery |
| [Source-resolution regions](INGESTION_REGION_INPUTS.md) | R2 geometry, resource limits, recovery, and old/new Qwen/Gemma results |
| [Canonical content](CANONICAL_CONTENT.md) | R3 block/review contracts, tables/equations/figures, identities, and CLI workflow |
| [Source library](SOURCE_LIBRARY.md) | Offline compilation, scoped lookup, and exact citations |

## Earlier audits and experiments

- [Original project review](PROJECT_REVIEW.md)
- [Authorized sample audit](INGESTION_SAMPLE_AUDIT.md)
- [Native ingestion baseline](INGESTION_BASELINE.md)
- [Windows OCR comparison](INGESTION_OCR_COMPARISON.md)
- [Correction workflow](INGESTION_CORRECTION_WORKFLOW.md)
- [Table and figure structures](INGESTION_STRUCTURES.md)
- [Local Qwen/Gemma comparison](INGESTION_VISION_COMPARISON.md)

Private originals, generated workspaces, databases, model weights, and temporary processing files remain outside Git. Historical local artifacts referenced by these reports are not included in a clone. Use the original synthetic demos and tests in the repository to reproduce the public development workflows.

- [Bounded full-document ingestion and recovery (R4)](BOUNDED_DOCUMENTS.md)

- [Frozen chapter fidelity and coverage diagnostics (R5 preparation)](CHAPTER_FIDELITY.md)

- [Three complete chapter slices and owner review queue (R5b)](CHAPTER_SLICE_REVIEW.md)
