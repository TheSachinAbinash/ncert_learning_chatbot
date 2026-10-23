"""Compare local vision transcription on identical checksum-bound image crops."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import time
from .ocr import WindowsOcr
from .unit_review import canonical, require, sha

from .vision_protocol import PROMPT,SCHEMA,OPTIONS,local_api,validate_answer


def distance(a,b):
    previous=list(range(len(b)+1))
    for i,left in enumerate(a,1):
        row=[i]
        for j,right in enumerate(b,1):row.append(min(row[-1]+1,previous[j]+1,previous[j-1]+(left!=right)))
        previous=row
    return previous[-1]


def score(case,answer,*,table_supported=True):
    validate_answer(answer)
    tables=answer['tables']
    expected=' '.join(case['expected_text'].split());observed=' '.join(answer['text'].split())
    cells=matched=0
    for t,table in enumerate(case.get('expected_tables',[])):
        actual=tables[t]['rows'] if t<len(tables) else []
        for r,row in enumerate(table):
            for c,value in enumerate(row):
                cells+=1
                if r<len(actual) and c<len(actual[r]) and ' '.join(actual[r][c].split())==' '.join(value.split()):matched+=1
    return {'exact_text_whitespace_only':expected==observed,'character_error_rate':distance(expected,observed)/max(1,len(expected)),
            'word_error_rate':distance(expected.split(),observed.split())/max(1,len(expected.split())),
            'expected_characters':len(expected),'output_characters':len(observed),
            'blank_invention':not expected and bool(observed or tables or answer['uncertain']),
            'table_supported':table_supported,'table_cells':cells,'matching_cells':matched if table_supported else None,
            'exact_tables':tables==[{'rows':rows} for rows in case.get('expected_tables',[])] if table_supported else None,
            'eligible_for_answer_index':False}


def load_cases(path):
    path=Path(path).resolve();require(path.stat().st_size<=128*1024,"Vision challenge exceeds 128 KiB.")
    challenge=json.loads(path.read_text(encoding='utf-8'))
    require(challenge.get('schema_version')==1 and challenge.get('kind')=='vision_transcription_challenge'
            and challenge.get('split')=='development_diagnostic' and 1<=len(challenge['cases'])<=12,"Invalid vision challenge.")
    ids=set()
    for case in challenge['cases']:
        require(isinstance(case['id'],str) and case['id'].isascii() and case['id'].replace('-','').isalnum()
                and case['id'] not in ids,"Invalid or duplicate image case.");ids.add(case['id'])
        image=(path.parent/case['image']).resolve()
        require(image.is_relative_to(path.parent) and image.suffix.lower()=='.png' and image.stat().st_size<=2*1024*1024,"Unsafe or oversized benchmark image.")
        require(hashlib.sha256(image.read_bytes()).hexdigest()==case['image_sha256'],"Benchmark image checksum differs.")
        require(isinstance(case['expected_text'],str) and len(case['expected_text'])<=4000,"Invalid image transcription reference.")
    return challenge


def run(challenge_path,output,*,model=None,base='http://127.0.0.1:11435',windows=False):
    require(windows != bool(model),"Select a local model or Windows OCR.")
    challenge_path=Path(challenge_path).resolve();challenge=load_cases(challenge_path)
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    metadata={'engine':'windows.media.ocr' if windows else model,'challenge_sha256':sha(challenge),
              'prompt_sha256':sha(PROMPT),'prompt':PROMPT,'options':OPTIONS,'eligible_for_answer_index':False}
    if not windows:
        require('cloud' not in model.lower(),"Cloud model tags are not allowed in the local benchmark.")
        metadata['runtime']=local_api(base,'/api/version')
        metadata['model']=local_api(base,'/api/show',{'model':model})
        require('vision' in metadata['model'].get('capabilities',[]),"Selected model does not advertise vision support.")
        metadata['tags']=local_api(base,'/api/tags')
    (output/'metadata.json').write_text(canonical(metadata),encoding='utf-8')
    results=[]
    for case in challenge['cases']:
        image=(challenge_path.parent/case['image']).resolve();started=time.perf_counter()
        record={'case_id':case['id'],'image_sha256':case['image_sha256'],'eligible_for_answer_index':False}
        try:
            if windows:
                from PIL import Image
                import tempfile
                with Image.open(image) as pixels:width,height=pixels.size
                # The adapter requires its input and request in an owned temporary directory.
                temporary_root=Path('tmp/vision-benchmark').resolve();temporary_root.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=temporary_root) as directory:
                    workspace=Path(directory).resolve();require(workspace.is_relative_to(temporary_root),'Invalid OCR temporary directory.')
                    target=workspace/'source.png';target.write_bytes(image.read_bytes())
                    raw=WindowsOcr().recognize([{'id':case['id'],'path':str(target),'width':width,'height':height}],workspace)
                result=raw['results'][0];require(result.get('status')=='recognized_unverified','Windows OCR failed.')
                answer={'text':result.get('text',''),'tables':[],'uncertain':[]};record['raw']=raw
            else:
                payload={'model':model,'messages':[{'role':'user','content':PROMPT,'images':[base64.b64encode(image.read_bytes()).decode()]}],
                         'format':SCHEMA,'stream':False,'think':False,'options':OPTIONS,'keep_alive':'2m'}
                raw=local_api(base,'/api/chat',payload);record['raw']=raw
                require(raw.get('done') is True and raw.get('done_reason')=='stop',"Model output was incomplete or truncated.")
                answer=json.loads(raw['message']['content'])
                record['loaded_models']=local_api(base,'/api/ps')
            record.update(status='completed_unverified',answer=answer,metrics=score(case,answer,table_supported=not windows))
        except (ValueError,OSError,KeyError,TypeError) as error:record.update(status='failed',error=f'{type(error).__name__}: {str(error)[:500]}')
        record['wall_seconds']=round(time.perf_counter()-started,4);results.append(record)
        (output/(case['id']+'.json')).write_text(canonical(record),encoding='utf-8')
        print(json.dumps({k:record[k] for k in ('case_id','status','wall_seconds')}),flush=True)
    report={'schema_version':1,'kind':'local_vision_benchmark','engine':metadata['engine'],'challenge_sha256':sha(challenge),
            'held_out':False,'results':results,'eligible_for_answer_index':False,
            'limitations':['Small manually transcribed development set; not corpus accuracy or a scientific-content approval.',
                           'CER/WER preserve case and notation and collapse whitespace only; error rates may exceed 1.',
                           'All engines use identical image bytes; crop experiments do not establish full-page extraction quality.',
                           'Reported model size/VRAM from the server are not measured peak memory or Android measurements.']}
    (output/'report.json').write_text(canonical(report),encoding='utf-8');return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('challenge',type=Path);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--model');parser.add_argument('--windows',action='store_true');parser.add_argument('--base',default='http://127.0.0.1:11435')
    args=parser.parse_args()
    try:run(args.challenge,args.out,model=args.model,base=args.base,windows=args.windows)
    except (ValueError,OSError,KeyError,TypeError) as error:parser.exit(2,f'Vision benchmark failed: {error}\n')


if __name__=='__main__':main()
