"""Measure bounded job runs and source-scoped anchors without approving content."""

import argparse
import json
from pathlib import Path
import sqlite3
import time

from .jobs import JobStore, DEFAULT_DB
from .inspect_pdf import InspectionError
from .ocr import text_in_box
from .unit_review import canonical, require, sha, normalized


def evaluate(snapshot, challenge):
    require(challenge.get("schema_version")==1 and challenge.get("kind")=="ingestion_anchor_challenge"
            and challenge.get("split")=="development_diagnostic", "Unsupported diagnostic challenge.")
    require(challenge["source_id"]==snapshot["source"]["id"] and challenge["document_id"]==snapshot["document_id"],
            "Challenge source or document fingerprint differs.")
    require(isinstance(challenge["cases"],list) and 1<=len(challenge["cases"])<=100,"Use 1–100 source anchors.")
    units={u["number"]:u for u in snapshot["units"]};raw={u["unit_number"]:u for u in snapshot["results"]}
    seen=set();results=[]
    for case in challenge["cases"]:
        require(set(case)=={"id","unit_number","bbox","expected"} and isinstance(case["id"],str)
                and case["id"] not in seen,"Invalid or duplicate challenge ID.")
        seen.add(case["id"]);number=case["unit_number"]
        require(type(number) is int and number in units,"Anchor refers to an unselected source unit.")
        bounds=normalized(case["bbox"])
        require(bounds is not None and isinstance(case["expected"],str) and 0<len(case["expected"].strip())<=500,
                "Anchor needs a source rectangle and nonempty bounded text.")
        unit=raw.get(number);methods={}
        for method in ("native","ocr"):
            text="";spatial="unavailable";observed=""
            if unit:
                if method=="native" and "native" in unit:
                    native=unit["native"];width,height=unit["width"],unit["height"]
                    words=[{"text":w["text"],"bbox":[w["bbox"][0]/width,w["bbox"][1]/height,w["bbox"][2]/width,w["bbox"][3]/height]} for w in native["words"]]
                    text=native["native_text"];spatial="checked";observed=text_in_box(words,bounds)
                elif method=="ocr" and unit.get("ocr",{}).get("status")=="recognized_unverified":
                    ocr=unit["ocr"];text=ocr["text"]
                    spatial="checked" if ocr.get("coordinate_mapping_verified") else "mapping_unverified"
                    if spatial=="checked":observed=text_in_box(ocr["words"],bounds)
            expected=" ".join(case["expected"].split())
            methods[method]={"spatial_status":spatial,"spatial_match":expected in " ".join(observed.split()) if spatial=="checked" else None,
                             "region_text":observed,"unit_literal_present":expected in " ".join(text.split())}
        results.append({**case,"methods":methods})
    return {"cases":results,"challenge_sha256":sha(challenge),"held_out":False,"eligible_for_answer_index":False,
            "scope":"Case-sensitive source anchors; whitespace collapsed only. Unit literal presence is not spatial or scientific correctness.",
            "summary":{m:{"anchors":len(results),"spatial_matches":sum(r["methods"][m]["spatial_match"] is True for r in results),
                           "spatial_unavailable":sum(r["methods"][m]["spatial_match"] is None for r in results),
                           "unit_literal_present":sum(r["methods"][m]["unit_literal_present"] for r in results)} for m in ("native","ocr")}}


def run(store, source, units, output, *, drive_source_id=None, modes=("disabled","windows"), challenge=None, retry_failed=False):
    output=Path(output).resolve()
    require(not output.exists(),"Benchmark output exists; choose a new folder.")
    require(1<=len(modes)<=2 and len(set(modes))==len(modes) and set(modes)<={"disabled","windows"},"Invalid benchmark modes.")
    output.mkdir(parents=True);runs=[]
    for mode in modes:
        started=time.perf_counter()
        job=store.create(source,units=units,drive_source_id=drive_source_id,config={"ocr":mode,"language":"en-US"})
        before=store.status(job);created=time.perf_counter()
        store.run(job,retry_failed=retry_failed);finished=time.perf_counter()
        snapshot=store.export(job,output/mode)
        rows=[]
        for unit in snapshot["units"]:
            raw=next((r for r in snapshot["results"] if r["unit_number"]==unit["number"]),None)
            rows.append({"number":unit["number"],"state":unit["state"],"attempts":unit["attempts"],"error":unit["error"],
                         "native_characters":len(raw.get("native",{}).get("native_text","")) if raw else None,
                         "ocr_characters":len(raw.get("ocr",{}).get("text") or "") if raw else None,
                         "issues":raw["issues"] if raw else [],"checkpoint_sha256":unit["sha256"]})
        runs.append({"job_id":job,"mode":mode,"state":snapshot["state"],"create_seconds":round(created-started,4),
                     "run_seconds":round(finished-created,4),"previously_saved_units":sum(u["state"]=="succeeded" for u in before["units"]),
                     "retained_export_bytes":sum(p.stat().st_size for p in (output/mode).rglob('*') if p.is_file()),"units":rows,
                     "evaluation":evaluate(snapshot,challenge) if challenge else None})
    report={"schema_version":1,"kind":"ingestion_job_benchmark","source":snapshot["source"],"document_id":snapshot["document_id"],
            "runs":runs,"eligible_for_answer_index":False,"held_out":False,
            "limitations":["Timings include this host and cache state; reused checkpoints are explicitly counted.",
                           "Memory, manual correction effort, complete transcription accuracy, and Android performance are not measured.",
                           "A saved unit or recovered anchor never approves source content."]}
    (output/"benchmark.json").write_text(canonical(report),encoding="utf-8")
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("source",type=Path)
    parser.add_argument("--db",type=Path,default=DEFAULT_DB);parser.add_argument("--units",nargs="+",type=int,required=True)
    parser.add_argument("--out",type=Path,required=True);parser.add_argument("--drive-source-id")
    parser.add_argument("--modes",nargs="+",choices=("disabled","windows"),default=["disabled","windows"])
    parser.add_argument("--challenge",type=Path);parser.add_argument("--retry-failed",action="store_true");args=parser.parse_args()
    try:
        challenge=None
        if args.challenge:
            require(args.challenge.stat().st_size<=128*1024,"Challenge exceeds 128 KiB.")
            challenge=json.loads(args.challenge.read_text(encoding="utf-8"))
        report=run(JobStore(args.db),args.source,args.units,args.out,drive_source_id=args.drive_source_id,modes=args.modes,challenge=challenge,retry_failed=args.retry_failed)
        print(json.dumps({"runs":[{k:r[k] for k in ("job_id","mode","state","run_seconds","previously_saved_units")} for r in report["runs"]],"eligible_for_answer_index":False}))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as error:parser.exit(2,f"Benchmark failed: {error}\n")


if __name__=="__main__":main()
