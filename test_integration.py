import hashlib
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from adapters import ADAPTERS,engine,preview
from storage import Store,stage,protect,hash_file
from queue_service import Queue
from processes import execute
from transfer import Stopped
from engines import locate

def bencode(v):
    if isinstance(v,int): return b"i"+str(v).encode()+b"e"
    if isinstance(v,dict): return b"d"+b"".join(bencode(k)+bencode(v[k]) for k in sorted(v))+b"e"
    if isinstance(v,list): return b"l"+b"".join(map(bencode,v))+b"e"
    if isinstance(v,str): v=v.encode()
    return str(len(v)).encode()+b":"+v

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

class Integrated(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=Store(self.root/"db")
        self.q=Queue(self.db,ADAPTERS)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(self.root)))
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.url=f"http://127.0.0.1:{self.server.server_port}/"
    def tearDown(self):
        self.q.close()
        self.server.shutdown()
        self.server.server_close()
        self.db.db.close()
        self.tmp.cleanup()
    def test_local_torrent_piece_check(self):
        payload=b"controlled legal fixture"
        (self.root/"payload.bin").write_bytes(payload)
        torrent=self.root/"local.torrent"
        torrent.write_bytes(bencode({"url-list":self.url+"payload.bin","info":{"name":"payload.bin","private":1,"piece length":16384,"pieces":hashlib.sha1(payload).digest(),"length":len(payload)}}))
        id=self.db.add(str(torrent),"Torrent",self.root/"out","authorized-torrent")
        stop=threading.Event()
        timeout=threading.Timer(25,stop.set)
        timeout.start()
        try: self.q.work(id,stop)
        finally: timeout.cancel()
        j=self.db.get(id)
        self.assertEqual(j["state"],"Completed",j["message"])
        self.assertEqual((Path(j["final"])/"payload.bin").read_bytes(),payload)
    def test_media_inspection_and_download(self):
        path=self.root/"authorized.mp4"
        subprocess.run([engine("FFmpeg"),"-loglevel","error","-f","lavfi","-i","color=purple:size=64x64:duration=0.5",path],check=True)
        url=self.url+path.name
        metadata=preview(url,threading.Event())
        self.assertTrue(metadata.get("formats"))
        id=self.db.add(url,"Media",self.root/"out","authorized media")
        self.q.work(id,threading.Event())
        j=self.db.get(id)
        self.assertEqual(j["state"],"Completed",j["message"])
        self.assertEqual(hash_file(next(Path(j["final"]).glob("*.mp4"))),hash_file(path))
    def test_dash_merge(self):
        manifest=self.root/"media.mpd"
        subprocess.run([engine("FFmpeg"),"-loglevel","error","-f","lavfi","-i","color=purple:size=96x64:duration=1","-f","lavfi","-i","sine=duration=1","-map","0:v","-map","1:a","-c:v","libx264","-c:a","aac","-f","dash",manifest.name],cwd=self.root,check=True)
        id=self.db.add(self.url+"media.mpd","Media",self.root/"out","merged",{"format":"bestvideo+bestaudio"})
        self.q.work(id,threading.Event())
        job=self.db.get(id)
        self.assertEqual(job["state"],"Completed",job["message"])
        file=next(Path(job["final"]).iterdir())
        data=subprocess.check_output([locate("FFmpeg","ffprobe.exe"),"-v","error","-show_entries","stream=codec_type","-of","json",file])
        self.assertEqual({s["codec_type"] for s in json.loads(data)["streams"]},{"audio","video"})
    def test_metalink_over_one_rpc_page(self):
        import xml.etree.ElementTree as xml
        root=xml.Element("metalink",xmlns="urn:ietf:params:xml:ns:metalink")
        for i in range(103):
            name=f"item-{i}.bin"
            data=f"item {i}".encode()
            (self.root/name).write_bytes(data)
            item=xml.SubElement(root,"file",name=name)
            xml.SubElement(item,"size").text=str(len(data))
            xml.SubElement(item,"hash",type="sha-256").text=hashlib.sha256(data).hexdigest()
            xml.SubElement(item,"url").text=self.url+name
        descriptor=self.root/"package.meta4"
        xml.ElementTree(root).write(descriptor,encoding="utf-8",xml_declaration=True)
        id=self.db.add(str(descriptor),"Metalink",self.root/"out","package")
        stop=threading.Event()
        limit=threading.Timer(60,stop.set)
        limit.start()
        try:self.q.work(id,stop)
        finally:limit.cancel()
        job=self.db.get(id)
        self.assertEqual(job["state"],"Completed",job["message"])
        actual={p.name:p.read_bytes() for p in Path(job["final"]).iterdir()}
        self.assertEqual(actual,{f"item-{i}.bin":f"item {i}".encode() for i in range(103)})
    def test_external_engine_crash(self):
        from unittest.mock import patch
        from processes import Child
        from test_recovery import Handler,Server,DATA
        remote=Server(("127.0.0.1",0),Handler)
        remote.mode="ok"
        remote.tag='"torrent"'
        remote.slow=True
        remote.requests=[]
        threading.Thread(target=remote.serve_forever,daemon=True).start()
        piece=256*1024
        name="crash.bin"
        meta=self.root/"crash.torrent"
        pieces=b"".join(hashlib.sha1(DATA[n:n+piece]).digest() for n in range(0,len(DATA),piece))
        meta.write_bytes(bencode({"url-list":f"http://127.0.0.1:{remote.server_port}/{name}","info":{"name":name,"private":1,"piece length":piece,"pieces":pieces,"length":len(DATA)}}))
        id=self.db.add(str(meta),"Torrent",self.root/"out","recovered torrent")
        children=[]
        def capture(*args,**kwargs):
            child=Child(*args,**kwargs)
            children.append(child)
            return child
        try:
            with patch("processes.Child",side_effect=capture):
                stop=threading.Event()
                worker=threading.Thread(target=self.q.work,args=(id,stop))
                worker.start()
                end=time.monotonic()+20
                partial=stage(self.db.get(id))/"files"/name
                while time.monotonic()<end and not (partial.exists() and partial.stat().st_size>=piece):
                    time.sleep(.015)
                try:
                    self.assertTrue(partial.exists())
                    children[0].p.kill()
                finally:
                    worker.join(12)
                    if worker.is_alive():stop.set()
                    worker.join(5)
                self.assertIn(self.db.get(id)["state"],("Failed","Needs attention"))
                self.assertFalse(self.db.get(id)["final"])
            remote.slow=False
            stop=threading.Event()
            timer=threading.Timer(30,stop.set)
            timer.start()
            try:self.q.work(id,stop)
            finally:timer.cancel()
            j=self.db.get(id)
            self.assertEqual(j["state"],"Completed",j["message"])
            self.assertEqual((Path(j["final"])/name).read_bytes(),DATA)
        finally:
            remote.shutdown()
            remote.server_close()
    def test_torrent_creation(self):
        from torrents import create,describe
        src=self.root/"owned.bin"
        src.write_bytes(b"owned asset")
        path=self.root/"owned.torrent"
        create(src,path,self.url+"announce",True,threading.Event())
        self.assertIn("owned.bin",describe(path,threading.Event()))
    def test_cancel_ffmpeg(self):
        stop=threading.Event()
        timer=threading.Timer(.6,stop.set)
        timer.start()
        try:
            with self.assertRaises(Stopped):
                execute([engine("FFmpeg"),"-re","-f","lavfi","-i","sine=duration=20","-f","null","-"],stop)
        finally: timer.cancel()

