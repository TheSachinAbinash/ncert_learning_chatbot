**Initial Drive sample inventory — 20 October 2026, corrected after direct folder verification.** Direct connector access is working. Access was limited to exact-name discovery of `ingestion-engine`, metadata listings inside its three subject subfolders, direct folder reads, parent verification for the Physics files, and readable-text fetches of two verified child files. No source originals were downloaded, changed, copied, or shared.

The authorized root is [ingestion-engine](https://drive.google.com/drive/folders/12mP9bwsY-3LrpjukuZQkLLxsepkj0EaZ). File IDs, verified parents, sizes, and inspection status are recorded in `ingestion/samples/drive_inventory.json`. Connector text previews are not saved as authoritative extracted textbook content.

| Subject | Current files | Combined bytes | Inspection |
|---|---:|---:|---|
| Biology | 2 PDFs | 88,032,604 | Metadata; readable-text preview of the smaller supplementary document |
| Chemistry | 2 PDFs | 92,629,939 | Metadata; readable-text preview of the smaller IUPAC document |
| Physics | 2 PDFs | 7,858,370 | Direct folder listing plus independent parent metadata verification |

Total source size is 188,520,913 bytes, approximately 188.5 MB or 179.8 MiB. This is remote source size, not laptop storage consumed. The local inventory is only a small JSON file.

The initial parent-filtered search incorrectly returned no Physics results. A direct fetch of the authorized Physics folder returned [Physics Practicals.pdf](https://drive.google.com/file/d/1pM7CF_3A8q3bD0QOwb1G8q8-MfW3X5Kj/view) and [Physics Derivations (1) (1) (1).pdf](https://drive.google.com/file/d/1brwLT-eOvyLMK5aslqyolhTDi20j4ZnB/view). Both files' parent IDs were independently verified. Direct reads of Biology and Chemistry confirmed two PDFs each. The discrepancy is between connector operations; its underlying cause is not established. Empty search results must not be treated as proof that a folder is empty. Future inventory implementation must enumerate folder contents and account for pagination rather than rely on search completeness.

**Early extraction signals.** The [IUPAC PDF](https://drive.google.com/file/d/1UBQCiXCgaOeZ8IHl7lefquBjCPUrerJY/view) is a useful first candidate because it is about 1.37 MB and its readable-text preview contains chemistry notation and tabular material. Several numbered pages appear in that preview as footers with little or no accompanying content. Control characters and flattened table text also appear. These are warning signals to investigate against the rendered original; they do not establish whether a particular parser failed or whether those source regions are image-only. Do not fabricate missing structures from nearby names or questions.

The [Biology supplementary PDF](https://drive.google.com/file/d/19KjIS50riDCPdjgjRBifsFb9T0-BIv-Y/view) yields readable paragraphs, page markers, and references to figures in its connector preview. That preview does not establish figure extraction, reading order, or equation fidelity. Treat it as supplementary material with unverified authority rather than labeling it as current official NCERT content.

The current sample set includes Class 11 material and a document named as a 2019 revision. These remain valuable stress-test inputs, but they must not silently become the Class 12 authoritative production corpus. Class, edition, publisher, and source role need confirmation from originals.

**What remains untested.** No original has yet been rendered or evaluated through the project's extraction pipeline. The verified inventory includes two PDFs per subject, six in total, but no standalone images or PPT/PPTX files. Required format coverage therefore remains incomplete; freshly uploaded files can be discovered with another direct folder listing confined to this root.

**Storage policy for the first experiment.** Keep originals in Drive. Prefer connector metadata and readable previews for selection. Native parser evaluation will require source bytes in an authorized processing environment; connector preview text cannot replace this. Use a small, explicitly bounded temporary source cache, process one source at a time, persist only the compact report and approved fixtures, and remove temporary bytes after the run. Begin with the 1.37 MB candidate rather than either 80–90 MB guide. Do not sync the entire folder or retain a local source mirror. A no-local-bytes requirement would require an explicitly chosen remote processing environment, not an assumption that the Drive connector executes our custom parser remotely.

The first native extraction experiment was subsequently completed on the small Chemistry PDF. Its temporary original was removed after processing. Results, storage accounting, visual findings, and the remaining OCR/layout work are recorded in `docs/INGESTION_BASELINE.md`; the historical inventory-stage observations above should be read with that later result.
