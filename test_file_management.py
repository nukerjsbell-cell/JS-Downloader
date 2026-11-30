from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from file_management import (OUTPUT,RECOVERY,delete,hide,interrupted,journal,list_files,
                             publishing,published,related,track_new_partial,seal_partial,undo)
from queue_service import Queue,artifact_hash
from storage import Store,stage
from transfer import publish
import windows_files as win

class FileOperations(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.out=self.root/"downloads"
        self.out.mkdir()
        self.db=Store(self.root/"db")
        self.q=Queue(self.db)
        self.stop=threading.Event()
    def tearDown(self):
        self.q.close()
        self.db.db.close()
        self.tmp.cleanup()
    def create(self,name="result.bin",kind="HTTP",source=None,opts=None,parts=None):
        id=self.db.add(source or ("https://example.org/"+name),kind,self.out,name,opts)
        job=self.db.get(id)
        work=stage(job)
        work.mkdir(exist_ok=True)
        payload=work/"fixture"
        descriptors=None
        if parts is None:
            payload.write_bytes(b"managed bytes")
            checksum=hashlib.sha256(payload.read_bytes()).hexdigest()
        else:
            payload.mkdir()
            for relative in parts:
                entry=payload/relative
                entry.parent.mkdir(exist_ok=True,parents=True)
                entry.write_bytes(relative.encode())
            descriptors=[]
            checksum=artifact_hash(payload,self.stop,descriptors)
        publish(self.db,job,payload,checksum,descriptors)
        self.db.update(id,state="Completed")
        return self.db.get(id)
    def remove(self,job,permanent=True,with_history=False):
        return delete(self.q,list_files(self.db,[job["id"]]),permanent,with_history,{job["id"]},self.stop)
    def test_recycle_real_windows_and_history(self):
        job=self.create()
        items=self.remove(job,False,True)
        self.assertEqual(items.succeeded,[job["final"]],items.skipped)
        self.assertFalse(Path(job["final"]).exists())
        self.assertFalse(self.db.jobs())
        self.assertEqual(undo(self.db),1)
        self.assertEqual(self.db.get(job["id"])["state"],"Output removed")
        self.assertEqual(self.db.rows("select * from file_journal"),[])
    def test_permanent_multiple_outputs_leave_neighbours_and_inputs(self):
        original=self.root/"input-video.mp4"
        original.write_bytes(b"not app owned")
        for i,kind in enumerate(("Torrent","Archive","Media","Conversion")):
            job=self.create(f"{kind}-{i}",kind,str(original) if kind in ("Archive","Conversion","Torrent") else "https://example.org/media",parts=["one.bin","sub/video.mp4","sub/caption.vtt","cover.jpg"])
            final=Path(job["final"])
            unrelated=final/"unrelated.txt"
            unrelated.write_text("keep")
            r=self.remove(job)
            self.assertEqual(len(r.succeeded),4,r.skipped)
            self.assertTrue(unrelated.exists())
            self.assertTrue(original.exists())
    def test_replacement_changed_readonly_missing_locked(self):
        for case in ("replaced","changed","missing","readonly","locked"):
            j=self.create(case+".bin")
            p=Path(j["final"])
            if case=="replaced":
                replacement=p.with_suffix(".new")
                replacement.write_bytes(p.read_bytes())
                replacement.replace(p)
            elif case=="changed":p.write_bytes(b"changed bytes")
            elif case=="missing":p.unlink()
            elif case=="readonly":os.chmod(p,0o444)
            try:
                if case=="locked":
                    with win.locked(p):
                        result=self.remove(j)
                else:
                    result=self.remove(j)
                self.assertEqual(len(result.skipped),1,case)
                self.assertEqual(self.db.get(j["id"])["state"],"Completed")
                if case!="missing":self.assertTrue(p.is_file(),case)
            finally:
                if case=="readonly":os.chmod(p,0o666)
    def test_shared_output_and_preexisting_destination_are_protected(self):
        preexisting=self.out/"shared.bin"
        preexisting.write_bytes(b"owned by the user")
        job=self.create("shared.bin")
        assert Path(job["final"])!=preexisting
        self.db.add(job["final"],"Conversion",self.out,"child.mp4",{"ext":"mp4"})
        self.assertEqual(len(self.remove(job).skipped),1)
        self.assertTrue(Path(job["final"]).exists())
        self.assertEqual(preexisting.read_bytes(),b"owned by the user")
    def test_legacy_row_has_no_ownership(self):
        id=self.db.add("https://example.org/legacy",dest=self.out)
        p=self.out/"legacy"
        p.write_bytes(b"previous install")
        self.db.update(id,state="Completed",final=str(p),sha=hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertFalse(list_files(self.db,[id]))
        result=hide(self.q,[id],self.stop)
        self.assertEqual(len(result.succeeded),1)
        self.assertTrue(p.exists())
        self.assertEqual(undo(self.db),1)
    def test_partial_removal_stops_active_worker_and_invalidates_checkpoints(self):
        id=self.db.add("https://example.org/partial",dest=self.out)
        job=self.db.get(id)
        work=stage(job)
        work.mkdir()
        payload=work/"transfer.part"
        payload.write_bytes(b"refill")
        track_new_partial(self.db,job,payload)
        self.db.commit_block(id,0,b"refill")
        running=threading.Event()
        def worker():
            running.wait(10)
            seal_partial(self.db,id)
            self.db.update(id,state="Paused")
        t=threading.Thread(target=worker)
        self.q.running[id]=(running,t)
        self.db.update(id,state="Downloading")
        t.start()
        result=self.remove(job)
        t.join()
        self.assertEqual(len(result.succeeded),1,result.skipped)
        self.assertTrue(running.is_set())
        self.assertFalse(payload.exists())
        self.assertEqual(self.db.get(id)["state"],"Partial removed")
        self.assertEqual(list(self.db.blocks(id)),[])
        self.q.resume(id)
        self.assertEqual(self.db.get(id)["state"],"Partial removed")
    def test_unavailable_recycle_restores_and_partial_failure_reports(self):
        j=self.create("collection",parts=["a.bin","b.bin"])
        with patch("windows_files.recycle",side_effect=win.SafetyError("recycling unavailable")):
            r=self.remove(j,False,True)
        self.assertEqual(len(r.skipped),2)
        self.assertTrue((Path(j["final"])/"a.bin").exists())
        self.assertTrue(self.db.jobs())
        (Path(j["final"])/"b.bin").unlink()
        r=self.remove(j,True,True)
        self.assertEqual(len(r.skipped),1)
        self.assertEqual(len(r.succeeded),1)
        self.assertTrue(self.db.jobs())
    def test_cancel_preserves_unprocessed_files(self):
        j=self.create()
        self.stop.set()
        r=self.remove(j)
        self.assertTrue(r.cancelled)
        self.assertTrue(Path(j["final"]).exists())
    def test_interrupted_recycle_restores_staged_identity(self):
        j=self.create()
        row=list_files(self.db,[j["id"]])[0]
        p=Path(row["path"])
        folder=p.parent/".jsd-recycle-fixture"
        folder.mkdir()
        temp=folder/p.name
        token=journal(self.db,row,temp,"Recycle")
        with win.locked(p,mutate=True) as (handle,_,_):
            win.rename_open(handle,temp)
        self.assertFalse(p.exists())
        self.assertEqual(interrupted(self.db),[])
        self.assertTrue(p.exists())
        self.assertEqual(self.db.get(j["id"])["state"],"Completed")
    def test_live_http_partial_uses_real_worker_and_keeps_neighbour(self):
        from test_recovery import Handler,Server
        engine=Server(("127.0.0.1",0),Handler)
        engine.mode="ok"
        engine.tag='"deletion-fixture"'
        engine.slow=True
        engine.requests=[]
        thread=threading.Thread(target=engine.serve_forever,daemon=True)
        thread.start()
        try:
            id=self.db.add(f"http://127.0.0.1:{engine.server_port}/partial",dest=self.out,opts={"limit":180})
            self.q.start()
            end=time.monotonic()+8
            while time.monotonic()<end and not self.db.get(id)["done"]:
                time.sleep(.04)
            self.assertGreater(self.db.get(id)["done"],0)
            neighbour=stage(self.db.get(id))/"unrelated.txt"
            neighbour.write_text("keep me")
            report=self.remove(self.db.get(id))
            self.assertEqual(len(report.succeeded),1,report.skipped)
            self.assertEqual(self.db.get(id)["state"],"Partial removed")
            self.assertEqual(neighbour.read_text(),"keep me")
        finally:
            self.q.close()
            engine.shutdown()
            engine.server_close()
            thread.join()

    def test_process_terminated_after_staging_restores_on_reopen(self):
        import sys
        job=self.create()
        row=list_files(self.db,[job["id"]])[0]
        p=Path(row["path"])
        source="""
import os,sys
from pathlib import Path
from storage import Store
from file_management import list_files,journal
from windows_files import locked,rename_open
db=Store(sys.argv[1])
row=list_files(db,[sys.argv[2]])[0]
p=Path(row['path'])
wrapper=p.parent/'.jsd-recycle-termination'
wrapper.mkdir()
target=wrapper/p.name
journal(db,row,target,'Recycle')
with locked(p,mutate=True) as (handle,_,_):
    rename_open(handle,target)
os._exit(27)
"""
        proc=subprocess.run([sys.executable,"-c",source,str(self.db.root),job["id"]],timeout=30)
        self.assertEqual(proc.returncode,27)
        self.assertFalse(p.exists())
        self.assertEqual(interrupted(self.db),[])
        self.assertEqual(p.read_bytes(),b"managed bytes")

    def test_recycle_declines_external_volume_without_mutating(self):
        job=self.create()
        p=Path(job["final"])
        with patch("windows_files.drive_type",return_value=2):
            report=self.remove(job,False)
        self.assertEqual(len(report.skipped),1)
        self.assertTrue(p.is_file())
        self.assertEqual(self.db.rows("select * from file_journal"),[])

    def test_hardlinks_and_junctions_are_not_deleted(self):
        j=self.create("junction",parts=["source/owned.bin"])
        final=Path(j["final"])
        folder=final/"source"
        moved=final/"moved"
        folder.rename(moved)
        cmd=[str(Path(os.environ["SystemRoot"])/"System32/cmd.exe"),"/d","/c","mklink","/J",str(folder),str(moved)]
        result=subprocess.run(cmd,capture_output=True)
        if result.returncode:self.skipTest("Junction creation unavailable")
        try:
            r=self.remove(j)
            self.assertEqual(len(r.skipped),1)
            self.assertTrue((moved/"owned.bin").exists())
        finally:folder.rmdir()
        j=self.create("hard.bin")
        p=Path(j["final"])
        linked=p.with_suffix(".link")
        os.link(p,linked)
        self.assertEqual(len(self.remove(j).skipped),1)
        self.assertTrue(linked.exists())
    def test_bulk_rename_updates_identity_without_overwriting(self):
        from managed_move import move,bulk_move,verify
        job=self.create()
        parent=Path(job["final"]).parent
        collision=parent/"taken.bin"
        collision.write_bytes(b"already here")
        with self.assertRaises(OSError):move(self.q,job["id"],parent,self.stop,collision.name)
        result=Path(move(self.q,job["id"],parent,self.stop,"renamed.bin"))
        self.assertEqual(result.name,"renamed.bin")
        self.assertFalse(Path(job["final"]).exists())
        self.assertEqual(list_files(self.db,[job["id"]])[0]["path"],str(result))
        folder=self.root/"secondary"
        folder.mkdir()
        report=bulk_move(self.q,[job["id"]],folder,self.stop)
        self.assertEqual(len(report.succeeded),1,report.skipped)
        self.assertEqual(verify(self.q,[job["id"]],self.stop).succeeded,["renamed.bin"])
        self.assertEqual(collision.read_bytes(),b"already here")

    def test_multipart_related_rows_and_path_guard(self):
        first=self.create("series.7z.001",opts={"group":"same"})
        second=self.create("series.7z.002",opts={"group":"same"})
        stranger=self.create("series.7z.003",opts={"group":"different"})
        self.assertEqual(related(self.db,[first["id"]]),{first["id"],second["id"]})
        self.assertNotIn(stranger["id"],related(self.db,[first["id"]]))
        with self.assertRaises(win.SafetyError):win.path_from(str(self.out/".."/"irrelevant.bin"))
