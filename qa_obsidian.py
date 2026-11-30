"""Capture real UI pages and exercise file dialogs in an isolated fixture library."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",default=".")
    parser.add_argument("--out",default="evidence/obsidian-after")
    parser.add_argument("--scale",default="1")
    parser.add_argument("--movie",action="store_true")
    parser.add_argument("--perf-only",action="store_true")
    args=parser.parse_args()
    sys.path.insert(0,str(Path(args.source).resolve()))
    os.environ["QT_SCALE_FACTOR"]=args.scale
    destination=Path(args.out)
    destination.mkdir(parents=True,exist_ok=True)
    temp=tempfile.TemporaryDirectory()
    root=Path(temp.name)
    os.environ["JSD_HOME"]=str(root/"app")
    from PySide6.QtCore import QEventLoop,QTimer,Qt
    from PySide6.QtWidgets import QApplication,QPushButton,QLineEdit,QWidget
    from adapters import ADAPTERS
    from storage import Store
    from queue_service import Queue
    from test_recovery import Handler,Server
    from window import Window,NAV
    app=QApplication([])
    app.setStyle("Fusion")
    db=Store()
    db.save("advanced",True)
    db.save("notify",False)
    db.save("destination",str(root/"downloads"))
    queue=Queue(db,ADAPTERS)
    server=Server(("127.0.0.1",0),Handler)
    server.mode="ok"
    server.tag='"fixture"'
    server.slow=False
    server.requests=[]
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{server.server_port}"
    name="Reference texture collection – master export with an intentionally long filename.zip"
    id=db.add(base+"/file",name=name,opts={"group":"fixture"})
    archive=db.add(base+"/archive",name="Obsidian artwork.7z.001",opts={"group":"fixture"})
    for fixture in (id,archive):
        queue.work(fixture,threading.Event())
        assert db.get(fixture)["state"]=="Completed"
    server.slow=True
    db.add(base+"/active",name="Project resources.bin",opts={"limit":640})
    db.add(base+"/audio",name="Field recording.wav",opts={"limit":540})
    fail=db.add(base+"/failed",name="Unavailable mirror.iso",opts={"after":time.time()+600})
    db.update(fail,state="Needs attention",message="Fixture server returned a webpage.")
    win=Window(db,queue)
    delays=[]
    last=time.perf_counter()
    measure=QTimer()
    measure.setTimerType(Qt.PreciseTimer)
    measure.setInterval(16)
    def tick():
        nonlocal last
        now=time.perf_counter()
        delays.append((now-last)*1000)
        last=now
    measure.timeout.connect(tick)
    def wait(ms):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    def shot(filename,widget=win):
        assert QWidget.grab(widget).save(str(destination/(filename+".png")))
    callbacks=[]
    try:
        win.resize(1250,850)
        win.show()
        queue.start()
        if args.perf_only:
            wait(650)
            delays.clear()
            last=time.perf_counter()
            cpu=time.process_time()
            wall=time.perf_counter()
            measure.start()
            wait(5500)
            measure.stop()
            values=sorted(delays)
            data={"scale":args.scale,"samples":len(values),"seconds":round(time.perf_counter()-wall,3),
                  "cpu_seconds":round(time.process_time()-cpu,3),"timer_median_ms":round(values[len(values)//2],2),
                  "timer_p95_ms":round(values[int(len(values)*.95)],2),"worst_ms":round(values[-1],2),
                  "durable_bytes":sum(j["done"] for j in db.jobs() if j["state"] in ("Downloading","Completed"))}
            (destination/"performance.json").write_text(json.dumps(data,indent=2),encoding="utf-8")
            print(json.dumps(data),flush=True)
            return
        measure.start()
        wait(4800)
        shot("dashboard")
        win.resize(800,620)
        wait(300)
        shot("dashboard-small")
        win.resize(1250,850)
        for _,pages in NAV:
            for name,_ in pages:
                if name=="Dashboard":continue
                win.show_page(name)
                wait(650 if name=="Storage manager" else 270)
                shot(name.lower().replace(" ","-"))
        win.show_page("All downloads")
        win.find()
        assert win.search.hasFocus()
        if "Storage manager" in win.nav:
            from file_dialogs import review
            from file_management import list_files
            assert list_files(db,[id])
            def shot_modal(label):
                def inside():
                    dialog=app.activeModalWidget()
                    if dialog:
                        shot(label,dialog)
                        dialog.reject()
                    else:callbacks.append("Missing modal: "+label)
                QTimer.singleShot(260,inside)
            shot_modal("delete-review")
            review(win,[id])
            shot_modal("permanent-review")
            review(win,[id],permanent=True)
            shot_modal("associated-files")
            review(win,[id],readonly=True)
            shot_modal("properties")
            win.detail(id)
            win.show_page("Settings")
            win.settings_filter.setText("motion")
            wait(300)
            shot("settings-search")
            for page in ("Dashboard","Settings","Storage manager","Dashboard"):
                win.show_page(page)
                wait(28)
            wait(400)
            assert win.page=="Dashboard"
            win.show_page("Storage manager")
            wait(800)
            shot("storage-manager")
            win.show_page("Dashboard")
            if args.movie:
                from PIL import Image
                from PySide6.QtCore import QBuffer,QIODevice
                frames=[]
                win.show_page("Storage manager")
                for _ in range(9):
                    buffer=QBuffer()
                    buffer.open(QIODevice.WriteOnly)
                    QWidget.grab(win).save(buffer,"PNG")
                    from io import BytesIO
                    frames.append(Image.open(BytesIO(bytes(buffer.data()))).convert("RGB"))
                    wait(25)
                frames[0].save(destination/"page-transition.gif",save_all=True,append_images=frames[1:],loop=0,duration=75)
                win.show_page("Dashboard")
            if win.tray.isVisible():
                db.save("background",True)
                win.close()
                assert not win.isVisible()
                win.restore()
                assert win.isVisible()
        assert not callbacks,callbacks
        values=sorted(delays)
        data={"scale":args.scale,"samples":len(values),"timer_target_ms":16,
              "median_ms":round(values[len(values)//2],2),"p95_ms":round(values[int(len(values)*.95)],2),
              "max_ms":round(values[-1],2),"pages":len(list(destination.glob("*.png")))}
        (destination/"metrics.json").write_text(json.dumps(data,indent=2),encoding="utf-8")
        print(json.dumps(data),flush=True)
    finally:
        measure.stop()
        win.exit_app()
        queue.close()
        for thread in list(win.workers.values()):thread.join()
        server.shutdown()
        server.server_close()
        db.db.close()
        temp.cleanup()
if __name__=="__main__":main()
