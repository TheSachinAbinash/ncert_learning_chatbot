"""Bounded, read-only PDF baseline. Extraction is never automatic approval.

Run with ``python -m ingestion.inspect_pdf --help``. This module makes no
network requests and never invokes OCR or a language model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import subprocess
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

AUTHORIZED_ROOT = "12mP9bwsY-3LrpjukuZQkLLxsepkj0EaZ"
MIB = 1024 * 1024
MAX_SOURCE_BYTES = 16 * MIB
MAX_PAGES = 80
MAX_OUTPUT_BYTES = 8 * MIB
DEFAULT_PREVIEWS = (1, 2, 4, 12)


class InspectionError(ValueError):
    """An actionable input or experiment-limit error."""


def registered_source(manifest: dict, source_id: str) -> dict:
    """Use only the reviewed allowlist, never a name-based search result."""
    if manifest.get("scope", {}).get("root_folder_id") != AUTHORIZED_ROOT:
        raise InspectionError("Inventory is not scoped to the authorized Drive root.")
    matches = []
    for subject in manifest.get("subjects", []):
        for item in subject.get("files", []):
            if item.get("id") == source_id:
                if subject.get("id") not in item.get("parent_ids", []):
                    raise InspectionError("Inventory lacks the verified subject parent.")
                matches.append(item)
    if len(matches) != 1:
        raise InspectionError("Source must occur exactly once in the authorized inventory.")
    source = matches[0]
    expected_url = f"https://drive.google.com/file/d/{source_id}/"
    if not source.get("url", "").startswith(expected_url):
        raise InspectionError("Inventory source URL does not match its file ID.")
    if source.get("mime_type") != "application/pdf":
        raise InspectionError("This baseline accepts registered PDFs only.")
    return source


def area_fraction(regions: list, width: float, height: float) -> float:
    """Exact rectangle-union area; overlapping images must not inflate coverage."""
    boxes = []
    for r in regions:
        x0, x1 = max(0, float(r[0])), min(width, float(r[2]))
        y0, y1 = max(0, float(r[1])), min(height, float(r[3]))
        if x1 > x0 and y1 > y0:
            boxes.append((x0, y0, x1, y1))
    xs = sorted({x for b in boxes for x in (b[0], b[2])})
    area = 0.0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((b[1], b[3]) for b in boxes if b[0] < right and b[2] > left)
        end = 0.0
        covered = 0.0
        for top, bottom in spans:
            covered += max(0.0, bottom - max(top, end))
            end = max(end, bottom)
        area += (right - left) * covered
    return round(area / (width * height), 4) if width * height > 0 else 0.0


def inspect_page(page, reference_text: str, *, origin=(0,0)) -> dict:
    ox,oy=origin
    def relative(rect):return [rect[0]-ox,rect[1]-oy,rect[2]-ox,rect[3]-oy]
    text = page.extract_text() or ""
    words = page.extract_words()
    # Keep canonical text intact. The lower band is excluded only from this
    # heuristic so a repeated footer cannot make a scanned body look complete.
    body_words = [w for w in words if w["top"]-oy < page.height * 0.90]
    regions = [relative([r["x0"], r["top"], r["x1"], r["bottom"]]) for r in page.images]
    flags = ["unverified_reading_order"]
    if len(body_words) < 25:
        flags.append("sparse_body_text")
    if regions:
        flags.append("raster_regions_require_review")
    if ("\ufffd" in text or re.search(r"\(cid:\d+\)", text)
            or any(ord(c) < 32 and c not in "\n\r\t" for c in text)):
        flags.append("encoding_anomaly")
    if " ".join(text.split()) != " ".join(reference_text.split()):
        flags.append("extractors_disagree")
    sizes = [c["size"] for c in page.chars if c.get("text", "").strip()
             and c["top"]-oy < page.height * 0.90]
    if sizes and min(sizes) < statistics.median(sizes) * 0.8:
        flags.append("small_positioned_glyphs_require_review")
    tables = []
    try:
        for table in page.find_tables():
            tables.append({"bbox": relative(table.bbox), "rows": table.extract()})
        if tables:
            flags.append("table_structure_requires_review")
    except Exception as error:
        flags.append("table_extraction_failed")
        tables = [{"error_type": type(error).__name__}]
    return {
        "page_index": page.page_number - 1,
        "page_number": page.page_number,
        "printed_page_label": None,
        "width_points": page.width,
        "height_points": page.height,
        "coordinate_system": "PDF points, origin top-left; extraction-space coordinates",
        "status": "needs_review",
        "eligible_for_answer_index": False,
        "flags": flags,
        "native_text": text,
        "reference_text": reference_text,
        "word_count": len(words),
        "body_word_count": len(body_words),
        "words": [{"text": w["text"], "bbox": relative([w["x0"], w["top"], w["x1"], w["bottom"]])}
                  for w in words],
        "characters": [{"text": c["text"], "bbox": relative([c["x0"], c["top"], c["x1"], c["bottom"]]),
                        "font_size": c["size"]} for c in page.chars],
        "raster_regions": regions,
        "raster_coverage": area_fraction(regions, page.width, page.height),
        "tables": tables,
        "preview": None,
    }


def inspect_document(path: Path, source: dict, *, max_bytes=MAX_SOURCE_BYTES,
                     max_pages=MAX_PAGES) -> dict:
    size = path.stat().st_size
    if size > max_bytes:
        raise InspectionError(f"Source exceeds the {max_bytes}-byte experiment limit.")
    if size != source["size_bytes"]:
        raise InspectionError("Local source size differs from the inventory; refresh metadata.")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise InspectionError("Source is not a PDF.")
        stream.seek(0)
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    if source.get("sha256") and source["sha256"] != fingerprint:
        raise InspectionError("Source fingerprint differs from the previously inspected original.")
    try:
        reference = PdfReader(path)
        if reference.is_encrypted:
            raise InspectionError("Encrypted PDFs need a separate authorized import workflow.")
        count = len(reference.pages)
        if count > max_pages:
            raise InspectionError(f"Source exceeds the {max_pages}-page experiment limit.")
        pages = []
        with pdfplumber.open(path) as document:
            if len(document.pages) != count:
                raise InspectionError("PDF parsers disagree on page count.")
            for index, page in enumerate(document.pages):
                try:
                    result = inspect_page(page, reference.pages[index].extract_text() or "")
                except Exception as error:
                    result = {"page_index": index, "page_number": index + 1,
                              "status": "failed", "eligible_for_answer_index": False,
                              "flags": ["page_extraction_failed"],
                              "error_type": type(error).__name__, "preview": None}
                pages.append(result)
                page.close()
    except InspectionError:
        raise
    except Exception as error:
        raise InspectionError(f"Cannot parse PDF ({type(error).__name__}).") from error
    return {
        "schema_version": 1,
        "document_id": f"sha256:{fingerprint}",
        "source": {"id": source["id"], "name": source["name"], "url": source["url"],
                   "size_bytes": size, "authority": "unverified",
                   "association": "registered inventory ID and byte count; not publisher authentication"},
        "extractors": {name: version(name) for name in ("pdfplumber", "pypdf")},
        "status": "needs_review",
        "pages": pages,
        "summary": {"page_count": count, "accounted_pages": len(pages),
                    "failed_pages": sum(p["status"] == "failed" for p in pages),
                    "eligible_pages": 0,
                    "flag_counts": dict(Counter(f for p in pages for f in p["flags"]))},
        "limitations": ["Native extraction only; OCR is not implemented.",
                        "Reading order, table semantics, and chemistry notation need human review.",
                        "Raster regions may contain text, tables, figures, or mixed content.",
                        "No page is approved for the answer index by this baseline.",
                        "This experimental parser does not provide production process isolation."],
    }


def render_previews(path: Path, report: dict, output: Path, renderer: str,
                    page_numbers=DEFAULT_PREVIEWS) -> None:
    """Render at most four bounded previews. A render error cannot erase extraction."""
    if len(page_numbers) > 4:
        raise InspectionError("At most four preview pages are allowed in this experiment.")
    for page in report["pages"]:
        if page["page_number"] not in page_numbers:
            continue
        stem = output / f"page-{page['page_number']:03d}"
        try:
            subprocess.run([renderer, "-f", str(page["page_number"]), "-l",
                            str(page["page_number"]), "-scale-to", "1100", "-jpeg",
                            "-singlefile", str(path.resolve()), str(stem.resolve())],
                           check=True, capture_output=True, timeout=30)
            preview = stem.with_suffix(".jpg")
            if not preview.exists() or preview.stat().st_size > 2 * MIB:
                raise InspectionError("Preview missing or exceeds its 2 MiB limit.")
            page["preview"] = preview.name
        except (OSError, subprocess.SubprocessError, InspectionError) as error:
            page["flags"].append("preview_render_failed")
            page["preview_error_type"] = type(error).__name__


def write_report(report: dict, output: Path) -> None:
    from .report import render_html

    (output / "inspection.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    (output / "index.html").write_text(render_html(report), encoding="utf-8")
    total = sum(f.stat().st_size for f in output.iterdir() if f.is_file())
    if total > MAX_OUTPUT_BYTES:
        raise InspectionError("Generated report exceeds the 8 MiB experiment limit.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--manifest", type=Path, default=Path("ingestion/samples/drive_inventory.json"))
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--out", type=Path, required=True, help="New output directory; never overwritten")
    parser.add_argument("--renderer", help="Path to pdftoppm; omit for a text-only report")
    args = parser.parse_args(argv)
    try:
        source = registered_source(json.loads(args.manifest.read_text(encoding="utf-8")), args.source_id)
        report = inspect_document(args.pdf, source)
        args.out.mkdir(parents=True, exist_ok=False)
        if args.renderer:
            render_previews(args.pdf, report, args.out, args.renderer)
        report["summary"]["flag_counts"] = dict(Counter(f for p in report["pages"] for f in p["flags"]))
        write_report(report, args.out)
        print(json.dumps({"report": str(args.out / "index.html"), "summary": report["summary"]}))
        return 0
    except (InspectionError, OSError, ValueError) as error:
        parser.exit(2, f"Inspection failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
