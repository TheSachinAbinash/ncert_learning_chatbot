"""Read-only environment preflight and bounded source-lookup timing."""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import statistics
import time

from .library import Library,require


def probe():
    connection=sqlite3.connect(':memory:')
    try:
        try:connection.execute('CREATE VIRTUAL TABLE probe USING fts5(text)');fts5=True
        except sqlite3.OperationalError:fts5=False
    finally:connection.close()
    tools={name:bool(shutil.which(name)) for name in ['node','rustc','cargo','java','adb','cmake','ollama']}
    android={key:bool(os.environ.get(key) and Path(os.environ[key]).is_dir()) for key in ['ANDROID_HOME','ANDROID_SDK_ROOT','NDK_HOME','JAVA_HOME']}
    return {'schema_version':1,'kind':'study_environment_preflight','system':platform.system(),'architecture':platform.machine(),
            'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'fts5':fts5,'tools_on_path':tools,
            'declared_android_directories':android,'android_device_performance':'not_measured',
            'detection_scope':'PATH and explicit environment variables only; no installation, download, device access, or model loading.'}


def benchmark(path,query,repeats=20):
    require(type(repeats) is int and 1<=repeats<=100,'Use 1–100 timing samples.')
    started=time.perf_counter();library=Library(path);opened=time.perf_counter();samples=[]
    for _ in range(repeats):
        tick=time.perf_counter();result=library.search(query)
        for row in result['results']:
            for excerpt in row['excerpts']:
                resolved=library.resolve_citation(excerpt['citation']);require(resolved['quote']==excerpt['quote'],'Citation round-trip differs.')
        samples.append((time.perf_counter()-tick)*1000)
    ordered=sorted(samples)
    return {'library_id':library.id,'library_bytes':Path(path).stat().st_size,'open_milliseconds':round((opened-started)*1000,4),
            'query':query,'samples':repeats,'status':result['status'],'matches':len(result['results']),
            'search_and_citation_milliseconds':{'first':round(samples[0],4),'median':round(statistics.median(samples),4),
                                                'p95':round(ordered[max(0,(95*len(ordered)+99)//100-1)],4)},
            'limitations':'Tiny selected library on this host and filesystem cache; not full-corpus, UI, model, or Android latency.',
            'eligible_for_answer_index':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--library',type=Path);parser.add_argument('--query')
    parser.add_argument('--out',type=Path);args=parser.parse_args()
    try:
        require(bool(args.library)==bool(args.query),'Provide both --library and --query for lookup timing.')
        report=probe()
        if args.library:report['lookup']=benchmark(args.library,args.query)
        if args.out:
            with args.out.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        print(json.dumps(report))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as error:parser.exit(2,f'Environment diagnostic failed: {error}\n')


if __name__=='__main__':main()
