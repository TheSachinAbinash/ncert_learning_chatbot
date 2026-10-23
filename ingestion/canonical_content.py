"""Canonical source blocks and explicit structure review over immutable v2 packs.

No model inference, scientific approval, or silent migration of old reviews.
"""

import argparse
import base64
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
import tempfile

from .content_pack import MAX_PACK_BYTES,validate_pack
from .unit_review import canonical,normalized,require

CONTRACT=json.loads((Path(__file__).resolve().parents[1]/'contracts/canonical-v1.schema.json').read_text(encoding='utf-8'))
KINDS=set(CONTRACT['$defs']['blockKinds']['enum'])
RELATIONS=set(CONTRACT['$defs']['relations']['enum'])
CELL_STATES=set(CONTRACT['$defs']['cellStates']['enum'])
CHECKS=set(CONTRACT['$defs']['reviewChecks']['required'])
BLOCK_FIELDS=set(CONTRACT['$defs']['block']['required'])
CELL_FIELDS=set(CONTRACT['$defs']['cell']['required'])


def sha(value):
    """Version-1 typed fingerprint: JSON numbers use IEEE-754, not float repr.

    This makes 1 and 1.0, and Python/JS exponent spellings, agree. Type tags
    prevent a number encoding from colliding with an ordinary source string.
    """
    def typed(v):
        if v is None:return ['null']
        if type(v) is bool:return ['boolean',v]
        if type(v) in (int,float):
            require(math.isfinite(v) and (not float(v).is_integer() or abs(v)<=2**53-1),'Invalid canonical fingerprint number.')
            return ['number',struct.pack('>d',float(v) if v else 0.).hex()]
        if isinstance(v,str):return ['string',v]
        if isinstance(v,list):return ['array',[typed(x) for x in v]]
        require(isinstance(v,dict),'Invalid canonical fingerprint value.')
        return ['object',[[k,typed(v[k])] for k in sorted(v)]]
    return hashlib.sha256(canonical(typed(value)).encode()).hexdigest()


def fields(value,expected,message):
    require(isinstance(value,dict) and set(value)==expected,message)


def text(value,limit,*,empty=True):
    return isinstance(value,str) and len(value)<=limit and (empty or bool(value.strip()))


def identity(unit,anchor):
    # An edition/source-byte change creates another namespace. Mapping between
    # editions is never inferred from page numbers or matching text.
    return sha([unit['source_id'],unit['document_id'],unit['unit_number'],anchor])


def revision(unit,block):
    value={k:v for k,v in block.items() if k not in {'id','revision_id','unit_key'}}
    return sha({'source_binding':unit['source_binding'],'block':value})


def refresh(content):
    """Seal edited proposals; this deliberately does not create review decisions."""
    units={u['unit_key']:u for u in content['units']}
    for block in content['blocks']:
        unit=units[block['unit_key']];block['id']=identity(unit,block['anchor']);block['revision_id']=revision(unit,block)
    validate_content(content)
    return content


def make_block(unit,anchor,kind,order,*,bbox=None,text_value=None,method='manual_source_annotation',ranges=None):
    return {'id':identity(unit,anchor),'revision_id':'','anchor':anchor,'unit_key':unit['unit_key'],'kind':kind,'order':order,
            'bbox':bbox,'text':text_value,'source_ranges':ranges or [],'method':method,'origin':None,'table':None,'asset':None,
            'links':[],'unresolved':[],'eligible_for_answer_index':False}


def source_units(pack):
    bundle=json.loads(pack['source_material']['bundle_json']);by_key={u['key']:u for u in bundle['units']}
    raw={(j['job_id'],r['unit_number']):r for j in map(json.loads,pack['source_material']['job_snapshots_json']) for r in j['results']}
    result=[]
    for entry in pack['entries']:
        unit=by_key[entry['unit_key']];saved=raw.get((unit['job_id'],unit['unit_number']),{})
        result.append({'unit_key':unit['key'],'source_id':unit['source']['id'],'document_id':unit['document_id'],
                       'unit_number':unit['unit_number'],'source_binding':{
                           'checkpoint_sha256':unit['checkpoint_sha256'],'preview_sha256':unit['preview_sha256'],
                           'texts_sha256':sha(entry['text_spans']),'source_visibility':unit['source_visibility']},
                       'source_geometry':saved.get('source_geometry',saved.get('image_metadata')),
                       'size':[saved.get('width'),saved.get('height')]})
    return result


def source_range(span,start=0,end=None):
    return {'target_key':span['target_key'],'start':start,'end':len(span['text']) if end is None else end,
            'text_sha256':hashlib.sha256(span['text'].encode()).hexdigest()}


def table_candidate(rows):
    columns=max((len(row) for row in rows),default=0);cells=[]
    for r,row in enumerate(rows):
        for c in range(columns):
            value=row[c]['text'] if c<len(row) else None
            cells.append({'row':r,'column':c,'row_span':None,'column_span':None,'state':'unresolved',
                          'text':value,'bbox':None,'source_ranges':[],'covered_by':None})
    return {'rows':len(rows),'columns':columns,'header_rows':None,'header_columns':None,'cells':cells}


def from_pack(pack):
    """Explicit durable-job adapter. Candidates are not automatically reviewed."""
    require(pack.get('kind')=='ncert_source_pack','Canonical proposals require a version-2 source pack, not another canonical wrapper.')
    validate_pack(pack);units=source_units(pack);by_key={u['unit_key']:u for u in units};blocks=[]
    for entry in pack['entries']:
        unit=by_key[entry['unit_key']];order=0
        for span in entry['text_spans']:
            block=make_block(unit,f'text-{order}','paragraph',order,bbox=span['bbox'],text_value=span['text'],
                             method='reviewed_transcription_adapter',ranges=[source_range(span)] if span['text'] else [])
            block['unresolved']=['classification_and_reading_order'];blocks.append(block);order+=1
        spans={s['target_key']:s for s in entry['text_spans']}
        for table in entry['raw_table_candidates']:
            block=make_block(unit,'table-'+table['id'],'table',order,bbox=table['bbox'],method='durable_table_adapter')
            block['table']=table_candidate(table['rows']);block['unresolved']=['table_topology']
            for cell in block['table']['cells']:
                row=table['rows'][cell['row']]
                ref=row[cell['column']].get('target_key') if cell['column']<len(row) else None
                if ref in spans:
                    span=spans[ref];cell['text']=span['text'];cell['source_ranges']=[source_range(span)] if span['text'] else []
            blocks.append(block);order+=1
        for figure in entry['figures']:
            block=make_block(unit,'visual-'+figure['id'],'figure',order,bbox=figure['bbox'],method='durable_visual_adapter')
            block['unresolved']=['original_crop_required','figure_role_and_caption'];blocks.append(block);order+=1
    return refresh({'schema_version':1,'kind':'canonical_source_content','units':units,'blocks':blocks,'eligible_for_answer_index':False})


def from_structures(content,manifest):
    """Adapt legacy structures.py output; retain its uncertainty, never approval.

    Legacy coordinates lack CropBox transforms. Reject incompatible viewports
    rather than projecting an old annotation onto the wrong part of a PDF.
    """
    validate_content(content)
    require(manifest.get('schema_version')==1 and manifest.get('kind')=='source_structure_candidates'
            and manifest.get('eligible_for_answer_index') is False,'Unsupported legacy structure manifest.')
    result=copy.deepcopy(content)
    from .structures import fingerprint
    def origin(raw):
        require(raw['record_sha256']==fingerprint({k:v for k,v in raw.items() if k!='record_sha256'}),'Legacy structure record checksum changed.')
        return {'adapter':'structures-v1','record':copy.deepcopy(raw)}
    units={(u['source_id'],u['document_id'],u['unit_number']):u for u in result['units']}
    for document in manifest['documents']:
        for page in document['pages']:
            key=(document['source']['id'],document['document_id'],page['page_number'])
            require(key in units,'Legacy structure source is absent or changed.');unit=units[key]
            width,height=page['width_points'],page['height_points'];geometry=unit['source_geometry']
            require(unit['size']==[width,height] and isinstance(geometry,dict) and geometry.get('display_to_pdf')==[1,0,0,-1,0,height],
                    'Legacy annotations need an explicit viewport rebase before canonical import.')
            order=max((b['order'] for b in result['blocks'] if b['unit_key']==unit['unit_key']),default=-1)+1
            for raw in page['tables']:
                block=make_block(unit,'legacy-'+raw['id'],'table',order,bbox=normalized(raw['bbox'],width,height),
                                 method='legacy_structures:'+raw['record_sha256'])
                block['origin']=origin(raw)
                rows=[[{'text':None} for _ in range(raw['columns'])] for _ in range(raw['rows'])]
                for cell in raw['cells']:rows[cell['row']][cell['column']]['text']=cell['text']
                block['table']=table_candidate(rows);block['unresolved']=['table_topology','legacy_cells_need_source_review']
                result['blocks'].append(block);order+=1
            for raw in page['visual_regions']:
                block=make_block(unit,'legacy-'+raw['id'],'figure',order,bbox=normalized(raw['bbox'],width,height),
                                 method='legacy_structures:'+raw['record_sha256'])
                block['origin']=origin(raw)
                block['unresolved']=['original_crop_required','figure_role_and_caption'];result['blocks'].append(block);order+=1
                if raw.get('caption'):
                    caption=make_block(unit,'legacy-'+raw['id']+'-caption','caption',order,
                                       bbox=normalized(raw['caption']['bbox'],width,height),text_value=raw['caption']['text'],
                                       method='legacy_caption_candidate')
                    caption['unresolved']=['caption_transcription'];block['links'].append({'relation':'caption','block_id':caption['id']})
                    caption['origin']=origin(raw)
                    result['blocks'].append(caption);order+=1
    return refresh(result)


def validate_ranges(ranges):
    require(isinstance(ranges,list) and len(ranges)<=64,'Invalid canonical source ranges.')
    for ref in ranges:
        fields(ref,{'target_key','start','end','text_sha256'},'Invalid source range fields.')
        require(text(ref['target_key'],1000,empty=False) and type(ref['start']) is int and type(ref['end']) is int
                and 0<=ref['start']<ref['end'] and bool(re.fullmatch(r'[0-9a-f]{64}',ref['text_sha256'])),'Invalid canonical source offsets.')


def validate_table(table):
    fields(table,{'rows','columns','header_rows','header_columns','cells'},'Invalid canonical table fields.')
    rows,cols=table['rows'],table['columns']
    require(type(rows) is int and type(cols) is int and 0<=rows<=64 and 0<=cols<=32,'Canonical table exceeds 64 rows/32 columns.')
    for name,limit in [('header_rows',rows),('header_columns',cols)]:
        values=table[name]
        require(values is None or isinstance(values,list) and all(type(v) is int and 0<=v<limit for v in values)
                and values==sorted(set(values)) and len(values)<=4,'Invalid reviewed table headers.')
    require(isinstance(table['cells'],list) and len(table['cells'])==rows*cols,'Table must account for every slot.')
    slots={}
    for cell in table['cells']:
        fields(cell,CELL_FIELDS,'Invalid canonical cell fields.');r,c=cell['row'],cell['column']
        require(type(r) is int and type(c) is int and 0<=r<rows and 0<=c<cols and (r,c) not in slots,'Duplicate/outside table slot.')
        slots[r,c]=cell;require(cell['state'] in CELL_STATES and (cell['text'] is None or text(cell['text'],2000)),'Invalid table cell state/text.')
        normalized(cell['bbox']);validate_ranges(cell['source_ranges'])
        if cell['state']=='value':require(text(cell['text'],2000,empty=False),'Value cell requires text.')
        if cell['state']=='empty':require(cell['text']=='','An empty cell must contain empty text.')
        if cell['state'] in {'covered','missing'}:require(cell['text'] is None and not cell['source_ranges'],'Missing/covered cells cannot invent text.')
        if cell['state']=='covered':
            require(isinstance(cell['covered_by'],list) and len(cell['covered_by'])==2
                    and all(type(v) is int for v in cell['covered_by']) and cell['row_span'] is None and cell['column_span'] is None,
                    'Covered cell needs an explicit merge owner.')
        else:
            require(cell['covered_by'] is None,'Only covered slots can name a merge owner.')
            for name,limit,pos in [('row_span',rows,r),('column_span',cols,c)]:
                value=cell[name]
                require(value is None and cell['state']=='unresolved' or type(value) is int and 1<=value<=limit-pos,'Invalid table merge span.')
    occupied={}
    for (r,c),cell in slots.items():
        if cell['state'] in {'covered','unresolved'}:continue
        for y in range(r,r+cell['row_span']):
            for x in range(c,c+cell['column_span']):
                require((y,x) not in occupied,'Table merge owners overlap.');occupied[y,x]=(r,c)
                if (y,x)!=(r,c):require(slots[y,x]['state']=='covered' and slots[y,x]['covered_by']==[r,c],'Merged slots need reciprocal coverage.')
    for position,cell in slots.items():
        if cell['state']=='covered':require(occupied.get(position)==tuple(cell['covered_by']),'Orphan/incorrect covered table slot.')


def validate_content(content):
    fields(content,{'schema_version','kind','units','blocks','eligible_for_answer_index'},'Invalid canonical document fields.')
    require(type(content['schema_version']) is int and content['schema_version']==1 and content['kind']=='canonical_source_content'
            and content['eligible_for_answer_index'] is False,'Unsupported or falsely approved canonical content.')
    require(isinstance(content['units'],list) and len(content['units'])<=250 and isinstance(content['blocks'],list)
            and len(content['blocks'])<=500 and len(canonical(content).encode())<=2*1024*1024,'Canonical content exceeds its budget.')
    def no_approval(value):
        if isinstance(value,dict):
            require(value.get('eligible_for_answer_index',False) is False,'Canonical source metadata cannot grant answer eligibility.')
            for child in value.values():no_approval(child)
        elif isinstance(value,list):
            for child in value:no_approval(child)
    no_approval(content)
    units={};blocks={};orders=set()
    for unit in content['units']:
        fields(unit,set(CONTRACT['$defs']['unit']['required']),'Invalid canonical source unit.')
        require(text(unit['unit_key'],100,empty=False) and unit['unit_key'] not in units and text(unit['source_id'],200,empty=False)
                and bool(re.fullmatch(r'sha256:[0-9a-f]{64}',unit['document_id'])) and type(unit['unit_number']) is int
                and unit['unit_number']>0,'Invalid canonical source identity.')
        fields(unit['source_binding'],{'checkpoint_sha256','preview_sha256','texts_sha256','source_visibility'},'Invalid canonical source binding.')
        binding=unit['source_binding']
        require(all(binding[k] is None or isinstance(binding[k],str) and bool(re.fullmatch(r'[0-9a-f]{64}',binding[k]))
                    for k in ['checkpoint_sha256','preview_sha256','texts_sha256']) and binding['source_visibility'] in
                {'visible','hidden','unknown','not_applicable'},'Invalid canonical source binding values.')
        require(isinstance(unit['size'],list) and len(unit['size'])==2 and all(v is None or type(v) in (int,float) and math.isfinite(v) and v>0 for v in unit['size'])
                and (unit['source_geometry'] is None or isinstance(unit['source_geometry'],dict)),'Invalid canonical source dimensions.')
        units[unit['unit_key']]=unit
    for block in content['blocks']:
        fields(block,BLOCK_FIELDS,'Invalid canonical block fields.')
        require(block['unit_key'] in units and block['kind'] in KINDS and text(block['anchor'],100,empty=False)
                and bool(re.fullmatch(r'[A-Za-z0-9:._-]+',block['anchor'])),'Invalid block source/kind/anchor.')
        unit=units[block['unit_key']]
        require(block['id']==identity(unit,block['anchor']) and block['id'] not in blocks,'Invalid or duplicate logical block identity.')
        require(block['revision_id']==revision(unit,block),'Canonical block revision changed; seal proposals and review again.')
        require(type(block['order']) is int and 0<=block['order']<=10000 and (block['unit_key'],block['order']) not in orders,'Duplicate/invalid reading order.')
        orders.add((block['unit_key'],block['order']));blocks[block['id']]=block
        require(block['eligible_for_answer_index'] is False and text(block['method'],250,empty=False)
                and (block['text'] is None or text(block['text'],20000)),'Invalid block text/method/authority.')
        normalized(block['bbox']);validate_ranges(block['source_ranges'])
        if block['origin'] is not None:
            fields(block['origin'],{'adapter','record'},'Invalid legacy structure origin.')
            require(block['origin']['adapter']=='structures-v1' and isinstance(block['origin']['record'],dict),'Invalid legacy origin adapter.')
        require(isinstance(block['unresolved'],list) and len(block['unresolved'])<=32
                and all(text(v,120,empty=False) for v in block['unresolved']),'Invalid unresolved structure list.')
        require((block['table'] is not None)==(block['kind']=='table'),'Only a table block can contain table topology.')
        if block['table'] is not None:
            require(block['text'] is None,'Table text must be represented by reviewed cells/caption blocks.')
            validate_table(block['table'])
            for cell in block['table']['cells']:
                if block['bbox'] is not None and cell['bbox'] is not None:
                    outer,inner=block['bbox'],cell['bbox']
                    require(outer[0]<=inner[0] and outer[1]<=inner[1] and outer[2]>=inner[2] and outer[3]>=inner[3],
                            'Canonical cell lies outside its source table region.')
        require(block['asset'] is None or isinstance(block['asset'],dict),'Invalid original region asset.')
        require(isinstance(block['links'],list) and len(block['links'])<=16,'Too many block relationships.')
    for block in blocks.values():
        seen=set()
        for link in block['links']:
            fields(link,{'relation','block_id'},'Invalid canonical relationship fields.')
            pair=(link['relation'],link['block_id']);target=blocks.get(link['block_id'])
            require(link['relation'] in RELATIONS and target is not None and pair not in seen and target['id']!=block['id'],'Unknown/self/duplicate relationship.')
            seen.add(pair);owner_unit=units[block['unit_key']];target_unit=units[target['unit_key']]
            require((owner_unit['source_id'],owner_unit['document_id'])==(target_unit['source_id'],target_unit['document_id']),
                    'Relationships cannot cross source editions.')
            if link['relation']=='caption':require(target['kind']=='caption','Caption relationship requires a caption block.')
            if link['relation']=='figure':require(target['kind']=='figure','Figure relationship requires a figure block.')
            if link['relation']=='figure_number':require(block['kind']=='figure' and target['kind']=='caption' and text(target['text'],20000,empty=False),
                                                        'Figure-number links need an explicit source label block.')
            if link['relation']=='section':require(target['kind']=='heading','Section relationship requires a heading.')
            if link['relation']=='worked_example':require(target['kind']=='worked_example','Worked-example relationship requires an example block.')
            if link['relation']=='continues':
                require(target['kind']==block['kind'] and (target_unit['unit_number'],target['order'])>(owner_unit['unit_number'],block['order']),
                        'Continuation must follow source reading order with the same block kind.')
    for relation in ['continues','section']:
        visited=set();active=set()
        def walk(key):
            require(key not in active,'Cyclic reading-order/section relationship.')
            if key in visited:return
            active.add(key)
            for edge in blocks[key]['links']:
                if edge['relation']==relation:walk(edge['block_id'])
            active.remove(key);visited.add(key)
        for key in blocks:walk(key)
    return True


def attach_regions(content,source_paths):
    """Re-render from hash-checked originals; never crop a review thumbnail."""
    from .adapters import ImageAdapter,PdfAdapter,MAX_SOURCE_BYTES
    validate_content(content)
    require(isinstance(source_paths,dict) and 1<=len(source_paths)<=250,'Region rendering needs a bounded unit-key to original-path map.')
    result=copy.deepcopy(content);assets=[];units={u['unit_key']:u for u in result['units']}
    for key,path in source_paths.items():
        require(key in units,'Unknown source unit for region rendering.');unit=units[key];path=Path(path)
        require(path.stat().st_size<=MAX_SOURCE_BYTES,'Region source exceeds the current staging limit.')
        data=path.read_bytes();require('sha256:'+hashlib.sha256(data).hexdigest()==unit['document_id'],'Original source bytes changed.')
        if path.suffix.lower()=='.pptx':
            from .jobs import JobStore
            from .render_slides import render_job
            selected=[b for b in result['blocks'] if b['unit_key']==key and b['kind'] in {'figure','equation'} and b['bbox'] is not None]
            if not selected:continue
            temporary_root=Path('tmp/canonical-slides').resolve();temporary_root.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=temporary_root) as directory:
                workspace=Path(directory).resolve();require(workspace.is_relative_to(temporary_root),'Slide region staging escaped its workspace.')
                store=JobStore(workspace/'jobs.sqlite3');job=store.create(path,units=[unit['unit_number']])
                rendered=render_job(store,job,workspace/'rendered',region_requests=[{'id':b['id'],'unit_number':unit['unit_number'],'bbox':b['bbox']} for b in selected])
                by_id={r['id']:r for r in rendered['regions']}
                for block in selected:
                    region=by_id[block['id']];png=(workspace/'rendered'/region['file']).read_bytes();checksum=hashlib.sha256(png).hexdigest()
                    name=f'regions/{checksum}.png';block['asset']={'path':name,'sha256':checksum,'preparation':region['preparation'],'source_document_id':unit['document_id']}
                    assets.append({'path':name,'sha256':checksum,'data_base64':base64.b64encode(png).decode('ascii')})
                    block['unresolved']=[v for v in block['unresolved'] if v!='original_crop_required']
            continue
        require(path.suffix.lower() in {'.pdf','.png','.jpg','.jpeg'},'Original source region rendering supports PDF, PNG/JPEG, and macro-free PPTX.')
        adapter=(PdfAdapter if path.suffix.lower()=='.pdf' else ImageAdapter)(data,{'ocr':'disabled','language':'en-US'})
        try:
            for block in result['blocks']:
                if block['unit_key']!=key or block['kind'] not in {'figure','equation'}:continue
                if block['kind']=='equation' and block['bbox'] is None and block['text'] is not None:continue
                require(block['bbox'] is not None,'Original regions need explicit source bounds.')
                png,metadata=adapter.vision_region(unit['unit_number'],block['bbox']);checksum=hashlib.sha256(png).hexdigest()
                name=f'regions/{checksum}.png'
                block['asset']={'path':name,'sha256':checksum,'preparation':metadata,'source_document_id':unit['document_id']}
                assets.append({'path':name,'sha256':checksum,'data_base64':base64.b64encode(png).decode('ascii')})
                block['unresolved']=[v for v in block['unresolved'] if v!='original_crop_required']
        finally:adapter.close()
    # Identical immutable crops have one retained payload.
    return refresh(result),list({a['path']:a for a in assets}.values())


def empty_decisions():
    return {'schema_version':1,'kind':'canonical_structure_reviews','records':[]}


def linked_revisions(content,block):
    blocks={b['id']:b for b in content['blocks']}
    return [{**link,'revision_id':blocks[link['block_id']]['revision_id']} for link in block['links']]


def review_states(content,decisions):
    validate_content(content)
    fields(decisions,{'schema_version','kind','records'},'Invalid canonical review envelope.')
    require(type(decisions['schema_version']) is int and decisions['schema_version']==1
            and decisions['kind']=='canonical_structure_reviews' and isinstance(decisions['records'],list),'Unsupported canonical reviews.')
    blocks={b['id']:b for b in content['blocks']};records={}
    for record in decisions['records']:
        fields(record,set(CONTRACT['$defs']['reviewRecord']['required']),'Invalid canonical review fields.')
        block=blocks.get(record['block_id'])
        require(block is not None and record['block_id'] not in records and record['block_revision']==block['revision_id'],
                'Unknown, duplicate, or stale canonical structure review.')
        require(record['linked_revisions']==linked_revisions(content,block),'Related content changed since structure review.')
        require(record['state'] in {'included','excluded'} and record['eligible_for_answer_index'] is False
                and text(record['reviewer'],80,empty=False) and text(record['reason'],2000,empty=False),'Canonical review needs an explicit reviewer and reason.')
        fields(record['checks'],CHECKS,'Invalid canonical verification checks.')
        require(all(type(v) is bool for v in record['checks'].values()),'Canonical checks must be booleans.')
        from datetime import datetime
        try:
            require(isinstance(record['updated_at'],str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z',record['updated_at'])),'Invalid canonical review time.')
            datetime.strptime(record['updated_at'],'%Y-%m-%dT%H:%M:%S.%fZ')
        except ValueError as error:raise ValueError('Invalid canonical review time.') from error
        if record['state']=='excluded':require(not any(record['checks'].values()),'Excluded content cannot claim verification.')
        else:
            require(all(record['checks'].values()),'Canonical inclusion requires all source/geometry/structure/coverage checks.')
            unresolved=set(block['unresolved'])
            if block['kind']=='equation' and block['asset'] and block['text'] is None:unresolved.discard('transcription_unresolved')
            require(not unresolved,'Resolve or explicitly exclude the proposed structure before inclusion.')
            if block['kind']=='figure' or block['kind']=='equation' and not block['text']:require(block['asset'] is not None,'Untranscribed equations/figures need an original source crop.')
            if block['kind']=='table':
                table=block['table']
                require(table['rows']>0 and table['columns']>0 and table['header_rows'] is not None and table['header_columns'] is not None
                        and all(c['state']!='unresolved' for c in table['cells']),'Table topology/headers/cells still need review.')
            elif block['kind']!='figure':
                require(text(block['text'],20000,empty=False) or block['kind']=='equation' and block['text'] is None and block['asset'] is not None,
                        'Included text must be nonempty; exclude blank text or retain an original unresolved equation crop.')
        records[block['id']]=record
    included={key for key,r in records.items() if r['state']=='included'}
    for key in included:
        require(all(records.get(link['block_id'],{}).get('state')!='excluded' for link in blocks[key]['links']),
                'Included structure links to excluded content.')
    return records


def coverage(source_pack,content,records):
    result=[]
    for entry in source_pack['entries']:
        spans={s['target_key']:s for s in entry['text_spans']};ranges={k:[] for k in spans}
        for block in content['blocks']:
            if block['unit_key']!=entry['unit_key']:continue
            refs=block['source_ranges']+[ref for c in (block['table'] or {}).get('cells',[]) for ref in c['source_ranges']]
            for ref in refs:
                require(ref['target_key'] in spans,'Source range belongs to another unit or an excluded transcription.')
                span=spans[ref['target_key']]
                require(ref['end']<=len(span['text']) and ref['text_sha256']==hashlib.sha256(span['text'].encode()).hexdigest(),'Canonical source range changed.')
                ranges[ref['target_key']].append((ref['start'],ref['end'],records.get(block['id'],{}).get('state','unreviewed'),block['id']))
        for key,span in spans.items():
            assigned=sorted((a,b) for a,b,state,_ in ranges[key] if state in {'included','excluded'});cursor=0;gaps=[]
            for a,b in assigned:
                if a>cursor:gaps.append([cursor,a])
                cursor=max(cursor,b)
            if cursor<len(span['text']):gaps.append([cursor,len(span['text'])])
            result.append({'unit_key':entry['unit_key'],'target_key':key,'source_text_length':len(span['text']),
                           'ranges':[{'start':a,'end':b,'state':s,'block_id':i,'exclusion_reason':records[i]['reason'] if s=='excluded' else None}
                                     for a,b,s,i in sorted(ranges[key])],'unassigned_ranges':gaps})
    return result


def build_pack(source_pack,content,decisions,assets=None,*,mode='draft'):
    require(source_pack.get('kind')=='ncert_source_pack','A canonical pack must wrap an immutable version-2 source pack.')
    validate_pack(source_pack);validate_content(content)
    require(content['units']==source_units(source_pack),'Canonical source checkpoint, transcription, or edition changed.')
    records=review_states(content,decisions);report=coverage(source_pack,content,records)
    require(mode in {'draft','reviewed'},'Invalid canonical pack mode.');assets=assets or []
    seen=set();total=0;dimensions={}
    for asset in assets:
        fields(asset,{'path','sha256','data_base64'},'Invalid canonical asset fields.')
        require(asset['path']==f"regions/{asset['sha256']}.png" and bool(re.fullmatch(r'[0-9a-f]{64}',asset['sha256']))
                and asset['path'] not in seen,'Unsafe or duplicate canonical crop path.');seen.add(asset['path'])
        data=base64.b64decode(asset['data_base64'],validate=True);total+=len(data)
        require(len(data)<=2*1024*1024 and total<=4*1024*1024 and data.startswith(b'\x89PNG\r\n\x1a\n')
                and hashlib.sha256(data).hexdigest()==asset['sha256'],'Canonical source crop hash/byte limit failed.')
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            require(image.format=='PNG' and image.mode=='RGB' and max(image.size)<=2400 and image.width*image.height<=2400*2400,
                    'Canonical crop exceeds decoded pixel limits or changes encoding.')
            dimensions[asset['path']]=list(image.size);image.verify()
    by_path={a['path']:a for a in assets};units={u['unit_key']:u for u in content['units']};used=set()
    source_kinds={e['unit_key']:e['source_kind'] for e in source_pack['entries']}
    for block in content['blocks']:
        asset=block['asset']
        if asset is None:continue
        fields(asset,{'path','sha256','preparation','source_document_id'},'Invalid source crop provenance.')
        prep=asset['preparation'];unit=units[block['unit_key']]
        require(block['kind'] in {'figure','equation'} and block['bbox'] is not None and asset['path'] in by_path and asset['sha256']==by_path[asset['path']]['sha256']
                and asset['source_document_id']==unit['document_id'] and prep['requested_bbox']==block['bbox']
                and prep['input_png_sha256']==asset['sha256'] and prep['recipe_id']=='source-region-v2',
                'Original crop differs from its canonical source region.')
        actual=normalized(prep['bbox']);requested=block['bbox']
        require(prep['input_size']==dimensions[asset['path']] and actual[0]<=requested[0] and actual[1]<=requested[1]
                and actual[2]>=requested[2] and actual[3]>=requested[3],'Original crop dimensions or clipping changed.')
        if prep.get('source_conversion'):
            conversion=prep['source_conversion']
            require(source_kinds[unit['unit_key']]=='pptx' and prep['source_kind']=='pdf' and conversion['recipe_id']=='pptx-pdf-region-v1'
                    and conversion['source_document_id']==unit['document_id'] and conversion['source_unit_number']==unit['unit_number']
                    and conversion['source_size_emu']==unit['size'] and conversion['hidden_slides_rendered'] is True
                    and text(conversion['engine'],200,empty=False) and bool(re.fullmatch(r'[0-9a-f]{64}',conversion['converted_pdf_sha256'])),
                    'Converted slide crop differs from its original PPTX source/alignment.')
            expected=unit['size'][0]/unit['size'][1];actual_size=prep['source_geometry']['display_size']
            require(abs(actual_size[0]/actual_size[1]-expected)<=.01,'Converted slide region aspect ratio changed.')
        elif prep['source_kind']=='pdf':require(prep['source_geometry']==unit['source_geometry'],'PDF crop source transforms changed.')
        elif prep['source_kind']=='image':
            require(isinstance(unit['source_geometry'],dict) and all(prep['source_geometry'].get(k)==unit['source_geometry'].get(k)
                    for k in ['original_size','exif_orientation','oriented_size','alpha_background']),'Image crop source transforms changed.')
        else:require(False,'Unsupported original crop source kind.')
        used.add(asset['path'])
    require(used==set(by_path),'Unreferenced canonical region assets.')
    if mode=='reviewed':
        require(source_pack['mode']=='reviewed' and len(records)==len(content['blocks']) and any(r['state']=='included' for r in records.values()),
                'Canonical pack still needs source/block review.')
        require(not any(r['unassigned_ranges'] for r in report),'Canonical text coverage needs explicit inclusion/exclusion.')
    payload={'schema_version':1,'kind':'ncert_canonical_source_pack','mode':mode,'source_pack':source_pack,
             'content':content,'structure_reviews':decisions,'assets':assets,'coverage':report,
             'eligible_for_answer_index':False,'answer_policy':'not_approved_for_answers'}
    payload['content_id']='sha256:'+sha(payload)
    require(len(canonical(payload).encode())<=MAX_PACK_BYTES,'Canonical pack exceeds 8 MiB.')
    return payload


def validate_canonical_pack(pack):
    fields(pack,{'schema_version','kind','mode','source_pack','content','structure_reviews','assets','coverage','eligible_for_answer_index','answer_policy','content_id'},'Invalid canonical pack fields.')
    require(type(pack['schema_version']) is int and pack['schema_version']==1 and pack['kind']=='ncert_canonical_source_pack'
            and pack['eligible_for_answer_index'] is False and pack['answer_policy']=='not_approved_for_answers',
            'Unsupported or falsely approved canonical source pack.')
    require(pack==build_pack(pack['source_pack'],pack['content'],pack['structure_reviews'],pack['assets'],mode=pack['mode']),
            'Canonical pack differs from its reviewed source/content identity.')
    return True


def main():
    parser=argparse.ArgumentParser(description=__doc__);commands=parser.add_subparsers(dest='action',required=True)
    draft=commands.add_parser('draft');draft.add_argument('source_pack',type=Path);draft.add_argument('--structures',type=Path);draft.add_argument('--out',type=Path,required=True)
    seal=commands.add_parser('seal');seal.add_argument('content',type=Path);seal.add_argument('--out',type=Path,required=True)
    regions=commands.add_parser('regions');regions.add_argument('content',type=Path);regions.add_argument('--sources',type=Path,required=True);regions.add_argument('--assets-existing',type=Path);regions.add_argument('--assets-out',type=Path,required=True);regions.add_argument('--out',type=Path,required=True)
    build=commands.add_parser('build');build.add_argument('source_pack',type=Path);build.add_argument('--content',type=Path,required=True);build.add_argument('--reviews',type=Path,required=True);build.add_argument('--assets',type=Path);build.add_argument('--mode',choices=['draft','reviewed'],default='draft');build.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    from study.library import read_json
    try:
        if args.action=='draft':
            result=from_pack(read_json(args.source_pack))
            if args.structures:result=from_structures(result,read_json(args.structures))
        elif args.action=='seal':result=refresh(read_json(args.content))
        elif args.action=='regions':
            require(args.out.resolve()!=args.assets_out.resolve() and not args.out.exists() and not args.assets_out.exists(),'Choose two distinct new output files.')
            result,assets=attach_regions(read_json(args.content),read_json(args.sources,128*1024))
            previous=read_json(args.assets_existing) if args.assets_existing else []
            assets=list({a['path']:a for a in [*previous,*assets]}.values())
            with args.assets_out.open('x',encoding='utf-8') as stream:stream.write(canonical(assets))
        else:result=build_pack(read_json(args.source_pack),read_json(args.content),read_json(args.reviews),read_json(args.assets) if args.assets else [],mode=args.mode)
        with args.out.open('x',encoding='utf-8') as stream:stream.write(canonical(result))
        print(canonical({'path':str(args.out),'kind':result['kind'],'eligible_for_answer_index':False}))
    except (ValueError,OSError,KeyError,TypeError) as error:parser.exit(2,f'Canonical content failed: {error}\n')


if __name__=='__main__':main()
