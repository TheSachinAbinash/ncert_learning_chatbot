**Sampled local OCR and layout comparison — 20 October 2026.** A local OCR route, table-cell candidate recovery, and an offline Source Studio review workspace are now implemented. These are the next measured ingestion components, not a completed ingestion engine or an approved content pack.

The work stayed inside the previously verified `ingestion-engine` subtree. Three small source PDFs were staged sequentially, and originals were removed after processing. No package, model, language pack, or cloud inference service was added. Drive originals and sharing settings were unchanged.

The review workspace is generated at `output/ingestion/phase2/index.html`. It embeds the diagnostic data so a user can open it directly without a server or data-fetch permission. Its calm, reading-focused visual direction uses a source sidebar, page viewer, extraction-method controls, source-crop highlights, and page-specific review notes. Notes are saved in that browser or exported as JSON; they do not approve evidence or change the PDFs. The templates live in `ingestion/ui/` and can be regenerated from measured experiment records.

**What was processed.** Each main comparison deliberately samples two physical PDF pages, with full source-page counts retained separately:

| Subject | Source | Sampled PDF pages | Source pages | OCR candidates | Sampled run time |
|---|---|---|---:|---:|---:|
| Chemistry | IUPAC document | 2, 4 | 15 | 69 | 5.426 s |
| Physics | Derivations document | 2, 3 | 26 | 4 | 2.940 s |
| Biology | Supplementary material | 7, 9 | 36 | 21 | 3.921 s |

Times are single runs on this development machine, including rendering/cropping and OCR adapter startup. They are not repeated device benchmarks, full-book ingestion times, or Android performance predictions. All 94 candidates completed without an OCR exception; zero were approved for answer indexing.

The local recognizer is `Windows.Media.Ocr`, language `en-US`, on Windows version `10.0.26200.0`. The candidate-rendering route uses pypdfium2 5.14.0 and Pillow 12.3.0; native extraction uses pdfplumber 0.11.9 and pypdf 6.10.0. Windows OCR exposes text and word rectangles but no confidence score in this adapter; no confidence percentage is invented. [Microsoft OCR API](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine), [word rectangles](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrword).

**Chemistry fidelity checks.** Seven small checks were manually transcribed from the source image before the high-resolution comparison: six text labels and one triple-bond notation. Each is tied to a source rectangle and source fingerprint. The check is case-sensitive, collapses whitespace only, and does not substitute similar symbols.

| Method | Exact anchor recovery | Interpretation |
|---|---:|---|
| Native extraction | 0 / 7 | The selected content is inside an image-based table |
| Whole-page OCR | 6 / 7 | All six selected labels recovered; the scientific notation did not |
| Image-region OCR | 6 / 7 | Same small check result; not evidence that every table entry is correct |
| Cell-crop OCR | 5 / 7 | Recovers five labels while retaining candidate row/column association; a clipped outer border leaves one label without a cell candidate, and the bond remains unresolved |

This is a diagnostic set, not a held-out accuracy benchmark or a justification for general percentages. Page/region checks use recognized word positions where the OCR angle permits that mapping. Cell checks use the known crop rectangle, independently of uncertain OCR word positions. The same checks are being used for development, so additional held-out examples are needed before choosing a production extraction route.

The strongest result is that substantial missing prose can be recovered locally while the chemical error remains visible. The table route preserves source geometry and labels its inferred topology. It does not solve merged cells, rotated headings, missing borders, or molecular structures. The prototype never replaces the original with plausible-looking OCR output.

**Physics and Biology observations.** Original renders of the sampled Physics and Biology content were inspected. The Physics pages contain two-column derivations, vector notation, equations, and labeled diagrams. Native text is already substantial; OCR is a comparison candidate, not an automatic replacement. Native and OCR outputs both need reading-order and symbol review.

The Biology content combines selectable prose with figure content. The retained original figure is readable as a source image; OCR does not establish that allele labels, ratios, or diagram relationships are correct. The pipeline preserves image/crop coordinates rather than treating an OCR string as a reconstructed diagram.

An initial Biology selection of PDF pages 1 and 3 landed in a cover and Hindi front matter. The English recognizer's output on the Hindi page was unsuitable. Those records are retained in the separate preliminary `biology/` experiment; the main workspace uses Biology content at PDF pages 7 and 9. This is an explicit lesson for import design: physical PDF page numbers, printed page labels, document role, and OCR language must be reviewed before indexing. Automatic script detection and front-matter classification remain outstanding.

**Storage and source integrity.** A staging helper now reads only registered source IDs from the scoped inventory, streams one original at a time with byte limits, checks size and existing hashes, and retries temporary provider errors. The source hashes are:

- Chemistry: `5b39bf0eecb34604837499016258985d4d327298b598d143e91fda925c216c7d`
- Physics: `655eae5654a59969294b29ddef68a903a53f00e64df4b5853c6108a7b5c6a447`
- Biology: `2b8e0238ea647cac73a34f337d6d37872b2e248759c5accfbaf12368b2b8530f`

Signed file references are not persisted in reports. A transient provider error and an expired file reference were encountered; the helper distinguishes retries from an expired reference requiring connector refresh. No sharing changes were attempted. A product-level authenticated Drive integration and resumable downloads remain future work.

The phase-two report set occupies approximately 2.45 MB, including six content-page previews, two preliminary front-matter previews, measured JSON results, and the review workspace. The earlier baseline report occupies about 1.33 MB. Temporary originals and intermediate crops were removed after these runs. These are retained-output sizes, not peak memory measurements.

**Validation and current limits.** Twenty-nine automated tests pass, using synthetic PDFs/images and mocked OCR. They cover native-source preservation, fingerprints and inventory scope, OCR failure reporting, dimensions and coordinate transforms, nonzero OCR angles, no invented confidence, crop budgets, ruled-grid candidates, source-scoped text checks, sampled-page accounting, output escaping, preview-path traversal, and the workspace's data/element contract. JavaScript syntax checking also passes. The actual Windows OCR adapter was exercised against the three real source PDFs.

Browser Use rejected the local-file URL under its security policy. No workaround or alternate browser route was attempted. The workspace therefore has not passed visual or interactive browser acceptance testing. Static packaging checks cannot establish appearance, keyboard behavior, mobile overflow, or note persistence in the user's browser. A manual browser review is required before accepting this UI direction.

**Next development work.** Add correction overlays and a per-region review state before allowing anything into the answer index. Build a larger, held-out extraction set with separate text, equation, table-topology, figure-label, language, and reading-order checks. Compare a portable modern OCR/layout backend against this measured local baseline when a bounded model/runtime budget is agreed. Add direct images and PowerPoint samples to exercise those adapters; the currently supplied corpus contains PDFs only. Preserve the Android and laptop product target, while treating this Windows recognizer as an experimental adapter rather than the final cross-platform solution.
