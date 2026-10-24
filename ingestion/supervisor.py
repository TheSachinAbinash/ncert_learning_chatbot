"""One supervised subprocess at a time; no parsing in the controller.

Windows Job Objects bound committed memory and terminate descendants. POSIX
process groups provide termination; RLIMIT_AS bounds address space per process.
Neither mechanism is a security sandbox or a CPU/GPU model-server memory cap.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

MIB = 1024 * 1024
MAX_RESPONSE = 8 * MIB


class WorkerFailure(ValueError):
    pass


class WorkerCancelled(WorkerFailure):
    pass


class WindowsJob:
    def __init__(self, process, memory_bytes):
        import ctypes as c
        from ctypes import wintypes as w
        class BASIC(c.Structure):
            _fields_ = [('PerProcessUserTimeLimit', c.c_int64), ('PerJobUserTimeLimit', c.c_int64),
                        ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', c.c_size_t),
                        ('MaximumWorkingSetSize', c.c_size_t), ('ActiveProcessLimit', w.DWORD),
                        ('Affinity', c.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]
        class IO(c.Structure):
            _fields_ = [(name, c.c_uint64) for name in ('ReadOperationCount', 'WriteOperationCount',
                        'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]
        class LIMIT(c.Structure):
            _fields_ = [('BasicLimitInformation', BASIC), ('IoInfo', IO),
                        ('ProcessMemoryLimit', c.c_size_t), ('JobMemoryLimit', c.c_size_t),
                        ('PeakProcessMemoryUsed', c.c_size_t), ('PeakJobMemoryUsed', c.c_size_t)]
        self.c, self.LIMIT = c, LIMIT
        self.api = c.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
        self.api.CreateJobObjectW.restype = w.HANDLE
        self.api.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
        self.api.QueryInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.c_void_p]
        self.api.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        self.api.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        self.api.CloseHandle.argtypes = [w.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(c.get_last_error(), 'CreateJobObject failed')
        limits = LIMIT()
        # KILL_ON_JOB_CLOSE | JOB_MEMORY | PROCESS_MEMORY; descendants inherit.
        limits.BasicLimitInformation.LimitFlags = 0x2000 | 0x200 | 0x100
        limits.ProcessMemoryLimit = limits.JobMemoryLimit = memory_bytes
        if (not self.api.SetInformationJobObject(self.handle, 9, c.byref(limits), c.sizeof(limits))
                or not self.api.AssignProcessToJobObject(self.handle, w.HANDLE(int(process._handle)))):
            error = c.get_last_error()
            self.close()
            raise OSError(error, 'Cannot enforce Windows worker Job Object; worker was not started')

    def peak(self):
        value = self.LIMIT()
        if not self.api.QueryInformationJobObject(self.handle, 9, self.c.byref(value), self.c.sizeof(value), None):
            raise OSError(self.c.get_last_error(), 'Cannot measure Windows worker memory')
        return value.PeakJobMemoryUsed

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def run_worker(request, directory, *, deadline=60, memory_mib=1536, cancelled=lambda: False):
    if not 0 < deadline <= 900 or type(memory_mib) is not int or not 256 <= memory_mib <= 4096:
        raise WorkerFailure('Worker deadline must be 0–900 seconds and memory 256–4096 MiB.')
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    request_path, response_path = directory/'request.json', directory/'response.json'
    request = {**request, 'memory_mib': memory_mib, 'controller_pid':os.getpid()}
    payload = json.dumps(request, ensure_ascii=False).encode('utf-8')
    if len(payload) > 128 * 1024:
        raise WorkerFailure('Worker request exceeds 128 KiB.')
    request_path.write_bytes(payload)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', TMP=str(directory), TEMP=str(directory),
               TMPDIR=str(directory), NCERT_WORKER_TEMP=str(directory))
    options = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL,
               'stderr': subprocess.DEVNULL, 'env': env}
    if os.name == 'nt':
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
    else:
        options['start_new_session'] = True
    process = subprocess.Popen([sys.executable, '-B', '-m', 'ingestion.document_worker',
                                str(request_path), str(response_path)], **options)
    job = None
    started = time.perf_counter()
    peak_disk = 0
    try:
        if os.name == 'nt':
            job = WindowsJob(process, memory_mib * MIB)
        # Worker cannot import parsers until parent has assigned its memory job.
        (directory/'start').write_bytes(b'1')
        while True:
            temporary_bytes = 0
            for path in directory.rglob('*'):
                try:
                    if path.is_file(): temporary_bytes += path.stat().st_size
                except FileNotFoundError:
                    pass  # Parser/OCR may remove its own temporary input.

            peak_disk = max(peak_disk,temporary_bytes)
            if temporary_bytes > 160*MIB:
                raise WorkerFailure('Worker temporary files exceed the 160 MiB polling budget.')
            if cancelled():
                raise WorkerCancelled('Worker stopped by pause/cancel request.')
            if time.perf_counter() - started >= deadline:
                raise WorkerFailure(f'Worker exceeded hard deadline ({deadline:g} seconds).')
            if response_path.exists() and response_path.stat().st_size > MAX_RESPONSE:
                raise WorkerFailure('Worker output exceeds 8 MiB.')
            if process.poll() is not None:
                break
            time.sleep(.05)
        if process.returncode:
            raise WorkerFailure(f'Worker exited without a checkpoint (exit {process.returncode}); check memory/input limits.')
        if not response_path.is_file() or response_path.stat().st_size > MAX_RESPONSE:
            raise WorkerFailure('Worker returned no bounded response.')
        response = json.loads(response_path.read_text(encoding='utf-8'))
        if not response.get('ok'):
            raise WorkerFailure(response.get('error', 'Worker failed'))
        metrics = response.get('metrics', {})
        if job:
            metrics.update(peak_memory_bytes=job.peak(), memory_method='Windows Job Object peak committed bytes, descendants included')
        metrics.update(wall_seconds=round(time.perf_counter()-started, 4), memory_limit_mib=memory_mib,
                       deadline_seconds=deadline, concurrency=1,
                       peak_temporary_bytes=peak_disk, temporary_measurement='50 ms file-size samples; not an OS disk quota')
        return response['value'], metrics
    finally:
        if job:
            # Job close kills descendants even after the immediate worker exits.
            job.close()
        elif os.name != 'nt':
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)
