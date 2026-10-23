# Source-resolution region inputs — R2, 23 October 2026

R2 is implemented. Vision jobs now crop oriented original image pixels before resizing, and render PDF regions directly at up to 6× scale (432 DPI for ordinary PDF points). Review thumbnails remain at most 1100 pixels and are never the source for these model inputs. Native text, review requirements, and answer authority are unchanged. The old whole-page-first helpers remain only for controlled comparison.

## Geometry and provenance

`ingestion/region_inputs.py` owns the `source-region-v2` preparation recipe. Image inputs retain original/oriented sizes, EXIF orientation, white alpha-compositing policy, and an affine mapping back to original pixels. PDF inputs retain MediaBox, CropBox, their effective intersection, page rotation, displayed dimensions, the native-extractor viewport, and mappings to both the displayed source and PDF coordinates. All eight EXIF orientations and four PDF rotations are covered.

Normalized rectangles use the displayed, oriented source with a top-left origin. Pixel rectangles round left/top down and right/bottom up. Affines map **pixel edges**, including the effect of output resizing and PDF device-size rounding. Requests record requested and actual rectangles, source/virtual-render/output dimensions, crop pixels, scale, rounding, renderer/library identity, and exact PNG SHA-256. PDF renderer and native text now share the displayed CropBox viewport; text/word/character/table/image coordinates are relative to it. Full-MediaBox reference text remains separately labeled and can legitimately trigger extractor disagreement when content lies outside the displayed crop.

PDF clipping allocates the selected bitmap rather than a full virtual-page bitmap. Tests intercept the actual bitmap allocator and compare against independent full renders of small original controls. Pixel-edge/PDF mappings agree within 0.00005 PDF points. PDFium's clipped diagonal anti-aliasing differed from a full-render crop by at most one RGB level on 245 pixels in the 180° control; ink boundaries agree exactly. This is a documented renderer tolerance, not a tolerance for shifted notation. Repeated region preparation produces identical bytes/metadata under the same pinned environment.

## Limits and recovery

| Guard | Current development limit |
|---|---|
| Original PNG/JPEG decoded size | 24 megapixels, checked before orientation/conversion |
| Model input | 2400 pixels per edge; at most 5,760,000 pixels |
| Encoded model PNG | 2 MiB, enforced during encoding |
| PDF render scale | At most 6×, reduced to fit the selected region |
| Virtual PDF device edge | 1,000,000 pixels; no full bitmap allocation at that size |
| Preparation time | 30-second cooperative checks around operations/encoding writes |

The PDF output bitmap is at most about 23.04 MB at four bytes per pixel, plus RGB/encoding buffers, parser allocations, and source bytes. Images still decode the bounded original and can allocate an original-sized crop before resizing. These are allocation guards, **not an OS process-memory cap**. Native parsing/rendering cannot be interrupted by the cooperative timer; supervised worker deadlines, process memory policy, full-document batching, and source staging remain R4. Non-default PDF `/UserUnit` scaling fails explicitly rather than producing uncertified coordinates. Unusual PDFs still need real-source validation.

Vision requests and containers now use version 2; the prompt/answer protocol is unchanged. A preparation failure saves an explicit failed attempt with its recipe/request, leaves the native stage intact, and makes no inference request. Successful attempts retain preparation metadata/timing and the existing raw response diagnostics. Completed candidates/attempts are recovered without preparing pixels or contacting a model again. Tests cover partial failure, interruption between response and candidate checkpoints, source/stage integrity, and changed recipe settings.

The extraction signature includes preparation code/settings, PDFium's binary version, and PDFMiner's version. Old jobs remain inspectable/exportable, but further processing requires the matching pinned implementation or a fresh job with the original source. Do not patch old fingerprints, overwrite phase-eight evidence, or carry reviews onto changed source/region identities. No persisted pack/review schema bump beyond R1's version 2 is needed for this raw-extraction change.

## Fixed old/new local-model diagnostic

Three **original authored development controls** were frozen before the valid inference run: a 4800×3000 image containing small scientific notation, a 1200×800-point PDF containing a 3-point vector equation and a rule, and a blank region of the image. References are the authored drawing strings; there is no independent textbook/handwriting reference. Both routes select the same normalized source areas. No preview was upscaled.

| Control | Old input | New input |
|---|---:|---:|
| Image notation | 240×150 | 480×300 |
| PDF equation | 360×320 | 1080×960 |
| Blank image region | 240×150 | 480×300 |

Both cached models ran all six inputs sequentially on portable Ollama **0.40.8**, with the existing transcription prompt/schema, temperature 0, seed 42, context 4096, output limit 1024, and thinking disabled. Models, temporary runtime files, and server logs stayed on E:. No download, cloud request, or Drive access occurred. The isolated loopback server/runner were stopped after the comparison.

- Qwen `qwen3.5:2b-q8_0`: `0689d44085e06d165161a8a9a1731344278cfb5aade63a3c3dbdb48ab54b130a`.
- Gemma `gemma4:e2b-it-qat`: `07ea59a474013479c8b6b802bef095c40e964a1d776ba02f264c0e30e1aede0c`.

| Control | Qwen old → new | Gemma old → new |
|---|---|---|
| Image notation | Exact → exact after whitespace collapse | Both failed: output limit reached; repetitive newline output rejected |
| PDF equation | 11.11% → 0% character error rate | 40.74% → 7.41% character error rate |
| Blank | Empty → empty | Empty → empty |

Qwen's old PDF response changed `V/d` to `Vdc` and a semicolon to a colon; the new response preserved the reference. Gemma's new PDF response preserved the equation's symbols but omitted spaces before semicolons; those spaces still count under the fixed metric. CER collapses whitespace runs but preserves spaces adjacent to punctuation, case, and notation. Failed outputs have no CER and are not dropped or scored as correct. There is no aggregate accuracy/model ranking. These three cases demonstrate a benefit on one tiny vector equation and a remaining model failure; they do not establish real-chapter fidelity or select a production model.

| Request wall seconds | Qwen old → new | Gemma old → new |
|---|---:|---:|
| Image notation | 14.056 → 3.118 | 24.708 → 27.530, both failed |
| PDF equation | 3.119 → 14.117 | 1.287 → 1.520 |
| Blank | 2.766 → 3.852 | 2.039 → 2.244 |

These are single sequential requests on a working laptop; first-use/loading/caching and image-token effects prevent a speedup claim. Gemma was already loaded by an excluded pilot. Increasing useful pixels can increase inference latency.

Fresh-process preparation probes, excluding inference, measured peak working sets of **214.75–215.48 MB for images**, and **92.61 MB old / 61.80 MB new for the PDF**. Opening plus preparation took 0.379–0.380 s old / 0.087–0.098 s new for images and 0.594 s old / 0.625 s new for the PDF. Each process peak includes Python imports, source opening, parser/decoder allocations, and OS working-set effects; these are single controls, not peak memory guarantees, GPU measurements, or Android results. No full private source was retained on C:.

Local ignored evidence: `output/ingestion/phase10-r2/inputs-segoe/` contains source/control PNGs, immutable references, input/source/font hashes, and preparation metadata. `qwen-valid/` and `gemma-valid/` contain raw results/model metadata; `resources.json` includes the isolated probe code and records. The earlier Arial pilot had a missing subscript glyph and was interrupted/excluded in full; its `inputs/` and partial `gemma-local/` artifacts remain separate. A sandbox-denied initial loopback attempt created an empty `gemma/` folder. No earlier output was rewritten to pass.

To reproduce, use a new output directory and a local TrueType font with the required glyphs (the recorded run used Windows Segoe UI; its hash is in the manifest). The generator rejects a missing subscript/rho glyph before creating outputs:

```powershell
python -m ingestion.region_benchmark --out output/ingestion/region-inputs-new --font C:/Windows/Fonts/segoeui.ttf
python -m ingestion.vision_benchmark output/ingestion/region-inputs-new/challenge.json --model qwen3.5:2b-q8_0 --base http://127.0.0.1:11436 --out output/ingestion/region-qwen-new
python -m ingestion.vision_benchmark output/ingestion/region-inputs-new/challenge.json --model gemma4:e2b-it-qat --base http://127.0.0.1:11436 --out output/ingestion/region-gemma-new
```

Start only the explicitly configured local server described in [the vision comparison guide](INGESTION_VISION_COMPARISON.md); commands never pull models. Re-run on the same source/font/renderer hashes when comparing exact bytes. The generator requires the existing test/fixture dependencies, including ReportLab.

R2 checks pass: **150 Python tests and 36 Node tests**. R3 canonical content/review is next. Real Class 12 chapter coverage and independent fidelity references remain R5; Windows/Android native measurements remain R6. UI design/visual acceptance is still deferred.
