import os
import sys
import tempfile
from pathlib import Path
import threading
import subprocess
from http.server import ThreadingHTTPServer
from functools import partial
temp=tempfile.TemporaryDirectory()
os.environ["JSD_HOME"]=temp.name
from PySide6.QtCore import QTimer,QEventLoop
from PySide6.QtWidgets import QApplication,QDialog,QComboBox,QPushButton,QDialogButtonBox,QCheckBox,QLineEdit
from adapters import ADAPTERS,engine
from queue_service import Queue
from storage import Store
from window import Window
from intake import review
from test_integration import Quiet
from test_recovery import SHA

root=Path(temp.name)
media=root/"authorized.mp4"
subprocess.run([engine("FFmpeg"),"-loglevel","error","-f","lavfi","-i","color=purple:size=160x90:duration=1",media],check=True)
src=root/"package.txt"
src.write_bytes(bytes(range(256))*1800)
subprocess.run([engine("7-Zip"),"a","-mx0","-v200k",root/"local-assets.7z",src],stdout=subprocess.DEVNULL,check=True)
server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start()
base=f"http://127.0.0.1:{server.server_port}/"
app=QApplication([])
app.setStyle("Fusion")
db=Store(root/"db")
db.save("destination",str(root/"downloads"))
db.save("notify",False)
db.save("advanced",True)
db.save("auto_extract",True)
q=Queue(db,ADAPTERS)
win=Window(db,q)
win.show()
q.start()
out=Path("evidence")
def wait_until(fn,seconds=30):
    loop=QEventLoop()
    t=QTimer()
    t.timeout.connect(lambda:loop.quit() if fn() else None)
    t.start(100)
    QTimer.singleShot(seconds*1000,loop.quit)
    loop.exec()
    assert fn(),[(j["kind"],j["state"],j["message"],j["opts"]) for j in db.jobs()]
def modal():
    return app.activeModalWidget()
def inspect():
    d=modal()
    mode=next(c for c in d.findChildren(QComboBox) if c.findText("Media")>=0)
    mode.setCurrentText("Media")
    next(b for b in d.findChildren(QPushButton) if b.text()=="Inspect formats").click()
    wait_until(lambda:any(c.findText("Best available")>=0 and c.count()>1 for c in d.findChildren(QComboBox)),30)
    formats=next(c for c in d.findChildren(QComboBox) if c.findText("Best available")>=0)
    formats.setCurrentIndex(1)
    d.grab().save(str(out/"media-quality.png"))
    d.accept()
def guarded(fn):
    def run():
        try:fn()
        except BaseException as exc:
            problems.append(str(exc))
            if modal():modal().reject()
    return run
problems=[]
try:
    QTimer.singleShot(160,guarded(inspect))
    review(win,[base+media.name])
    assert not problems,problems
    wait_until(lambda:any(j["kind"]=="Media" and j["state"]=="Completed" for j in db.jobs()))
    QTimer.singleShot(180,lambda:modal().accept())
    review(win,[base+p.name for p in sorted(root.glob("local-assets.7z.*"))])
    wait_until(lambda:any(j["kind"]=="Archive" and j["state"]=="Completed" for j in db.jobs()))
    archive=next(j for j in db.jobs() if j["kind"]=="Archive")
    assert (Path(archive["final"])/src.name).read_bytes()==src.read_bytes()
    win.show_page("Archive manager")
    win.groups.expandAll()
    win.grab().save(str(out/"archive-packages.png"))
    def detail():
        modal().grab().save(str(out/"transfer-details.png"))
        modal().accept()
    QTimer.singleShot(160,detail)
    win.detail(archive["id"])
    if win.tray.isVisible():
        db.save("background",True)
        win.close()
        assert not win.isVisible() and not win.going
        win.restore()
        assert win.isVisible()
    print("Inspected and selected an actual media format, downloaded it, grouped three archive parts, automatically extracted and compared output, opened details and exercised available tray behavior.")
finally:
    win.exit_app()
    q.close()
    server.shutdown()
    server.server_close()
    db.db.close()
    temp.cleanup()

