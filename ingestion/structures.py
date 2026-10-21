"""Source-linked table and visual-region candidates; never answer-ready evidence."""

import argparse
import copy
import hashlib
import json
import math
import re
from pathlib import Path

from .inspect_pdf import InspectionError, MIB
from .ocr import text_in_box
from .review import review_key, review_targets

DEFAULT_ANNOTATIONS = Path("ingestion/samples/structure_annotations.json")
MAX_OUTPUT_BYTES = 2 * MIB


def require(condition, message):
    if not condition:
        raise InspectionError(message)


def box(value, width, height):
    require(isinstance(value, list) and len(value) == 4 and all(
        type(v) in (int, float) and math.isfinite(v) for v in value), "Invalid structure bounding box.")
    x0, y0, x1, y1 = value
    require(0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height, "Structure box lies outside its page.")
    return list(value)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def base_record(record_id, bbox, method):
    return {"id": record_id, "bbox": bbox, "method": method, "status": "needs_review",
        "eligible_for_answer_index": False}


def cell(row, column, text=None, bbox=None, target=None, state="not_extracted", flags=None):
    require(text is None or isinstance(text, str), "Invalid structured cell text.")
    return {"row": row, "column": column, "row_span": None, "column_span": None,
        "text": text, "text_state": state, "bbox": bbox, "review_target_key": target,
        "flags": list(flags or []), "eligible_for_answer_index": False}


def table_records(document, page, targets):
    width, height = page["width_points"], page["height_points"]
    records, issues = [], []
    for index, raw in enumerate(page["native"].get("tables", [])):
        if "error_type" in raw:
            issues.append("native_table_extraction_failed")
            continue
        bounds = box(raw["bbox"], width, height)
        rows = raw["rows"]
        require(isinstance(rows, list) and len(rows) <= 64 and all(isinstance(r, list) for r in rows),
                "Native table exceeds the row budget or has malformed rows.")
        columns = max((len(r) for r in rows), default=0)
        require(columns <= 32, "Table exceeds the column budget.")
        record = base_record(f"native-table-{index}", bounds, "native_table")
        flags = ["table_topology_unverified", "cell_geometry_unavailable", "headers_and_spans_unresolved"]
        if bounds[1] >= height * .90:
            flags.append("possible_footer_not_table")
        cells = []
        for r, row in enumerate(rows):
            for c in range(columns):
                present = c < len(row)
                text = row[c] if present else None
                state = "missing_slot" if not present else "native_null" if text is None else "blank" if text == "" else "raw"
                cells.append(cell(r, c, text, state=state))
        record.update(rows=len(rows), columns=columns, cells=cells, flags=flags,
                      missing_slots=sum(c["text_state"] == "missing_slot" for c in cells),
                      skipped_for_budget=0, header_rows=None)
        records.append(record)

    candidates = {c["id"]: c for c in page["candidates"]}
    require(len(candidates) == len(page["candidates"]), "Duplicate extraction candidate ID.")
    linked = set()
    grid_ids = set()
    for grid in page.get("grids", []):
        require(grid["id"] not in grid_ids, "Duplicate grid ID.")
        grid_ids.add(grid["id"])
        if grid["status"] == "no_reliable_grid":
            require(not grid["cells"], "Unreliable grid cannot contain cell claims.")
            issues.append("grid_attempt_without_reliable_grid")
            continue
        require(grid["status"] == "grid_candidate", "Unknown grid detection status.")
        bounds = box(grid["bbox"], width, height)
        row_count, column_count = len(grid["rows_pixels"]) - 1, len(grid["columns_pixels"]) - 1
        require(1 <= row_count <= 64 and 1 <= column_count <= 32, "Invalid grid dimensions.")
        for lines in (grid["rows_pixels"], grid["columns_pixels"]):
            require(all(type(v) in (int, float) and math.isfinite(v) for v in lines)
                    and all(a < b for a, b in zip(lines, lines[1:])), "Grid lines must be finite and ordered.")
        slots = {}
        for candidate_id in grid["cells"]:
            require(candidate_id in candidates and candidate_id not in linked, "Missing or multiply linked grid cell.")
            linked.add(candidate_id)
            candidate = candidates[candidate_id]
            association = candidate["cell"]
            r, c = association["row"], association["column"]
            require(candidate["method"] == "grid_cell" and association["grid_id"] == grid["id"]
                    and type(r) is int and type(c) is int and 0 <= r < row_count and 0 <= c < column_count,
                    "Grid cell has an invalid row, column or parent.")
            require((r, c) not in slots, "Two candidates claim the same table slot.")
            bounds_cell = box(candidate["bbox"], width, height)
            require(bounds[0] <= bounds_cell[0] < bounds_cell[2] <= bounds[2]
                    and bounds[1] <= bounds_cell[1] < bounds_cell[3] <= bounds[3], "Grid cell lies outside its table.")
            key = review_key({"source_id": document["source"]["id"], "document_id": document["document_id"],
                "page_number": page["page_number"], "region_id": candidate_id})
            require(key in targets, "Structured cell has no extraction review target.")
            failed = candidate.get("status") == "failed"
            text = candidate.get("text", "")
            slots[r, c] = cell(r, c, text, bounds_cell, key,
                "failed" if failed else "blank" if text == "" else "raw", candidate.get("flags"))
        cells = [slots.get((r, c), cell(r, c)) for r in range(row_count) for c in range(column_count)]
        missing = row_count * column_count - len(slots)
        flags = [*grid.get("flags", []), "table_topology_unverified", "headers_and_spans_unresolved"]
        if missing:
            flags.append("incomplete_grid_coverage")
        if not slots or len(slots) / len(cells) < .5:
            flags.append("sparse_grid_may_not_be_table")
        skipped = grid.get("skipped_for_budget", 0)
        require(type(skipped) is int and skipped >= 0, "Invalid grid budget accounting.")
        record = base_record("ocr-grid:" + grid["id"], bounds, "grid_cell")
        record.update(rows=row_count, columns=column_count, cells=cells, flags=flags,
                      missing_slots=missing, skipped_for_budget=skipped, header_rows=None)
        records.append(record)
    require(linked == {c["id"] for c in page["candidates"] if c["method"] == "grid_cell"},
            "Orphan grid-cell extraction would be lost from structured output.")
    return records, issues


def build_manifest(documents, annotations=None):
    """Keep detection, human region selection, and scientific verification distinct."""
    if annotations is None:
        annotations = {"schema_version": 1, "kind": "manual_visual_regions", "regions": []}
    require(isinstance(annotations, dict) and set(annotations) == {"schema_version", "kind", "regions"}
            and type(annotations["schema_version"]) is int and annotations["schema_version"] == 1
            and annotations["kind"] == "manual_visual_regions" and isinstance(annotations["regions"], list)
            and len(annotations["regions"]) <= 100, "Unsupported visual-region annotations.")
    targets = {review_key(t): t for t in review_targets(documents)}
    pages = {}
    output = {"schema_version": 1, "kind": "source_structure_candidates", "documents": [],
              "eligible_for_answer_index": False}
    for document in documents:
        result = {k: copy.deepcopy(document[k]) for k in ("document_id", "source")}
        result["pages"] = []
        for page in document["pages"]:
            width, height = page["width_points"], page["height_points"]
            require(type(width) in (int, float) and type(height) in (int, float)
                    and math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0,
                    "Invalid structured page dimensions.")
            tables, issues = table_records(document, page, targets)
            visuals = []
            for i, raw in enumerate(page["native"].get("raster_regions", [])):
                bounds = box(raw, width, height)
                region = base_record(f"raster-{i}", bounds, "pdf_raster_region")
                flags = ["visual_role_unclassified", "caption_and_labels_unverified"]
                if (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]) / (width * height) >= .90:
                    flags.append("page_sized_image_may_be_background_or_scan")
                region.update(role="unclassified", title=f"Embedded image {i + 1}", caption=None,
                              flags=flags, scientific_meaning_verified=False)
                visuals.append(region)
            result_page = {"page_number": page["page_number"], "width_points": width, "height_points": height,
                "preview": page["preview"], "coordinate_system": "PDF points, origin top-left",
                "tables": tables, "visual_regions": visuals, "issues": issues,
                "vector_figure_detection": "not_implemented", "eligible_for_answer_index": False}
            key = (document["source"]["id"], document["document_id"], page["page_number"])
            require(key not in pages, "Duplicate structured page identity.")
            pages[key] = (result_page, page)
            result["pages"].append(result_page)
        output["documents"].append(result)
    seen = set()
    for annotation in annotations["regions"]:
        expected = {"source_id", "document_id", "page_number", "id", "bbox", "role", "title", "caption_bbox"}
        require(isinstance(annotation, dict) and set(annotation) == expected, "Invalid manual region fields.")
        require(isinstance(annotation["source_id"], str) and isinstance(annotation["document_id"], str)
                and type(annotation["page_number"]) is int, "Invalid manual region source identity.")
        key = (annotation["source_id"], annotation["document_id"], annotation["page_number"])
        require(key in pages, "Manual region refers to an unknown source, stale fingerprint or unsampled page.")
        identity = (*key, annotation["id"])
        require(isinstance(annotation["id"], str) and bool(re.fullmatch(r"manual-[a-z0-9-]{1,60}", annotation["id"]))
                and identity not in seen, "Invalid or duplicate manual region ID.")
        seen.add(identity)
        page, raw_page = pages[key]
        bounds = box(annotation["bbox"], page["width_points"], page["height_points"])
        require(annotation["role"] in {"figure", "table", "decoration"} and isinstance(annotation["title"], str)
                and 0 < len(annotation["title"]) <= 120, "Invalid manual region role or title.")
        region = base_record(annotation["id"], bounds, "manual_source_region")
        caption = None
        if annotation["caption_bbox"] is not None:
            caption_bounds = box(annotation["caption_bbox"], page["width_points"], page["height_points"])
            require("words" in raw_page["native"], "Caption extraction needs native word geometry.")
            text = text_in_box(raw_page["native"]["words"], caption_bounds)
            caption = {"bbox": caption_bounds, "text": text, "method": "native_words_in_manual_roi",
                       "status": "needs_review", "eligible_for_answer_index": False}
        region.update(role=annotation["role"], title=annotation["title"], caption=caption,
            flags=["manual_region_not_scientific_verification", "caption_and_labels_unverified"],
            scientific_meaning_verified=False)
        page["visual_regions"].append(region)
    for document in output["documents"]:
        for page in document["pages"]:
            for record in [*page["tables"], *page["visual_regions"]]:
                record["record_sha256"] = fingerprint(record)
    all_pages = [p for d in output["documents"] for p in d["pages"]]
    output["summary"] = {"sampled_pages": len(all_pages),
        "table_candidates": sum(len(p["tables"]) for p in all_pages),
        "visual_regions": sum(len(p["visual_regions"]) for p in all_pages),
        "manual_regions": len(seen), "approved_for_answers": 0}
    require(len(json.dumps(output, ensure_ascii=False).encode("utf-8")) <= MAX_OUTPUT_BYTES,
            "Structured output exceeds 2 MiB.")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        from .build_workspace import load_documents
        require(args.annotations.stat().st_size <= 128 * 1024, "Annotation file exceeds 128 KiB.")
        documents = load_documents(args.workspace, retain_words=True)
        result = build_manifest(documents, json.loads(args.annotations.read_text(encoding="utf-8")))
        # Exclusive creation protects an existing artifact from accidental overwrite.
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
        print(json.dumps(result["summary"]))
    except (InspectionError, OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Structure build failed: {error}\n")


if __name__ == "__main__":
    main()
