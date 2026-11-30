import sys
import threading
from PySide6.QtCore import QLockFile,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from engines import ROOT
from storage import Store
from queue_service import Queue
from adapters import ADAPTERS
from window import Window

def main():
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("JS Downloader")
    app.setApplicationVersion("0.3.0")
    from obsidian import fonts
    from visuals import logo
    from PySide6.QtGui import QIcon
    fonts()
    app.setWindowIcon(QIcon(logo()))
    app.setQuitOnLastWindowClosed(False)
    ROOT.mkdir(exist_ok=True,parents=True)
    lock=QLockFile(str(ROOT/"library.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None,"JS Downloader","This library is already open. Use the JS Downloader window or its tray icon.")
        return 0
    db=Store()
    queue=Queue(db,ADAPTERS)
    window=Window(db,queue)
    window.show()
    queue.start()
    try:
        return app.exec()
    finally:
        queue.close()
        for thread in list(window.workers.values()):
            thread.join()
        db.db.close()
        lock.unlock()

if __name__=="__main__":
    sys.exit(main())

