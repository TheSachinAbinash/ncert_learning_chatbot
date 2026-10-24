"""Package read-only import-job snapshots without a server or original copies."""

import argparse
import json
import sqlite3
from pathlib import Path

from .inspect_pdf import InspectionError, MIB
from .jobs import JobStore
from .render_slides import load_renderings
from .unit_review import build_bundle,empty_session,validate_session
from .content_pack import source_material
from .review import read_json
from .review_contract import browser_contract


def build_workspace(store, jobs, output, *, renderings_root=None, session_path=None, runner=None):
    if not 1 <= len(jobs) <= 10 or len(jobs) != len(set(jobs)):
        raise InspectionError("Select between 1 and 10 distinct jobs.")
    # Check identifiers before creating output paths; export locks each job in turn.
    for job in jobs:
        store.status(job)
    output = Path(output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    snapshots = [store.export(job,output/job) for job in jobs]
    renderings=load_renderings(renderings_root,snapshots,output) if renderings_root else {}
    bundle=build_bundle(snapshots,renderings)
    blobs={}
    for job in snapshots:
        for unit in job["results"]:
            for asset in unit["assets"]:
                relative=f"{job['job_id']}/{asset['name']}";blobs[relative]=(output/relative).read_bytes()
    for record in renderings.values():blobs[record["preview"]]=(output/record["preview"]).read_bytes()
    material=source_material(snapshots,bundle,blobs,renderings)
    session=read_json(session_path) if session_path else empty_session(bundle)
    validate_session(session,bundle)
    payload = json.dumps({"schema_version":1,"kind":"job_source_review_workspace","store_path":store.path.as_posix(),
                         "runner":runner,"jobs":snapshots,"review_bundle":bundle,"review_session":session,"pack_source":material},ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e")
    ui = Path(__file__).with_name("ui")
    template = (ui/"jobs.html").read_text(encoding="utf-8")
    if template.count("__JOB_DATA__") != 1:
        raise InspectionError("Ambiguous job-workspace data slot.")
    html = template.replace("__JOB_DATA__",payload)
    assets = {name:(ui/name).read_bytes() for name in ("workbench.css","jobs.css","review-store.js","unit-policy.js","source-pack.js","unit-review-ui.js","jobs-view.js")}
    assets['review-contract.js']=browser_contract()
    retained = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    total = retained + len(html.encode("utf-8")) + sum(len(b) for b in assets.values())
    if total > 8*MIB:
        raise InspectionError("Job workspace exceeds its 8 MiB retained-output budget; export fewer jobs.")
    for name,data in assets.items(): (output/name).write_bytes(data)
    # Write the entry point last so an incomplete export never looks ready.
    (output/"index.html").write_text(html,encoding="utf-8")
    return {"path":str(output/"index.html"),"jobs":len(jobs),"retained_bytes":total}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path("output/ingestion/jobs.sqlite3"))
    parser.add_argument("--jobs",nargs="+",required=True);parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--renderings",type=Path);parser.add_argument("--session",type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(build_workspace(JobStore(args.db),args.jobs,args.out,renderings_root=args.renderings,session_path=args.session)))
    except (InspectionError,OSError,ValueError,sqlite3.Error) as error:
        parser.exit(2,f"Job workspace failed: {error}\n")


if __name__ == "__main__": main()
