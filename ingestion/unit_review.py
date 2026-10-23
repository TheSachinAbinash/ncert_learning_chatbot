"""Project immutable job checkpoints into a common, source-bound review contract."""

import copy
import hashlib
import json
import math
from datetime import datetime
import re

from .inspect_pdf import InspectionError, MIB
from .review import review_key, validate_reviews
from .review_contract import SCHEMA_VERSION,VISIBILITIES,SCOPE_FIELDS,UNIT_KINDS


def require(condition, message):
    if not condition:
        raise InspectionError(message)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def sha(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def unit_key(job_id,number):
    return f"{job_id}:{number}"


def normalized(bounds,width=1,height=1):
    if bounds is None:
        return None
    require(isinstance(bounds,list) and len(bounds)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in bounds),"Invalid review geometry.")
    x0,y0,x1,y1=bounds
    require(0<=x0<x1<=width and 0<=y0<y1<=height,"Review geometry lies outside its source unit.")
    return [x0/width,y0/height,x1/width,y1/height]


def validate_membership(bundle):
    """Check both directions of the unit/target graph, including table links."""
    require(type(bundle.get('schema_version')) is int and bundle['schema_version']==SCHEMA_VERSION,
            'Unsupported review bundle; reproject legacy checkpoints into a new version-2 workspace.')
    units={u['key']:u for u in bundle['units']}
    require(len(units)==len(bundle['units']),'Duplicate review unit identity.')
    targets={review_key(t):t for t in bundle['targets']}
    require(len(targets)==len(bundle['targets']),'Duplicate review target identity.')
    referenced=set()
    for key,unit in units.items():
        visibility=unit.get('source_visibility')
        require(unit['kind'] in UNIT_KINDS and visibility in VISIBILITIES and ((unit['kind']=='pptx')==(visibility!='not_applicable')),
                'Invalid or missing source visibility classification.')
        for ref in unit['targets']:
            require(ref in targets and ref not in referenced,'Unknown or duplicate unit target reference.')
            require(targets[ref].get('unit_key')==key,'Review target parent differs from its source unit.')
            referenced.add(ref)
        for table in unit.get('tables',[]):
            for row in table['rows']:
                for cell in row:
                    ref=cell.get('target_key')
                    require(ref is None or ref in unit['targets'],'Table cell target belongs to another source unit.')
    require(referenced==set(targets),'Review target is not listed by its source unit.')


def build_bundle(snapshots,renderings=None):
    renderings=renderings or {}
    require(isinstance(renderings,dict),"Invalid source rendering map.")
    used_renderings=set()
    bundle={"schema_version":SCHEMA_VERSION,"kind":"job_source_review_bundle","units":[],"targets":[],"eligible_for_answer_index":False}
    seen=set()
    for job in snapshots:
        states={u["number"]:u for u in job["units"]}
        require(len(states)==len(job["units"]),"Duplicate selected job unit.")
        results={u["unit_number"]:u for u in job["results"]}
        require(len(results)==len(job["results"]) and set(results)<=set(states),"Duplicate or unknown checkpoint unit.")
        for number,state in sorted(states.items()):
            key=unit_key(job["job_id"],number)
            require(key not in seen,"Duplicate review job unit.");seen.add(key)
            raw=results.get(number)
            page={"key":key,"job_id":job["job_id"],"unit_number":number,"kind":job["format"],
                  "source":copy.deepcopy(job["source"]),"document_id":job["document_id"],
                  "checkpoint_sha256":state["sha256"],"extraction_state":state["state"],
                  "error":state["error"],"preview":None,"preview_sha256":None,"targets":[],"tables":[],
                  "visuals":[],"issues":[],"source_visibility":"unknown" if job['format']=='pptx' else 'not_applicable',
                  "eligible_for_answer_index":False}
            bundle["units"].append(page)
            if raw is None:
                require(state["state"]!="succeeded","Successful unit has no saved checkpoint.")
                page["issues"]=["extraction_not_checkpointed"];continue
            require(state["state"]=="succeeded" and sha(raw)==state["sha256"],"Saved checkpoint checksum differs from its review source.")
            require(raw["document_id"]==job["document_id"] and raw["source_id"]==job["source"]["id"],"Checkpoint source differs from its job.")
            if 'extraction_signature' in job:
                require(raw['adapter_signature_sha256']==sha(job['extraction_signature']),'Checkpoint extraction signature differs from its job.')
            page["issues"]=list(raw["issues"])
            if raw['kind']=='slide':
                if 'hidden' in raw:
                    require(type(raw['hidden']) is bool,'Invalid source slide visibility.')
                    page['source_visibility']='hidden' if raw['hidden'] else 'visible'
                if page['source_visibility']=='unknown':page['issues'].append('source_visibility_unknown')
            assets={a["name"]:a for a in raw["assets"]}
            if raw["preview"]:
                require(raw["preview"] in assets,"Source preview is not a checkpointed asset.")
                page.update(preview=f"{job['job_id']}/{raw['preview']}",preview_sha256=assets[raw["preview"]]["sha256"])
            rendered=renderings.get(key)
            if rendered:
                require(isinstance(rendered,dict) and set(rendered)=={"job_id","document_id","unit_number","preview","sha256","engine"}
                        and raw["kind"]=="slide" and rendered["job_id"]==job["job_id"] and rendered["document_id"]==job["document_id"]
                        and type(rendered["unit_number"]) is int and rendered["unit_number"]==number,
                        "Slide rendering refers to a different source.")
                require(rendered["preview"]==f"{job['job_id']}/render-{number:03d}.jpg"
                        and isinstance(rendered["sha256"],str) and bool(re.fullmatch(r"[0-9a-f]{64}",rendered["sha256"]))
                        and isinstance(rendered["engine"],str) and 0<len(rendered["engine"])<=200,"Invalid source rendering metadata.")
                used_renderings.add(key)
                page.update(preview=rendered["preview"],preview_sha256=rendered["sha256"])
                page["rendering"]=copy.deepcopy(rendered)
            if not page["preview"]:
                page["issues"].append("source_preview_required_for_verification")

            def target(identity,label,text,bounds,method,context=None,alternatives=None):
                require(isinstance(text,str),"Review transcription must be a string.")
                region_id=f"job:{job['job_id']}:{identity}"
                bounds=normalized(bounds)
                value={"source_id":job["source"]["id"],"document_id":job["document_id"],"page_number":number,
                    "region_id":region_id,"base_text_sha256":hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "text":text,"bbox":bounds,"method":method,"reviewable":bool(page["preview"]),
                    "label":label,"unit_key":key,"context":copy.deepcopy(context or {}),
                    "alternatives":copy.deepcopy(alternatives or [])}
                value["region_sha256"]=sha({"checkpoint":state["sha256"],"preview":page["preview_sha256"],
                    "bbox":bounds,"method":method,"context":value["context"],"reviewable":value["reviewable"]})
                identity_key=review_key(value)
                require(not any(review_key(t)==identity_key for t in bundle["targets"]),"Duplicate projected text region.")
                bundle["targets"].append(value);page["targets"].append(identity_key)
                return identity_key

            def visual(identity,label,bounds,preview=None,flags=None):
                value={"id":identity,"label":label,"bbox":normalized(bounds),"preview":preview,
                       "flags":list(flags or []),"role":"unclassified","eligible_for_answer_index":False}
                value["record_sha256"]=sha(value);page["visuals"].append(value)

            if raw["kind"] in {"image","pdf_page"}:
                native=next((b["text"] for b in raw["blocks"] if b.get("text") is not None),"")
                ocr=raw.get("ocr",{})
                ocr_text=ocr.get("text") if ocr.get("status")=="recognized_unverified" else None
                primary=native if native.strip() else ocr_text or ""
                target("transcription","Page transcription" if raw["kind"]=="pdf_page" else "Image transcription",
                       primary,[0,0,1,1],"unit_transcription",alternatives=[{"method":"native","text":native},
                       *([{"method":"ocr","text":ocr_text}] if ocr_text is not None else [])])
                if raw["kind"]=="image":visual("image","Whole source image",[0,0,1,1],page["preview"],["image_role_unclassified"])
                else:
                    native_page=raw["native"];width,height=raw["width"],raw["height"]
                    for index,table in enumerate(native_page.get("tables",[])):
                        if "error_type" in table:continue
                        page["tables"].append({"id":f"native-table-{index}","bbox":normalized(table["bbox"],width,height),
                            "rows":[[{"text":text,"target_key":None} for text in row] for row in table["rows"]],
                            "flags":["table_layout_unverified","individual_cell_geometry_unavailable"],"eligible_for_answer_index":False})
                    for index,bounds in enumerate(native_page.get("raster_regions",[])):
                        visual(f"raster-{index}",f"Embedded image {index+1}",normalized(bounds,width,height),page["preview"],["image_role_unclassified"])
                vision=raw.get('vision')
                if vision:
                    from .vision_protocol import validate_answer
                    require(vision['eligible_for_answer_index'] is False and vision['status'] in {'recognized_unverified','not_requested_for_unit'}
                            and isinstance(vision['candidates'],list) and len(vision['candidates'])<=4,'Invalid saved vision candidates.')
                    if vision['status']=='not_requested_for_unit':require(not vision['candidates'],'Skipped vision unit contains candidates.')
                    ids=set()
                    for candidate in vision['candidates']:
                        identity=candidate['id'];request=candidate['request'];answer=validate_answer(candidate['answer'])
                        require(identity not in ids and bool(re.fullmatch(r'vision-\d{2}',identity))
                                and candidate['status']=='recognized_unverified' and candidate['unit_number']==number
                                and request['unit_number']==number and request['region_id']==identity
                                and request['identity']==vision['identity'] and candidate['eligible_for_answer_index'] is False,
                                'Vision candidate identity differs from its source unit.')
                        ids.add(identity);bounds=normalized(candidate['bbox'])
                        require(bounds is not None and bounds==request['bbox']
                                and request['source_preview_sha256']==page['preview_sha256']
                                and isinstance(request['input_png_sha256'],str) and bool(re.fullmatch(r'[0-9a-f]{64}',request['input_png_sha256'])),
                                'Vision candidate crop or source preview differs.')
                        response=json.loads(candidate['raw_response_json'])
                        require(response.get('done') is True and response.get('done_reason')=='stop'
                                and json.loads(response['message']['content'])==answer,'Vision candidate differs from its raw model response.')
                        context={'model_identity':vision['identity'],'input_png_sha256':request['input_png_sha256'],
                                 'prompt_sha256':request['prompt_sha256'],'flags':candidate['flags'],
                                 'source_coverage':'unverified','uncertain':answer['uncertain']}
                        if bounds==[0,0,1,1]:
                            primary_target=next(t for t in bundle['targets'] if review_key(t)==page['targets'][0])
                            primary_target['alternatives'].append({'method':f"local vision {vision['identity']['model']}",'text':answer['text']})
                        else:
                            target(f'{identity}:transcription',f'Vision crop {identity} · unverified',answer['text'],bounds,
                                   'vision_region_transcription',context)
                        for t,table in enumerate(answer['tables']):
                            table_id=f'{identity}-table-{t+1}';rows=[]
                            for r,row in enumerate(table['rows']):
                                cells=[]
                                for c,text in enumerate(row):
                                    cell_key=target(f'{table_id}:r{r}:c{c}',f'Vision table · row {r+1}, column {c+1}',text,bounds,
                                               'vision_table_cell',{**context,'row':r,'column':c,'table_id':table_id,'cell_geometry_available':False})
                                    cells.append({'text':text,'target_key':cell_key})
                                rows.append(cells)
                            page['tables'].append({'id':table_id,'bbox':bounds,'rows':rows,
                                                   'flags':['vision_table_topology_unverified','individual_cell_geometry_unavailable'],
                                                   'eligible_for_answer_index':False})
            elif raw["kind"]=="slide":
                for block in raw["blocks"]:
                    bounds=block.get("bbox");identity=block["id"]
                    if block.get("text","").strip():
                        target(f"block:{identity}",f"Text block {identity}",block["text"],bounds,"slide_text",
                               {"paragraphs":block.get("paragraphs",[]),"flags":block.get("flags",[])})
                    elif block["kind"]=="table":
                        rows=[]
                        for r,row in enumerate(block["rows"]):
                            cells=[]
                            for c,cell in enumerate(row):
                                text="\n".join(p["text"] for p in cell["paragraphs"])
                                ref=target(f"table:{identity}:r{r}:c{c}",f"Table {identity} · row {r+1}, column {c+1}",
                                    text,bounds,"slide_table_cell",{"paragraphs":cell["paragraphs"],"merge_attributes":cell["merge_attributes"],
                                                                  "row":r,"column":c,"table_id":identity,"cell_geometry_available":False})
                                cells.append({"text":text,"target_key":ref,"merge_attributes":cell["merge_attributes"]})
                            rows.append(cells)
                        page["tables"].append({"id":identity,"bbox":normalized(bounds),"rows":rows,
                            "flags":block["flags"],"eligible_for_answer_index":False})
                    else:
                        asset=block.get("preview")
                        if asset:require(asset in assets,"Embedded preview is not a checkpointed asset.")
                        visual(f"block:{identity}",f"{block['kind'].replace('_',' ')} · {identity}",bounds,
                               f"{job['job_id']}/{asset}" if asset else None,block.get("flags",[]))
            else:raise InspectionError("Unsupported review unit kind.")
            for record in [*page["tables"],*page["visuals"]]:record["record_sha256"]=sha(record)
    require(set(renderings)==used_renderings,"Rendering map contains an unknown or uncheckpointed source unit.")
    require(len(bundle["targets"])<=250,"Review workspace exceeds 250 text regions; select fewer units.")
    validate_membership(bundle)
    for page in bundle["units"]:page["review_sha256"]=sha(page)
    bundle["bundle_sha256"]=sha(bundle)
    require(len(canonical(bundle).encode("utf-8"))<=2*MIB,"Review bundle exceeds 2 MiB.")
    return bundle


def empty_reviews():
    return {"schema_version":1,"kind":"extraction_review_overlays","records":[]}


def empty_decisions(bundle):
    return {"schema_version":SCHEMA_VERSION,"kind":"unit_readiness_reviews","bundle_sha256":bundle["bundle_sha256"],"records":[]}


CHECKS={"source_compared","text_scope_complete","structures_checked","exclusions_reviewed"}


def readiness(bundle,reviews,decisions):
    """Compute readiness from exact review revisions; never trust a saved badge."""
    validate_membership(bundle)
    validate_reviews(reviews,bundle["targets"])
    require(isinstance(decisions,dict) and set(decisions)=={"schema_version","kind","bundle_sha256","records"}
        and type(decisions["schema_version"]) is int and decisions["schema_version"]==SCHEMA_VERSION
        and decisions["kind"]=="unit_readiness_reviews" and isinstance(decisions["bundle_sha256"],str)
        and bool(re.fullmatch(r"[0-9a-f]{64}",decisions["bundle_sha256"])),"Unsupported unit readiness format.")
    units={u["key"]:u for u in bundle["units"]}
    latest={review_key(r):r["revisions"][-1] for r in reviews["records"]}
    histories={review_key(r):r["revisions"] for r in reviews["records"]}
    decisions_by_key={};require(isinstance(decisions["records"],list) and len(decisions["records"])<=250,"Invalid unit decision count.")
    fields=SCOPE_FIELDS
    for record in decisions["records"]:
        require(isinstance(record,dict) and set(record)==fields,"Invalid unit review fields.")
        key=record["unit_key"]
        require(key in units and key not in decisions_by_key,"Unknown or duplicate reviewed unit.")
        require(record["unit_sha256"]==units[key]["review_sha256"],"Unit extraction or preview changed since scope review.")
        require(record["state"] in {"ready_for_pack","excluded"} and record["eligible_for_answer_index"] is False,"Invalid unit readiness state.")
        require(type(record['include_hidden_source']) is bool and (not record['include_hidden_source'] or
                units[key]['source_visibility']=='hidden' and record['state']=='ready_for_pack'),
                'Hidden-source inclusion requires a hidden unit and an included scope decision.')
        require(all(isinstance(record[k],str) and len(record[k])<=limit for k,limit in (("reviewer",80),("reason",2000)))
                and bool(record["reviewer"].strip()),"Unit reviewer or reason is invalid.")
        require(isinstance(record["checks"],dict) and set(record["checks"])==CHECKS
                and all(type(v) is bool for v in record["checks"].values()),"Invalid unit verification checks.")
        visuals=record["selected_visuals"]
        require(isinstance(visuals,list) and all(isinstance(v,str) for v in visuals) and len(visuals)==len(set(visuals))
                and set(visuals)<={v["id"] for v in units[key]["visuals"]},"Unknown or duplicate selected figure.")
        if record["state"]=="excluded":require(bool(record["reason"].strip()) and not visuals and not any(record["checks"].values()),"Excluding a unit requires a reason and no verification claims.")
        require(isinstance(record["text_review_snapshot"],list),"Invalid text review snapshot.")
        snapshot=record["text_review_snapshot"]
        require(all(isinstance(s,dict) and set(s)=={"target","revision"} for s in snapshot)
                and [s["target"] for s in snapshot]==units[key]["targets"],"Scope review text targets differ from the source unit.")
        require(all(s["revision"] is None or s["revision"] in histories.get(s["target"],[]) for s in snapshot),
                "Scope review refers to an unknown text revision.")
        stamp=record["updated_at"]
        require(isinstance(stamp,str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z",stamp)),"Invalid scope review timestamp.")
        try:datetime.strptime(stamp,"%Y-%m-%dT%H:%M:%S.%fZ")
        except ValueError as error:raise InspectionError("Invalid scope review timestamp.") from error
        decisions_by_key[key]=record
    result=[]
    for page in bundle["units"]:
        key=page["key"];record=decisions_by_key.get(key);blockers=[]
        revisions=[{"target":ref,"revision":latest.get(ref)} for ref in page["targets"]]
        unresolved=[r for r in revisions if r["revision"] is None or r["revision"]["state"] not in {"verified_text","excluded"}]
        if page["extraction_state"]!="succeeded":blockers.append("extraction_not_checkpointed")
        if page['source_visibility']=='unknown':blockers.append('source_visibility_unknown')
        if page['source_visibility']=='hidden' and not (record and record['include_hidden_source']):
            blockers.append('hidden_source_inclusion_required')
        if not page["preview"]:blockers.append("source_preview_missing")
        if unresolved:blockers.append("text_regions_need_review")
        if not record:blockers.append("unit_scope_not_reviewed")
        elif record["state"]=="excluded":
            result.append({"unit_key":key,"state":"excluded","blockers":[],"text_review_snapshot":revisions});continue
        else:
            if record["text_review_snapshot"]!=revisions:blockers.append("text_changed_since_unit_review")
            if not all(record["checks"].values()):blockers.append("source_or_structure_checks_incomplete")
            verified=[r for r in revisions if r["revision"] and r["revision"]["state"]=="verified_text"]
            if not verified and not record["selected_visuals"]:blockers.append("no_reviewed_content_selected")
        result.append({"unit_key":key,"state":"needs_review" if blockers else "ready_for_pack","blockers":blockers,
                       "text_review_snapshot":revisions})
    return result


def validate_session(session,bundle):
    require(isinstance(session,dict) and set(session)=={"schema_version","kind","bundle_sha256","text_reviews","unit_decisions"}
            and type(session["schema_version"]) is int and session["schema_version"]==SCHEMA_VERSION and session["kind"]=="job_review_session"
            and isinstance(session["bundle_sha256"],str) and bool(re.fullmatch(r"[0-9a-f]{64}",session["bundle_sha256"])),
            "Unsupported job review session.")
    require(len(canonical(session).encode("utf-8"))<=2*MIB,"Review session exceeds 2 MiB.")
    return readiness(bundle,session["text_reviews"],session["unit_decisions"])


def empty_session(bundle):
    return {"schema_version":SCHEMA_VERSION,"kind":"job_review_session","bundle_sha256":bundle["bundle_sha256"],
            "text_reviews":empty_reviews(),"unit_decisions":empty_decisions(bundle)}
