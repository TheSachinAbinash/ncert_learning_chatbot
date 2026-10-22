"""Reproducible, small original import fixtures. Never accesses Google Drive."""

import argparse
import json
import sqlite3
from pathlib import Path

from .fixtures import write_fixtures
from .inspect_pdf import InspectionError
from .job_workspace import build_workspace
from .jobs import DEFAULT_DB, JobStore
from .render_slides import render_job


def prepare(root, image_ocr="disabled", db=DEFAULT_DB):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=False)
    paths=write_fixtures(root/"inputs");store=JobStore(db)
    jobs={path.suffix[1:]:store.create(path,config={"ocr":image_ocr if path.suffix==".png" else "disabled","language":"en-US"}) for path in paths}
    record={"fixture_kind":"original_synthetic_parser_inputs","db":str(store.path),"jobs":jobs}
    (root/"demo.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record


def run(root, render_slides=False):
    root=Path(root).resolve();record=json.loads((root/"demo.json").read_text(encoding="utf-8"));store=JobStore(record["db"])
    before=store.run(record["jobs"]["pdf"],max_units=1)
    after=store.run(record["jobs"]["pdf"])
    if before["units"][0]["sha256"]!=after["units"][0]["sha256"] or after["units"][0]["attempts"]!=1:
        raise InspectionError("Demo resume unexpectedly replaced its completed PDF checkpoint.")
    results={"pdf":after,"pptx":store.run(record["jobs"]["pptx"]),"png":store.run(record["jobs"]["png"])}
    renderings=None
    if render_slides:
        renderings=root/"renderings"
        render_job(store,record["jobs"]["pptx"],renderings/record["jobs"]["pptx"])
    report=build_workspace(store,list(record["jobs"].values()),root/"workspace",renderings_root=renderings)
    verification={"pdf_first_checkpoint_unchanged":True,"pdf_unit_attempts":[u["attempts"] for u in after["units"]],
                  "states":{kind:r["state"] for kind,r in results.items()},"eligible_for_answer_index":False,**report}
    (root/"verification.json").write_text(json.dumps(verification,indent=2),encoding="utf-8")
    return verification


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="action",required=True)
    command=commands.add_parser("prepare");command.add_argument("root",type=Path)
    command.add_argument("--image-ocr",choices=("disabled","windows"),default="disabled")
    command=commands.add_parser("run");command.add_argument("root",type=Path)
    command.add_argument("--render-slides",action="store_true",help="Use installed LibreOffice for full-slide source previews.")
    args=parser.parse_args()
    try:
        print(json.dumps(prepare(args.root,args.image_ocr) if args.action=="prepare" else run(args.root,args.render_slides)))
    except (InspectionError,OSError,ValueError,sqlite3.Error) as error:
        parser.exit(2,f"Import demonstration failed: {error}\n")


if __name__ == "__main__": main()
