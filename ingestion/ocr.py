"""Local OCR adapters and explicit image/PDF coordinate transforms.

OCR candidates never overwrite native text or approve answer evidence.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from .inspect_pdf import InspectionError, MIB


class OcrUnavailable(InspectionError):
    """The configured local OCR engine could not be used."""


def pixel_box_to_page(box, crop, pixel_width, pixel_height):
    if (len(crop) != 4 or any(not math.isfinite(float(v)) for v in [*crop, pixel_width, pixel_height])
            or pixel_width <= 0 or pixel_height <= 0 or crop[2] <= crop[0] or crop[3] <= crop[1]):
        raise InspectionError("Invalid OCR coordinate transform.")
    if len(box) != 4 or any(not math.isfinite(float(v)) for v in box):
        raise InspectionError("Invalid OCR bounding box.")
    x0, y0, x1, y1 = box
    if not (0 <= x0 <= x1 <= pixel_width and 0 <= y0 <= y1 <= pixel_height):
        raise InspectionError("OCR bounding box lies outside its image.")
    sx, sy = (crop[2] - crop[0]) / pixel_width, (crop[3] - crop[1]) / pixel_height
    return [crop[0] + x0 * sx, crop[1] + y0 * sy,
            crop[0] + x1 * sx, crop[1] + y1 * sy]


def map_candidate(raw, candidate):
    """Keep angle caveats and raw text; do not infer confidence or fix symbols."""
    result = {k: v for k, v in candidate.items() if k != "path"}
    result["flags"] = list(candidate.get("flags", []))
    result.update(status=raw.get("status", "failed"), text=raw.get("text", ""),
                  confidence=None, eligible_for_answer_index=False, words=[])
    if raw.get("status") != "recognized_unverified":
        result["error"] = raw.get("error", "Missing OCR result")
        return result
    if (raw.get("width"), raw.get("height")) != (candidate["width"], candidate["height"]):
        raise InspectionError("OCR output dimensions do not match the staged image.")
    angle = raw.get("text_angle_degrees")
    result["text_angle_degrees"] = angle
    result["coordinate_mapping_verified"] = angle is None or abs(float(angle)) < 0.01
    if not result["coordinate_mapping_verified"]:
        result["flags"].append("nonzero_ocr_angle_mapping_unverified")
    for line in raw.get("lines", []):
        for word in line.get("words", []):
            result["words"].append({"text": word["text"], "bbox": pixel_box_to_page(
                word["bbox"], candidate["bbox"], candidate["width"], candidate["height"])})
    result["flags"].extend(["ocr_text_unverified", "scientific_symbols_unverified"])
    return result


class WindowsOcr:
    name = "windows.media.ocr"

    def __init__(self, shell=None, language="en-US"):
        self.shell = shell or str(Path(os.environ.get("SystemRoot", "C:/Windows")) /
                                  "System32/WindowsPowerShell/v1.0/powershell.exe")
        self.language = language

    def recognize(self, candidates, workspace):
        if not 1 <= len(candidates) <= 96:
            raise InspectionError("OCR batch requires between 1 and 96 candidates.")
        ids = [c["id"] for c in candidates]
        if len(ids) != len(set(ids)):
            raise InspectionError("OCR candidate IDs must be unique.")
        request_path = Path(workspace) / "ocr-request.json"
        images = []
        for c in candidates:
            path = Path(c["path"]).resolve(strict=True)
            if not path.is_relative_to(Path(workspace).resolve()):
                raise InspectionError("OCR image is outside the experiment workspace.")
            if path.stat().st_size > 8 * MIB:
                raise InspectionError("OCR image exceeds 8 MiB.")
            images.append({"id": c["id"], "path": str(path)})
        request_path.write_text(json.dumps({"images": images}), encoding="utf-8")
        script = Path(__file__).with_name("windows_ocr.ps1")
        try:
            process = subprocess.run([self.shell, "-NoProfile", "-File", str(script),
                                      "-RequestPath", str(request_path), "-Language", self.language],
                                     capture_output=True, timeout=180, encoding="utf-8-sig")
            payload = json.loads(process.stdout)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            raise OcrUnavailable(f"Local OCR could not run ({type(error).__name__}).") from error
        if process.returncode or payload.get("status") == "unavailable":
            raise OcrUnavailable(payload.get("error", "Local OCR adapter failed."))
        outputs = payload.get("results", [])
        if sorted(r["id"] for r in outputs) != sorted(ids):
            raise OcrUnavailable("Local OCR omitted or duplicated candidate IDs.")
        return payload


def _cluster_positions(positions):
    groups = []
    for position in positions:
        if not groups or position > groups[-1][-1] + 2:
            groups.append([position])
        else:
            groups[-1].append(position)
    return [round(sum(g) / len(g)) for g in groups]


def detect_grid(image):
    """Detect ruled grid candidates, including orange rules in these samples.

    This is a diagnostic line detector, not a general table-structure model.
    Missing borders are flagged; merged cells are not guessed.
    """
    rgb = image.convert("RGB")
    red, green, blue = rgb.split()
    dark = ImageOps.grayscale(rgb).point(lambda v: 255 if v < 125 else 0)
    orange = ImageChops.multiply(
        ImageChops.subtract(red, green).point(lambda v: 255 if v > 35 else 0),
        ImageChops.subtract(green, blue).point(lambda v: 255 if v > 20 else 0))
    mask = ImageChops.lighter(dark, orange)
    width, height = mask.size
    rows = _cluster_positions([y for y in range(height)
                               if mask.crop((0, y, width, y + 1)).histogram()[255] >= width * 0.55])
    columns = _cluster_positions([x for x in range(width)
                                  if mask.crop((x, 0, x + 1, height)).histogram()[255] >= height * 0.45])
    if not 2 <= len(rows) <= 16 or not 2 <= len(columns) <= 12:
        return {"status": "no_reliable_grid", "rows": rows, "columns": columns, "cells": []}

    def edge_support(box):
        strip = mask.crop(tuple(box))
        return strip.histogram()[255] / max(1, strip.width * strip.height)

    cells = []
    for row, (top, bottom) in enumerate(zip(rows, rows[1:])):
        for col, (left, right) in enumerate(zip(columns, columns[1:])):
            if right - left < 18 or bottom - top < 18:
                continue
            support = [edge_support([left, max(0, top - 1), right, min(height, top + 2)]),
                       edge_support([left, max(0, bottom - 1), right, min(height, bottom + 2)]),
                       edge_support([max(0, left - 1), top, min(width, left + 2), bottom]),
                       edge_support([max(0, right - 1), top, min(width, right + 2), bottom])]
            flags = ["grid_topology_unverified"]
            if min(support) < 0.30:
                flags.append("possible_merged_or_open_cell")
            if bottom - top > 2 * (right - left):
                flags.append("possible_rotated_text")
            cells.append({"row": row, "column": col,
                          "pixel_bbox": [left + 3, top + 3, right - 3, bottom - 3],
                          "border_support": support, "flags": flags})
    return {"status": "grid_candidate", "rows": rows, "columns": columns, "cells": cells}


def text_in_box(words, box):
    """Select by word-area overlap, avoiding unrelated same-page answer matches."""
    selected = []
    for w in words:
        x0, y0, x1, y1 = w["bbox"]
        area = max(0, x1 - x0) * max(0, y1 - y0)
        overlap = max(0, min(x1, box[2]) - max(x0, box[0])) * max(0, min(y1, box[3]) - max(y0, box[1]))
        if area and overlap / area >= 0.5:
            selected.append(w["text"])
    return " ".join(selected)


def evaluate_anchors(pages, gold):
    """Small manually transcribed checks, not a corpus-wide accuracy claim."""
    methods = ("native", "full_page", "raster_region", "grid_cell")
    results = []
    for case in gold.get("cases", []):
        page = next((p for p in pages if p["page_number"] == case["page_number"]), None)
        if page is None:
            raise InspectionError("Gold check refers to an unsampled page.")
        expected = " ".join(case["expected"].split())
        if not expected:
            raise InspectionError("Gold check must contain a nonempty transcription.")
        observed = {}
        for method in methods:
            if method == "native":
                candidates = [{"words": page["native"]["words"], "coordinate_mapping_verified": True}]
            else:
                candidates = [c for c in page["candidates"] if c["method"] == method]
            texts = []
            for candidate in candidates:
                # Cell crop coordinates come from the staged source transform,
                # independently of Windows' often nonzero estimated text angle.
                # Use raw cell text only when the gold box contains that crop.
                if method == "grid_cell":
                    b, g = candidate["bbox"], case["bbox"]
                    overlap = max(0, min(b[2], g[2]) - max(b[0], g[0])) * max(0, min(b[3], g[3]) - max(b[1], g[1]))
                    area = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
                    if area and overlap / area >= 0.8:
                        texts.append(" ".join(candidate["text"].split()))
                elif candidate.get("coordinate_mapping_verified"):
                    texts.append(" ".join(text_in_box(candidate["words"], case["bbox"]).split()))
            observed[method] = {"matched": any(expected in t for t in texts), "texts": texts}
        results.append({**case, "observed": observed})
    return {"definition": "Case-sensitive anchor recovery in manually specified source rectangles; whitespace collapsed only. Page/region checks use mapped words; cell checks use a contained, known source crop regardless of estimated text angle.",
            "scope": "Diagnostic checks on reviewed text labels and scientific notation; not complete page correctness.",
            "cases": results,
            "counts": {m: {"matched": sum(c["observed"][m]["matched"] for c in results),
                           "total": len(results)} for m in methods}}
