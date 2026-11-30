"""Optional >4 GiB streamed fixture, bounded server memory and a known SHA-256."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import re
import tempfile
import threading
import time
from queue_service import Queue
from storage import Store
SIZE=4*1024**3+19
CHUNK=bytes(range(256))*4096
class Stream(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        a,b=map(int,re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers["Range"]).groups())
        self.send_response(206)
        self.send_header("Content-Length",str(b-a+1))
        self.send_header("Content-Range",f"bytes {a}-{b}/{SIZE}")
        self.send_header("ETag",'"four-gibibytes"')
        self.end_headers()
        pos=a
        while pos<=b:
            idx=pos%len(CHUNK)
            data=CHUNK[idx:idx+min(b-pos+1,len(CHUNK)-idx)]
            self.wfile.write(data)
            pos+=len(data)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--gib",type=int,default=4,choices=range(4,17))
    args=parser.parse_args()
    SIZE=args.gib*1024**3+19
    start=time.monotonic()
    h=hashlib.sha256()
    for i in range(SIZE//len(CHUNK)): h.update(CHUNK)
    h.update(CHUNK[:SIZE%len(CHUNK)])
    server=ThreadingHTTPServer(("127.0.0.1",0),Stream)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with tempfile.TemporaryDirectory() as folder:
        db=Store(Path(folder)/"state")
        id=db.add(f"http://127.0.0.1:{server.server_port}/large.bin",dest=Path(folder)/"output",opts={"checksum":h.hexdigest()})
        Queue(db).work(id,threading.Event())
        job=db.get(id)
        assert job["state"]=="Completed",job["message"]
        assert Path(job["final"]).stat().st_size==SIZE
        assert job["sha"]==h.hexdigest()
        print(f"Verified {SIZE:,} bytes | SHA-256 {job['sha']} | {time.monotonic()-start:.1f} s",flush=True)
        db.db.close()
    server.shutdown()
    server.server_close()

