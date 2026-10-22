**Local vision extraction comparison — 22 October 2026.** Qwen3.5-2B and Gemma 4 E2B were actually run on this laptop against the same six image crops as the existing Windows OCR adapter. Both recovered substantially more handwriting/table content on this small development sample. Both also made scientific-notation or interpretation errors. The evidence supports testing a vision-assisted fallback, not approving model output automatically or replacing every deterministic parser.

The owner authorized local model execution and requested E: storage. Model weights are in `E:/NCERTLearningCompanion/model-lab/models`, and a portable Ollama 0.40.8 runtime is alongside them. The installed Ollama 0.20.5 rejected both packages before downloading weights; it was left unchanged. The official portable ZIP was verified against SHA-256 `04d1d43ac62c2deb0393307bb49fed7caf6b192de41bdd497aaa9488089d5552`, extracted on E:, and removed. Server configuration was process-specific, local-only on port 11435, with cloud disabled and one loaded model at a time. Images were sent only to that local server. [Official runtime release](https://github.com/ollama/ollama/releases/tag/v0.40.8), [Ollama configuration](https://docs.ollama.com/faq).

**Source and baseline discovery.** Direct listings of the authorized root and its three subject folders still returned six PDFs, with no standalone images/PPTX. The newly tested Physics Practicals PDF is 5,357,413 bytes and eight pages, with scanned handwritten content in the sampled pages. Selectable text was absent on the five inspected physical pages (1–4 and 8); only pages 2 and 4 received detailed job extraction/OCR. The other pages were not evaluated for fidelity. No wider Drive search or external-folder access occurred. Its temporary original was removed; originals remain in Drive. Its fingerprint and scope refresh are recorded in the inventory.

Native processing of the two sampled pages in a fresh store took 0.447 seconds and recovered no text. Windows OCR retry processing took 3.5605 seconds, producing 11 characters on one page and none on the other; none of six manually specified source anchors matched. The earlier sandbox OCR failure and explicit retry remain in job histories. Reused native checkpoints are separately identified, not presented as a cold processing speed. This finding led to explicit `ocr_returned_no_text` and `sparse_ocr_text_requires_review` flags for subsequent image/PDF extraction. A completed OCR API call can still leave a source untranscribed; a legitimate blank page may also produce the empty flag and needs contextual review.

**Comparison protocol.** `ingestion/vision_benchmark.py` runs checksummed local PNG cases through Windows OCR or the loopback Ollama API. All engines received identical crop pixels. The four private cases came from retained 1100-pixel source previews: a handwritten procedure, an observations table, a short formula, and ray-diagram labels. Two original synthetic controls test printed notation and a blank image. Small crops and preview resolution are important limitations, particularly for the handwritten formula. This is not a test of full-page layout, full-resolution handwriting, or the latest specialist OCR systems.

References were transcribed from source images/known original render text, not provided to either model. The challenge is explicitly development_diagnostic, not held out. Source handwriting, especially the formula's radius/length glyphs and header spelling, still needs independent reviewer confirmation. The challenge was not rewritten to improve model scores after output inspection. Formula CER therefore remains a diagnostic against that provisional reference, not a reliable semantic correctness percentage.

Models received the same strict transcription-only prompt, JSON schema, temperature 0, seed 42, 4096-token context, 1024-token output limit, and disabled thinking. The prompt forbids solving, correcting, inventing labels, or interpreting diagrams and asks for an explicit uncertainty list. Raw outputs, finish status, model metadata/digests, timings, and server-reported allocation are saved per case. Truncated/malformed output fails rather than becoming an extraction success. All records remain unapproved for answers and are not automatically inserted into jobs, packs, or search.

| Candidate | Recorded variant | Registry package bytes | Model digest prefix |
|---|---|---:|---|
| Qwen | `qwen3.5:2b-q8_0`; runtime reports 1.9B, Q8_0 | 2,683,396,812 | `0689d44085e0` |
| Gemma | `gemma4:e2b-it-qat`; runtime reports 4.6B, Q4_0 | 4,336,358,185 | `07ea59a47401` |

These differ in architecture, total size, quantization, vision processing, and default image-token behavior. They are practical deployment candidates, not a parameter/precision-matched experiment. E2B is an effective-size name, not a promise of a two-billion-parameter download. Both have documented image support; their model cards establish suitability to test rather than performance on this corpus. [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-2B), [Gemma model card](https://ai.google.dev/gemma/docs/core/model_card_4), [Qwen package](https://ollama.com/library/qwen3.5:2b-q8_0), [Gemma package](https://ollama.com/library/gemma4:e2b-it-qat).

| Case | Windows OCR | Qwen | Gemma |
|---|---|---|---|
| Handwritten procedure | No text | 2.44% CER, 15% WER against the manual reference | 1.63% CER, 10% WER |
| Handwritten table | No text; no table-structure implementation in this route | 15/18 exact cells; all 15 body/numeric cells in correct positions | 17/18 exact cells; all 15 body/numeric cells in correct positions |
| Printed notation control | 72% CER; lost/misread multiple symbols | Exact after whitespace collapse, including chemical bond/subscript/Greek characters | 4% CER; emitted `H2O` instead of `H₂O` |
| Formula | No text | Emitted the reference's length glyph as `2`; also disagreed on the radius glyph | Emitted LaTeX despite Unicode instruction; used rho where the reference has pi, with other glyph disagreements |
| Diagram labels | No text | Recovered the heading and `L1`, flattening the subscript | Missed the lens label and added an unsupported “laser cavity” description in the uncertainty field |
| Blank control | Empty | Empty | Empty |

CER/WER collapse whitespace only and preserve case/notation; table matching is by exact row/column position. Both models changed at least one handwritten table header, so neither achieved an exact table. Qwen put the table in `tables` with an empty `text` field; its raw text-field CER is consequently 100% on that case. This is a representation difference, not evidence of lost numeric cells. Do not average those text-field metrics into an overall ranking. Gemma's extra diagram interpretation was outside its transcription text but is still unsupported output and must never become source knowledge. Empty uncertainty lists also did not establish correctness.

| Request wall time, seconds | Windows OCR | Qwen | Gemma |
|---|---:|---:|---:|
| First procedure request, including startup | 1.0872 | 136.4656 | 91.3588 |
| Table, model already loaded | 0.6817 | 10.3833 | 6.1842 |
| Formula | 0.7418 | 17.8159 | 2.5032 |
| Diagram labels | 0.7576 | 5.4956 | 2.4376 |
| Printed notation | 0.6732 | 5.1374 | 2.4456 |
| Blank | 0.6723 | 3.1598 | 1.9908 |

The model-reported first-load portions were 78.2097 seconds for Qwen and 47.8506 for Gemma; first-request totals also include prompt/image processing and output. Subsequent crops differ in output length and image content. These are single sequential runs on a working development laptop, not isolated repeated performance measurements, general model speed rankings, or full-page throughput. No model loading occurred simultaneously.

The host has about 16 GB RAM and an NVIDIA GTX 1650 Ti Max-Q with 4096 MiB VRAM. Ollama reported roughly 2.96 GB model allocation/1.86 GB VRAM for Qwen and 3.95 GB/1.47 GB for Gemma during requests. These are server-reported allocations with CPU/GPU offload, not measured process peak RAM, total GPU occupancy, Android memory use, or model-file size. Android inference was not tested.

At the recorded run, model cache files totalled 7,019,793,247 bytes on E: and the portable runtime totalled 2,220,287,225 bytes there. The compressed runtime archive was removed. The local phase-seven experiment artifacts totalled approximately 2.51 MB on C:, including review crops/reports and the source-lookup demos, without retaining the private PDF original. Weights stay on E: for reuse; the benchmark server is stopped after the run to release its resources. No global Ollama setting or installed application was changed.

**Implementation decision.** Preserve native PDF/PPTX text and deterministic source image/crop extraction where they work. For scanned/handwritten regions, add an explicit vision-transcription candidate behind source hashes, raw-output preservation, uncertainty/error flags, and the existing review gate. Keep original figures as pixels; use a model to propose labels/captions/structure separately, never to silently redraw or repair textbook science. Cross-engine disagreements on bonds, subscripts, signs, Greek letters, cell relationships, and source coverage should trigger review rather than a majority-vote approval.

Gemma is a promising prose/table candidate from this run; Qwen did better on the printed notation/diagram-label controls. Neither is selected as a production default. Next compare larger full-resolution crops, held-out independently labeled cases, a specialist OCR baseline, and runtime/precision settings. Measure manual correction effort and missing/invented content alongside latency and storage. Only then choose a router and device budget. Heavy ingestion on the laptop can produce small reviewed packs for Android; these results do not justify requiring a vision model on every student's phone.

Private local artifacts are `output/ingestion/phase7/vision-inputs/challenge.json`, `vision-windows/`, `vision-qwen/`, `vision-gemma/`, and `vision-comparison.json`. They remain ignored by Git. To rerun against an explicitly started local model server/cache:

For the retained portable setup, start a dedicated hidden server from a PowerShell session with these process-scoped settings. Do not replace a server already using port 11435:

```powershell
$env:OLLAMA_MODELS = 'E:/NCERTLearningCompanion/model-lab/models'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:TEMP = 'E:/NCERTLearningCompanion/model-lab/tmp'
$env:TMP = $env:TEMP
$modelServer = Start-Process 'E:/NCERTLearningCompanion/model-lab/runtime-0.40.8/ollama.exe' -ArgumentList 'serve' -WindowStyle Hidden -PassThru
```

Run the harness from the project root, then stop only the server/owned runner created for that experiment after requests finish. The two model tags above are already cached on E:.

```powershell
python -m ingestion.vision_benchmark path/to/challenge.json --windows --out output/ingestion/windows-new
python -m ingestion.vision_benchmark path/to/challenge.json --model qwen3.5:2b-q8_0 --base http://127.0.0.1:11435 --out output/ingestion/qwen-new
python -m ingestion.vision_benchmark path/to/challenge.json --model gemma4:e2b-it-qat --base http://127.0.0.1:11435 --out output/ingestion/gemma-new
```

The harness does not install or pull a model. It rejects remote/cloud endpoints, disables HTTP proxying and redirects, and validates image bytes before requests. Each output folder must be new; per-case files preserve completed results if execution stops. Model responses remain untrusted data. Review these alongside the [source-library boundary](SOURCE_LIBRARY.md), not as an approved curriculum pack.
