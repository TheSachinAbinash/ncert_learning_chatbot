"""Package the measured OCR experiments as an offline review workspace."""

import argparse
import copy
import json
import re
from pathlib import Path

from .inspect_pdf import InspectionError, MIB, registered_source
from .review import review_targets
from .structures import DEFAULT_ANNOTATIONS, MAX_OUTPUT_BYTES, build_manifest
from .evaluate_structures import evaluate

REPORTS = (("Chemistry", "chemistry"), ("Physics", "physics"), ("Biology", "biology-content"))


def load_documents(root, manifest_path=Path("ingestion/samples/drive_inventory.json"), *, retain_words=False):
    root = Path(root).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    documents = []
    for subject, directory in REPORTS:
        path = (root / directory / "recovery.json").resolve()
        if not path.is_relative_to(root):
            raise InspectionError("Experiment path escaped its root.")
        report = json.loads(path.read_text(encoding="utf-8"))
        source = registered_source(manifest, report["source"]["id"])
        if report["source"]["url"] != source["url"]:
            raise InspectionError("Report source URL differs from the registered source.")
        if source.get("sha256") and report["document_id"] != f"sha256:{source['sha256']}":
            raise InspectionError("Report fingerprint differs from the registered original.")
        report = copy.deepcopy(report)
        report.update(subject=subject, asset_prefix=directory)
        for page in report["pages"]:
            preview = page["preview"]
            if not re.fullmatch(r"page-\d{3}\.jpg", preview):
                raise InspectionError("Unexpected source preview name.")
            asset = (root / directory / preview).resolve()
            if not asset.is_relative_to(root) or not asset.is_file():
                raise InspectionError("Source preview missing or outside the experiment root.")
            page["native"].pop("characters", None)
            if not retain_words:
                page["native"].pop("words", None)
            page["native"].pop("reference_text", None)
            for candidate in page["candidates"]:
                candidate.pop("words", None)
        if subject == "Biology":
            report["discovery_note"] = "Sampling note: Biology content begins at PDF page 7. The cover and Hindi front matter were inspected separately and excluded from this content comparison. English OCR is not a valid Hindi transcription."
        documents.append(report)
    return documents


def build_workspace(root, manifest_path=Path("ingestion/samples/drive_inventory.json"), *, annotations_path=DEFAULT_ANNOTATIONS):
    root = Path(root).resolve()
    documents = load_documents(root, manifest_path, retain_words=True)
    annotations = None
    if annotations_path is not None:
        if Path(annotations_path).stat().st_size > 128 * 1024:
            raise InspectionError("Annotation file exceeds 128 KiB.")
        annotations = json.loads(Path(annotations_path).read_text(encoding="utf-8"))
    structures = build_manifest(documents, annotations)
    diagnostic = None
    checks_path = root / "structure-checks.json"
    if checks_path.is_file():
        if checks_path.stat().st_size > MAX_OUTPUT_BYTES:
            raise InspectionError("Structure diagnostics exceed 2 MiB.")
        diagnostic = evaluate(structures, json.loads(checks_path.read_text(encoding="utf-8")))
    for document in documents:
        for page in document["pages"]:
            page["native"].pop("words", None)
    encoded_structures = json.dumps(structures, ensure_ascii=False, separators=(",", ":"))
    if len(encoded_structures.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise InspectionError("Structured output exceeds 2 MiB.")
    payload = json.dumps({"documents": documents, "review_targets": review_targets(documents),
        "structure_manifest": structures, "structure_evaluation": diagnostic}, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    templates = Path(__file__).with_name("ui")
    html = (templates / "index.html").read_text(encoding="utf-8")
    if html.count("__INSPECTION_DATA__") != 1:
        raise InspectionError("Workspace template data slot is ambiguous.")
    (root / "index.html").write_text(html.replace("__INSPECTION_DATA__", payload), encoding="utf-8")
    (root / "structures.json").write_text(encoded_structures, encoding="utf-8")
    if diagnostic is not None:
        (root / "structure-evaluation.json").write_text(json.dumps(diagnostic, ensure_ascii=False,
            separators=(",", ":")), encoding="utf-8")
    for name in ("workbench.css", "review-store.js", "structure-view.js", "workbench.js"):
        (root / name).write_text((templates / name).read_text(encoding="utf-8"), encoding="utf-8")
    total = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    if total > 8 * MIB:
        raise InspectionError("Review workspace exceeds the 8 MiB retained-output budget.")
    return {"path": str(root / "index.html"), "sampled_content_pages": sum(len(d["pages"]) for d in documents),
            "source_documents": len(documents), "retained_bytes": total}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(build_workspace(args.root)))
    except (InspectionError, OSError, ValueError) as error:
        parser.exit(2, f"Workspace build failed: {error}\n")


if __name__ == "__main__":
    main()
