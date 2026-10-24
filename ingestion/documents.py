"""Bounded original-document builder: managed staging, supervised units, CAS audit.

This is a new store/CLI, not an in-place rewrite of historical JobStore records.
Review snapshots retain the existing version-1 projection and physical numbers.
"""
import argparse
import base64
from contextlib import contextmanager, closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import time

from .adapters import identify, runtime_signature
from .inspect_pdf import InspectionError, MIB, registered_source
from .jobs import digest, encoded, exclusive, no_approval
from .supervisor import WorkerCancelled, WorkerFailure, run_worker

APPLICATION_ID = 0x4E434434
MAX_SOURCE_BYTES = 64 * MIB
MAX_UNITS = 800  # Existing 3-digit asset names and bounded coverage arrays.
MAX_RETAINED_BYTES = 256 * MIB
MAX_DATABASE_BYTES = 1024 * MIB
RESERVE_BYTES = 64 * MIB
MAX_EXPORT_BYTES = 8 * MIB
MAX_WINDOWS_PPTX_STAGE_CHARS = 50  # Conservative converter profile/cache path headroom.


def file_hash(path, limit=MAX_SOURCE_BYTES):
    total, value = 0, hashlib.sha256()
    with Path(path).open('rb') as stream:
        while data := stream.read(MIB):
            total += len(data)
            if total > limit:
                raise InspectionError(f'Source exceeds {limit // MIB} MiB; use a supported original or revise the measured budget.')
            value.update(data)
    if not total:
        raise InspectionError('Source is empty.')
    return value.hexdigest()


def atomic_file(path, data):
    with Path(path).open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def config_valid(config):
    if (not isinstance(config, dict) or set(config) not in ({'ocr','language'}, {'ocr','language','vision'})
            or config['ocr'] not in {'disabled','windows'} or not isinstance(config['language'], str)
            or not re.fullmatch(r'[a-z]{2}(?:-[A-Z]{2})?', config['language'])):
        raise InspectionError('Invalid OCR configuration.')
    return config


def extraction_signature(config):
    signature = runtime_signature(config)
    signature['document_runner'] = {'schema_version': 1, 'max_units': MAX_UNITS,
        'max_source_bytes': MAX_SOURCE_BYTES, 'code_sha256': {name: digest(Path(__file__).with_name(name).read_bytes())
            for name in ('documents.py','document_worker.py','supervisor.py','render_slides.py','jobs.py')}}
    return signature


class DocumentStore:
    def __init__(self, path, *, stage_root=None, deadline=60, memory_mib=1536):
        self.path = Path(path).resolve()
        configured = stage_root or os.environ.get('NCERT_STAGING_ROOT')
        if not configured:
            raise InspectionError('Set --stage-root or NCERT_STAGING_ROOT to your E: staging directory; no source cache defaults to C:.')
        self.root = Path(configured).resolve()
        self.deadline, self.memory_mib = deadline, memory_mib
        if not 0 < deadline <= 900 or type(memory_mib) is not int or not 256 <= memory_mib <= 4096:
            raise InspectionError('Use deadline 0–900 seconds and memory 256–4096 MiB.')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.root.mkdir(parents=True, exist_ok=True)
        self.sources = self.root/'sources'; self.sources.mkdir(exist_ok=True)
        self.work = self.root/'workers'; self.work.mkdir(exist_ok=True)
        self.lock = self.root/'controller.lock'
        with exclusive(self.root/'initialize.lock'):
            owner = self.root/'store.json'
            if owner.exists():
                if owner.stat().st_size>8192 or json.loads(owner.read_text(encoding='utf-8')) != {'database':str(self.path),'schema_version':1}:
                    raise InspectionError('Staging root belongs to another database; use one controller store per root.')
            else:
                atomic_file(owner,encoded({'database':str(self.path),'schema_version':1}).encode())
            if self.path.exists():
                with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro', uri=True)) as db:
                    if (db.execute('PRAGMA application_id').fetchone()[0] != APPLICATION_ID
                            or db.execute('PRAGMA user_version').fetchone()[0] != 1):
                        raise InspectionError('Not a bounded document store; historical job databases are read separately.')
            else:
                with self.connection() as db:
                    db.executescript(f"""
                        PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version=1;
                        CREATE TABLE settings(root TEXT NOT NULL);
                        CREATE TABLE jobs(id TEXT PRIMARY KEY, source TEXT NOT NULL, fingerprint TEXT NOT NULL,
                            format TEXT NOT NULL, signature TEXT NOT NULL, source_units INTEGER NOT NULL,
                            original_path TEXT NOT NULL, staged_name TEXT NOT NULL, released INTEGER NOT NULL DEFAULT 0,
                            state TEXT NOT NULL, request TEXT, error TEXT, created REAL NOT NULL, updated REAL NOT NULL);
                        CREATE TABLE units(job TEXT NOT NULL REFERENCES jobs(id), number INTEGER NOT NULL,
                            state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT,
                            result TEXT REFERENCES blobs(sha), checkpoint_sha256 TEXT, metrics TEXT,
                            PRIMARY KEY(job,number));
                        CREATE TABLE blobs(sha TEXT PRIMARY KEY, data BLOB NOT NULL);
                        CREATE TABLE assets(job TEXT NOT NULL, number INTEGER NOT NULL, stage TEXT NOT NULL,
                            name TEXT NOT NULL, sha TEXT NOT NULL REFERENCES blobs(sha),
                            PRIMARY KEY(job,number,stage,name), FOREIGN KEY(job,number) REFERENCES units(job,number));
                        CREATE TABLE stages(job TEXT NOT NULL, number INTEGER NOT NULL, name TEXT NOT NULL,
                            result TEXT NOT NULL REFERENCES blobs(sha), sha256 TEXT NOT NULL,
                            PRIMARY KEY(job,number,name), FOREIGN KEY(job,number) REFERENCES units(job,number));
                        CREATE TABLE regions(job TEXT NOT NULL REFERENCES jobs(id), identity TEXT NOT NULL,
                            metadata TEXT NOT NULL REFERENCES blobs(sha), png TEXT NOT NULL REFERENCES blobs(sha),
                            PRIMARY KEY(job,identity));
                        CREATE TABLE events(id INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id),
                            number INTEGER, event TEXT NOT NULL, detail TEXT, time REAL NOT NULL);
                    """)
                    db.execute('INSERT INTO settings VALUES(?)', (str(self.root),))
            with self.connection() as db:
                if db.execute('SELECT root FROM settings').fetchone()[0] != str(self.root):
                    raise InspectionError('Store is pinned to another staging root; use its original --stage-root.')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA synchronous=FULL')
        size = db.execute('PRAGMA page_size').fetchone()[0]
        db.execute(f'PRAGMA max_page_count={MAX_DATABASE_BYTES // size}')
        try:
            with db:
                yield db
        finally:
            db.close()

    def row(self, db, job):
        if not isinstance(job, str) or not re.fullmatch('[0-9a-f]{32}', job):
            raise InspectionError('Invalid document job ID.')
        row = db.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone()
        if row is None:
            raise InspectionError('Unknown document job.')
        return row

    def event(self, db, job, event, number=None, detail=None):
        db.execute('INSERT INTO events(job,number,event,detail,time) VALUES(?,?,?,?,?)',
                   (job,number,event,encoded(detail) if detail is not None else None,time.time()))

    def disk_estimate(self, size):
        # Output reservation includes rollback journal headroom; not a decompression bound.
        return {'source_bytes': size, 'source_copy_peak_bytes': 2*size,
                'worker_temporary_ceiling_bytes': 160*MIB, 'retained_store_ceiling_bytes': MAX_RETAINED_BYTES,
                'required_free_bytes': 2*size + 160*MIB + 2*MAX_RETAINED_BYTES + RESERVE_BYTES,
                'free_bytes': shutil.disk_usage(self.root).free,
                'note': 'Conservative admission estimate, not an OS disk quota or a parser-memory estimate.'}

    def stage(self, path):
        path = Path(path).resolve()
        kind = identify(path)
        size = path.stat().st_size
        if not 0 < size <= MAX_SOURCE_BYTES:
            raise InspectionError('Source is empty or exceeds 64 MiB.')
        fingerprint = file_hash(path)
        destination = self.sources/(fingerprint + { 'pdf':'.pdf','pptx':'.pptx','image':path.suffix.lower() }[kind])
        estimate = self.disk_estimate(size)
        if destination.exists():
            if file_hash(destination) != fingerprint:
                raise InspectionError('Cached source fingerprint failed; release/remove the damaged owned cache explicitly.')
            return destination, fingerprint, kind, size, estimate, True
        if estimate['free_bytes'] < estimate['required_free_bytes']:
            raise InspectionError('Insufficient staging disk headroom; choose a larger staging volume or explicitly release unused sources.')
        partial = destination.with_suffix(destination.suffix+'.partial')
        try:
            with path.open('rb') as source, partial.open('xb') as target:
                copied = 0
                while data := source.read(MIB):
                    copied += len(data)
                    if copied > MAX_SOURCE_BYTES:
                        raise InspectionError('Source grew while staging.')
                    target.write(data)
                target.flush(); os.fsync(target.fileno())
            if copied != size or file_hash(partial) != fingerprint:
                raise InspectionError('Source changed while staging; partial copy was discarded.')
            os.replace(partial,destination)
        finally:
            partial.unlink(missing_ok=True)
        return destination, fingerprint, kind, size, estimate, False

    def recover_temporary(self):
        # Caller owns global root lock: no active staging/worker is removed.
        removed = 0
        for path in self.sources.glob('*.partial'):
            if re.fullmatch(r'[0-9a-f]{64}\.(?:pdf|pptx|png|jpg|jpeg)\.partial',path.name):
                path.unlink(); removed += 1
        for path in self.work.glob('run-*'):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path); removed += 1
        return removed

    def worker(self, request, *, cancelled=lambda:False):
        directory = self.work/('run-'+os.urandom(16).hex())
        try:
            return run_worker(request,directory,deadline=self.deadline,memory_mib=self.memory_mib,cancelled=cancelled)
        finally:
            if directory.exists():
                shutil.rmtree(directory)

    def create(self, path, *, units=None, config=None, drive_source_id=None):
        config = config_valid({'ocr':'disabled','language':'en-US'} if config is None else config)
        # Reject invalid source identity before copying/parsing any registered bytes.
        registered = None
        if drive_source_id:
            inventory = json.loads(Path(__file__).with_name('samples').joinpath('drive_inventory.json').read_text(encoding='utf-8'))
            registered = registered_source(inventory, drive_source_id)
            if (identify(path) != 'pdf' or Path(path).stat().st_size != registered['size_bytes']
                    or file_hash(path) != registered.get('sha256')):
                raise InspectionError('Drive source differs from its authorized inventory and pinned SHA.')
        with exclusive(self.lock):
            self.recover_temporary()
            staged, fingerprint, kind, size, estimate, reused = self.stage(path)
            source = {'id': 'local:'+fingerprint,'name':Path(path).name,'origin':'explicit_local_import',
                      'size_bytes':size,'authority':'unverified'}
            if registered:
                source.update(id=registered['id'],name=registered['name'],url=registered['url'],origin='registered_drive_source')
            signature = extraction_signature(config)
            # Discovery always runs with native OCR disabled; no model calls.
            discovered, metrics = self.worker({'action':'discover','source_path':str(staged),
                'source_sha256':fingerprint,'format':kind,'config':{'ocr':'disabled','language':'en-US'}})
            count = discovered['source_units']
            selected = sorted(range(1,count+1) if units is None else units)
            if (not 1 <= count <= MAX_UNITS or not selected or len(selected)!=len(set(selected))
                    or any(type(n) is not int or not 1<=n<=count for n in selected)):
                raise InspectionError('Select distinct physical units within the 800-unit source ceiling.')
            if 'vision' in config:
                from .vision_adapter import validate_plan
                if config['ocr'] != 'disabled':
                    raise InspectionError('Vision comparison requires native extraction with OCR disabled.')
                validate_plan(config['vision'],kind,selected)
            identity = {'source_id':source['id'],'sha256':fingerprint,'kind':kind,'signature':signature,'units':selected}
            job = digest(encoded(identity).encode())[:32]
            with self.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM jobs WHERE id=?',(job,)).fetchone():
                    db.execute('UPDATE jobs SET released=0 WHERE id=?',(job,))
                    return job
                now = time.time()
                db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (job,encoded(source),fingerprint,kind,encoded(signature),count,str(Path(path).resolve()),
                     staged.name,0,'queued',None,None,now,now))
                db.executemany("INSERT INTO units(job,number,state) VALUES(?,?,'pending')",[(job,n) for n in selected])
                self.event(db,job,'created',detail={'staging':estimate,'cache_reused':reused,'discovery':metrics})
            return job

    def status(self, job):
        with self.connection() as db:
            row = self.row(db,job)
            units = [dict(r) for r in db.execute('SELECT number,state,attempts,error,checkpoint_sha256 AS sha256,metrics FROM units WHERE job=? ORDER BY number',(job,))]
        for unit in units:
            unit['metrics'] = json.loads(unit['metrics']) if unit['metrics'] else None
        return {'job_id':job,'source':json.loads(row['source']),'document_id':'sha256:'+row['fingerprint'],
                'format':row['format'],'source_units':row['source_units'],'state':row['state'],'request':row['request'],
                'error':row['error'],'created_at':row['created'],'updated_at':row['updated'],
                'extraction_signature':json.loads(row['signature']),'units':units,
                'staging':{'root':str(self.root),'source_cached':(self.sources/row['staged_name']).is_file(),
                           'released':bool(row['released'])},'eligible_for_answer_index':False}

    def request(self, job, action):
        if action not in {'pause','cancel','resume'}:
            raise InspectionError('Unsupported document action.')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE'); row = self.row(db,job)
            if action == 'resume' and row['state'] in {'running','cancelling'}:
                raise InspectionError('Wait for worker termination before resuming.')
            state = ('paused' if action=='resume' else 'cancelling' if row['state']=='running' and action=='cancel'
                     else row['state'] if row['state']=='running' else 'paused' if action=='pause' else 'cancelled')
            db.execute('UPDATE jobs SET state=?,request=?,updated=? WHERE id=?',
                       (state,None if action=='resume' else action,time.time(),job))
            self.event(db,job,action+'_requested')
        return self.status(job)

    def cancelled(self, job):
        with self.connection() as db:
            return self.row(db,job)['request'] in {'pause','cancel'}

    def put_blob(self, db, data):
        sha = digest(data)
        existing = db.execute('SELECT data FROM blobs WHERE sha=?',(sha,)).fetchone()
        if existing is not None:
            if existing[0] != data:
                raise InspectionError('Content-addressed blob checksum collision/corruption.')
        else:
            used = db.execute('SELECT coalesce(sum(length(data)),0) FROM blobs').fetchone()[0]
            if used+len(data) > MAX_RETAINED_BYTES:
                raise InspectionError('Store retained audit exceeds 256 MiB; begin another bounded store for additional chapters.')
            db.execute('INSERT INTO blobs VALUES(?,?)',(sha,data))
        return sha

    def blob(self, db, sha):
        row = db.execute('SELECT data FROM blobs WHERE sha=?',(sha,)).fetchone()
        if row is None or digest(row[0]) != sha:
            raise InspectionError('Stored blob checksum failed.')
        return row[0]

    def put_value(self, db, value):
        # Typed internal encoding; user dictionary keys cannot impersonate refs.
        # Long text/raw response strings are shared by stages and final records.
        def pack(value):
            if isinstance(value,dict): return ['d',{k:pack(v) for k,v in value.items()}]
            if isinstance(value,list): return ['l',[pack(v) for v in value]]
            if isinstance(value,str) and len(value.encode()) >= 1024:
                return ['s',self.put_blob(db,value.encode())]
            return ['v',value]
        return self.put_blob(db,encoded(pack(value)).encode())

    def value(self, db, sha):
        def unpack(value,depth=0):
            if depth > 80: raise InspectionError('Stored record nesting exceeds its limit.')
            tag, payload = value
            if tag=='d': return {k:unpack(v,depth+1) for k,v in payload.items()}
            if tag=='l': return [unpack(v,depth+1) for v in payload]
            if tag=='s': return self.blob(db,payload).decode('utf-8')
            if tag=='v': return payload
            raise InspectionError('Invalid stored record tag.')
        result = unpack(json.loads(self.blob(db,sha)))
        if len(encoded(result).encode()) > 2*MIB:
            raise InspectionError('Stored record exceeds hydrated size budget.')
        no_approval(result)
        return result

    def save_assets(self, db, job, number, stage, assets):
        if (not isinstance(assets,dict) or len(assets)>32 or any(
                not re.fullmatch(rf'unit-{number:03d}(?:-image-\d{{2}})?\.jpg',name)
                or not isinstance(data,bytes) or len(data)>2*MIB for name,data in assets.items())
                or sum(map(len,assets.values()))>4*MIB):
            raise InspectionError('Invalid or oversized unit asset.')
        for name,data in assets.items():
            db.execute('INSERT INTO assets VALUES(?,?,?,?,?)',(job,number,stage,name,self.put_blob(db,data)))

    def load_assets(self, db, job, number, stage):
        return {r['name']:self.blob(db,r['sha']) for r in db.execute(
            'SELECT name,sha FROM assets WHERE job=? AND number=? AND stage=? ORDER BY name',(job,number,stage))}

    def write_stage(self, job, number, name, result, assets):
        if not re.fullmatch(r'native|vision-\d{2}(?:-attempt-\d{2})?',name):
            raise InspectionError('Invalid processing stage name.')
        no_approval(result)
        if result.get('unit_number')!=number or result.get('eligible_for_answer_index') is not False or len(encoded(result).encode())>2*MIB:
            raise InspectionError('Invalid or oversized processing stage.')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE'); self.row(db,job)
            unit = db.execute('SELECT state FROM units WHERE job=? AND number=?',(job,number)).fetchone()
            if unit is None or unit[0]!='running':
                raise InspectionError('Stage unit is not claimed.')
            self.save_assets(db,job,number,name,assets)
            db.execute('INSERT INTO stages VALUES(?,?,?,?,?)',(job,number,name,self.put_value(db,result),digest(encoded(result).encode())))
            self.event(db,job,'stage_checkpointed',number,{'stage':name})

    def read_stage(self, job, number, name):
        with self.connection() as db:
            self.row(db,job)
            stage = db.execute('SELECT result,sha256 FROM stages WHERE job=? AND number=? AND name=?',(job,number,name)).fetchone()
            if stage is None: return None
            result = self.value(db,stage['result'])
            if digest(encoded(result).encode()) != stage['sha256']:
                raise InspectionError('Stored stage checksum failed.')
            if result.get('unit_number') != number or result.get('eligible_for_answer_index') is not False:
                raise InspectionError('Stored stage unit or approval differs.')
            return result, self.load_assets(db,job,number,name)

    def list_stages(self, job, number):
        with self.connection() as db:
            self.row(db,job)
            return [dict(r) for r in db.execute('SELECT name,sha256 FROM stages WHERE job=? AND number=? ORDER BY name',(job,number))]

    def checkpoint(self, job, number, result, assets, metrics):
        no_approval(result)
        if result.get('eligible_for_answer_index') is not False or result.get('unit_number')!=number:
            raise InspectionError('Worker returned an invalid or approved unit.')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE'); row = self.row(db,job)
            claimed = db.execute('SELECT state,result FROM units WHERE job=? AND number=?',(job,number)).fetchone()
            if claimed is None or claimed['state']!='running' or claimed['result'] is not None:
                raise InspectionError('Checkpoint would replace an existing or unclaimed unit.')
            if row['request'] in {'pause','cancel'}:
                raise WorkerCancelled('Pause/cancel requested before checkpoint.')
            result.update(document_id='sha256:'+row['fingerprint'],source_id=json.loads(row['source'])['id'],
                          adapter_signature_sha256=digest(row['signature'].encode()))
            result['assets'] = [{'name':name,'sha256':digest(data),'size_bytes':len(data)} for name,data in sorted(assets.items())]
            payload = encoded(result).encode()
            if len(payload)>2*MIB or len(payload)+sum(map(len,assets.values()))>4*MIB:
                raise InspectionError('Unit result exceeds its checkpoint budget.')
            self.save_assets(db,job,number,'final',assets)
            pointer = self.put_value(db,result)
            db.execute("UPDATE units SET state='succeeded',result=?,checkpoint_sha256=?,metrics=?,error=NULL WHERE job=? AND number=?",
                       (pointer,digest(payload),encoded(metrics),job,number))
            self.event(db,job,'unit_checkpointed',number)

    def run(self, job, *, max_units=16, retry_failed=False):
        if type(max_units) is not int or not 1<=max_units<=80:
            raise InspectionError('A batch processes 1–80 physical units.')
        with exclusive(self.lock):
            self.recover_temporary()
            with self.connection() as db: row = self.row(db,job)
            if row['request']=='cancel' or row['state']=='cancelled':
                raise InspectionError('Job cancelled; explicitly resume before running.')
            if encoded(extraction_signature(json.loads(row['signature'])['config'])) != row['signature']:
                raise InspectionError('Extraction runtime changed; create a new job and preserve historical checkpoints.')
            staged = self.sources/row['staged_name']
            try:
                if row['released'] or file_hash(staged) != row['fingerprint']:
                    raise InspectionError('Source cache released or fingerprint changed; create again from the matching original to restage.')
            except (OSError,InspectionError) as error:
                with self.connection() as db:
                    db.execute("UPDATE jobs SET state='source_required',error=?,updated=? WHERE id=?",(str(error),time.time(),job))
                raise
            with self.connection() as db:
                db.execute('BEGIN IMMEDIATE'); current = self.row(db,job)
                if current['request'] in {'pause','cancel'}: return self.status(job)
                db.execute("UPDATE units SET state='pending',error='Interrupted before checkpoint' WHERE job=? AND state='running'",(job,))
                if retry_failed: db.execute("UPDATE units SET state='pending' WHERE job=? AND state='failed'",(job,))
                db.execute("UPDATE jobs SET state='running',error=NULL,updated=? WHERE id=?",(time.time(),job))
                self.event(db,job,'worker_started')
            try:
                for _ in range(max_units):
                    with self.connection() as db:
                        db.execute('BEGIN IMMEDIATE')
                        if self.row(db,job)['request'] in {'pause','cancel'}: break
                        unit = db.execute("SELECT number FROM units WHERE job=? AND state='pending' ORDER BY number LIMIT 1",(job,)).fetchone()
                        if unit is None: break
                        number = unit['number']
                        db.execute("UPDATE units SET state='running',attempts=attempts+1,error=NULL WHERE job=? AND number=?",(job,number))
                        self.event(db,job,'unit_started',number)
                    try:
                        if shutil.disk_usage(self.root).free < RESERVE_BYTES + 160*MIB:
                            raise InspectionError('Insufficient free disk headroom before unit; existing checkpoints are retained.')
                        value, metrics = self.worker({'action':'extract','source_path':str(staged),
                            'source_sha256':row['fingerprint'],'source_units':row['source_units'],'format':row['format'],
                            'config':json.loads(row['signature'])['config'],'number':number,'db':str(self.path),
                            'stage_root':str(self.root),'job_id':job},cancelled=lambda:self.cancelled(job))
                        assets = {k:base64.b64decode(v,validate=True) for k,v in value['assets'].items()}
                        self.checkpoint(job,number,value['result'],assets,metrics)
                    except WorkerCancelled:
                        with self.connection() as db:
                            db.execute("UPDATE units SET state='pending',error='Worker stopped before checkpoint' WHERE job=? AND number=? AND state='running'",(job,number))
                            self.event(db,job,'unit_stopped',number)
                        break
                    except Exception as error:
                        with self.connection() as db:
                            db.execute("UPDATE units SET state='failed',error=? WHERE job=? AND number=? AND state='running'",
                                (f'{type(error).__name__}: {str(error)[:1000]}',job,number))
                            self.event(db,job,'unit_failed',number,{'type':type(error).__name__})
                with self.connection() as db:
                    db.execute('BEGIN IMMEDIATE'); request = self.row(db,job)['request']
                    states = {r[0] for r in db.execute('SELECT state FROM units WHERE job=?',(job,))}
                    state = ('cancelled' if request=='cancel' else 'paused' if 'pending' in states or request=='pause'
                             else 'completed_with_errors' if 'failed' in states else 'awaiting_review')
                    db.execute('UPDATE jobs SET state=?,updated=? WHERE id=?',(state,time.time(),job))
                    self.event(db,job,'worker_stopped',detail={'state':state})
            except BaseException as error:
                with self.connection() as db:
                    db.execute("UPDATE jobs SET state='interrupted',error=?,updated=? WHERE id=?",(type(error).__name__,time.time(),job))
                raise
        return self.status(job)

    def regions(self, job, requests):
        """Render original crops under the same source/resource controls; cache by request."""
        from .region_inputs import bounds
        if not isinstance(requests,list) or not 1<=len(requests)<=16:
            raise InspectionError('Select 1–16 original regions.')
        status = self.status(job); selected = {u['number'] for u in status['units']}
        seen = set()
        for request in requests:
            if (not isinstance(request,dict) or set(request)!={'id','unit_number','bbox'}
                    or not isinstance(request['id'],str) or not re.fullmatch(r'[0-9a-f]{64}',request['id'])
                    or request['id'] in seen or type(request['unit_number']) is not int or request['unit_number'] not in selected):
                raise InspectionError('Invalid region identity or physical page selection.')
            bounds(request['bbox']); seen.add(request['id'])
        results = []
        with exclusive(self.lock):
            self.recover_temporary()
            with self.connection() as db: row = self.row(db,job)
            if row['request'] in {'pause','cancel'} or row['state']=='cancelled':
                raise InspectionError('Resume this job before rendering regions.')
            if row['format']=='pptx' and os.name=='nt' and len(str(self.root))>MAX_WINDOWS_PPTX_STAGE_CHARS:
                raise InspectionError('Windows PPTX rendering requires a short staging root (at most 50 characters). '
                    'Use a new store at E:/NCERTLearningCompanion/ingestion/staging; existing audit/checkpoints remain intact.')
            if encoded(extraction_signature(json.loads(row['signature'])['config'])) != row['signature']:
                raise InspectionError('Extraction runtime changed; create a new job for regions.')
            staged = self.sources/row['staged_name']
            if row['released'] or file_hash(staged)!=row['fingerprint']:
                raise InspectionError('Original source cache released or changed.')
            total = 0
            for request in requests:
                if self.cancelled(job): raise WorkerCancelled('Region rendering cancelled.')
                identity = digest(encoded({'number':request['unit_number'],'bbox':request['bbox']}).encode())
                with self.connection() as db:
                    cached = db.execute('SELECT metadata,png FROM regions WHERE job=? AND identity=?',(job,identity)).fetchone()
                    if cached:
                        preparation, png = self.value(db,cached['metadata']), self.blob(db,cached['png'])
                if not cached:
                    value, metrics = self.worker({'action':'region','source_path':str(staged),
                        'source_sha256':row['fingerprint'],'source_units':row['source_units'],'format':row['format'],
                        'config':{'ocr':'disabled','language':'en-US'},'number':request['unit_number'],'bbox':request['bbox'],
                        'region_id':request['id']},cancelled=lambda:self.cancelled(job))
                    preparation, png = value['preparation'], base64.b64decode(value['png'],validate=True)
                    if len(png)>2*MIB or digest(png)!=preparation['input_png_sha256']:
                        raise InspectionError('Region PNG checksum or byte budget failed before checkpoint.')
                    with self.connection() as db:
                        db.execute('BEGIN IMMEDIATE')
                        if self.row(db,job)['request'] in {'pause','cancel'}: raise WorkerCancelled('Region rendering cancelled before checkpoint.')
                        db.execute('INSERT INTO regions VALUES(?,?,?,?)',
                                   (job,identity,self.put_value(db,preparation),self.put_blob(db,png)))
                        self.event(db,job,'region_checkpointed',request['unit_number'],{'identity':identity,'metrics':metrics})
                if len(png)>2*MIB or digest(png)!=preparation['input_png_sha256']:
                    raise InspectionError('Region PNG checksum or byte budget failed.')
                total += len(png)
                if total>4*MIB: raise InspectionError('Combined canonical region assets exceed 4 MiB; use smaller batches.')
                results.append({'id':request['id'],'unit_number':request['unit_number'],'png':png,'preparation':preparation})
        return results

    def canonical_regions(self, job, content):
        from .canonical_content import validate_content, refresh
        import copy
        validate_content(content); status = self.status(job)
        units = {u['unit_key']:u for u in content['units']}
        blocks = [b for b in content['blocks'] if b['unit_key'].startswith(job+':') and b['kind'] in {'figure','equation'} and b['bbox'] is not None]
        if not blocks: raise InspectionError('No selected original figure/equation regions belong to this job.')
        for block in blocks:
            unit = units[block['unit_key']]
            if unit['document_id']!=status['document_id'] or unit['source_id']!=status['source']['id']:
                raise InspectionError('Canonical region source/edition differs from this job.')
        rendered = self.regions(job,[{'id':b['id'],'unit_number':units[b['unit_key']]['unit_number'],'bbox':b['bbox']} for b in blocks])
        result = copy.deepcopy(content); by_id = {b['id']:b for b in result['blocks']}; assets = {}
        for region in rendered:
            checksum = digest(region['png']); name = f'regions/{checksum}.png'; block = by_id[region['id']]
            block['asset'] = {'path':name,'sha256':checksum,'preparation':region['preparation'],'source_document_id':status['document_id']}
            block['unresolved'] = [v for v in block['unresolved'] if v!='original_crop_required']
            assets[name] = {'path':name,'sha256':checksum,'data_base64':base64.b64encode(region['png']).decode('ascii')}
        refresh(result); validate_content(result)
        return result,list(assets.values())

    def coverage(self, job, *, reviewed_pack=None):
        status = self.status(job); selected = {u['number']:u for u in status['units']}
        decisions = {}
        packs = [] if reviewed_pack is None else reviewed_pack if isinstance(reviewed_pack,list) else [reviewed_pack]
        if len(packs)>50: raise InspectionError('Coverage accepts at most 50 bounded reviewed packs.')
        for reviewed_pack in packs:
            from .content_pack import validate_pack
            validate_pack(reviewed_pack)
            source_pack = reviewed_pack.get('source_pack',reviewed_pack)
            if reviewed_pack.get('mode') != 'reviewed' or source_pack.get('mode') != 'reviewed':
                raise InspectionError('Coverage review overlay requires an explicitly reviewed pack, not a draft.')
            # Reviewed status is accepted only from a fully validated source/canonical pack.
            for row in source_pack['readiness']:
                key = row['unit_key']
                if key.startswith(job+':') and row['state'] in {'ready_for_pack','excluded'}:
                    n = int(key.split(':')[1]); unit = selected.get(n)
                    matching = [u for s in map(json.loads,source_pack['source_material']['job_snapshots_json']) for u in s['units']
                                if s['job_id']==job and s['document_id']==status['document_id']
                                and s['source']['id']==status['source']['id'] and s.get('extraction_signature')==status['extraction_signature'] and u['number']==n]
                    if unit and matching and matching[0]['sha256']==unit['sha256']:
                        review = 'excluded' if row['state']=='excluded' else 'reviewed'
                        if review=='reviewed' and unit['state']!='succeeded': continue
                        if n in decisions and decisions[n]['state']!=review:
                            raise InspectionError('Conflicting review coverage decisions; supply one applicable review per page.')
                        reason = next(r['reason'] for r in source_pack['review_session']['unit_decisions']['records'] if r['unit_key']==key)
                        decisions[n] = {'state':review,'reason':reason,'pack_content_id':reviewed_pack['content_id']}
        pages = []
        for number in range(1,status['source_units']+1):
            unit = selected.get(number)
            pages.append({'number':number,'selected':unit is not None,
                          'processing':unit['state'] if unit else 'unselected',
                          'review':decisions.get(number,{}).get('state','unreviewed') if unit else 'not_selected',
                          'review_reason':decisions.get(number,{}).get('reason'),
                          'review_pack_content_id':decisions.get(number,{}).get('pack_content_id'),
                          'checkpoint_sha256':unit['sha256'] if unit else None})
        return {'schema_version':1,'kind':'document_coverage','job_id':job,'source':status['source'],
                'document_id':status['document_id'],'source_units':status['source_units'],
                'selection_scope':'full_document' if len(selected)==status['source_units'] else 'selected_units',
                'extraction_complete':all(u['state']=='succeeded' for u in status['units']),
                'full_document_extraction_complete':len(selected)==status['source_units'] and all(u['state']=='succeeded' for u in status['units']),
                'pages':pages,'review_scope':'source_review_only; canonical structure/fidelity/authority require their own decisions',
                'eligible_for_answer_index':False}

    def snapshot(self, job, *, units):
        if (not isinstance(units,list) or not 1<=len(units)<=80 or len(units)!=len(set(units))
                or any(type(n) is not int for n in units)):
            raise InspectionError('Export 1–80 distinct physical units; review packs stay bounded.')
        status = self.status(job); selected = {u['number'] for u in status['units']}
        if not set(units)<=selected: raise InspectionError('Export refers to an unselected source page.')
        # No stage audits/raw model responses copied again into the portable review snapshot.
        status.pop('staging'); status['units'] = [{k:v for k,v in u.items() if k!='metrics'} for u in status['units'] if u['number'] in units]
        status.update(schema_version=1,kind='ingestion_job_snapshot',results=[],events=[],events_truncated=True)
        assets = {}; total = len(encoded(status).encode())
        with self.connection() as db:
            self.row(db,job)
            for number in sorted(units):
                unit = db.execute('SELECT result,checkpoint_sha256 FROM units WHERE job=? AND number=?',(job,number)).fetchone()
                if unit['result'] is None: continue
                result = self.value(db,unit['result'])
                if digest(encoded(result).encode())!=unit['checkpoint_sha256']:
                    raise InspectionError('Stored unit checkpoint checksum failed.')
                blobs = self.load_assets(db,job,number,'final')
                expected = [{'name':k,'sha256':digest(v),'size_bytes':len(v)} for k,v in sorted(blobs.items())]
                if expected!=result['assets']: raise InspectionError('Unit assets differ from checkpoint.')
                total += len(encoded(result).encode())+sum(map(len,blobs.values()))
                if total > MAX_EXPORT_BYTES:
                    raise InspectionError('Review batch exceeds 8 MiB; select fewer pages. Builder audit is retained separately.')
                status['results'].append(result); assets.update(blobs)
        return status,assets

    def review_workspace(self, job, output, *, units):
        from .job_workspace import build_workspace
        store = self
        class BatchView:
            path = store.path
            def status(self, key): return store.status(key)
            def export(self, key, folder):
                snapshot,assets = store.snapshot(key,units=units)
                folder = Path(folder); folder.mkdir(parents=True,exist_ok=False)
                for name,data in assets.items(): atomic_file(folder/name,data)
                atomic_file(folder/'job.json',encoded(snapshot).encode())
                return snapshot
        with exclusive(self.lock):
            output = Path(output).resolve()
            if output.exists(): raise FileExistsError(output)
            output.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.review-export-',dir=output.parent) as temporary:
                folder = Path(temporary)/'publish'
                report = build_workspace(BatchView(),[job],folder,
                    runner={'kind':'bounded_documents','stage_root':str(self.root)})
                atomic_file(folder/'coverage.json',encoded(self.coverage(job)).encode())
                if output.exists(): raise FileExistsError(output)
                os.rename(folder,output)
            return {**report,'path':str(output/'index.html')}

    def export(self, job, output, *, units):
        with exclusive(self.lock):
            snapshot,assets = self.snapshot(job,units=units)
            output = Path(output).resolve()
            if output.exists(): raise FileExistsError(output)
            output.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.document-export-',dir=output.parent) as temp:
                folder = Path(temp)/'publish'; folder.mkdir()
                for name,data in assets.items(): atomic_file(folder/name,data)
                atomic_file(folder/'job.json',encoded(snapshot).encode())
                # Destination is exclusive; this controller serializes its own exports.
                if output.exists(): raise FileExistsError(output)
                os.rename(folder,output)
            return snapshot

    def release_source(self, job):
        with exclusive(self.lock):
            with self.connection() as db:
                db.execute('BEGIN IMMEDIATE'); row = self.row(db,job)
                db.execute('UPDATE jobs SET released=1 WHERE id=?',(job,))
                remaining = db.execute('SELECT count(*) FROM jobs WHERE staged_name=? AND released=0',(row['staged_name'],)).fetchone()[0]
                if not remaining: (self.sources/row['staged_name']).unlink(missing_ok=True)
                self.event(db,job,'source_released',detail={'retained_for_other_jobs':bool(remaining)})
        return self.status(job)

    def cleanup(self):
        with exclusive(self.lock):
            temporary = self.recover_temporary()
            with self.connection() as db:
                retained = {r[0] for r in db.execute('SELECT staged_name FROM jobs WHERE released=0')}
            removed = []
            for path in self.sources.iterdir():
                if (path.name not in retained and re.fullmatch(r'[0-9a-f]{64}\.(?:pdf|pptx|png|jpg|jpeg)',path.name)
                        and path.is_file() and not path.is_symlink()):
                    path.unlink(); removed.append(path.name)
            return {'removed_temporary_entries':temporary,'removed_unreferenced_sources':removed,**self.storage()}

    def storage(self):
        with self.connection() as db:
            total = db.execute('SELECT coalesce(sum(length(data)),0),count(*) FROM blobs').fetchone()
        return {'database_bytes':self.path.stat().st_size,'unique_blob_bytes':total[0],'unique_blobs':total[1],
                'staged_source_bytes':sum(p.stat().st_size for p in self.sources.iterdir() if p.is_file()),
                'worker_temporary_bytes':sum(p.stat().st_size for p in self.work.rglob('*') if p.is_file()),
                'retained_ceiling_bytes':MAX_RETAINED_BYTES,'database_ceiling_bytes':MAX_DATABASE_BYTES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,required=True)
    parser.add_argument('--stage-root',type=Path)
    parser.add_argument('--deadline',type=float,default=60)
    parser.add_argument('--memory-mib',type=int,default=1536)
    commands = parser.add_subparsers(dest='action',required=True)
    create = commands.add_parser('create'); create.add_argument('input',type=Path)
    create.add_argument('--units',type=int,nargs='+'); create.add_argument('--drive-source-id')
    create.add_argument('--config',type=Path,help='Explicit existing OCR/local vision config JSON, at most 128 KiB.')
    for action in ('run','status','pause','cancel','resume','coverage','export','release-source'):
        command = commands.add_parser(action); command.add_argument('job')
        if action=='run':
            command.add_argument('--max-units',type=int,default=16); command.add_argument('--retry-failed',action='store_true')
        if action=='export':
            command.add_argument('out',type=Path); command.add_argument('--units',type=int,nargs='+',required=True)
        if action=='coverage': command.add_argument('--reviewed-pack',type=Path,nargs='+')
    workspace = commands.add_parser('workspace'); workspace.add_argument('job'); workspace.add_argument('--units',type=int,nargs='+',required=True); workspace.add_argument('--out',type=Path,required=True)
    region = commands.add_parser('regions'); region.add_argument('job'); region.add_argument('--content',type=Path,required=True); region.add_argument('--out',type=Path,required=True)
    commands.add_parser('storage'); commands.add_parser('cleanup')
    args = parser.parse_args()
    try:
        store = DocumentStore(args.db,stage_root=args.stage_root,deadline=args.deadline,memory_mib=args.memory_mib)
        if args.action=='create':
            config = None
            if args.config:
                if args.config.stat().st_size>128*1024: raise InspectionError('Config exceeds 128 KiB.')
                config = json.loads(args.config.read_text(encoding='utf-8'))
            result = store.status(store.create(args.input,units=args.units,config=config,drive_source_id=args.drive_source_id))
        elif args.action=='run': result = store.run(args.job,max_units=args.max_units,retry_failed=args.retry_failed)
        elif args.action=='status': result = store.status(args.job)
        elif args.action=='coverage':
            packs = []
            for path in args.reviewed_pack or []:
                if len(packs)>=50 or path.stat().st_size>MAX_EXPORT_BYTES: raise InspectionError('Use at most 50 review packs of at most 8 MiB each.')
                packs.append(json.loads(path.read_text(encoding='utf-8')))
            result = store.coverage(args.job,reviewed_pack=packs)
        elif args.action=='export': result = store.export(args.job,args.out,units=args.units)
        elif args.action=='workspace': result = store.review_workspace(args.job,args.out,units=args.units)
        elif args.action=='regions':
            if args.content.stat().st_size>2*MIB: raise InspectionError('Canonical content exceeds 2 MiB.')
            content,assets = store.canonical_regions(args.job,json.loads(args.content.read_text(encoding='utf-8')))
            output = args.out.resolve()
            if output.exists(): raise FileExistsError(output)
            output.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.region-export-',dir=output.parent) as temporary:
                folder = Path(temporary)/'publish'; folder.mkdir()
                atomic_file(folder/'content.json',encoded(content).encode())
                atomic_file(folder/'assets.json',encoded(assets).encode())
                if output.exists(): raise FileExistsError(output)
                os.rename(folder,output)
            result = {'output':str(output),'regions':len(assets),'eligible_for_answer_index':False}
        elif args.action=='release-source': result = store.release_source(args.job)
        elif args.action=='storage': result = store.storage()
        elif args.action=='cleanup': result = store.cleanup()
        else: result = store.request(args.job,args.action)
        print(encoded(result))
        return 3 if result.get('state')=='completed_with_errors' else 0
    except (InspectionError,WorkerFailure,OSError,sqlite3.Error,ValueError) as error:
        parser.exit(2,f'Document processing failed: {error}\n')


if __name__=='__main__':
    raise SystemExit(main())
