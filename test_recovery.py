import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from storage import Store, stage
from queue_service import Queue
from transfer import BLOCK

DATA = (bytes(range(256))*4096)*8 + b"verified end"
SHA = hashlib.sha256(DATA).hexdigest()

class Server(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self,*args):
        pass

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        srv = self.server
        if self.path=="/redirect":
            self.send_response(302)
            self.send_header("Location","/file")
            self.end_headers()
            return
        if srv.mode in (403,404,503):
            self.send_error(srv.mode)
            return
        total = len(DATA)
        r = self.headers.get("Range")
        partial = bool(r and srv.mode!="whole")
        a,b = map(int,re.findall(r"\d+",r)) if partial else (0,total-1)
        srv.requests.append((a,b))
        self.send_response(206 if partial else 200)
        self.send_header("ETag",srv.tag)
        self.send_header("Content-Length",str(b-a+1+(1 if srv.mode=="length" else 0)))
        if partial:
            start = a+1 if srv.mode=="invalid" and b>0 else a
            self.send_header("Content-Range",f"bytes {start}-{b}/{total}")
        self.end_headers()
        body = DATA[a:b+1]
        if srv.mode=="drop" and b>0:
            srv.mode="ok"
            body=body[:BLOCK*2]
        for offset in range(0,len(body),65536):
            self.wfile.write(body[offset:offset+65536])
            self.wfile.flush()
            if srv.slow:
                time.sleep(.012)

class Recovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Store(self.root/"db")
        self.db.save("connections",1)
        self.q = Queue(self.db)
        self.server=Server(("127.0.0.1",0),Handler)
        self.server.mode="ok"
        self.server.tag='"v1"'
        self.server.slow=False
        self.server.requests=[]
        self.url=f"http://127.0.0.1:{self.server.server_port}/file"
        threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.02},daemon=True).start()
    def tearDown(self):
        self.q.close()
        self.server.shutdown()
        self.server.server_close()
        self.db.db.close()
        self.temp.cleanup()
    def add(self,url=None,**opts):
        return self.db.add(url or self.url,dest=self.root/"out",name="test.bin",opts={"checksum":SHA,**opts})
    def run_one(self,id):
        self.q.work(id,threading.Event())
        return self.db.get(id)
    def finished(self,id):
        job=self.db.get(id)
        self.assertEqual(job["state"],"Completed",job["message"])
        self.assertEqual(hashlib.sha256(Path(job["final"]).read_bytes()).hexdigest(),SHA)
    def wait_for(self,test):
        deadline=time.monotonic()+25
        while not test():
            if time.monotonic()>deadline:
                self.fail("Deadline expired")
            time.sleep(.02)
    def test_normal_redirect_and_parallel(self):
        self.db.save("connections",3)
        id=self.add(self.url.replace("/file","/redirect"))
        self.run_one(id)
        self.finished(id)
        self.assertGreaterEqual(len(self.server.requests),4)
    def test_connection_drop_exact_resume(self):
        self.server.mode="drop"
        id=self.add()
        job=self.run_one(id)
        self.assertEqual(job["state"],"Waiting for connection")
        saved=job["done"]
        self.assertGreater(saved,0)
        self.server.requests.clear()
        self.run_one(id)
        self.finished(id)
        self.assertEqual(self.server.requests[1][0],saved)
    def test_automatic_retry(self):
        self.server.mode=503
        id=self.add()
        self.q.start()
        self.wait_for(lambda:self.db.get(id)["state"]=="Waiting for connection")
        self.server.mode="ok"
        self.wait_for(lambda:self.db.get(id)["state"]=="Completed")
        self.finished(id)
    def test_actual_process_termination(self):
        self.server.slow=True
        id=self.add()
        proc=subprocess.Popen([sys.executable,__file__,"worker",str(self.db.root),id])
        try:
            self.wait_for(lambda:self.db.get(id)["done"]>=BLOCK)
        finally:
            proc.kill()
            proc.wait()
        saved=self.db.get(id)["done"]
        self.assertLess(saved,len(DATA))
        self.server.requests.clear()
        self.q.reconcile()
        self.assertEqual(self.db.get(id)["state"],"Queued")
        self.server.slow=False
        self.run_one(id)
        self.finished(id)
        self.assertEqual(self.server.requests[1][0],saved)
    def test_pause_resume(self):
        self.server.slow=True
        id=self.add()
        self.q.start()
        self.wait_for(lambda:self.db.get(id)["done"]>=BLOCK)
        self.q.pause(id)
        self.wait_for(lambda:self.db.get(id)["state"]=="Paused")
        self.server.slow=False
        self.q.resume(id)
        self.wait_for(lambda:self.db.get(id)["state"]=="Completed")
        self.finished(id)
    def test_changed_identity_and_replacement(self):
        self.server.mode="drop"
        id=self.add()
        old=self.run_one(id)["done"]
        self.server.tag='"new"'
        self.assertEqual(self.run_one(id)["state"],"Needs attention")
        self.assertEqual(self.db.get(id)["done"],old)
        self.server.tag='"v1"'
        self.q.replace(id,self.url+"?fresh")
        self.run_one(id)
        self.finished(id)
    def test_invalid_range_and_length(self):
        for mode in ("invalid","length"):
            self.server.mode=mode
            job=self.run_one(self.add(self.url+"?"+mode))
            self.assertEqual(job["state"],"Needs attention")
            self.assertFalse(job["final"])
    def test_permanent_and_storage(self):
        self.server.mode=403
        id=self.add()
        self.assertEqual(self.run_one(id)["state"],"Link unavailable")
        self.server.mode="ok"
        from shutil import disk_usage
        with patch("transfer.shutil.disk_usage",return_value=type(disk_usage("."))(100,99,1)):
            self.assertEqual(self.run_one(id)["state"],"Storage paused")
    def test_non_range_interruption(self):
        self.server.mode="whole"
        self.server.slow=True
        id=self.add()
        self.q.start()
        self.wait_for(lambda:self.db.get(id)["done"]>=BLOCK)
        self.q.pause(id)
        self.wait_for(lambda:self.db.get(id)["state"]=="Paused")
        self.q.resume(id)
        self.wait_for(lambda:self.db.get(id)["state"]=="Needs attention")
        self.assertEqual(len(self.server.requests),1)
    def test_disk_damage(self):
        self.server.mode="drop"
        id=self.add()
        self.run_one(id)
        with (stage(self.db.get(id))/"transfer.part").open("r+b") as f:
            f.write(b"corrupt")
        self.assertEqual(self.run_one(id)["state"],"Integrity failed")
    def test_concurrent_names_and_reconcile(self):
        self.server.mode="whole"
        ids=[self.add(self.url+"?"+str(i)) for i in range(2)]
        self.q.start()
        self.wait_for(lambda:all(self.db.get(id)["state"]=="Completed" for id in ids))
        for id in ids:
            self.finished(id)
        self.assertNotEqual(*(self.db.get(id)["final"] for id in ids))
        Path(self.db.get(ids[0])["final"]).write_bytes(b"changed")
        self.q.reconcile()
        self.assertEqual(self.db.get(ids[0])["state"],"Integrity failed")
    def test_move_interrupted_transfer(self):
        from relocate import move_paused
        self.server.mode="drop"
        id=self.add()
        j=self.run_one(id)
        self.assertGreater(j["done"],0)
        self.q.pause(id)
        dest=self.root/"another"
        dest.mkdir()
        move_paused(self.q,id,str(dest),threading.Event())
        self.run_one(id)
        self.finished(id)
        self.assertEqual(Path(self.db.get(id)["final"]).parent,dest)
    def test_browser_prefix(self):
        prefix=self.root/"browser.crdownload"
        prefix.write_bytes(DATA[:BLOCK+17])
        id=self.add(import_part=str(prefix),import_size=prefix.stat().st_size)
        self.run_one(id)
        self.finished(id)
        self.assertEqual(self.server.requests[1][0],BLOCK+17)
        self.assertEqual(prefix.read_bytes(),DATA[:BLOCK+17])
        traffic=self.db.rows("select sum(bytes) n from traffic where job=?",(id,))[0]["n"]
        self.assertEqual(traffic,len(DATA)-BLOCK-17)
    def test_checksum_mismatch_and_duplicates(self):
        id=self.add(checksum="0"*64)
        self.assertEqual(self.run_one(id)["state"],"Integrity failed")
        with self.assertRaises(ValueError):
            self.add(checksum="0"*64)

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="worker":
        Queue(Store(sys.argv[2])).work(sys.argv[3],threading.Event())
    else:
        unittest.main()

