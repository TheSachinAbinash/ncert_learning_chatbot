"""Internal bounded-document worker. Invoked by supervisor, never user input code."""
import base64
import json
import os
from pathlib import Path
import sys
import time


def main():
    request_path, response_path = map(Path, sys.argv[1:])
    gate = request_path.parent/'start'
    started = time.monotonic()
    while not gate.exists():
        if time.monotonic()-started > 15:
            return 2
        time.sleep(.02)
    request = json.loads(request_path.read_text(encoding='utf-8'))
    if sys.platform.startswith('linux'):
        import ctypes
        import signal
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(1,signal.SIGKILL,0,0,0) != 0:
            return 4
        if os.getppid()!=request['controller_pid']:
            return 4
    if os.name != 'nt':
        import resource
        memory = request['memory_mib'] * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024 * 1024, 64 * 1024 * 1024))
    try:
        # Test fault injection uses an original request, no document-supplied hooks.
        if request['action'] == 'test_stall':
            time.sleep(30)
        if request['action'] == 'test_crash':
            os._exit(17)
        from .documents import MAX_SOURCE_BYTES, MAX_UNITS, DocumentStore, file_hash
        from .adapters import open_adapter
        from .inspect_pdf import InspectionError
        path = Path(request['source_path'])
        if file_hash(path, MAX_SOURCE_BYTES) != request['source_sha256']:
            raise InspectionError('Staged source fingerprint changed.')
        # All readers need random access. Only worker retains the bounded bytes.
        data = path.read_bytes()
        adapter = open_adapter(request['format'], data, request['config'],
                               max_pages=MAX_UNITS, max_source_bytes=MAX_SOURCE_BYTES)
        try:
            if request['action'] == 'discover':
                value = {'source_units': adapter.count}
            elif request['action'] == 'region':
                if adapter.count != request['source_units']:
                    raise InspectionError('Source page count changed.')
                if request['format']=='pptx':
                    # Reuse the existing converter's macros/external-resource checks.
                    # The outer supervisor owns hard time, memory and descendant cleanup.
                    from contextlib import contextmanager
                    from .render_slides import render_job
                    class SlideStore:
                        locks = request_path.parent/'slide-locks'
                        @contextmanager
                        def connection(self): yield None
                        def row(self, db, job):
                            return {'kind':'pptx','path':str(path),'fingerprint':request['source_sha256'],'source_units':adapter.count}
                        def status(self, job): return {'units':[{'number':request['number']}]}
                    folder = request_path.parent/'rendered'
                    rendered = render_job(SlideStore(),'original',folder,max_pages=MAX_UNITS,max_source_bytes=MAX_SOURCE_BYTES,
                        region_requests=[{'id':request['region_id'],'unit_number':request['number'],'bbox':request['bbox']}])
                    region = rendered['regions'][0]
                    png, preparation = (folder/region['file']).read_bytes(), region['preparation']
                else:
                    png, preparation = adapter.vision_region(request['number'],request['bbox'])
                value = {'png':base64.b64encode(png).decode('ascii'),'preparation':preparation}
            elif request['action'] == 'extract':
                if adapter.count != request['source_units']:
                    raise InspectionError('Source page count changed.')
                number = request['number']
                if request['config'].get('vision'):
                    from .vision_adapter import VisionAdapter
                    store = DocumentStore(request['db'], stage_root=request['stage_root'])
                    adapter = VisionAdapter(adapter, request['config']['vision'],
                        lambda n, name: store.read_stage(request['job_id'], n, name),
                        lambda n, name, result, assets: store.write_stage(request['job_id'], n, name, result, assets),
                        lambda n: store.list_stages(request['job_id'], n))
                result, assets = adapter.extract(number)
                value = {'result': result, 'assets': {k: base64.b64encode(v).decode('ascii') for k,v in assets.items()}}
            else:
                raise InspectionError('Unknown worker operation.')
        finally:
            adapter.close()
        metrics = {}
        if os.name != 'nt':
            import resource
            # Linux KB, Darwin bytes. This is worker RSS, not group-wide RSS.
            metrics = {'peak_memory_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform=='darwin' else 1024),
                       'memory_method': 'ru_maxrss worker RSS; RLIMIT_AS per-process address space'}
        response = {'ok': True, 'value': value, 'metrics': metrics}
    except Exception as error:
        response = {'ok': False, 'error': f'{type(error).__name__}: {str(error)[:1000]}'}
    encoded = json.dumps(response, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(encoded) > 8 * 1024 * 1024:
        return 3
    with response_path.open('xb') as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
