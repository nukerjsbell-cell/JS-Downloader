"""Launch the distribution with an isolated account library and no project environment on PATH."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import subprocess
import tempfile
import threading
import time
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from storage import Store,protect
from test_recovery import Handler,Server,SHA
from PIL import ImageGrab

def wait(fn,seconds=30):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=fn()
        if value: return value
        time.sleep(.1)
    raise RuntimeError("Packaged verification timed out: "+str(fn))

def run():
    evidence=Path("evidence").absolute()
    evidence.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        kit=base/"Application"
        distribution=sys.argv[1] if len(sys.argv)>1 else "dist/v0.3.0/JSDownloader"
        shutil.copytree(distribution,kit)
        env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","VIRTUAL_ENV","PYTHONHOME","QT_PLUGIN_PATH","QT_QPA_PLATFORM")}
        env["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
        env["JSD_HOME"]=str(base/"library")
        from engines import HOME
        env["JSD_ENGINES"]=str(HOME)
        db=Store(env["JSD_HOME"])
        db.save("destination",str(base/"downloads"))
        db.save("notify",False)
        db.save("connections",1)
        server=Server(("127.0.0.1",0),Handler)
        server.mode="ok"
        server.tag='"v1"'
        server.slow=True
        server.requests=[]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}/package.bin"
        origin="chrome-extension://"+"a"*32+"/"
        allow=db.root/"browser"
        allow.mkdir()
        (allow/"origins.txt").write_text(origin)
        body=json.dumps({"links":[url]}).encode()
        msg=struct.pack("<I",len(body))+body
        for who,rc in [(origin,0),(origin.replace("a"*32,"b"*32),2)]:
            host=subprocess.run([kit/"JSBrowserHost.exe",who],input=msg,capture_output=True,env=env,cwd=base,timeout=10)
            assert host.returncode==rc,host.returncode
        inbox=list((db.root/"inbox").glob("*.links"))
        assert len(inbox)==1 and json.loads(protect(inbox[0].read_text(),True))==[url]
        print("Native host accepted the authorized origin and rejected the unregistered origin.",flush=True)
        def launch():
            return subprocess.Popen([kit/"JSDownloader.exe"],env=env,cwd=base)
        proc=launch()
        desk=Desktop(backend="uia")
        try:
            win=desk.window(title="JS Downloader",process=proc.pid)
            win.wait("visible",timeout=30)
            win.set_focus()
            edit=win.descendants(control_type="Edit")[0]
            edit.set_edit_text(url)
            win.child_window(title="Add download",control_type="Button").invoke()
            time.sleep(.5)
            # Qt exposes modal dialogs as owned native windows.
            import win32gui,win32process
            native=[]
            win32gui.EnumWindows(lambda hw,_:native.append((hw,win32gui.GetWindowText(hw))) if win32process.GetWindowThreadProcessId(hw)[1]==proc.pid and win32gui.IsWindowVisible(hw) else None,None)
            assert any(title=="Review download" for _,title in native)
            hwnd=next((hw for hw,title in native if title=="Review download"),None)
            dlg=desk.window(handle=hwnd) if hwnd else win
            dlg.child_window(title="Add to queue",control_type="Button").invoke()
            wait(lambda:db.jobs() and db.jobs()[0]["done"]>0)
            proc.kill()
            proc.wait()
            saved=db.jobs()[0]["done"]
            assert saved<len(__import__("test_recovery").DATA)
            print("Killed packaged EXE at",saved,"durable bytes.",flush=True)
            server.slow=False
            server.requests.clear()
            proc=launch()
            wait(lambda:db.jobs()[0]["state"]=="Completed")
            job=db.jobs()[0]
            assert (saved,len(__import__("test_recovery").DATA)-1) in server.requests,server.requests
            assert hashlib.sha256(Path(job["final"]).read_bytes()).hexdigest()==SHA
            win=desk.window(title="JS Downloader",process=proc.pid)
            win.wait("visible",timeout=20)
            win.capture_as_image().save(evidence/"obsidian-packaged-desktop.png")
            import wave
            fixture=base/"fixture.wav"
            with wave.open(str(fixture),"wb") as audio:
                audio.setparams((1,2,8000,0,"NONE","not compressed"))
                audio.writeframes(bytes(16000))
            conversion=db.add(str(fixture),"Conversion",name="verified.flac",opts={"ext":"flac"})
            wait(lambda:db.get(conversion)["state"] in ("Completed","Failed","Storage paused"))
            result=db.get(conversion)
            assert result["state"]=="Completed",result["message"]
            assert Path(result["final"]).read_bytes().startswith(b"fLaC")
            print("The packaged application used the installed FFmpeg and ffprobe to convert a fixture.",flush=True)
            win.close()
            proc.wait(timeout=20)
            print("Restarted from saved range; output matched SHA-256",SHA,flush=True)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            server.shutdown()
            server.server_close()
            db.db.close()
if __name__=="__main__": run()

