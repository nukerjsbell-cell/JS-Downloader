"""Controlled loopback benchmark. Use --source to run the exact same test against an older tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time

class MemoryCounters(ct.Structure):
    _fields_=[("size",wintypes.DWORD),("faults",wintypes.DWORD)] + [(k,ct.c_size_t) for k in
        ("peak","working","page_peak","page","nonpage_peak","nonpage","pagefile","pagefile_peak")]

class IOCounters(ct.Structure):
    _fields_=[(k,ct.c_ulonglong) for k in ("reads","writes","other","read_bytes","write_bytes","other_bytes")]

def stats():
    h=ct.c_void_p(ct.windll.kernel32.GetCurrentProcess())
    mem=MemoryCounters()
    mem.size=ct.sizeof(mem)
    io=IOCounters()
    ct.windll.psapi.GetProcessMemoryInfo(h,ct.byref(mem),mem.size)
    ct.windll.kernel32.GetProcessIoCounters(h,ct.byref(io))
    return mem.peak,io.write_bytes

class Stream(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*args): pass
    def do_GET(self):
        a,b=map(int,re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers["Range"]).groups())
        self.send_response(206)
        self.send_header("Content-Length",str(b-a+1))
        self.send_header("Content-Range",f"bytes {a}-{b}/{self.server.size}")
        self.send_header("ETag",'"benchmark-v1"')
        self.end_headers()
        chunk=self.server.chunk
        pos=a
        while pos<=b:
            idx=pos%len(chunk)
            data=chunk[idx:idx+min(b-pos+1,len(chunk)-idx)]
            self.wfile.write(data)
            pos+=len(data)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=Path.cwd())
    parser.add_argument("--mib",type=int,default=384)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--profile",default="Balanced")
    parser.add_argument("--checkpoint",type=int,default=1024)
    args=parser.parse_args()
    sys.path.insert(0,str(args.source.absolute()))
    import transfer
    from queue_service import Queue
    from storage import Store
    h=hashlib.sha256()
    chunk=bytes(range(256))*4096
    for _ in range(args.mib):h.update(chunk)
    size=args.mib*1024**2
    server=ThreadingHTTPServer(("127.0.0.1",0),Stream)
    server.chunk=chunk
    server.size=size
    threading.Thread(target=server.serve_forever,daemon=True).start()
    metrics={}
    lock=threading.Lock()
    def measure(owner,key):
        fn=getattr(owner,key)
        def wrapper(*a,**kw):
            start=time.perf_counter()
            try:return fn(*a,**kw)
            finally:
                with lock:
                    calls,elapsed=metrics.get(key,(0,0))
                    metrics[key]=(calls+1,elapsed+time.perf_counter()-start)
        setattr(owner,key,wrapper)
    measure(transfer.os,"fsync")
    measure(transfer,"finish")
    measure(Store,"commit_block")
    with tempfile.TemporaryDirectory() as folder:
        db=Store(Path(folder)/"db")
        db.save("connections",args.workers)
        db.save("profile",args.profile)
        db.save("checkpoint_kib",args.checkpoint)
        db.save("host_limit",max(6,args.workers))
        id=db.add(f"http://127.0.0.1:{server.server_port}/file.bin",dest=Path(folder)/"out",opts={"checksum":h.hexdigest()})
        _,io0=stats()
        cpu=time.process_time()
        wall=time.perf_counter()
        Queue(db).work(id,threading.Event())
        elapsed=time.perf_counter()-wall
        cpu=time.process_time()-cpu
        job=db.get(id)
        assert job["state"]=="Completed",job["message"]
        assert job["sha"]==h.hexdigest()
        mem,io1=stats()
        blocks=db.rows("select count(*) n from blocks")[0]["n"]
        print(json.dumps(dict(mib=args.mib,workers=args.workers,profile=args.profile,seconds=round(elapsed,3),mib_per_second=round(args.mib/elapsed,2),cpu_seconds=round(cpu,3),peak_working_set_mib=round(mem/1024**2,2),process_io_write_mib=round((io1-io0)/1024**2,2),checkpoints=blocks,operations=metrics)))
        db.db.close()
    server.shutdown()
    server.server_close()
if __name__=="__main__":main()
