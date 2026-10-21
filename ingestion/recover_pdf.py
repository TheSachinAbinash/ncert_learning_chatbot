"""Sampled PDF OCR/layout experiment with bounded local processing.

Native text, OCR, and grid cells remain separate unverified candidates.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import tempfile
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from pypdf import PdfReader

from .inspect_pdf import (InspectionError, MAX_SOURCE_BYTES, MIB, inspect_page,
                          registered_source)
from .ocr import (OcrUnavailable, WindowsOcr, detect_grid, evaluate_anchors,
                  map_candidate, pixel_box_to_page)


def _stage_image(image, path, budget):
    encoded = io.BytesIO()
    image.convert("RGB").save(encoded, format="PNG")
    payload = encoded.getvalue()
    if len(payload) > 8 * MIB or budget[0] + len(payload) > 16 * MIB:
        raise InspectionError("Temporary OCR images exceed the experiment budget.")
    budget[0] += len(payload)
    path.write_bytes(payload)


def prepare_candidates(image, page, workspace, budget, candidate_budget=96):
    candidates = []
    grids = []
    page_box = [0, 0, page["width_points"], page["height_points"]]
    number = page["page_number"]

    def add(image_part, method, box, suffix, flags=(), cell=None):
        if len(candidates) >= candidate_budget:
            page["ocr_images_not_sampled"] = page.get("ocr_images_not_sampled", 0) + 1
            return False
        candidate_id = f"page-{number}-{suffix}"
        path = workspace / f"{candidate_id}.png"
        _stage_image(image_part, path, budget)
        candidate = {"id": candidate_id, "path": str(path), "method": method,
                     "bbox": box, "width": image_part.width, "height": image_part.height,
                     "flags": list(flags), "page_number": number}
        if cell is not None:
            candidate["cell"] = cell
        candidates.append(candidate)
        return True

    add(image, "full_page", page_box, "full")
    # The two largest image regions cover this experiment without processing
    # dozens of diagram fragments or silently declaring those fragments complete.
    regions = sorted(page["raster_regions"],
                     key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    page["raster_regions_not_sampled"] = max(0, len(regions) - 2)
    for region_index, region in enumerate(regions[:2]):
        pixels = [round(region[0] * image.width / page_box[2]),
                  round(region[1] * image.height / page_box[3]),
                  round(region[2] * image.width / page_box[2]),
                  round(region[3] * image.height / page_box[3])]
        if not (0 <= pixels[0] < pixels[2] <= image.width and
                0 <= pixels[1] < pixels[3] <= image.height):
            page["flags"].append("raster_region_outside_render")
            continue
        crop = image.crop(pixels)
        # Use actual rounded render coordinates for the inverse transform.
        crop_box = pixel_box_to_page(pixels, page_box, image.width, image.height)
        if not add(crop, "raster_region", crop_box, f"region-{region_index}"):
            continue
        parts = [(crop, crop_box, [])]
        grid = detect_grid(crop)
        seam_pairs = [round((left + right) / 2)
                      for left, right in zip(grid["columns"], grid["columns"][1:])
                      if 4 < right - left < crop.width * 0.03
                      and crop.width * 0.4 < (left + right) / 2 < crop.width * 0.6]
        if crop.width > crop.height * 1.2 and (seam_pairs or grid["status"] == "no_reliable_grid"):
            # Explicitly labeled diagnostic fallback for side-by-side ruled tables.
            split = min(seam_pairs, key=lambda x: abs(x - crop.width / 2)) if seam_pairs else crop.width // 2
            split_flag = "paired_border_split_unverified" if seam_pairs else "heuristic_midpoint_split_unverified"
            parts = [(crop.crop((0, 0, split, crop.height)),
                      pixel_box_to_page([0, 0, split, crop.height], crop_box, crop.width, crop.height),
                      [split_flag]),
                     (crop.crop((split, 0, crop.width, crop.height)),
                      pixel_box_to_page([split, 0, crop.width, crop.height], crop_box, crop.width, crop.height),
                      [split_flag])]
        for part_index, (part, part_box, part_flags) in enumerate(parts):
            grid = detect_grid(part)
            grid_record = {"id": f"page-{number}-region-{region_index}-part-{part_index}",
                           "bbox": part_box, "status": grid["status"],
                           "columns_pixels": grid["columns"], "rows_pixels": grid["rows"],
                           "flags": part_flags, "cells": [], "skipped_for_budget": 0}
            for cell in grid["cells"]:
                if len(candidates) >= candidate_budget:
                    grid_record["skipped_for_budget"] += 1
                    continue
                box = cell["pixel_bbox"]
                source_box = pixel_box_to_page(box, part_box, part.width, part.height)
                suffix = f"region-{region_index}-part-{part_index}-r{cell['row']}-c{cell['column']}"
                add(part.crop(box), "grid_cell", source_box, suffix,
                    cell["flags"] + part_flags,
                    {"grid_id": grid_record["id"], "row": cell["row"], "column": cell["column"],
                     "border_support": cell["border_support"]})
                grid_record["cells"].append(candidates[-1]["id"])
            grids.append(grid_record)
    return candidates, grids


def recover_document(path, source, page_numbers, output, *, adapter=None, gold=None):
    if not page_numbers or len(page_numbers) > 2 or len(set(page_numbers)) != len(page_numbers):
        raise InspectionError("Choose one or two distinct pages per document in this experiment.")
    size = path.stat().st_size
    if size > MAX_SOURCE_BYTES or size != source["size_bytes"]:
        raise InspectionError("Source exceeds its budget or differs from registered size.")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise InspectionError("Source is not a PDF.")
        stream.seek(0)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if source.get("sha256") and digest != source["sha256"]:
        raise InspectionError("Source fingerprint differs from the prior inspected original.")
    reference = PdfReader(path)
    if reference.is_encrypted:
        raise InspectionError("Encrypted sources are not supported in this experiment.")
    total_pages = len(reference.pages)
    if any(n < 1 or n > total_pages for n in page_numbers):
        raise InspectionError("Selected page lies outside the source document.")
    if gold and (gold.get("source_id") != source["id"] or gold.get("sha256") != digest):
        raise InspectionError("Gold checks do not match the source ID and fingerprint.")
    if output.exists():
        raise InspectionError("Output directory already exists; choose a new experiment path.")
    output.mkdir(parents=True)
    started = time.perf_counter()
    adapter = adapter or WindowsOcr()
    pages, candidates = [], []
    temp_root = Path("tmp/ingestion-ocr/jobs").resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    budget = [0]
    with tempfile.TemporaryDirectory(dir=temp_root) as temp:
        workspace = Path(temp).resolve()
        if not workspace.is_relative_to(temp_root):
            raise InspectionError("Temporary workspace escaped the expected root.")
        with pdfplumber.open(path, pages=page_numbers) as document, pdfium.PdfDocument(path) as rendered:
            for page in document.pages:
                native = inspect_page(page, reference.pages[page.page_number - 1].extract_text() or "")
                pdf_page = rendered[page.page_number - 1]
                width, height = pdf_page.get_size()
                if abs(width - page.width) > 0.5 or abs(height - page.height) > 0.5:
                    raise InspectionError("Renderer/extractor geometry differs; coordinate mapping needs review.")
                bitmap = pdf_page.render(scale=min(3, 2400 / max(width, height)))
                image = bitmap.to_pil().convert("RGB")
                bitmap.close()
                pdf_page.close()
                page_candidates, grids = prepare_candidates(image, native, workspace, budget,
                                                            candidate_budget=min(48, 96 - len(candidates)))
                candidates.extend(page_candidates)
                preview = image.copy()
                preview.thumbnail((1100, 1100))
                preview_name = f"page-{page.page_number:03d}.jpg"
                preview.save(output / preview_name, quality=85)
                pages.append({"page_number": page.page_number, "preview": preview_name,
                              "width_points": width, "height_points": height,
                              "native": native, "grids": grids, "candidates": []})
                image.close()
                page.close()
        try:
            ocr = adapter.recognize(candidates, workspace)
            lookup = {r["id"]: r for r in ocr["results"]}
            ocr_status = "completed_with_unverified_candidates"
            engine = {k: ocr[k] for k in ("engine", "language", "platform_version") if k in ocr}
        except OcrUnavailable as error:
            lookup = {c["id"]: {"status": "failed", "error": str(error)} for c in candidates}
            ocr_status, engine = "unavailable", {"engine": adapter.name}
        for candidate in candidates:
            mapped = map_candidate(lookup[candidate["id"]], candidate)
            target = next(p for p in pages if p["page_number"] == candidate["page_number"])
            target["candidates"].append(mapped)
    report = {"schema_version": 1, "experiment": "sampled_local_ocr_and_grid_v1",
              "document_id": f"sha256:{digest}",
              "source": {k: source[k] for k in ("id", "name", "url", "size_bytes")},
              "source_authority": "unverified", "status": "needs_review", "ocr_status": ocr_status,
              "engine": engine, "extractors": {n: version(n) for n in ("pdfplumber", "pypdf", "pypdfium2", "Pillow")},
              "pages": pages,
              "summary": {"source_pages": total_pages, "sampled_pages": len(pages),
                          "ocr_candidates": len(candidates),
                          "failed_candidates": sum(c["status"] == "failed" for p in pages for c in p["candidates"]),
                          "approved_candidates": 0,
                          "temporary_image_bytes": budget[0],
                          "elapsed_seconds": round(time.perf_counter() - started, 3)},
              "limitations": ["This is a sampled comparison; unselected pages were not processed.",
                              "OCR text and grid topology remain unverified; no automatic indexing.",
                              "Heuristic grids do not solve merged cells or rotated headings.",
                              "The selected OCR language is explicit; language/script detection is not implemented.",
                              "Chemical structures are not reconstructed from OCR.",
                              "Windows OCR is a diagnostic adapter, not an Android runtime."]}
    if gold:
        report["evaluation"] = evaluate_anchors(pages, gold)
    (output / "recovery.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    if sum(p.stat().st_size for p in output.iterdir() if p.is_file()) > 8 * MIB:
        raise InspectionError("Retained experiment report exceeds 8 MiB.")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--pages", type=int, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=Path("ingestion/samples/drive_inventory.json"))
    parser.add_argument("--gold", type=Path)
    args = parser.parse_args(argv)
    try:
        source = registered_source(json.loads(args.manifest.read_text(encoding="utf-8")), args.source_id)
        gold = json.loads(args.gold.read_text(encoding="utf-8")) if args.gold else None
        result = recover_document(args.pdf, source, args.pages, args.out, gold=gold)
        print(json.dumps({"source": source["id"], "ocr_status": result["ocr_status"],
                          "summary": result["summary"],
                          "evaluation": result.get("evaluation", {}).get("counts")}))
        return 3 if result["ocr_status"] == "unavailable" else 0
    except (InspectionError, OSError, ValueError) as error:
        parser.exit(2, f"OCR experiment failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
