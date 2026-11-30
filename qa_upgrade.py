"""Create a v0.2.0 database and checkpoint, copy them, and resume from the v0.3.0 EXE."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from pywinauto import Desktop
from qa_packaged import wait
from test_recovery import DATA,SHA,Handler,Server

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--old",default="checkpoints/pre-obsidian/source")
    arg.add_argument("--exe",default="dist/v0.3.0/JSDownloader/JSDownloader.exe")
    args=arg.parse_args()
    old=Path(args.old).absolute()
    exe=Path(args.exe).absolute()
    server=Server(("127.0.0.1",0),Handler)
    server.mode="drop"
    server.tag='"upgrade"'
    server.slow=False
    server.requests=[]
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            previous=root/"previous"
            upgraded=root/"upgraded"
            old_output=root/"old-output"
            destination=root/"upgraded-output"
            env=dict(os.environ,PYTHONPATH=str(old),JSD_HOME=str(previous),JSD_ENGINES=str(root/"engine-stub"))
            url=f"http://127.0.0.1:{server.server_port}/upgrade.bin"
            construct="""
import os,threading
from storage import Store
from queue_service import Queue
db=Store()
db.save('connections',1)
db.save('notify',False)
db.save('accent','#a479f4')
db.save('jobs',1)
id=db.add(os.environ['UPGRADE_URL'],dest=os.environ['UPGRADE_OUT'],opts={'checksum':os.environ['UPGRADE_SHA'],'group':'retained'})
Queue(db).work(id,threading.Event())
print(id)
db.db.close()
"""
            env.update(UPGRADE_URL=url,UPGRADE_OUT=str(old_output),UPGRADE_SHA=SHA)
            id=subprocess.check_output([sys.executable,"-c",construct],env=env,cwd=old,text=True,timeout=30).strip()
            shutil.copytree(old_output,destination)
            upgraded.mkdir()
            with closing(sqlite3.connect(previous/"queue.sqlite")) as src,closing(sqlite3.connect(upgraded/"queue.sqlite")) as tgt:
                src.backup(tgt)
                job=tgt.execute("select done,opts from jobs where id=?",(id,)).fetchone()
                assert 0<job[0]<len(DATA)
                saved=job[0]
                assert json.loads(job[1])["group"]=="retained"
                tgt.execute("update jobs set dest=?,next=0 where id=?",(str(destination),id))
                tgt.execute("update jobs set state='Queued' where id=?",(id,))
                tgt.commit()
            env.pop("PYTHONPATH",None)
            env["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
            env["JSD_HOME"]=str(upgraded)
            server.requests.clear()
            proc=subprocess.Popen([exe],env=env,cwd=root)
            try:
                with closing(sqlite3.connect(upgraded/"queue.sqlite")) as copy:
                    def complete():
                        row=copy.execute("select done,state,final,opts from jobs where id=?",(id,)).fetchone()
                        return row if row[1]=="Completed" else None
                    row=wait(complete)
                    assert row[0]==len(DATA)
                    assert hashlib.sha256(Path(row[2]).read_bytes()).hexdigest()==SHA
                    assert server.requests[1][0]==saved
                    assert json.loads(row[3])["group"]=="retained"
                    assert copy.execute("pragma user_version").fetchone()[0]==1
                    assert json.loads(copy.execute("select value from settings where key='accent'").fetchone()[0])=="#a479f4"
                Desktop(backend="uia").window(title="JS Downloader",process=proc.pid).close()
                proc.wait(timeout=20)
                print(f"Upgraded an isolated v0.2.0 SQLite library without rewriting the core schema. Preserved its settings, group and {saved} checkpoint bytes. Finished SHA-256 {SHA}.")
            finally:
                if proc.poll() is None:proc.kill()
                proc.wait()
    finally:
        server.shutdown()
        server.server_close()
if __name__=="__main__":main()
