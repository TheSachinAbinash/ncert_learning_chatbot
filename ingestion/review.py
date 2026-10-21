"""Source-bound correction overlays. Validation never grants answer eligibility."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from .inspect_pdf import InspectionError

MAX_BYTES = 2 * 1024 * 1024
STATES = {"needs_correction", "corrected_pending_review", "verified_text", "excluded"}
IDENTITY = {"source_id", "document_id", "page_number", "region_id", "base_text_sha256", "region_sha256"}
RECORD_FIELDS = IDENTITY | {"revisions", "eligible_for_answer_index"}
REVISION_FIELDS = {"revision", "state", "text", "reason", "reviewer", "updated_at", "checks",
                   "eligible_for_answer_index"}


def review_key(target):
    return json.dumps([target[k] for k in ("source_id", "document_id", "page_number", "region_id")],
                      ensure_ascii=False, separators=(",", ":"))


def review_targets(documents):
    """Derive identities from immutable measured reports, not from imported review JSON."""
    targets = []
    seen = set()
    for document in documents:
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", document["document_id"]):
            raise InspectionError("Invalid source fingerprint for review.")
        for page in document["pages"]:
            native = {"id": "native", "method": "native", "text": page["native"]["native_text"],
                      "bbox": [0, 0, page["width_points"], page["height_points"]]}
            for candidate in [native, *page["candidates"]]:
                text = candidate.get("text", "")
                target = {"source_id": document["source"]["id"], "document_id": document["document_id"],
                          "page_number": page["page_number"], "region_id": candidate["id"],
                          "base_text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                          "text": text, "method": candidate["method"], "bbox": candidate["bbox"],
                          "reviewable": candidate.get("status") != "failed" and bool(text.strip())}
                geometry = {k: target[k] for k in ("method", "bbox", "reviewable")}
                target["region_sha256"] = hashlib.sha256(json.dumps(geometry, sort_keys=True,
                    separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
                key = review_key(target)
                if key in seen:
                    raise InspectionError("Duplicate review region identity.")
                seen.add(key)
                targets.append(target)
    return targets


def _require(condition, message):
    if not condition:
        raise InspectionError(message)


def validate_reviews(payload, targets):
    """Reject an entire import on stale, unknown, malformed or falsely eligible records."""
    try:
        size = len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except (UnicodeError, TypeError) as error:
        raise InspectionError("Invalid review JSON or Unicode.") from error
    _require(size <= MAX_BYTES, "Review file exceeds 2 MiB.")
    _require(isinstance(payload, dict) and set(payload) == {"schema_version", "kind", "records"}
             and type(payload["schema_version"]) is int and payload["schema_version"] == 1
             and payload["kind"] == "extraction_review_overlays", "Unsupported review format.")
    records = payload["records"]
    _require(isinstance(records, list) and len(records) <= 250, "Invalid review record count.")
    index = {review_key(t): t for t in targets}
    seen = set()
    for record in records:
        _require(isinstance(record, dict) and set(record) == RECORD_FIELDS, "Invalid review record fields.")
        _require(type(record["page_number"]) is int and record["eligible_for_answer_index"] is False,
                 "Review cannot grant answer eligibility.")
        key = review_key(record)
        _require(key in index and key not in seen, "Unknown or duplicate review region.")
        seen.add(key)
        target = index[key]
        _require(all(record[k] == target[k] for k in IDENTITY), "Stale extraction: text or source region differs.")
        revisions = record["revisions"]
        _require(isinstance(revisions, list) and 1 <= len(revisions) <= 50, "Invalid revision count.")
        previous_time = None
        for number, revision in enumerate(revisions, 1):
            _require(isinstance(revision, dict) and set(revision) == REVISION_FIELDS, "Invalid revision fields.")
            _require(type(revision["revision"]) is int and revision["revision"] == number
                     and isinstance(revision["state"], str) and revision["state"] in STATES
                     and revision["eligible_for_answer_index"] is False, "Invalid review state or sequence.")
            for field, limit in (("text", 20000), ("reason", 2000), ("reviewer", 80)):
                value = revision[field]
                _require(isinstance(value, str) and len(value) <= limit, f"Invalid review {field}.")
                # Reject invalid Unicode so browser and Python fingerprints agree.
                _require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "Invalid Unicode in review.")
            _require(bool(revision["reviewer"].strip()), "Reviewer name is required.")
            stamp = revision["updated_at"]
            _require(isinstance(stamp, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", stamp)),
                     "Invalid revision timestamp.")
            try:
                parsed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ")
            except ValueError as error:
                raise InspectionError("Invalid revision timestamp.") from error
            _require(previous_time is None or parsed >= previous_time, "Revision timestamps go backwards.")
            previous_time = parsed
            checks = revision["checks"]
            _require(isinstance(checks, dict) and set(checks) == {"compared_with_source", "text_complete_for_region"}
                     and all(type(v) is bool for v in checks.values()), "Invalid verification checks.")
            if revision["state"] == "verified_text":
                _require(target["reviewable"] and bool(revision["text"].strip()) and all(checks.values()),
                         "Text verification requires a readable candidate and both source checks.")
            else:
                _require(not any(checks.values()), "Only verified text can carry verification checks.")
            if revision["state"] in {"needs_correction", "excluded"}:
                _require(bool(revision["reason"].strip()), "This review state requires a reason.")
    return records


def read_json(path):
    _require(path.stat().st_size <= MAX_BYTES, "Review file exceeds 2 MiB.")
    # Duplicate JSON keys can otherwise hide conflicting claims.
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            _require(key not in result, "Duplicate JSON field.")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviews", type=Path)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    try:
        # Re-read registered, fingerprint-checked experiments. Never trust an imported target list.
        from .build_workspace import load_documents
        records = validate_reviews(read_json(args.reviews), review_targets(load_documents(args.workspace)))
        counts = {state: sum(r["revisions"][-1]["state"] == state for r in records) for state in sorted(STATES)}
        print(json.dumps({"valid": True, "reviewed_regions": len(records), "states": counts,
                          "eligible_for_answer_index": False}))
    except (InspectionError, OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Review validation failed: {error}\n")


if __name__ == "__main__":
    main()
