"""Render the actual Qt interface using an isolated library of generated local downloads."""
import os
import sys
import tempfile
import threading
from pathlib import Path
temp=tempfile.TemporaryDirectory()
os.environ["JSD_HOME"]=temp.name
from PySide6.QtCore import Qt,QEventLoop,QTimer

def wait(ms):
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PIL import Image
from adapters import ADAPTERS
from main import Window,Queue,Store
from test_recovery import Handler,Server
from visuals import logo
from engines import ROOT

app=QApplication([])
app.setStyle("Fusion")
db=Store()
queue=Queue(db,ADAPTERS)
db.save("notify",False)
db.save("advanced",True)
db.save("destination",str(ROOT/"downloads"))
s=Server(("127.0.0.1",0),Handler)
s.requests=[]
s.tag='"qa"'
s.mode="ok"
s.slow=False
threading.Thread(target=s.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{s.server_port}"
for name in ("Reference images.zip","Field recording.wav"):
    id=db.add(url+"/"+name.replace(" ","-"),name=name)
    queue.work(id,threading.Event())
    assert db.get(id)["state"]=="Completed"
s.slow=True
id=db.add(url+"/large",name="Project resources.bin",opts={"limit":768})
win=Window(db,queue)
win.show()
queue.start()
wait(5600)
out=Path("evidence")
out.mkdir(exist_ok=True)
win.grab().save(str(out/"dashboard.png"))
win.resize(800,600)
wait(200)
win.grab().save(str(out/"dashboard-small.png"))
for name in ("Torrent manager","Media downloader","Archive manager","Settings","Engine manager","Diagnostics","Browser integration","Scheduler","Link grabber","Statistics","Media converter","All downloads"):
    win.show_page(name)
    wait(60)
    if name in ("Settings","Archive manager","Engine manager"):
        win.grab().save(str(out/(name.lower().replace(" ","-")+".png")))
win.show_page("All downloads")
win.find()
assert win.search.hasFocus()
win.exit_app()
queue.close()
s.shutdown()
s.server_close()
db.db.close()
logo(256).save("logo.png")
with Image.open("logo.png") as im:
    im.save("logo.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
temp.cleanup()
print("UI pages, resizing, search focus and local transfer rendering passed.")

