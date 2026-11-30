"""Exercise the real dialogs, history feedback, and Recycle Bin against a temp library."""
import hashlib
import os
from pathlib import Path
import tempfile
import time

def main():
    from PySide6.QtCore import Qt,QEventLoop,QTimer
    from PySide6.QtWidgets import QApplication,QCheckBox,QLineEdit,QPushButton,QTreeWidget,QWidget
    app=QApplication([])
    app.setStyle("Fusion")
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        os.environ["JSD_HOME"]=str(root/"app")
        from file_dialogs import review
        from queue_service import Queue
        from storage import Store,stage
        from transfer import publish
        from window import Window
        db=Store()
        db.save("notify",False)
        db.save("motion_quality","Full")
        out=root/"downloads"
        out.mkdir()
        def completed(name):
            id=db.add("https://example.org/"+name,dest=out,name=name)
            job=db.get(id)
            folder=stage(job)
            folder.mkdir()
            body=folder/"test.part"
            body.write_bytes(("verified bytes of "+name).encode())
            digest=hashlib.sha256(body.read_bytes()).hexdigest()
            publish(db,job,body,digest)
            db.update(id,state="Completed")
            return db.get(id)
        first=completed("velvet-texture.zip")
        second=completed("field-audio.flac")
        neighbour=out/"keep.txt"
        neighbour.write_text("unrelated")
        queue=Queue(db)
        win=Window(db,queue)
        win.show()
        win.show_page("All downloads")
        evidence=Path("evidence/obsidian-after")
        evidence.mkdir(exist_ok=True,parents=True)
        errors=[]
        def wait(test,limit=6):
            until=time.monotonic()+limit
            while not test():
                if time.monotonic()>=until:raise TimeoutError("UI operation did not finish")
                loop=QEventLoop()
                QTimer.singleShot(30,loop.quit)
                loop.exec()
        def guard(fn):
            try:fn()
            except BaseException as exc:
                errors.append(str(exc))
                if modal:=app.activeModalWidget():modal.reject()
        def open_permanent():
            d=app.activeModalWidget()
            confirm=next(b for b in d.findChildren(QPushButton) if b.text()=="Permanently delete")
            assert not confirm.isEnabled()
            entry=d.findChild(QLineEdit)
            entry.setText("delete")
            assert not confirm.isEnabled()
            entry.setText("DELETE")
            assert confirm.isEnabled()
            assert QWidget.grab(d).save(str(evidence/"permanent-confirmed-mode.png"))
            d.reject()
        def open_recycle():
            d=app.activeModalWidget()
            table=d.findChild(QTreeWidget)
            assert table.topLevelItemCount()==2
            for i in range(table.topLevelItemCount()):
                item=table.topLevelItem(i)
                item.setCheckState(0,Qt.Checked if item.text(0)==first["name"] else Qt.Unchecked)
            history=d.findChild(QCheckBox)
            assert not history.isChecked()
            history.setChecked(True)
            next(b for b in d.findChildren(QPushButton) if b.text()=="Move to Recycle Bin").click()
            def close_report():
                result=app.activeModalWidget()
                if result and result.windowTitle()=="Review file deletion":
                    QWidget.grab(result).save(str(evidence/"file-removal-result.png"))
                    result.accept()
                elif not errors:QTimer.singleShot(80,close_report)
            QTimer.singleShot(100,close_report)
        try:
            QTimer.singleShot(230,lambda:guard(open_permanent))
            review(win,[first["id"],second["id"]],permanent=True)
            assert Path(first["final"]).exists() and Path(second["final"]).exists()
            QTimer.singleShot(230,lambda:guard(open_recycle))
            review(win,[first["id"],second["id"]])
            wait(lambda:not Path(first["final"]).exists() and not win.workers and not win.retiring)
            assert [j["id"] for j in db.jobs()]==[second["id"]]
            assert Path(second["final"]).exists() and neighbour.read_text()=="unrelated"
            win.undo_history()
            assert len(db.jobs())==2
            assert db.get(first["id"])["state"]=="Output removed"
            assert not errors,errors
            print("Permanent confirmation gating, per-file recycle selection, result dialog, preserved neighbour, and history undo passed.")
        finally:
            win.exit_app()
            queue.close()
            for thread in list(win.workers.values()):thread.join()
            db.db.close()
if __name__=="__main__":main()
