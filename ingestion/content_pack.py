"""Portable source packs. Reviewed transcription never implies answer approval."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .inspect_pdf import InspectionError,MIB
from .jobs import DEFAULT_DB,JobStore
from .render_slides import load_renderings
from .review import read_json,review_key
from .unit_review import build_bundle,canonical,empty_session,require,sha,validate_session
from .review_contract import SCHEMA_VERSION

MAX_PACK_BYTES=8*MIB


def source_material(snapshots,bundle,assets,renderings=None):
    require(sum(len(b) for b in assets.values())<=4*MIB,"Pack assets exceed 4 MiB; select fewer units.")
    # JSON strings preserve checkpoint byte canonicalization across Python/JavaScript (e.g. 1.0 versus 1).
    material={"schema_version":SCHEMA_VERSION,"kind":"job_review_source_material","bundle_json":canonical(bundle),
        "job_snapshots_json":[canonical(j) for j in snapshots],"renderings_json":canonical(renderings or {}),
        "assets":[{"path":path,"sha256":hashlib.sha256(data).hexdigest(),"data_base64":base64.b64encode(data).decode("ascii")}
                  for path,data in sorted(assets.items())]}
    require(len(canonical(material).encode("utf-8"))<=MAX_PACK_BYTES,"Pack source material exceeds 8 MiB.")
    return material


def collect_source(store,jobs,renderings_root=None):
    snapshots=[];assets={}
    require(1<=len(jobs)<=10 and len(jobs)==len(set(jobs)),"Select 1–10 distinct source jobs.")
    for job in jobs:
        snapshot,blobs=store.snapshot(job);snapshots.append(snapshot)
        assets.update({f"{job}/{name}":data for name,data in blobs.items()})
    renderings=load_renderings(renderings_root,snapshots) if renderings_root else {}
    for record in renderings.values():
        data=(Path(renderings_root)/record["preview"]).read_bytes()
        require(hashlib.sha256(data).hexdigest()==record["sha256"],"Rendering changed during pack collection.")
        assets[record["preview"]]=data
    bundle=build_bundle(snapshots,renderings)
    return source_material(snapshots,bundle,assets,renderings)


def validate_source(material):
    fields={"schema_version","kind","bundle_json","job_snapshots_json","renderings_json","assets"}
    require(isinstance(material,dict) and set(material)==fields and type(material["schema_version"]) is int and material["schema_version"]==SCHEMA_VERSION
            and material["kind"]=="job_review_source_material","Unsupported pack source material; reproject checkpoints into a version-2 workspace.")
    require(len(canonical(material).encode("utf-8"))<=MAX_PACK_BYTES,"Pack source material exceeds 8 MiB.")
    require(isinstance(material["job_snapshots_json"],list) and all(isinstance(j,str) for j in material["job_snapshots_json"])
            and isinstance(material["renderings_json"],str) and isinstance(material["bundle_json"],str),"Invalid pack source JSON fields.")
    snapshots=[json.loads(j) for j in material["job_snapshots_json"]];renderings=json.loads(material["renderings_json"])
    require(isinstance(renderings,dict),"Invalid pack source renderings.")
    require(1<=len(snapshots)<=10,"Invalid pack source count.")
    def no_approval(value):
        if isinstance(value,dict):
            require(value.get("eligible_for_answer_index",False) is False,"Source material falsely grants answer eligibility.")
            for child in value.values():no_approval(child)
        elif isinstance(value,list):
            for child in value:no_approval(child)
    no_approval(snapshots);no_approval(renderings)
    expected={f"{job['job_id']}/{asset['name']}":asset["sha256"] for job in snapshots for unit in job["results"] for asset in unit["assets"]}
    for record in renderings.values():expected[record["preview"]]=record["sha256"]
    seen=set()
    require(isinstance(material["assets"],list) and len(material["assets"])<=800,"Invalid pack asset count.")
    total=0
    for asset in material["assets"]:
        require(isinstance(asset,dict) and set(asset)=={"path","sha256","data_base64"},"Invalid pack asset fields.")
        path=asset["path"]
        require(isinstance(path,str) and bool(re.fullmatch(r"[0-9a-f]{32}/(?:unit-\d{3}(?:-image-\d{2})?|render-\d{3})\.jpg",path))
                and path not in seen and path in expected,"Unknown, duplicate or unsafe pack asset path.")
        seen.add(path)
        try:data=base64.b64decode(asset["data_base64"],validate=True)
        except (ValueError,TypeError) as error:raise InspectionError("Invalid pack asset encoding.") from error
        total+=len(data)
        require(len(data)<=2*MIB and total<=4*MIB and hashlib.sha256(data).hexdigest()==asset["sha256"]==expected[path],"Pack asset checksum or byte limit failed.")
    require(seen==set(expected),"Pack source assets are missing.")
    bundle=build_bundle(snapshots,renderings)
    require(bundle==json.loads(material["bundle_json"]),"Pack review bundle differs from its saved source checkpoints.")
    return bundle


def entries_for(bundle,session,report):
    latest={review_key(r):r["revisions"][-1] for r in session["text_reviews"]["records"]}
    decisions={r["unit_key"]:r for r in session["unit_decisions"]["records"]}
    targets={review_key(t):t for t in bundle["targets"]};rows={r["unit_key"]:r for r in report};entries=[];excluded=[]
    for unit in bundle["units"]:
        row=rows[unit["key"]]
        if row["state"]=="excluded":
            excluded.append({"unit_key":unit["key"],"reason":decisions[unit["key"]]["reason"]});continue
        texts=[]
        for key in unit["targets"]:
            revision=latest.get(key)
            if revision and revision["state"]=="verified_text":
                target=targets[key]
                texts.append({"target_key":key,"text":revision["text"],"raw_text":target["text"],"bbox":target["bbox"],
                              "context":target["context"],"reviewer":revision["reviewer"],"revision":revision["revision"],
                              "eligible_for_answer_index":False})
        chosen=set(decisions.get(unit["key"],{}).get("selected_visuals",[]))
        entries.append({"unit_key":unit["key"],"source_id":unit["source"]["id"],"document_id":unit["document_id"],
            "source_unit_number":unit["unit_number"],"source_kind":unit["kind"],"source_preview":unit["preview"],
            "source_visibility":unit['source_visibility'],"hidden_source_included":decisions.get(unit['key'],{}).get('include_hidden_source',False),
            "checkpoint_sha256":unit["checkpoint_sha256"],"readiness":row["state"],"text_spans":texts,
            "figures":[v for v in unit["visuals"] if v["id"] in chosen],"raw_table_candidates":unit["tables"],
            "source_authority":"unverified","eligible_for_answer_index":False})
    return entries,excluded


def build_pack(material,session,*,title,version,mode="draft"):
    require(isinstance(title,str) and 0<len(title.strip())<=120,"Pack title must be 1–120 characters.")
    require(isinstance(version,str) and bool(re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)",version)),"Pack version must use MAJOR.MINOR.PATCH.")
    require(mode in {"draft","reviewed"},"Pack mode must be draft or reviewed.")
    bundle=validate_source(material);report=validate_session(session,bundle)
    if mode=="reviewed":
        require(all(r["state"] in {"ready_for_pack","excluded"} for r in report),"Reviewed pack blocked: selected units still need source/text/structure review.")
        require(any(r["state"]=="ready_for_pack" for r in report),"Reviewed pack needs at least one included reviewed unit.")
    entries,excluded=entries_for(bundle,session,report)
    identity={"title":title.strip(),"version":version,"mode":mode,"bundle_sha256":bundle["bundle_sha256"],"session":session}
    result={"schema_version":SCHEMA_VERSION,"kind":"ncert_source_pack","title":title.strip(),"version":version,"mode":mode,
        "content_id":"sha256:"+sha(identity),"source_material":material,"review_session":session,
        "readiness":report,"entries":entries,"excluded_units":excluded,"eligible_for_answer_index":False,
        "answer_policy":"not_approved_for_answers"}
    require(len(canonical(result).encode("utf-8"))<=MAX_PACK_BYTES,"Portable pack exceeds 8 MiB; select fewer units.")
    return result


def validate_pack(pack):
    if isinstance(pack,dict) and pack.get('kind')=='ncert_canonical_source_pack':
        from .canonical_content import validate_canonical_pack
        validate_canonical_pack(pack)
        return {'valid':True,'mode':pack['mode'],'content_id':pack['content_id'],'canonical_content_version':1,
                'blocks':len(pack['content']['blocks']),'eligible_for_answer_index':False}
    fields={"schema_version","kind","title","version","mode","content_id","source_material","review_session","readiness",
            "entries","excluded_units","eligible_for_answer_index","answer_policy"}
    require(isinstance(pack,dict) and set(pack)==fields and type(pack["schema_version"]) is int and pack["schema_version"]==SCHEMA_VERSION
            and pack["kind"]=="ncert_source_pack" and pack["eligible_for_answer_index"] is False
            and pack["answer_policy"]=="not_approved_for_answers","Unsupported or falsely eligible source pack; legacy packs require a version-2 rebuild and scope review.")
    expected=build_pack(pack["source_material"],pack["review_session"],title=pack["title"],version=pack["version"],mode=pack["mode"])
    require(pack==expected,"Pack entries, readiness, or identity differ from their source reviews.")
    return {"valid":True,"version":pack["version"],"mode":pack["mode"],"content_id":pack["content_id"],
            "included_units":len(pack["entries"]),"excluded_units":len(pack["excluded_units"]),"eligible_for_answer_index":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);commands=parser.add_subparsers(dest="action",required=True)
    build=commands.add_parser("build");build.add_argument("--db",type=Path,default=DEFAULT_DB);build.add_argument("--jobs",nargs="+",required=True)
    build.add_argument("--renderings",type=Path);build.add_argument("--session",type=Path);build.add_argument("--title",required=True)
    build.add_argument("--version",required=True);build.add_argument("--mode",choices=("draft","reviewed"),default="draft");build.add_argument("--out",type=Path,required=True)
    check=commands.add_parser("validate");check.add_argument("pack",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="validate":
            require(args.pack.stat().st_size<=MAX_PACK_BYTES,"Pack file exceeds 8 MiB.")
            result=validate_pack(json.loads(args.pack.read_text(encoding="utf-8")))
        else:
            material=collect_source(JobStore(args.db),args.jobs,args.renderings);bundle=json.loads(material["bundle_json"])
            session=read_json(args.session) if args.session else empty_session(bundle)
            pack=build_pack(material,session,title=args.title,version=args.version,mode=args.mode)
            with args.out.open("x",encoding="utf-8") as stream:stream.write(canonical(pack))
            result=validate_pack(pack)
        print(json.dumps(result))
    except (InspectionError,OSError,ValueError,KeyError,TypeError,sqlite3.Error) as error:parser.exit(2,f"Source pack failed: {error}\n")


if __name__=="__main__":main()
