**Offline source-library reference backend — 22 October 2026.** A reviewed source pack can now be compiled into a small SQLite library and queried without the ingestion packages, a model, a web server, or network access. It supports book/chapter navigation data, edition/class/subject filters, word lookup, exact literal notation lookup, source-unit/span reading, original previews/selected visuals, and source-bound citations. This is the backend foundation for a future student reader, not a packaged Windows/Android application or an approved-answer system.

**R3 update, 23 October:** [canonical content](CANONICAL_CONTENT.md) adds a separate version-1 reviewed wrapper, SQLite library version 3, and lookup version 3 with exact table components, original source regions, block relationships, and stable bookmarks. Version-2 libraries remain readable. Use the canonical guide for new reader/editor integration; raw table candidates are not reviewed canonical tables. The historical description below remains the version-2 transcription path.

**R1 update, 23 October:** current review/source packs and compiled libraries use version 2 with explicit source visibility; legacy artifacts require the rebuild/scope-review rules in [the migration guide](REVIEW_CONTRACT_V2.md). Lookup responses are explicitly version 2: `excerpts` contains separately cited contiguous ranges, up to 800 code points each and 2400 total per result, with at most twelve ranges. `quote`/`citation` remain aliases of the primary range for existing callers. New clients display all excerpts, and diagnostics resolve them all. Source visibility/hidden inclusion is retained in source and citation metadata. Later historical counts, timings, and the old demo path in this document describe the preceding checkpoint; the fresh version-2 demonstration and 137 Python/36 Node results are recorded in `REVIEW_IMPLEMENTATION_PROGRESS.md`.

The builder is `ingestion/library_builder.py`; runtime code is in `study/`. Runtime imports only Python's standard library. Building reuses full source-pack validation and therefore requires the existing ingestion environment. The student/native implementation will need the same contracts and device tests; Python running here is not proof of mobile packaging.

**Catalog boundary.** A schema-1 `study_source_catalog` names the exact `pack_content_id` and contains books, chapters, and unit mappings. Each book explicitly provides `id`, `source_id`, `document_id`, `title`, `subject`, `class_level`, `edition`, `language`, `publisher`, and `source_role`. Subjects are Physics, Chemistry, Biology, or Other; roles are textbook, supplementary, or original_demo. Unknown class and edition are null, never inferred from file names. Unknown publisher/language should be labeled explicitly in their text fields. These are declared catalog metadata, not publisher authentication or a syllabus certification.

Each chapter provides `book_id`, book-local `id`, title, and order. Each included source unit maps exactly once to a book and chapter, with an optional explicit printed-page label. Printed labels stay separate from physical PDF page/slide/image numbers. Unit/source fingerprints must match the book. Stale pack IDs, cross-source mappings, duplicate/absent units, unknown chapters, unused books, and multiple extraction variants for one physical source unit are rejected. Choose the reviewed extraction variant deliberately before compilation.

Only reviewed source packs are accepted. Drafts and stale/unresolved source reviews fail before publication. Source authority remains unverified; `eligible_for_answer_index` stays false and `answer_policy` remains `not_approved_for_answers`. No current catalog declaration can promote material into an authoritative NCERT answer corpus.

```powershell
python -m ingestion.library_builder path/to/reviewed.ncertpack.json --catalog path/to/catalog.json --out output/ingestion/library-new.sqlite3
python -m study --library output/ingestion/library-new.sqlite3 contents
python -m study --library output/ingestion/library-new.sqlite3 search "electric current" --book-id BOOK_ID --chapter-id CHAPTER_ID
python -m study --library output/ingestion/library-new.sqlite3 search "C≡N" --mode literal --book-id BOOK_ID
python -m study --library output/ingestion/library-new.sqlite3 unit UNIT_KEY
python -m study --library output/ingestion/library-new.sqlite3 span SPAN_ID
python -m study --library output/ingestion/library-new.sqlite3 resolve path/to/citation.json
```

Use a new output filename. The builder constructs a temporary SQLite file beside the destination, validates it, and publishes without overwriting existing files (Windows rename; POSIX hard link). It never edits the source pack or original documents. The schema stores catalog/pack descriptors, units, reviewed text spans, source preview bytes with checksums, and a separate FTS5 index. Libraries have a 32 MiB development cap; input packs retain their 8 MiB cap. Upgrades, transactional multi-pack installation/removal, authenticated distribution, and writable learner progress are not implemented.

**Lookup semantics.** Word mode uses FTS5, ANDs up to twelve quoted terms, and ranks with BM25. It folds case for retrieval while preserving source text in the result. Diacritics are retained. Punctuation-bearing queries must use literal mode: FTS tokenization can discard a chemical bond or mathematical operator. Literal mode uses a case-sensitive Unicode substring without rewriting notation, so `C=C` does not match `C≡C`, and `nacl` does not match `NaCl`. This conservative mode is for exact source lookup, not formula equivalence or mathematical reasoning. [SQLite FTS5 documentation](https://www.sqlite.org/fts5.html).

Queries are bounded to 200 characters and at most twenty results. A chapter filter requires a book ID. Book, chapter, subject, class, and edition selection never silently falls back to another scope. Outcomes are `source_matches`, `no_matches`, or `scope_not_installed`. No matches means only that this lookup found no span in the selected reviewed subset; it never proves the full textbook lacks a fact. This is lexical retrieval, not semantic question answering.

Each result quotes at most 800 code points copied from a stored reviewed transcription, with no generator or paraphrasing. A citation binds library identity, pack content ID, span ID, span checksum, and exact start/end offsets. Resolution checks those bindings and slices the same text. Source metadata includes original document fingerprint, book/edition/chapter, physical unit number, and optional printed label. Full spans retain raw and corrected text. Offset units are Unicode code points, not JavaScript UTF-16 offsets; clients should pass citations unchanged or use code-point-aware slicing.

The runtime opens SQLite in read-only/query-only mode, checks application/schema identifiers and database integrity, validates metadata identity, and checks span/unit/preview hashes before returning source records or pixels. Asset paths are known relative JPEG identifiers and cannot navigate the filesystem. Original figures retain their unclassified/reviewed selection metadata rather than gaining scientific approval. Figure-only units remain readable even when all their text is explicitly excluded from search. Raw table candidates remain labeled unapproved.

The library is an unsigned derived artifact. Its hashes detect inconsistent changes; they are not trusted authorship, a proof of source truth, or protection against an attacker rewriting all content and checksums. The FTS index is a rebuildable local search aid, not an independent authority. There is no answer generator or automatic scientific verifier in this layer.

**Reproducible demonstration.** Run with a new folder:

```powershell
python -m ingestion.demo_library output/ingestion/lookup-demo-new
python -m study --library output/ingestion/lookup-demo-new/library.sqlite3 search "voltage difference" --book-id original-demo --chapter-id electricity
python -m study --library output/ingestion/lookup-demo-new/library.sqlite3 resolve output/ingestion/lookup-demo-new/example-citation.json
python -m study.diagnostics --library output/ingestion/lookup-demo-new/library.sqlite3 --query "voltage difference" --out output/ingestion/lookup-environment-new.json
```

The demo authors a tiny original two-page PDF and reproduces its known transcription programmatically. Its review records explicitly identify an automated fixture author; they are not human review, curriculum coverage, or approval of the owner's material. Class is deliberately unknown and the source role is original_demo. The source pack, catalog, library, example citation, and verification JSON stay under ignored output. No Drive access or model is required.

The recorded final demo is `output/ingestion/phase7/source-lookup-final/`: its library is 126,976 bytes and its complete reproducible folder is 418,777 bytes. A twenty-sample search-plus-citation diagnostic measured 3.6852 ms median and 4.4397 ms p95 on this host. Opening/integrity checks measured 4.9801 ms. This is a two-page sample under the current filesystem cache, not a full-corpus or physical-phone latency benchmark. `environment.json` records the measurement and limits.

Environment preflight found Windows AMD64, Python 3.12.14, SQLite 3.53.1 with FTS5, and Node/CMake/Ollama on PATH. Rust, Cargo, Java, and ADB were not detected on PATH; Android SDK/NDK/JAVA_HOME directories were not declared. The check does not prove those tools are absent elsewhere, install anything, access a phone, or establish Android performance. The separate local vision experiment establishes laptop execution only. Before promising device readiness, set up and measure the native Windows/Android slice with a pinned runtime and actual phone.

All 112 Python tests and 21 Node tests pass at this checkpoint. New checks exercise exact Unicode/bond preservation, edition isolation, explicit missing-scope states, citation tampering/offsets, malformed catalogs, draft rejection, safe previews, figure-only units, read-only persistence, existing-file preservation, and an import proving runtime lookup loads no ingestion/ML packages.

Next, connect these APIs to the accepted reader/Study design, establish reviewed Class 12 PCB catalogs and source authority, evaluate real query recall against source-grounded labels, and port/test the shared contract in the native device core. Dense/hybrid retrieval, generated explanations, question banks, marking, revision scheduling, and the final app remain outstanding.
