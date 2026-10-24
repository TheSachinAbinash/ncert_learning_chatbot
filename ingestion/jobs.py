"""Durable local import jobs. Sources are referenced, never copied into the store."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from .adapters import identify, open_adapter, runtime_signature
from .inspect_pdf import InspectionError, MAX_SOURCE_BYTES, MIB, registered_source

APPLICATION_ID = 0x4E434A42
MAX_JOB_BYTES = 8 * MIB
DEFAULT_DB = Path("output/ingestion/jobs.sqlite3")


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def no_approval(value):
    if isinstance(value,dict):
        if 'eligible_for_answer_index' in value and value['eligible_for_answer_index'] is not False:
            raise InspectionError('Adapter cannot grant answer eligibility.')
        for child in value.values():no_approval(child)
    elif isinstance(value,list):
        for child in value:no_approval(child)


def read_source(path, *, max_bytes=MAX_SOURCE_BYTES):
    with Path(path).open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if not data or len(data) > max_bytes:
        raise InspectionError(f"Source is empty or exceeds {max_bytes // MIB} MiB.")
    return data


@contextmanager
def exclusive(path):
    """OS releases this lock after a crash; no unsafe lease timeout or PID guessing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if os.fstat(stream.fileno()).st_size == 0:
            stream.write(b"0"); stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise InspectionError("Another worker is using this job/store.") from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


class JobStore:
    def __init__(self, path=DEFAULT_DB):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.locks = self.path.parent / (self.path.name + ".locks")
        with exclusive(self.locks / "initialize.lock"):
            if self.path.exists():
                connection = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
                try:
                    if (connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
                            or connection.execute("PRAGMA user_version").fetchone()[0] not in {1,2}):
                        raise InspectionError("Existing file is not a compatible ingestion job store.")
                finally:
                    connection.close()
                self.migrate_stages()
                return
            with self.connection() as connection:
                connection.executescript(f"""
                    PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version=1;
                    CREATE TABLE jobs(id TEXT PRIMARY KEY, source TEXT NOT NULL, path TEXT NOT NULL,
                        fingerprint TEXT NOT NULL, kind TEXT NOT NULL, signature TEXT NOT NULL,
                        source_units INTEGER NOT NULL, state TEXT NOT NULL, request TEXT,
                        error TEXT, created REAL NOT NULL, updated REAL NOT NULL);
                    CREATE TABLE units(job TEXT NOT NULL REFERENCES jobs(id), number INTEGER NOT NULL,
                        state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT,
                        result TEXT, sha256 TEXT, PRIMARY KEY(job,number));
                    CREATE TABLE assets(job TEXT NOT NULL, number INTEGER NOT NULL, name TEXT NOT NULL,
                        data BLOB NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(job,number,name),
                        FOREIGN KEY(job,number) REFERENCES units(job,number));
                    CREATE TABLE events(id INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id),
                        number INTEGER, event TEXT NOT NULL, detail TEXT, time REAL NOT NULL);
                """)
            self.migrate_stages()

    def migrate_stages(self):
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute('PRAGMA user_version').fetchone()[0]==1:
                connection.execute('''CREATE TABLE stages(job TEXT NOT NULL,number INTEGER NOT NULL,name TEXT NOT NULL,
                    result TEXT NOT NULL,sha256 TEXT NOT NULL,PRIMARY KEY(job,number,name),
                    FOREIGN KEY(job,number) REFERENCES units(job,number))''')
                connection.execute('''CREATE TABLE stage_assets(job TEXT NOT NULL,number INTEGER NOT NULL,stage TEXT NOT NULL,
                    name TEXT NOT NULL,data BLOB NOT NULL,sha256 TEXT NOT NULL,PRIMARY KEY(job,number,stage,name),
                    FOREIGN KEY(job,number,stage) REFERENCES stages(job,number,name))''')
                connection.execute('PRAGMA user_version=2')

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        size = connection.execute("PRAGMA page_size").fetchone()[0]
        connection.execute(f"PRAGMA max_page_count={64 * MIB // size}")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def event(self, connection, job, name, number=None, detail=None):
        connection.execute("INSERT INTO events(job,number,event,detail,time) VALUES(?,?,?,?,?)",
                           (job, number, name, detail, time.time()))

    def row(self, connection, job):
        if not re.fullmatch(r"[0-9a-f]{32}", job):
            raise InspectionError("Invalid job ID.")
        result = connection.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if result is None:
            raise InspectionError("Unknown job ID.")
        return result

    def create(self, path, *, config=None, units=None, drive_source_id=None):
        path = Path(path).resolve()
        kind, data = identify(path), read_source(path)
        config = {"ocr": "disabled", "language": "en-US"} if config is None else config
        if (not isinstance(config,dict) or set(config) not in ({"ocr", "language"},{"ocr","language","vision"}) or config["ocr"] not in {"disabled", "windows"}
                or not isinstance(config["language"],str)
                or not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", config["language"])):
            raise InspectionError("Invalid OCR configuration.")
        source = {"id": "local:" + digest(data), "name": path.name, "origin": "explicit_local_import",
                  "size_bytes": len(data), "authority": "unverified"}
        if drive_source_id:
            inventory = json.loads(Path("ingestion/samples/drive_inventory.json").read_text(encoding="utf-8"))
            registered = registered_source(inventory, drive_source_id)
            if kind != "pdf" or registered["size_bytes"] != len(data) or registered.get("sha256") != digest(data):
                raise InspectionError("Drive source does not match its registered size and pinned fingerprint.")
            source.update(id=registered["id"], name=registered["name"], url=registered["url"], origin="registered_drive_source")
        adapter = open_adapter(kind, data, config)
        try:
            count = adapter.count
        finally:
            adapter.close()
        selected = sorted(units if units is not None else range(1, count + 1))
        if not selected or len(selected) != len(set(selected)) or any(type(n) is not int or not 1 <= n <= count for n in selected):
            raise InspectionError("Select distinct units within the source.")
        if 'vision' in config:
            from .vision_adapter import validate_plan
            if config['ocr']!='disabled':raise InspectionError('Use a separate Windows OCR job for comparison; vision jobs preserve native extraction with OCR disabled.')
            validate_plan(config['vision'],kind,selected)
        signature = encoded(runtime_signature(config))
        identity = {"source_id": source["id"], "sha256": digest(data), "kind": kind,
                    "signature": signature, "units": selected}
        job = digest(encoded(identity).encode("utf-8"))[:32]
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
                return job
            now = time.time()
            connection.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (job, encoded(source), str(path), digest(data), kind, signature, count, "queued", None, None, now, now))
            connection.executemany("INSERT INTO units(job,number,state) VALUES(?,?,'pending')", [(job,n) for n in selected])
            self.event(connection, job, "created")
        return job

    def status(self, job):
        with self.connection() as connection:
            row = self.row(connection, job)
            units = [dict(r) for r in connection.execute("SELECT number,state,attempts,error,sha256 FROM units WHERE job=? ORDER BY number", (job,))]
            return {"job_id": job, "source": json.loads(row["source"]), "document_id": "sha256:" + row["fingerprint"],
                    "format": row["kind"], "source_units": row["source_units"], "state": row["state"],
                    "created_at":row["created"],"updated_at":row["updated"],
                    "request": row["request"], "error": row["error"], "units": units,
                    "extraction_signature":json.loads(row['signature']),
                    "eligible_for_answer_index": False}

    def request(self, job, action):
        if action not in {"pause", "cancel", "resume"}:
            raise InspectionError("Unsupported job action.")
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = self.row(connection, job)
            if row["state"] in {"awaiting_review", "completed_with_errors"}:
                raise InspectionError("Job has finished extraction. Use run --retry-failed for failures.")
            if action == "resume" and row["state"] in {"running", "cancelling"}:
                raise InspectionError("Cannot resume while a worker may still be active.")
            state = ("paused" if action == "resume" else "cancelling" if row["state"] == "running" and action == "cancel"
                     else row["state"] if row["state"] == "running" else "paused" if action == "pause" else "cancelled")
            connection.execute("UPDATE jobs SET state=?,request=?,updated=? WHERE id=?",
                               (state, None if action == "resume" else action, time.time(), job))
            self.event(connection, job, action + "_requested")
        return self.status(job)

    def run(self, job, *, max_units=80, retry_failed=False, source_path=None):
        if type(max_units) is not int or not 1 <= max_units <= 80:
            raise InspectionError("A run can process between 1 and 80 units.")
        # Validate before composing any filesystem path from the identifier.
        with self.connection() as connection:
            row = self.row(connection, job)
        with exclusive(self.locks / (job + ".lock")):
            with self.connection() as connection:
                row = self.row(connection, job)
            if row["request"] == "cancel" or row["state"] == "cancelled":
                raise InspectionError("Job is cancelled. Request resume explicitly before running.")
            signature = json.loads(row["signature"])
            if encoded(runtime_signature(signature["config"])) != row["signature"]:
                raise InspectionError("Extraction runtime changed. Create a new job to preserve provenance.")
            try:
                data = read_source(source_path or row["path"])
                if digest(data) != row["fingerprint"]:
                    raise InspectionError("Source fingerprint changed; staged source must match the original.")
            except (OSError, InspectionError) as error:
                with self.connection() as connection:
                    connection.execute("UPDATE jobs SET state='source_required',error=?,updated=? WHERE id=?",
                                       (str(error), time.time(), job))
                raise
            adapter = open_adapter(row["kind"], data, signature["config"])
            if signature['config'].get('vision'):
                from .vision_adapter import VisionAdapter
                adapter=VisionAdapter(adapter,signature['config']['vision'],
                    lambda n,name:self.read_stage(job,n,name),
                    lambda n,name,result,assets:self.write_stage(job,n,name,result,assets),
                    lambda n:self.list_stages(job,n))
            try:
                if adapter.count != row["source_units"]:
                    raise InspectionError("Source unit count changed.")
                with self.connection() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    current = self.row(connection,job)
                    if current["request"] == "cancel" or (current["request"] == "pause" and current["updated"] != row["updated"]):
                        return self.status(job)
                    connection.execute("UPDATE units SET state='pending',error='Interrupted before checkpoint' WHERE job=? AND state='running'", (job,))
                    if retry_failed:
                        connection.execute("UPDATE units SET state='pending' WHERE job=? AND state='failed'", (job,))
                    connection.execute("UPDATE jobs SET state='running',request=NULL,error=NULL,updated=? WHERE id=?", (time.time(),job))
                    if source_path:
                        connection.execute("UPDATE jobs SET path=? WHERE id=?",(str(Path(source_path).resolve()),job))
                    self.event(connection, job, "worker_started")
                for _ in range(max_units):
                    with self.connection() as connection:
                        connection.execute("BEGIN IMMEDIATE")
                        if self.row(connection, job)["request"] in {"pause", "cancel"}:
                            break
                        next_unit = connection.execute("SELECT number FROM units WHERE job=? AND state='pending' ORDER BY number LIMIT 1", (job,)).fetchone()
                        if next_unit is None:
                            break
                        number = next_unit["number"]
                        connection.execute("UPDATE units SET state='running',attempts=attempts+1,error=NULL WHERE job=? AND number=?", (job,number))
                        self.event(connection,job,"unit_started",number)
                    try:
                        result, assets = adapter.extract(number)
                        self.checkpoint(job, number, result, assets, row)
                    except Exception as error:
                        with self.connection() as connection:
                            connection.execute("UPDATE units SET state='failed',error=? WHERE job=? AND number=? AND state='running'", (f"{type(error).__name__}: {str(error)[:1000]}",job,number))
                            self.event(connection,job,"unit_failed",number,type(error).__name__)
                with self.connection() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    request = self.row(connection,job)["request"]
                    states = {r[0] for r in connection.execute("SELECT state FROM units WHERE job=?", (job,))}
                    state = ("cancelled" if request == "cancel" else "paused" if "pending" in states or request == "pause"
                             else "completed_with_errors" if "failed" in states else "awaiting_review")
                    connection.execute("UPDATE jobs SET state=?,updated=? WHERE id=?", (state,time.time(),job))
                    self.event(connection,job,"worker_stopped",detail=state)
            except BaseException as error:
                with self.connection() as connection:
                    connection.execute("UPDATE jobs SET state='interrupted',error=?,updated=? WHERE id=?", (type(error).__name__,time.time(),job))
                raise
            finally:
                adapter.close()
        return self.status(job)

    def checkpoint(self, job, number, result, assets, row):
        no_approval(result)
        if result.get("eligible_for_answer_index") is not False or result.get("unit_number") != number:
            raise InspectionError("Adapter returned an invalid or falsely approved unit.")
        if any(not re.fullmatch(rf"unit-{number:03d}(?:-image-\d{{2}})?\.jpg", name) or len(data) > 2 * MIB for name,data in assets.items()):
            raise InspectionError("Invalid or oversized unit asset.")
        result.update(document_id="sha256:" + row["fingerprint"], source_id=json.loads(row["source"])["id"],
                      adapter_signature_sha256=digest(row["signature"].encode("utf-8")))
        result["assets"] = [{"name":name,"sha256":digest(data),"size_bytes":len(data)} for name,data in sorted(assets.items())]
        payload = encoded(result)
        size = len(payload.encode("utf-8")) + sum(len(data) for data in assets.values())
        if len(payload.encode("utf-8")) > 2 * MIB or size > 4 * MIB:
            raise InspectionError("Unit result exceeds its checkpoint budget.")
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute("SELECT state,result FROM units WHERE job=? AND number=?",(job,number)).fetchone()
            if current is None or current["state"] != "running" or current["result"] is not None:
                raise InspectionError("Checkpoint would replace an existing or unclaimed unit.")
            used = connection.execute("SELECT coalesce(sum(length(cast(result AS BLOB))),0) FROM units WHERE job=?", (job,)).fetchone()[0]
            used += connection.execute("SELECT coalesce(sum(length(data)),0) FROM assets WHERE job=?", (job,)).fetchone()[0]
            if used + self.stage_bytes(connection,job) + size > MAX_JOB_BYTES:
                raise InspectionError("Job retained output exceeds 8 MiB.")
            connection.executemany("INSERT INTO assets VALUES(?,?,?,?,?)", [(job,number,name,data,digest(data)) for name,data in assets.items()])
            connection.execute("UPDATE units SET state='succeeded',result=?,sha256=? WHERE job=? AND number=?",
                               (payload,digest(payload.encode("utf-8")),job,number))
            self.event(connection,job,"unit_checkpointed",number)

    def stage_bytes(self,connection,job):
        total=connection.execute('SELECT coalesce(sum(length(cast(result AS BLOB))),0) FROM stages WHERE job=?',(job,)).fetchone()[0]
        return total+connection.execute('SELECT coalesce(sum(length(data)),0) FROM stage_assets WHERE job=?',(job,)).fetchone()[0]

    def list_stages(self,job,number):
        with self.connection() as connection:
            self.row(connection,job)
            return [dict(r) for r in connection.execute('SELECT name,sha256 FROM stages WHERE job=? AND number=? ORDER BY name',(job,number))]

    def read_stage(self,job,number,name):
        with self.connection() as connection:
            row=self.row(connection,job)
            stage=connection.execute('SELECT result,sha256 FROM stages WHERE job=? AND number=? AND name=?',(job,number,name)).fetchone()
            if stage is None:return None
            if digest(stage['result'].encode())!=stage['sha256']:raise InspectionError('Stored stage checksum failed.')
            saved=json.loads(stage['result']);no_approval(saved)
            if (saved['unit_number']!=number or saved['stage_name']!=name or saved['result'].get('unit_number')!=number
                    or saved['source_document_id']!='sha256:'+row['fingerprint'] or saved['adapter_signature_sha256']!=digest(row['signature'].encode())):
                raise InspectionError('Stage source or extraction signature differs.')
            blobs=connection.execute('SELECT name,data,sha256 FROM stage_assets WHERE job=? AND number=? AND stage=? ORDER BY name',(job,number,name)).fetchall()
            if any(digest(b['data'])!=b['sha256'] for b in blobs):raise InspectionError('Stored stage asset checksum failed.')
            expected=[{'name':b['name'],'sha256':b['sha256'],'size_bytes':len(b['data'])} for b in blobs]
            if expected!=saved['assets']:raise InspectionError('Stored stage assets differ from their manifest.')
            return saved['result'],{b['name']:b['data'] for b in blobs}

    def write_stage(self,job,number,name,result,assets):
        if not re.fullmatch(r'native|vision-\d{2}(?:-attempt-\d{2})?',name):raise InspectionError('Invalid processing stage name.')
        no_approval(result)
        if result.get('unit_number')!=number or result.get('eligible_for_answer_index') is not False:
            raise InspectionError('Processing stage returned an invalid unit.')
        if any(not re.fullmatch(rf'unit-{number:03d}(?:-image-\d{{2}})?\.jpg',n) or len(b)>2*MIB for n,b in assets.items()):
            raise InspectionError('Invalid or oversized stage asset.')
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE');row=self.row(connection,job)
            claimed=connection.execute('SELECT state FROM units WHERE job=? AND number=?',(job,number)).fetchone()
            if claimed is None or claimed[0]!='running':raise InspectionError('Stage unit is not claimed by a worker.')
            record={'unit_number':number,'stage_name':name,'source_document_id':'sha256:'+row['fingerprint'],
                    'adapter_signature_sha256':digest(row['signature'].encode()),'result':result,
                    'assets':[{'name':n,'sha256':digest(b),'size_bytes':len(b)} for n,b in sorted(assets.items())],
                    'eligible_for_answer_index':False}
            payload=json.dumps(record,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
            size=len(payload.encode())+sum(len(b) for b in assets.values())
            if len(payload.encode())>2*MIB or size>4*MIB:raise InspectionError('Processing stage exceeds its checkpoint budget.')
            used=connection.execute('SELECT coalesce(sum(length(cast(result AS BLOB))),0) FROM units WHERE job=?',(job,)).fetchone()[0]
            used+=connection.execute('SELECT coalesce(sum(length(data)),0) FROM assets WHERE job=?',(job,)).fetchone()[0]
            if used+self.stage_bytes(connection,job)+size>MAX_JOB_BYTES:raise InspectionError('Job stages and results exceed 8 MiB.')
            connection.execute('INSERT INTO stages VALUES(?,?,?,?,?)',(job,number,name,payload,digest(payload.encode())))
            connection.executemany('INSERT INTO stage_assets VALUES(?,?,?,?,?,?)',[(job,number,name,n,b,digest(b)) for n,b in assets.items()])
            self.event(connection,job,'stage_checkpointed',number,name)

    def snapshot(self, job):
        with self.connection() as connection:
            self.row(connection,job)
        with exclusive(self.locks / (job + ".lock")):
            status = self.status(job)
            with self.connection() as connection:
                records = connection.execute("SELECT number,result,sha256 FROM units WHERE job=? AND state='succeeded' ORDER BY number", (job,)).fetchall()
                assets = connection.execute("SELECT name,data,sha256 FROM assets WHERE job=? ORDER BY number,name", (job,)).fetchall()
                event_count=connection.execute("SELECT count(*) FROM events WHERE job=?",(job,)).fetchone()[0]
                events=[dict(e) for e in connection.execute("SELECT number,event,detail,time FROM events WHERE job=? ORDER BY id DESC LIMIT 1000",(job,))][::-1]
            for record in records:
                if digest(record["result"].encode("utf-8")) != record["sha256"]:
                    raise InspectionError("Stored unit checksum failed.")
            for asset in assets:
                if digest(asset["data"]) != asset["sha256"] or not re.fullmatch(r"unit-\d{3}(?:-image-\d{2})?\.jpg",asset["name"]):
                    raise InspectionError("Stored asset checksum/name failed.")
            report = {**status, "schema_version":1, "kind":"ingestion_job_snapshot",
                      "results":[json.loads(r["result"]) for r in records],"events":events,
                      "events_truncated":event_count>len(events)}
            audit=[]
            for unit in status['units']:
                for stage in self.list_stages(job,unit['number']):
                    value,_=self.read_stage(job,unit['number'],stage['name'])
                    audit.append({'unit_number':unit['number'],**stage,
                                  'result':value if '-attempt-' in stage['name'] else None,'eligible_for_answer_index':False})
            if audit:report['stage_audit']=audit
            return report,{asset["name"]:asset["data"] for asset in assets}

    def export(self, job, output):
        report,assets=self.snapshot(job)
        output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
        for name,payload in assets.items():(output/name).write_bytes(payload)
        (output/"job.json").write_text(encoded(report),encoding="utf-8")
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    commands = parser.add_subparsers(dest="action",required=True)
    create = commands.add_parser("create"); create.add_argument("input",type=Path)
    create.add_argument("--ocr",choices=("disabled","windows"),default="disabled")
    create.add_argument("--language",default="en-US"); create.add_argument("--units",type=int,nargs="+")
    create.add_argument("--drive-source-id")
    create.add_argument('--vision-model');create.add_argument('--vision-endpoint',default='http://127.0.0.1:11435')
    create.add_argument('--vision-policy',choices=['gaps','always'],default='gaps')
    create.add_argument('--vision-regions',type=Path,help='JSON list of unit_number and normalized bbox records.')
    for name in ("run","status","pause","cancel","resume","export"):
        command = commands.add_parser(name); command.add_argument("job")
        if name == "run":
            command.add_argument("--max-units",type=int,default=80)
            command.add_argument("--retry-failed",action="store_true"); command.add_argument("--source-path",type=Path)
        if name == "export": command.add_argument("out",type=Path)
    args = parser.parse_args()
    try:
        store = JobStore(args.db)
        if args.action == "create":
            config={'ocr':args.ocr,'language':args.language}
            if args.vision_model:
                from .vision_adapter import make_plan
                regions=None
                if args.vision_regions:
                    if args.vision_regions.stat().st_size>128*1024:raise InspectionError('Vision region plan exceeds 128 KiB.')
                    regions=json.loads(args.vision_regions.read_text(encoding='utf-8'))
                config['vision']=make_plan(args.vision_model,base=args.vision_endpoint,policy=args.vision_policy,regions=regions)
            elif args.vision_regions:raise InspectionError('--vision-regions requires --vision-model.')
            result = store.status(store.create(args.input,config=config,units=args.units,drive_source_id=args.drive_source_id))
        elif args.action == "run": result = store.run(args.job,max_units=args.max_units,retry_failed=args.retry_failed,source_path=args.source_path)
        elif args.action == "status": result = store.status(args.job)
        elif args.action == "export": result = store.export(args.job,args.out)
        else: result = store.request(args.job,args.action)
        print(encoded({k:v for k,v in result.items() if k != "results"}))
        return 3 if result["state"] == "completed_with_errors" else 0
    except (InspectionError,OSError,ValueError,sqlite3.Error) as error:
        parser.exit(2,f"Ingestion job failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
