"""Qt file review, deletion confirmation, and asynchronous operation reports."""
from pathlib import Path
import time
from PySide6.QtCore import QObject,Qt,Signal,QUrl
from PySide6.QtGui import QDesktopServices,QColor
from PySide6.QtWidgets import (
    QApplication,QCheckBox,QDialog,QFileDialog,QHBoxLayout,QHeaderView,QInputDialog,
    QLineEdit,QMenu,QProgressBar,QTreeWidget,QTreeWidgetItem,QVBoxLayout,QWidget
)
from file_management import (OUTPUT,RECOVERY,LIVE,delete,hide,interrupted,list_files,related,undo)
from managed_move import bulk_move,move,verify
from obsidian import Hero,ERROR,WARN,SUCCESS
from visuals import button,human,label,surface

class FileRow(QTreeWidgetItem):
    def __lt__(self,other):
        view=self.treeWidget() or other.treeWidget()
        col=max(0,view.sortColumn()) if view else 0
        left,right=self.data(col,Qt.UserRole+1),other.data(col,Qt.UserRole+1)
        if isinstance(left,(float,int)) and isinstance(right,(float,int)):
            return left<right
        return self.text(col).casefold()<other.text(col).casefold()

def table(headers):
    view=QTreeWidget()
    view.setHeaderLabels(headers)
    view.setRootIsDecorated(False)
    view.setAlternatingRowColors(True)
    view.header().setStretchLastSection(False)
    view.header().setSectionResizeMode(0,QHeaderView.Stretch)
    return view

def frame(owner,title,description,width=690,height=440):
    from motions import ObsidianDialog
    d=ObsidianDialog(owner)
    d.setWindowTitle(title)
    d.resize(width,height)
    layout=QVBoxLayout(d)
    layout.setContentsMargins(20,15,20,17)
    layout.setSpacing(12)
    layout.addWidget(Hero(title,description))
    return d,layout

def show_report(owner,title,report):
    ok=len(report.succeeded)
    skipped=len(report.skipped)
    summary=label(f"{ok:,} succeeded   ·   {skipped:,} kept or failed"+("   ·   Cancelled" if report.cancelled else ""),"section")
    d,box=frame(owner,title,"Review the result for each affected item.")
    box.addWidget(summary)
    view=table(["Item","Result"])
    view.header().setSectionResizeMode(1,QHeaderView.Stretch)
    for entry in report.succeeded:
        item=QTreeWidgetItem([entry,"Completed"])
        item.setToolTip(0,entry)
        item.setForeground(1,QColor(SUCCESS))
        view.addTopLevelItem(item)
    for entry,error in report.skipped:
        item=QTreeWidgetItem([entry,error])
        item.setToolTip(0,entry)
        item.setToolTip(1,error)
        item.setForeground(1,QColor(WARN))
        view.addTopLevelItem(item)
    box.addWidget(view,1)
    row=QHBoxLayout()
    row.addStretch()
    row.addWidget(button("Close",d.accept,True))
    box.addLayout(row)
    d.exec()

class Progress(QObject):
    changed=Signal(int,int,str)

def run(owner,title,fn,report=True):
    d,box=frame(owner,title,"The operation runs in the background. Cancellation takes effect between safe steps.",560,225)
    d.setModal(False)
    text=label("Preparing…","muted")
    text.setWordWrap(True)
    progress=QProgressBar()
    progress.setRange(0,0)
    progress.setTextVisible(False)
    box.addWidget(text)
    box.addWidget(progress)
    btn=button("Cancel",lambda:d.reject())
    box.addWidget(btn,alignment=Qt.AlignRight)
    tracker=Progress(d)
    def advance(step,total,name):
        progress.setRange(0,max(1,total))
        progress.setValue(step)
        text.setText(f"{step:,} of {total:,}  ·  {name}")
    tracker.changed.connect(advance)
    d.show()
    def done(result):
        d.accept()
        d.deleteLater()
        def display():
            owner.refresh()
            if report:
                if result.succeeded and hasattr(owner,"play_feedback"):
                    owner.play_feedback("complete")
                show_report(owner,title,result)
            else:
                owner.statusBar().showMessage(str(result),5000)
        if report and result.hidden:
            owner.animate_history_removal(result.hidden,display)
        else:display()
    def work(flag):
        from file_management import Report
        from transfer import Stopped
        try:
            result=fn(flag,tracker.changed.emit)
            return result,True
        except Stopped:
            return Report(cancelled=True),False
        except (OSError,ValueError) as exc:
            return str(exc),False
    def deliver(value):
        result,success=value
        if success:
            done(result)
        else:
            d.accept()
            d.deleteLater()
            owner.refresh()
            if isinstance(result,str):owner.error(result)
            else:show_report(owner,title,result)
    stop=owner.background(work,deliver)
    d.rejected.connect(stop.set)
    return d

def open_location(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

def path_action(owner,path,containing=False):
    target=Path(path)
    if containing and not target.is_dir():
        target=target.parent
    if not target.exists():
        owner.error("The saved location is currently unavailable.")
        return
    if not containing and target.suffix.lower() not in {
        ".png",".jpg",".jpeg",".webp",".gif",".bmp",".mp4",".webm",".mov",".mkv",".avi",
        ".mp3",".m4a",".wav",".flac",".ogg",".pdf",".txt",".srt",".vtt",".docx",".xlsx",
        ".zip",".7z",".rar"
    } and not target.is_dir():
        owner.error("Use Open containing folder for this file type.")
        return
    open_location(target)

def open_bin():
    import ctypes
    ctypes.windll.shell32.ShellExecuteW(None,"open","explorer.exe","shell:RecycleBinFolder",None,1)

def review(owner,ids,associated=False,recovery=False,permanent=False,readonly=False,prepared=False):
    from queue_service import ACTIVE,READY
    db=owner.db
    selected=set(ids)
    scope=related(db,ids,associated)
    rows=list_files(db,scope)
    if recovery:rows=[row for row in rows if row["role"]!=OUTPUT]
    if not readonly and not prepared and any(db.get(r["job"])["state"] in ACTIVE|READY for r in rows):
        d,box=frame(owner,"Pause transfers to review files","The files can be measured and reviewed after their workers stop.",540,180)
        row=QHBoxLayout()
        row.addWidget(button("Cancel",d.reject))
        row.addStretch()
        row.addWidget(button("Pause and review",d.accept,True))
        box.addLayout(row)
        if not d.exec():return
        def stop_workers(stop):
            from file_management import exclusive
            from transfer import Stopped
            failures=[]
            for id in scope:
                try:
                    with exclusive(owner.queue,id,stop):pass
                except (OSError,ValueError) as exc:
                    failures.append(str(exc))
                except Stopped:return None
            return failures
        def after(failures):
            if failures is None:return
            if failures:
                owner.error("\n".join(dict.fromkeys(failures)))
            review(owner,ids,associated,recovery,permanent,readonly,prepared=True)
        owner.background(stop_workers,after)
        return
    title="Associated files" if readonly else "Permanently delete files" if permanent else "Review file deletion"
    desc="Choose verified outputs or retained recovery files." if not readonly else "Published files and recovery records for these transfers."
    d,box=frame(owner,title,desc,880,min(540,330+max(0,len(rows)-2)*23))
    view=table(["File","Type","Size","Location"])
    view.setColumnWidth(1,128)
    view.setColumnWidth(2,86)
    view.setColumnWidth(3,340)
    view.setSortingEnabled(True)
    for row in rows:
        path=Path(row["path"])
        item=FileRow([path.name,row["role"],human(row["bytes"]),str(path.parent)])
        item.setData(2,Qt.UserRole+1,row["bytes"])
        item.setData(0,Qt.UserRole,row)
        item.setToolTip(0,path.name)
        item.setToolTip(3,str(path))
        if not readonly:
            item.setCheckState(0,Qt.Checked if row["job"] in selected and (recovery or row["role"]==OUTPUT) else Qt.Unchecked)
        if row["availability"]!=LIVE:
            item.setForeground(1,QColor(WARN))
            item.setText(1,"Worker must stop")
        view.addTopLevelItem(item)
    if readonly:
        for id in scope:
            job=db.get(id)
            if job["final"] and not any(row["job"]==id and row["role"]==OUTPUT for row in rows):
                path=Path(job["final"])
                view.addTopLevelItem(QTreeWidgetItem([path.name,"Legacy / untracked","—",str(path.parent)]))
            for entry in db.rows("select temporary from file_journal where job=? and temporary<>''",(id,)):
                path=Path(entry["temporary"])
                view.addTopLevelItem(QTreeWidgetItem([path.name,"Interrupted operation","—",str(path.parent)]))
            if job["kind"] in ("Archive","Conversion"):
                from storage import protect
                try:
                    original=Path(protect(job["secret"],True))
                    view.addTopLevelItem(QTreeWidgetItem([original.name,"Input · kept","—",str(original.parent)]))
                except (OSError,ValueError):
                    pass
        view.itemDoubleClicked.connect(lambda item,col:path_action(owner,str(Path(item.text(3))/item.text(0)),True))
    box.addWidget(view,1)
    description=label("","muted")
    description.setWordWrap(True)
    box.addWidget(description)
    if readonly:
        if not view.topLevelItemCount():description.setText("No recorded files. Previous-version or externally added files are kept.")
        row=QHBoxLayout()
        row.addWidget(button("Open Recycle Bin",open_bin))
        row.addStretch()
        row.addWidget(button("Close",d.accept,True))
        box.addLayout(row)
        d.exec()
        return
    history=QCheckBox("Remove selected transfer records after successful deletion")
    box.addWidget(history)
    typing=None
    if permanent:
        typing=QLineEdit()
        typing.setAccessibleName("Permanent deletion confirmation")
        typing.setPlaceholderText("Type DELETE to confirm permanent deletion")
        box.addWidget(typing)
    row=QHBoxLayout()
    select=button("Select all eligible",lambda:[view.topLevelItem(i).setCheckState(0,Qt.Checked) for i in range(view.topLevelItemCount())])
    select.setEnabled(bool(rows))
    row.addWidget(select)
    row.addStretch()
    row.addWidget(button("Cancel",d.reject))
    apply=button("Permanently delete" if permanent else "Move to Recycle Bin",d.accept,not permanent)
    if permanent:apply.setObjectName("danger")
    row.addWidget(apply)
    box.addLayout(row)
    def picks():
        return [view.topLevelItem(i).data(0,Qt.UserRole) for i in range(view.topLevelItemCount()) if view.topLevelItem(i).checkState(0)==Qt.Checked]
    def update():
        chosen=picks()
        recovery_count=sum(r["role"]!=OUTPUT for r in chosen)
        text="No files selected." if not chosen else f"{len(chosen):,} selected   ·   {human(sum(r['bytes'] for r in chosen))}."
        if recovery_count:text+=f" Removing {recovery_count} recovery files stops resuming the affected transfers."
        text+=" Permanent deletion cannot be undone." if permanent else " Windows will attempt to recycle the checked files. If recycling fails, the files are kept."
        if not rows:text="No confirmed application-owned files are available for this action."
        description.setText(text)
        apply.setEnabled(len(chosen)>0 and (typing is None or typing.text()=="DELETE"))
    view.itemChanged.connect(update)
    if typing:typing.textChanged.connect(update)
    update()
    if not d.exec():return
    chosen=picks()
    if chosen:
        run(owner,title,lambda stop,progress:delete(owner.queue,chosen,permanent,history.isChecked(),selected,stop,progress))

def manage_menu(owner,menu,ids,job):
    from queue_service import ACTIVE,READY
    from storage import protect
    path=job.get("final")
    rows=list_files(owner.db,ids)
    output=[r for r in rows if r["role"]==OUTPUT]
    paused=[r for r in rows if r["role"]!=OUTPUT]
    exact=[r for r in output if r["job"]==job["id"] and r["path"]==path]
    if path:
        if job["state"]=="Completed":
            menu.addAction("Open file" if Path(path).suffix else "Open output",lambda:path_action(owner,path))
        menu.addAction("Open containing folder",lambda:path_action(owner,path,True))
        menu.addAction("Copy file path",lambda:QApplication.clipboard().setText(path))
    menu.addAction("View associated files",lambda:review(owner,ids,associated=True,readonly=True))
    menu.addAction("View properties",lambda:owner.detail(job["id"]))
    if job["state"]=="Completed":
        menu.addAction("Verify integrity",lambda:run(owner,"Verify integrity",lambda stop,p:verify(owner.queue,ids,stop,p)))
    if exact and job["state"]=="Completed":
        def rename():
            new,ok=QInputDialog.getText(owner,"Rename verified output","New filename",text=Path(path).name)
            if ok and new:
                run(owner,"Rename verified output",lambda stop,p:move(owner.queue,job["id"],Path(path).parent,stop,new),False)
        def move_all():
            folder=QFileDialog.getExistingDirectory(owner,"Move verified outputs to")
            if folder:
                run(owner,"Move verified files",lambda stop,p:bulk_move(owner.queue,ids,folder,stop,p))
        menu.addAction("Rename",rename)
        menu.addAction("Move to another folder",move_all)
    menu.addSeparator()
    if output:
        menu.addAction("Delete downloaded files…",lambda:review(owner,ids))
    if paused:
        menu.addAction("Delete partial data…",lambda:review(owner,ids,recovery=True))
    if list_files(owner.db,related(owner.db,ids,True)):
        menu.addAction("Delete associated files…",lambda:review(owner,ids,associated=True))
        menu.addAction("Permanently delete…",lambda:review(owner,ids,associated=True,permanent=True))
    def hide_selected():
        d,box=frame(owner,"Remove from download history",f"Keep files on disk and hide {len(ids)} selected records. Use Undo history removal to restore them.",580,190)
        row=QHBoxLayout()
        row.addWidget(button("Cancel",d.reject))
        row.addStretch()
        row.addWidget(button("Remove records",d.accept,True))
        box.addLayout(row)
        if d.exec():
            run(owner,"Remove from history",lambda stop,p:hide(owner.queue,ids,stop))
    menu.addAction("Remove from history…",hide_selected)
