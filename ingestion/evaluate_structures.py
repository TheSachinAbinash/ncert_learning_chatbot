"""Evaluate source-scoped diagnostic checks without silently fixing notation."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .inspect_pdf import InspectionError
from .structures import MAX_OUTPUT_BYTES, box, require


def overlap_ratio(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union if union else 0


def evaluate(manifest, gold):
    require(manifest.get("schema_version") == 1 and manifest.get("kind") == "source_structure_candidates"
            and manifest.get("eligible_for_answer_index") is False, "Unsupported or falsely eligible structure manifest.")
    require(gold.get("schema_version") == 1 and gold.get("split") == "development_diagnostic"
            and isinstance(gold.get("checks"), list) and 1 <= len(gold["checks"]) <= 200,
            "Use a nonempty, explicitly labeled development diagnostic set (at most 200 checks).")
    pages = {}
    for document in manifest["documents"]:
        for page in document["pages"]:
            key = (document["source"]["id"], document["document_id"], page["page_number"])
            require(key not in pages, "Duplicate evaluation source page.")
            pages[key] = page
    seen, results = set(), []
    for check in gold["checks"]:
        require(isinstance(check.get("id"), str) and check["id"] not in seen, "Duplicate or invalid check ID.")
        seen.add(check["id"])
        key = (check["source_id"], check["document_id"], check["page_number"])
        require(key in pages, "Diagnostic refers to an unknown source, stale fingerprint or unsampled page.")
        page = pages[key]
        kind = check["kind"]
        require(kind in {"cell_text", "cell_symbol", "table_shape", "figure_region", "caption_text"},
                "Unsupported structure diagnostic kind.")
        records = page["visual_regions"] if kind in {"figure_region", "caption_text"} else page["tables"]
        matches = [r for r in records if r["id"] == check["target_id"]]
        require(len(matches) <= 1, "Ambiguous diagnostic target.")
        target = matches[0] if matches else None
        matched, observed, reason = False, None, "target_not_recovered"
        if kind in {"cell_text", "cell_symbol", "caption_text"}:
            require(isinstance(check.get("expected"), str) and 0 < len(check["expected"]) <= 500,
                    "Text diagnostics need a nonempty bounded transcription.")
        if kind in {"cell_text", "cell_symbol"}:
            require(all(type(check.get(k)) is int and check[k] >= 0 for k in ("row", "column")),
                    "Invalid diagnostic cell position.")
            cells = [c for c in (target["cells"] if target else [])
                     if (c["row"], c["column"]) == (check["row"], check["column"])]
            require(len(cells) <= 1, "Ambiguous diagnostic cell.")
            value = cells[0] if cells else None
            if value:
                observed = value["text"]
                if observed is not None and value["text_state"] not in {"failed", "not_extracted", "missing_slot", "native_null"}:
                    matched = (" ".join(check["expected"].split()) == " ".join(observed.split())
                               if kind == "cell_text" else check["expected"] in observed)
                    reason = "matched" if matched else "notation_or_text_mismatch"
                else:
                    reason = "cell_not_transcribed"
        elif kind == "table_shape":
            require(isinstance(check.get("expected"), list) and len(check["expected"]) == 2
                    and all(type(v) is int and v > 0 for v in check["expected"]), "Invalid expected table shape.")
            if target:
                observed = [target["rows"], target["columns"]]
                matched = observed == check["expected"]
                reason = "matched" if matched else "shape_mismatch"
        elif kind == "figure_region":
            expected = box(check["expected_bbox"], page["width_points"], page["height_points"])
            threshold = check.get("minimum_iou", .9)
            require(type(threshold) in (int, float) and 0 < threshold <= 1, "Invalid figure overlap threshold.")
            if target:
                observed = {"role": target["role"], "bbox": target["bbox"], "iou": overlap_ratio(target["bbox"], expected)}
                matched = target["role"] == "figure" and observed["iou"] >= threshold
                reason = "matched" if matched else "role_or_region_mismatch"
        elif target and target.get("caption"):
            observed = target["caption"]["text"]
            matched = " ".join(observed.split()) == " ".join(check["expected"].split())
            reason = "matched" if matched else "caption_mismatch"
        results.append({"id": check["id"], "kind": kind, "matched": matched, "reason": reason, "observed": observed})
    kinds = Counter(r["kind"] for r in results)
    return {"schema_version": 1, "kind": "structure_diagnostic_result", "split": "development_diagnostic",
        "held_out": False, "cases": results, "eligible_for_answer_index": False,
        "summary": {"checks": len(results), "matched": sum(r["matched"] for r in results),
            "unmatched": sum(not r["matched"] for r in results),
            "by_kind": {kind: {"matched": sum(r["matched"] for r in results if r["kind"] == kind), "total": count}
                        for kind, count in sorted(kinds.items())}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--checks", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        require(all(p.stat().st_size <= MAX_OUTPUT_BYTES for p in (args.manifest, args.checks)),
                "Diagnostic input exceeds 2 MiB.")
        result = evaluate(json.loads(args.manifest.read_text(encoding="utf-8")),
                          json.loads(args.checks.read_text(encoding="utf-8")))
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        require(len(encoded.encode("utf-8")) <= MAX_OUTPUT_BYTES, "Diagnostic output exceeds 2 MiB.")
        if args.out:
            with args.out.open("x", encoding="utf-8") as stream:
                stream.write(encoded)
        print(json.dumps({**result["summary"], "held_out": False, "eligible_for_answer_index": False}))
    except (InspectionError, OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Structure evaluation failed: {error}\n")


if __name__ == "__main__":
    main()
