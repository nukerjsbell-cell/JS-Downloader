import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from archives import validate
from discovery import inspect_http
from http_policy import representation,retry_after
from queue_service import Queue
from resolvers import resolve
from storage import Store
from torrent_metadata import public_metadata
from transfer import Issue

class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        code=self.server.status
        if code!=200:
            self.send_response(code)
            self.send_header("Retry-After","1")
            self.end_headers()
            return
        data=self.server.data
        if self.path.endswith("?chunked"):
            self.send_response(200)
            self.send_header("Transfer-Encoding","chunked")
            self.end_headers()
            for offset in range(0,len(data),16384):
                chunk=data[offset:offset+16384]
                self.wfile.write(f"{len(chunk):x}\r\n".encode()+chunk+b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            return
        span=self.headers.get("Range")
        if span and not data:
            self.send_response(416)
            self.send_header("Content-Type","text/html")
            self.send_header("Content-Range","bytes */0")
            self.end_headers()
            return
        if span:
            a,b=map(int,re.findall(r"\d+",span))
            b=min(b,len(data)-1)
            self.send_response(206)
            self.send_header("Content-Range",f"bytes {a}-{b}/{len(data)}")
            self.send_header("ETag",'"version-1"')
            data=data[a:b+1]
        else:self.send_response(200)
        self.send_header("Content-Type","application/octet-stream")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

class Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=Store(self.root/"library")
        self.q=Queue(self.db)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        self.server.status=200
        self.server.data=b'safe fixture'*60000
        self.url=f"http://127.0.0.1:{self.server.server_port}/asset.zip"
        threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.02},daemon=True).start()
    def tearDown(self):
        self.q.close()
        self.db.db.close()
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()
    def add(self,suffix="",opts=None,name=None):
        return self.db.add(self.url+suffix,dest=self.root/"out",opts=opts,name=name)
    def test_520_then_recover_and_host_cooldown(self):
        self.server.status=520
        id=self.add()
        other=self.add("?second")
        self.q.work(id,threading.Event())
        j=self.db.get(id)
        self.assertEqual(j["state"],"Waiting for connection")
        self.assertIn("HTTP 520",j["message"])
        self.assertGreaterEqual(j["next"],time.time()+.8)
        self.server.status=200
        self.q.work(other,threading.Event())
        self.assertEqual(self.db.get(other)["state"],"Waiting for connection")
        self.assertEqual(self.db.get(other)["tries"],0)
        self.q.start()
        deadline=time.monotonic()+10
        while self.db.get(id)["state"]!="Completed" and time.monotonic()<deadline:time.sleep(.05)
        j=self.db.get(id)
        self.assertEqual(j["state"],"Completed")
        self.assertEqual(Path(j["final"]).read_bytes(),self.server.data)
    def test_429_503_and_tls_origin_classification(self):
        for index,code in enumerate((429,503,526)):
            with patch("transfer._cooldowns",{}):
                self.server.status=code
                id=self.add("?code="+str(code))
                self.q.work(id,threading.Event())
                row=self.db.get(id)
                self.assertEqual(row["state"],"Needs attention" if code==526 else "Waiting for connection")
                self.assertIn(str(code),row["message"])
    def test_html_under_zip_url_needs_attention_and_explicit_save(self):
        self.server.data=b'\xef\xbb\xbf  <!DOCTYPE html><html><form>Sign in</form></html>'
        meta=inspect_http(self.url,threading.Event())
        self.assertEqual(meta["kind"],"HTML")
        id=self.add()
        self.q.work(id,threading.Event())
        self.assertEqual(self.db.get(id)["state"],"Needs attention")
        self.assertFalse(self.db.get(id)["final"])
        id=self.add(opts={"save_html":True},name="page.html")
        self.q.work(id,threading.Event())
        row=self.db.get(id)
        self.assertEqual(row["state"],"Completed")
        self.assertEqual(Path(row["final"]).read_bytes(),self.server.data)
    def test_unknown_length_chunked_file(self):
        id=self.add("?chunked")
        self.q.work(id,threading.Event())
        row=self.db.get(id)
        self.assertEqual(row["state"],"Completed",row["message"])
        self.assertEqual(row["total"],len(self.server.data))
        self.assertEqual(Path(row["final"]).read_bytes(),self.server.data)

    def test_failed_sibling_cancels_a_throttled_wait(self):
        from bandwidth import Bandwidth
        from transfer import StopEither
        global_stop=threading.Event()
        sibling_stop=threading.Event()
        limited=Bandwidth()
        limited.set_limit(1)
        result=[]
        thread=threading.Thread(target=lambda:result.append(limited.acquire(1024**2,StopEither(global_stop,sibling_stop))))
        thread.start()
        sibling_stop.set()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result,[False])

    def test_empty_file_with_html_416_response(self):
        self.server.data=b""
        id=self.add()
        self.q.work(id,threading.Event())
        row=self.db.get(id)
        self.assertEqual(row["state"],"Completed",row["message"])
        self.assertEqual(Path(row["final"]).read_bytes(),b"")

    def test_event_retention_and_telemetry_dedup(self):
        id=self.add()
        for i in range(450):
            self.db.update(id,state="Downloading",done=i)
        self.assertEqual(len(self.db.rows("select * from events")),1)
        for i in range(267):self.db.update(id,state="Paused" if i%2 else "Connecting")
        self.assertEqual(len(self.db.rows("select * from events")),256)
    def test_supported_resolvers_and_weak_torrent_metadata(self):
        box=resolve("https://www.dropbox.com/scl/fi/token/file.zip?dl=0&rlkey=value",threading.Event())
        self.assertEqual(box[0].url,"https://www.dropbox.com/scl/fi/token/file.zip?rlkey=value&dl=1")
        release={"assets":[{"browser_download_url":"https://github.com/owner/repo/releases/download/v1/a.zip","name":"a.zip","size":5,"digest":"sha256:"+"a"*64}]}
        with patch("resolvers.json_document",return_value=release):
            entries=resolve("https://github.com/owner/repo/releases/tag/v1",threading.Event())
        self.assertEqual(entries[0].checksum,"a"*64)
        self.assertTrue(public_metadata(b"d4:infod4:name4:testee"))
        self.assertFalse(public_metadata(b"d4:infod4:name4:test7:privatei1eee"))
        self.assertFalse(public_metadata(b"d4:infod7:privatei1e7:privatei0eee"))
    def test_archive_policy_200_gib_and_ratio_warning(self):
        entries=[("legitimate.bin",200*1024**3,False)]
        with patch("archives.available") as space:
            self.assertEqual(validate(entries,self.root,{"archive_gib":350},100*1024**3),200*1024**3)
            space.assert_called_once_with(self.root,200*1024**3)
            with self.assertRaises(Issue):validate(entries,self.root,{"archive_gib":150},100*1024**3)
            with self.assertRaises(Issue):validate(entries,self.root,{"archive_ratio":100},1000)
    def test_power_actions_require_all_selected_and_an_idle_application(self):
        from power_actions import eligible,invoke_power
        rows=[{"id":"a","state":"Completed"},{"id":"b","state":"Downloading"}]
        self.assertFalse(eligible({"a","b"},rows,False))
        self.assertFalse(eligible({"a"},rows,True))
        self.assertTrue(eligible({"a"},rows,False))
        with patch("power_actions.subprocess.run") as command:
            invoke_power("Shut down")
            self.assertEqual(command.call_args.args[0][1:],["/s","/t","0"])

    def test_retry_seconds_and_http_date(self):
        self.assertEqual(retry_after("120"),120)
        self.assertEqual(retry_after("Thu, 01 Jan 1970 00:00:40 GMT",25),15)
