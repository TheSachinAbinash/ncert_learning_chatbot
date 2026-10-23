"""Staged, optional local vision candidates; native text is never replaced."""

import copy
import hashlib
import json
import re
import time
from urllib.parse import urlparse

from .unit_review import canonical,require,sha,normalized
from .vision_protocol import PROMPT,SCHEMA,OPTIONS,identity,local_api,validate_answer
from .region_inputs import RECIPE_ID,signature as preparation_signature


def make_plan(model,*,base='http://127.0.0.1:11435',policy='gaps',regions=None):
    return {'schema_version':1,'endpoint':base,'identity':identity(base,model),'policy':policy,
            'regions':[] if regions is None else regions}


def validate_plan(plan,kind,selected):
    require(kind in {'image','pdf'},'Vision jobs currently support PDF and PNG/JPEG; rendered slide integration is separate.')
    require(isinstance(plan,dict) and set(plan)=={'schema_version','endpoint','identity','policy','regions'}
            and type(plan['schema_version']) is int and plan['schema_version']==1,'Invalid vision plan.')
    endpoint=plan['endpoint'];require(isinstance(endpoint,str),'Invalid vision endpoint.')
    parsed=urlparse(endpoint)
    require(parsed.scheme=='http' and parsed.hostname in {'127.0.0.1','localhost','::1'} and not parsed.username
            and parsed.path in {'','/'} and not parsed.query and not parsed.fragment,'Vision requires a local-only endpoint.')
    pinned=plan['identity']
    require(isinstance(pinned,dict) and set(pinned)=={'model','digest','runtime_version','details'}
            and isinstance(pinned['model'],str) and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}',pinned['model']))
            and 'cloud' not in pinned['model'].lower() and isinstance(pinned['digest'],str)
            and bool(re.fullmatch(r'[0-9a-f]{64}',pinned['digest'])) and isinstance(pinned['runtime_version'],str)
            and 0<len(pinned['runtime_version'])<=80 and isinstance(pinned['details'],dict)
            and len(canonical(pinned).encode())<=8192,'Invalid pinned vision model identity.')
    require(plan['policy'] in {'gaps','always'},'Vision policy must be gaps or always.')
    regions=plan['regions'];require(isinstance(regions,list) and len(regions)<=16,'Use at most 16 explicit vision regions per job.')
    seen=set();counts={}
    for region in regions:
        require(isinstance(region,dict) and set(region)=={'unit_number','bbox'} and type(region['unit_number']) is int
                and region['unit_number'] in selected,'Vision region refers to an unselected source unit.')
        bounds=normalized(region['bbox']);require(bounds is not None,'Vision needs a source rectangle.')
        key=(region['unit_number'],tuple(bounds));require(key not in seen,'Duplicate vision source region.');seen.add(key)
        counts[region['unit_number']]=counts.get(region['unit_number'],0)+1
    require(all(count<=4 for count in counts.values()) and (bool(regions) or len(selected)<=16),
            'Use at most four regions per unit or sixteen whole units per vision job.')
    return plan


class VisionAdapter:
    def __init__(self,native,plan,read_stage,write_stage,list_stages):
        self.native=native;self.count=native.count;self.plan=plan
        self.read_stage=read_stage;self.write_stage=write_stage;self.list_stages=list_stages

    def close(self):self.native.close()

    def extract(self,number):
        saved=self.read_stage(number,'native')
        if saved:result,assets=saved
        else:
            result,assets=self.native.extract(number)
            self.write_stage(number,'native',result,assets)
        result=copy.deepcopy(result)
        explicit=self.plan['regions']
        regions=[r['bbox'] for r in explicit if r['unit_number']==number] if explicit else [[0,0,1,1]]
        text=' '.join(b.get('text','') for b in result['blocks'])
        gap=result['kind']=='image' or len(text.split())<25 or bool(set(result['issues']) & {
            'encoding_anomaly','extractors_disagree','raster_regions_require_review','sparse_body_text'})
        selected=bool(regions) and (bool(explicit) or self.plan['policy']=='always' or gap)
        result['vision']={'schema_version':2,'status':'recognized_unverified' if selected else 'not_requested_for_unit',
                          'identity':copy.deepcopy(self.plan['identity']),'policy':self.plan['policy'],'candidates':[],
                          'eligible_for_answer_index':False}
        if not selected:return result,assets
        for index,bounds in enumerate(regions,1):
            stage=f'vision-{index:02d}'
            cached=self.read_stage(number,stage)
            if cached:
                candidate=cached[0]
                self.check_preparation_request(candidate['request'],number,bounds,assets[result['preview']])
            else:
                candidate=self.recover(number,index,bounds,assets[result['preview']])
                if candidate is None:candidate=self.recognize(number,index,bounds,assets[result['preview']])
                self.write_stage(number,stage,candidate,{})
            result['vision']['candidates'].append(candidate)
            result['issues'].extend(flag for flag in candidate['flags'] if flag not in result['issues'])
        return result,assets

    def check_preparation_request(self,request,number,bounds,preview):
        preparation=request.get('preparation')
        require(request.get('request_version')==2 and isinstance(preparation,dict)
                and preparation.get('recipe_id')==RECIPE_ID and preparation.get('limits')==preparation_signature(),
                'Vision preparation recipe changed; create a new job instead of reusing old pixels.')
        require(request['requested_bbox']==bounds and request['identity']==self.plan['identity']
                and request['unit_number']==number and request['source_preview_sha256']==hashlib.sha256(preview).hexdigest()
                and preparation['requested_bbox']==bounds and request['bbox']==preparation['bbox']
                and request['input_png_sha256']==preparation['input_png_sha256'],
                'Completed vision attempt differs from its requested source region.')

    def recover(self,number,index,bounds,preview):
        prefix=f'vision-{index:02d}-attempt-'
        for stage in reversed(self.list_stages(number)):
            if not stage['name'].startswith(prefix):continue
            audit,_=self.read_stage(number,stage['name'])
            if audit['status']!='completed_unverified':continue
            request=audit['request']
            self.check_preparation_request(request,number,bounds,preview)
            return self.candidate(audit,stage['name'])
        return None

    def candidate(self,audit,stage):
        request=audit['request'];raw=json.loads(audit['raw_response_json'])
        answer=validate_answer(json.loads(raw['message']['content']))
        flags=['vision_transcription_unverified','scientific_symbols_unverified','vision_source_coverage_unverified']
        if answer['tables']:flags.append('vision_table_topology_unverified')
        if answer['uncertain']:flags.append('vision_reported_uncertainty')
        if not answer['text'].strip() and not answer['tables']:flags.append('vision_returned_no_text')
        return {'id':request['region_id'],'unit_number':request['unit_number'],'status':'recognized_unverified','bbox':request['bbox'],
                'request':request,'answer':answer,'raw_response_json':audit['raw_response_json'],'attempt_stage':stage,
                'wall_seconds':audit['wall_seconds'],'flags':flags,'eligible_for_answer_index':False}

    def recognize(self,number,index,bounds,preview):
        prefix=f'vision-{index:02d}-attempt-'
        previous=[s for s in self.list_stages(number) if s['name'].startswith(prefix)]
        require(len(previous)<50,'Vision region reached its fifty-attempt limit; create a new job.')
        attempt=len(previous)+1;stage=prefix+f'{attempt:02d}'
        request={'request_version':2,'unit_number':number,'region_id':f'vision-{index:02d}','requested_bbox':bounds,
                 'preparation':None,'preparation_recipe':preparation_signature(),
                 'source_preview_sha256':hashlib.sha256(preview).hexdigest(),
                 'identity':copy.deepcopy(self.plan['identity']),'prompt_sha256':sha(PROMPT),'schema_sha256':sha(SCHEMA),
                 'options':copy.deepcopy(OPTIONS),'eligible_for_answer_index':False}
        started=time.perf_counter();raw=None
        audit={'unit_number':number,'status':'failed','request':request,'raw_response_json':None,
               'eligible_for_answer_index':False}
        try:
            image,preparation=self.native.vision_region(number,bounds)
            request.update(preparation=preparation,**{k:preparation[k] for k in
                ['bbox','render_size','crop_pixels','input_size','input_png_sha256']})
            audit['preparation_wall_seconds']=round(time.perf_counter()-started,4)
            self.check_identity()
            import base64
            raw=local_api(self.plan['endpoint'],'/api/chat',{'model':self.plan['identity']['model'],
                'messages':[{'role':'user','content':PROMPT,'images':[base64.b64encode(image).decode()]}],
                'format':SCHEMA,'stream':False,'think':False,'options':OPTIONS,'keep_alive':'2m'})
            audit['raw_response_json']=canonical(raw)
            require(raw.get('model')==self.plan['identity']['model'],'Vision response model tag differs from its pinned request.')
            require(raw.get('done') is True and raw.get('done_reason')=='stop','Vision response was incomplete or truncated.')
            message=raw.get('message',{})
            require(message.get('role')=='assistant' and not message.get('tool_calls') and isinstance(message.get('content'),str),
                    'Vision returned tool calls or an invalid transcription message.')
            def pairs(items):
                value={}
                for key,item in items:require(key not in value,'Duplicate vision output field.');value[key]=item
                return value
            answer=validate_answer(json.loads(message['content'],object_pairs_hook=pairs))
            self.check_identity()
            audit.update(status='completed_unverified',wall_seconds=round(time.perf_counter()-started,4))
            self.write_stage(number,stage,audit,{})
            return self.candidate(audit,stage)
        except Exception as error:
            audit.update(error=f'{type(error).__name__}: {str(error)[:1000]}',wall_seconds=round(time.perf_counter()-started,4))
            self.write_stage(number,stage,audit,{})
            raise

    def check_identity(self):
        current=identity(self.plan['endpoint'],self.plan['identity']['model'])
        require(current==self.plan['identity'],'Vision model digest or runtime changed; restore the pinned model or create a new job.')
