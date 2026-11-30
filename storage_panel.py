from collections import Counter
from pathlib import Path
import time
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView,QComboBox,QHBoxLayout,QHeaderView,QLineEdit,QProgressBar,QTreeWidgetItem,QVBoxLayout,QWidget
from file_dialogs import FileRow,open_bin,path_action,review,table
from inventory import scan
from obsidian import metric
from visuals import button,human,icon,label,surface

class StoragePanel(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.rows=[]
        self.running=False
        self.setAccessibleName("Storage Manager")
        box=QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(10)

        metrics=QHBoxLayout()
        self.counts={}
        for name,code in (("Accounted on disk",0xe950),("Recovery data",0xe823),("Installed engines",0xe713)):
            card,value=metric(name,code=code,icon=icon)
            metrics.addWidget(card)
            self.counts[name]=value
        box.addLayout(metrics)

        overview=QHBoxLayout()
        self.categories=table(["Storage category","On disk","Share"])
        self.categories.setColumnWidth(2,83)
        self.categories.setColumnWidth(1,88)
        self.categories.setMaximumHeight(160)
        overview.addWidget(self.categories,3)
        self.drives=table(["Drive","Free","Capacity"])
        self.drives.setColumnWidth(1,85)
        self.drives.setColumnWidth(2,85)
        self.drives.setMaximumHeight(160)
        overview.addWidget(self.drives,2)
        box.addLayout(overview)

        toolbar=QHBoxLayout()
        self.find=QLineEdit()
        self.find.setPlaceholderText("Filter by file, category or location")
        self.find.setClearButtonEnabled(True)
        toolbar.addWidget(self.find,2)
        self.filter=QComboBox()
        self.filter.addItems(["All storage","Cleanup candidates"])
        toolbar.addWidget(self.filter)
        self.refresh=button("Scan again",self.rescan,False,0xe72c)
        self.refresh.setToolTip("Read storage usage and filesystem capacity")
        toolbar.addWidget(self.refresh)
        toolbar.addWidget(button("Open Recycle Bin",open_bin))
        box.addLayout(toolbar)

        self.files=table(["Name","Category","Size","Last modified","Location"])
        self.files.setColumnWidth(1,175)
        self.files.setColumnWidth(2,84)
        self.files.setColumnWidth(3,115)
        self.files.setColumnWidth(4,220)
        self.files.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.files.setSortingEnabled(True)
        self.files.sortItems(2,Qt.DescendingOrder)
        self.files.itemDoubleClicked.connect(lambda item,_:path_action(owner,item.text(4),True))
        box.addWidget(self.files,1)

        footer=QHBoxLayout()
        self.status=label("Waiting to scan…","muted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status,1)
        self.cleanup=button("Review selected files",self.review,True)
        self.cleanup.setEnabled(False)
        footer.addWidget(self.cleanup)
        box.addLayout(footer)
        self.find.textChanged.connect(self.render)
        self.filter.currentTextChanged.connect(self.render)
        self.files.itemSelectionChanged.connect(self.selection)
        owner.later(0,self.rescan)

    def rescan(self):
        if self.running:return
        self.running=True
        self.refresh.setEnabled(False)
        self.status.setText("Scanning recorded files and application storage…")
        def done(report):
            from shiboken6 import isValid
            if report is None or not isValid(self) or not self.isVisible():return
            self.running=False
            self.refresh.setEnabled(True)
            self.rows,totals,drives=report
            for name,value in self.counts.items():
                value.setText(human(sum(totals.values()) if name=="Accounted on disk" else totals.get(name,0)))
            self.categories.clear()
            total_bytes=sum(totals.values())
            for key,size in sorted(totals.items(),key=lambda pair:pair[1],reverse=True):
                entry=QTreeWidgetItem([key,human(size)])
                self.categories.addTopLevelItem(entry)
                share=QProgressBar()
                share.setRange(0,1000)
                share.setValue(round(size*1000/total_bytes) if total_bytes else 0)
                share.setTextVisible(False)
                share.setAccessibleName(key+" share")
                share.setToolTip(f"{size/total_bytes:.1%} of measured usage" if total_bytes else "")
                self.categories.setItemWidget(entry,2,share)
            self.drives.clear()
            for drive,current in drives.items():
                free,total=(human(current.free),human(current.total)) if current else ("Offline","—")
                self.drives.addTopLevelItem(QTreeWidgetItem([drive,free,total]))
            self.render()
        def read(flag):
            from transfer import Stopped
            try:return scan(self.owner.db,flag)
            except Stopped:return None
        stop=self.owner.background(read,done)
        self.destroyed.connect(lambda *_:stop.set())

    def render(self,*_):
        self.files.clear()
        phrase=self.find.text().casefold()
        suggestions=self.filter.currentIndex()==1
        for row in self.rows:
            if suggestions and not row.candidate:continue
            if phrase and phrase not in (row.name+" "+row.category+" "+row.path).casefold():continue
            age=time.strftime("%Y-%m-%d",time.localtime(row.time)) if row.time else "—"
            item=FileRow([row.name,row.category,human(row.size),age,row.path])
            item.setData(2,Qt.UserRole+1,row.size)
            item.setData(3,Qt.UserRole+1,row.time)
            item.setData(0,Qt.UserRole,row.job)
            item.setToolTip(4,row.path)
            self.files.addTopLevelItem(item)
        self.status.setText(f"{self.files.topLevelItemCount():,} entries shown   ·   Review files before cleanup." if self.rows else "No application files found in this library.")
        self.selection()

    def selection(self):
        self.cleanup.setEnabled(any(item.data(0,Qt.UserRole) for item in self.files.selectedItems()))

    def review(self):
        ids={item.data(0,Qt.UserRole) for item in self.files.selectedItems() if item.data(0,Qt.UserRole)}
        if ids:review(self.owner,ids,associated=True,recovery=self.filter.currentIndex()==1)
