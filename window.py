import csv
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlsplit
from PySide6.QtCore import Qt,QTimer,Signal,QObject,QSize
from PySide6.QtGui import QAction,QIcon,QKeySequence,QShortcut,QColor
from PySide6.QtWidgets import *
from engines import ROOT,PINS,locate,install,latest,active_version
from storage import protect,category
from queue_service import ACTIVE,READY,HALTED
from archives import volume
from intake import review,links,conversion,choice,spin,dialog,actions
from visuals import logo,icon,button,label,surface,theme,human,Graph
from browser import register
from transfer_rows import TransferRows
from obsidian import AMETHYST,EASE,Hero,SUCCESS,WARN,metric,motion,fonts
from file_dialogs import manage_menu,review as review_files
from motions import Menu,Toggle
from PySide6.QtCore import QPropertyAnimation

NAV=[
("LIBRARY",[("Dashboard",0xe80f),("All downloads",0xe896),("Active",0xe945),("Queued",0xe823),("Paused",0xe769),("Completed",0xe930),("Failed",0xe783)]),
("TOOLS",[("Media downloader",0xe8b2),("Torrent manager",0xe968),("Link grabber",0xe71b),("Archive manager",0xe838),("Media converter",0xe8ab),("Scheduler",0xe787)]),
("WORKSPACE",[("Statistics",0xe9ec),("Storage manager",0xe8b7),("Engine manager",0xe950),("Browser integration",0xe774),("Settings",0xe713),("Diagnostics",0xe9d9),("About",0xe946)])]
DESC={"Dashboard":"A live view of your transfers and queue.","All downloads":"Your download and processing history.","Link grabber":"Review links from text, files, the clipboard and your browser.","Engine manager":"Verified tools installed for your Windows account.","Archive manager":"Inspect multipart packages and extract local archives.","Scheduler":"Review delayed transfers and completion dependencies.","Media converter":"Convert local media with FFmpeg.","Media downloader":"Inspect available formats and queue authorized media.","Torrent manager":"Manage BitTorrent transfers and file selections.","Browser integration":"Send selected links from your browser to Link grabber.","Statistics":"Measured traffic for direct HTTP downloads.","Storage manager":"Account for downloads, unfinished data and application storage.","Diagnostics":"Local engine and library information.","Settings":"Configure transfers, appearance and background behavior.","About":"JS Downloader for Windows."}
class Bridge(QObject):
    result=Signal(object,object,object)
class Window(QMainWindow):
    later=staticmethod(QTimer.singleShot)
    def __init__(self,db,queue):
        super().__init__()
        self.db,self.queue=db,queue
        fonts()
        self.setWindowTitle("JS Downloader")
        self.setWindowIcon(QIcon(logo()))
        self.resize(1250,850)
        self.setMinimumSize(760,540)
        self.setAcceptDrops(True)
        self.page=""
        self.nav={}
        self.nav_groups={}
        self.manual_rail=db.setting("compact_sidebar",False)
        self.rail_compact=None
        self.capacity=None
        self.capacity_at=0
        self.coverage_cache={}
        self.coverage_pending=False
        self.coverage_time=0
        self.retiring=set()
        self.startup_played=False
        self.workers={}
        self.bridge=Bridge()
        self.bridge.result.connect(self.deliver)
        self.going=False
        self.power_plan=None
        self.power_dialog=None
        self.last={}
        self.speeds={}
        self.peak=0
        self.last_time=time.monotonic()
        self.samples=[]
        self.traffic_last=None
        self.sample_time=self.last_time
        self.traffic_begin=None
        self.rates={}
        self.job_peaks={}
        self.clip=""
        self.browser_pending=[]
        self.graph=None
        self.tree=None
        self.metrics=[]
        self.last_groups=None
        QApplication.instance().setStyleSheet(theme(db.setting("accent",AMETHYST)))
        base=QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        root=QHBoxLayout(base)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)
        rail=QWidget()
        self.rail=rail
        self.rail_headings=[]
        rail.setObjectName("rail")
        rail.setFixedWidth(216)
        r=QVBoxLayout(rail)
        r.setContentsMargins(13,17,12,10)
        r.setSpacing(10)
        brand=QHBoxLayout()
        self.brand_mark=QLabel()
        self.brand_mark.setPixmap(logo(40))
        self.brand_mark.setToolTip("JS Downloader · Obsidian Edition")
        brand.addWidget(self.brand_mark)
        words=QVBoxLayout()
        words.setSpacing(1)
        self.wordmark=label("JS Downloader","brand")
        self.edition=label("OBSIDIAN EDITION","edition")
        words.addWidget(self.wordmark)
        words.addWidget(self.edition)
        brand.addLayout(words)
        brand.addStretch()
        r.addLayout(brand)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner=QWidget()
        navbox=QVBoxLayout(inner)
        navbox.setContentsMargins(0,5,0,0)
        navbox.setSpacing(1)
        for group,pages in NAV:
            navbox.addSpacing(9)
            heading=button(group.title()+"   −",lambda checked=False,g=group:self.toggle_group(g))
            heading.setObjectName("group")
            heading.setAccessibleName(group.title()+" navigation section")
            self.rail_headings.append(heading)
            navbox.addWidget(heading)
            self.nav_groups[group]=(heading,[name for name,_ in pages])
            for name,glyph in pages:
                item=button(name,lambda checked=False,n=name:self.show_page(n),code=glyph)
                item.setObjectName("nav")
                item.setCheckable(True)
                item.setToolTip(name)
                item.setAccessibleName(name)
                navbox.addWidget(item)
                self.nav[name]=item
        self.collapsed=set(self.db.setting("nav_collapsed",[]))
        navbox.addStretch()
        scroll.setWidget(inner)
        r.addWidget(scroll)
        foot=surface()
        foot.setObjectName("statusPanel")
        footer=QHBoxLayout(foot)
        footer.setContentsMargins(7,4,4,0)
        self.rail_profile=label("","fine")
        footer.addWidget(self.rail_profile,1)
        self.rail_switch=button("",self.toggle_rail,code=0xe700)
        self.rail_switch.setObjectName("ghost")
        self.rail_switch.setAccessibleName("Toggle compact navigation")
        self.rail_switch.setToolTip("Toggle compact navigation")
        self.rail_switch.setFixedWidth(33)
        footer.addWidget(self.rail_switch)
        r.addWidget(foot)
        root.addWidget(rail)
        main=QWidget()
        self.outer=QVBoxLayout(main)
        self.outer.setContentsMargins(23,13,23,10)
        self.outer.setSpacing(11)
        commands=QFrame()
        commands.setObjectName("command")
        inputrow=QHBoxLayout(commands)
        inputrow.setContentsMargins(0,0,0,9)
        inputrow.setSpacing(8)
        self.link=QLineEdit()
        self.link.setObjectName("linkInput")
        self.link.setAccessibleName("Download URL")
        self.link.setPlaceholderText("Paste a URL, magnet link, or batch of links")
        self.link.setMinimumHeight(37)
        self.link.addAction(icon(0xe71b),QLineEdit.LeadingPosition)
        self.link.returnPressed.connect(self.from_bar)
        inputrow.addWidget(self.link,1)
        new_transfer=button("Add download",self.from_bar,True,0xe710)
        new_transfer.setMinimumHeight(37)
        inputrow.addWidget(new_transfer)
        finder=button("Search  Ctrl+K",self.global_search,code=0xe721)
        finder.setMinimumHeight(37)
        finder.setObjectName("ghost")
        finder.setToolTip("Find a page, setting or transfer")
        inputrow.addWidget(finder)
        self.outer.addWidget(commands)
        self.body=QWidget()
        self.outer.addWidget(self.body,1)
        root.addWidget(main,1)
        self.shortcuts={}
        self.shortcut_defaults={"New download":"Ctrl+N","Search":"Ctrl+F","Pause all":"Ctrl+Shift+P","Resume all":"Ctrl+Shift+R"}
        saved=self.db.setting("shortcuts",{})
        for title,fn in [("New download",self.link.setFocus),("Search",self.find),("Pause all",lambda:self.batch("pause",True)),("Resume all",lambda:self.batch("resume",True))]:
            sc=QShortcut(QKeySequence(saved.get(title,self.shortcut_defaults[title])),self)
            sc.activated.connect(fn)
            self.shortcuts[title]=sc
        self.global_shortcut=QShortcut(QKeySequence("Ctrl+K"),self)
        self.global_shortcut.activated.connect(self.global_search)
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        menu=QMenu(self)
        menu.addAction("Open JS Downloader",self.restore)
        menu.addAction("Pause all",lambda:self.batch("pause",True))
        menu.addAction("Resume all",lambda:self.batch("resume",True))
        menu.addAction("Cancel scheduled power action",self.cancel_power)
        menu.addAction("Exit application",self.exit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason:self.restore() if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick) else None)
        if QSystemTrayIcon.isSystemTrayAvailable(): self.tray.show()
        self.show_page("Dashboard")
        self.resize_navigation()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        QApplication.clipboard().dataChanged.connect(self.clipboard_update)

    def showEvent(self,event):
        super().showEvent(event)
        if self.startup_played or not hasattr(self,"brand_mark"):return
        self.startup_played=True
        duration=motion(self.brand_mark,"startup")
        if not duration:return
        effect=QGraphicsOpacityEffect(self.brand_mark)
        self.brand_mark.setGraphicsEffect(effect)
        anim=QPropertyAnimation(effect,b"opacity",self.brand_mark)
        anim.setDuration(duration)
        anim.setStartValue(.48)
        anim.setEndValue(1.0)
        anim.setEasingCurve(EASE)
        anim.finished.connect(lambda:self.brand_mark.setGraphicsEffect(None))
        anim.start()

    def animate_history_removal(self,ids,callback):
        view=self.tree
        duration=motion(self,"completion")
        if not view or not duration:
            callback()
            return
        members={view.topLevelItem(i).data(0,Qt.UserRole) for i in range(view.topLevelItemCount())} & set(ids)
        if not members:
            callback()
            return
        self.retiring.update(members)
        from PySide6.QtCore import QVariantAnimation
        anim=QVariantAnimation(self)
        anim.setDuration(min(220,duration))
        anim.setStartValue(1.)
        anim.setEndValue(0.)
        anim.setEasingCurve(EASE)
        def paint(value):
            if self.tree is not view:return
            for i in range(view.topLevelItemCount()):
                row=view.topLevelItem(i)
                if row.data(0,Qt.UserRole) not in members:continue
                for column in range(view.columnCount()):
                    data=row.data(column,Qt.UserRole+1)
                    if data:
                        data["opacity"]=value
                        row.setData(column,Qt.UserRole+1,data)
        def finish():
            self.retiring.difference_update(members)
            anim.deleteLater()
            if not self.going:callback()
        anim.valueChanged.connect(paint)
        anim.finished.connect(finish)
        anim.start()

    def play_feedback(self,event):
        if not self.db.setting("sound_feedback",False) or getattr(self.queue,"gaming_active",False):return
        from obsidian import ASSETS
        import winsound
        file=ASSETS/"sounds"/(event+".wav")
        if file.is_file():
            try:winsound.PlaySound(str(file),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
            except RuntimeError:pass

    def destination(self):
        return self.db.setting("destination",str(Path.home()/"Downloads"/"JS Downloader"))
    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
    def error(self,text):
        QMessageBox.warning(self,"JS Downloader",text)
    def background(self,fn,callback):
        stop=threading.Event()
        def work():
            try: result=fn(stop)
            except Exception as exc:
                from transfer import Issue
                result=exc if isinstance(exc,(Issue,ValueError)) else RuntimeError("Operation failed ("+type(exc).__name__+").")
            self.bridge.result.emit(stop,callback,result)
        t=threading.Thread(target=work,daemon=True)
        self.workers[stop]=t
        t.start()
        return stop
    def deliver(self,stop,callback,result):
        self.workers.pop(stop,None)
        if self.going: return
        if isinstance(result,BaseException): self.error(str(result))
        else: callback(result)
    def show_page(self,name):
        if self.page=="Link grabber":
            self.db.save("grabber_draft",protect(self.grab.toPlainText()[:2*1024**2]))
        self.page=name
        self.update_navigation()
        old=self.body
        self.body=QWidget()
        self.outer.replaceWidget(old,self.body)
        old.hide()
        old.deleteLater()
        self.layout_=QVBoxLayout(self.body)
        self.layout_.setContentsMargins(0,0,0,0)
        self.layout_.setSpacing(10)
        self.tree=self.graph=self.search=self.groups=None
        self.metrics=[]
        self.last_groups=None
        self.dashboard_count=None
        self.recovery_label=None
        self.capacity_label=None
        heading=Hero(name,DESC.get(name,"Transfers filtered by current status."),name=="Dashboard")
        self.layout_.addWidget(heading)
        if name in ("Dashboard","Statistics"):
            tiles=QHBoxLayout()
            tiles.setSpacing(9)
            for title,glyph in [("Receive",0xe896),("Engine upload",0xe898),("Active transfers",0xe945),("Completed",0xe930)]:
                panel,value=metric(title,code=glyph,icon=icon)
                self.metrics.append(value)
                tiles.addWidget(panel,1)
            self.layout_.addLayout(tiles)
            overview=QHBoxLayout()
            overview.setSpacing(9)
            chart=surface()
            g=QVBoxLayout(chart)
            g.setContentsMargins(14,9,14,6)
            g.setSpacing(4)
            head=QHBoxLayout()
            head.addWidget(label("Transfer activity","section"))
            head.addStretch()
            head.addWidget(label("HTTP · last 60 s","fine"))
            g.addLayout(head)
            self.graph=Graph()
            self.graph.setMinimumHeight(69)
            self.graph.setMaximumHeight(114)
            g.addWidget(self.graph)
            overview.addWidget(chart,3)
            if name=="Dashboard":
                insight=surface()
                side=QVBoxLayout(insight)
                side.setContentsMargins(13,9,13,8)
                side.setSpacing(4)
                side.addWidget(label("Storage & recovery","section"))
                self.capacity_label=label("Measuring destination…","gold")
                side.addWidget(self.capacity_label)
                self.recovery_label=label("","fine")
                side.addWidget(self.recovery_label)
                self.dashboard_count=label("","fine")
                side.addWidget(self.dashboard_count)
                side.addStretch()
                overview.addWidget(insight,2)
            self.layout_.addLayout(overview)
        if name in ("Dashboard","All downloads","Active","Queued","Paused","Completed","Failed","Media downloader","Media converter","Torrent manager","Scheduler"):
            self.library()
        elif name=="Statistics": self.statistics()
        elif name=="Archive manager": self.archive_page()
        elif name=="Link grabber": self.grabber()
        elif name=="Settings": self.settings_page()
        elif name=="Storage manager":
            from storage_panel import StoragePanel
            self.layout_.addWidget(StoragePanel(self),1)
        elif name in ("Engine manager","Diagnostics","Browser integration","About"): self.system_page(name)
        self.refresh()

        animated=self.body if self.db.setting("motion_quality","Balanced")=="Full" else heading
        duration=motion(animated,"page")
        if duration:
            effect=QGraphicsOpacityEffect(animated)
            animated.setGraphicsEffect(effect)
            animation=QPropertyAnimation(effect,b"opacity",animated)
            animation.setEasingCurve(EASE)
            animation.setStartValue(.77)
            animation.setEndValue(1.0)
            animation.setDuration(duration)
            animation.finished.connect(lambda widget=animated:widget.setGraphicsEffect(None))
            animation.start()

    def update_navigation(self):
        if not self.nav_groups:return
        advanced=self.db.setting("advanced",False)
        for group,(heading,names) in self.nav_groups.items():
            hiding=group in self.collapsed and not self.rail_compact
            heading.setText(group.title()+"   "+("+" if hiding else "−"))
            for name in names:
                widget=self.nav[name]
                widget.setChecked(name==self.page)
                relevant=advanced or name not in ("Active","Queued","Paused","Completed","Failed","Diagnostics")
                widget.setVisible(name==self.page or relevant and not hiding)

    def toggle_group(self,group):
        if group in self.collapsed:self.collapsed.remove(group)
        else:self.collapsed.add(group)
        self.db.save("nav_collapsed",sorted(self.collapsed))
        self.update_navigation()

    def toggle_rail(self):
        self.manual_rail=not self.manual_rail
        self.db.save("compact_sidebar",self.manual_rail)
        self.resize_navigation(True)

    def resize_navigation(self,animate=False):
        compact=self.manual_rail or self.width()<990
        if compact==self.rail_compact:return
        self.rail_compact=compact
        target=65 if compact else 216
        duration=motion(self.rail,"rail") if animate else 0
        current=self.rail.width()
        if getattr(self,"rail_motion",None):
            self.rail_motion.stop()
        if duration:
            from PySide6.QtCore import QVariantAnimation
            self.rail_motion=QVariantAnimation(self)
            self.rail_motion.setDuration(duration)
            self.rail_motion.setEasingCurve(EASE)
            self.rail_motion.setStartValue(current)
            self.rail_motion.setEndValue(target)
            self.rail_motion.valueChanged.connect(self.rail.setFixedWidth)
            self.rail_motion.start()
        else:self.rail.setFixedWidth(target)
        self.wordmark.setVisible(not compact)
        self.edition.setVisible(not compact)
        self.rail_profile.setVisible(not compact)
        for heading in self.rail_headings:heading.setVisible(not compact)
        for name,widget in self.nav.items():widget.setText("" if compact else name)
        self.update_navigation()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"rail_switch"):self.resize_navigation()

    def global_search(self):
        from file_dialogs import frame
        d,box=frame(self,"Search JS Downloader","Find a page, setting or saved transfer.",560,420)
        field=QLineEdit()
        field.setPlaceholderText("Type a filename or page name")
        field.setAccessibleName("Search pages and transfers")
        box.addWidget(field)
        popup=QListWidget()
        box.addWidget(popup,1)
        def update_search():
            query=field.text().strip().casefold()
            popup.clear()
            for page in self.nav:
                if not query or query in page.casefold() or page=="Settings" and query in ("preferences","options","appearance"):
                    item=QListWidgetItem(page)
                    item.setData(Qt.UserRole,("page",page))
                    popup.addItem(item)
            if query:
                for job in self.db.jobs():
                    if query not in job["name"].casefold():continue
                    item=QListWidgetItem(job["name"]+"    ·    "+job["state"])
                    item.setData(Qt.UserRole,("job",job["id"]))
                    popup.addItem(item)
                    if popup.count()>=75:break
            if popup.count():popup.setCurrentRow(0)
        def open_selection():
            item=popup.currentItem()
            if item:
                kind,value=item.data(Qt.UserRole)
                d.accept()
                if kind=="page":self.show_page(value)
                else:self.detail(value)
        field.textChanged.connect(update_search)
        field.returnPressed.connect(open_selection)
        popup.itemActivated.connect(lambda _:open_selection())
        update_search()
        field.setFocus()
        d.exec()
    def from_bar(self):
        src=self.link.text().strip()
        if not src:
            self.link.setFocus()
            return
        inputs=links(src) or [src]
        review(self,inputs)
        self.link.clear()
    def find(self):
        if self.search is None: self.show_page("All downloads")
        self.search.setFocus()
    def library(self):
        row=QHBoxLayout()
        if self.page=="Dashboard": row.addWidget(label("Transfers","section"))
        self.order=None
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search transfers")
        self.search.setMaximumWidth(245)
        self.search.textChanged.connect(self.refresh)
        row.addWidget(self.search)
        self.status_filter=choice(["All states","Active","Queued","Paused","Completed","Failed"])
        self.status_filter.currentTextChanged.connect(self.refresh)
        if self.page in ("Dashboard","All downloads"):
            row.addWidget(self.status_filter)
            if self.page=="All downloads":
                self.order=choice(["Queue order","Newest","Name","Largest"])
                self.order.currentTextChanged.connect(self.refresh)
                row.addWidget(self.order)
        row.addStretch()
        if self.page=="Media converter": row.addWidget(button("Convert files",lambda:conversion(self),True))
        elif self.page=="Torrent manager":
            row.addWidget(button("Open torrent",self.open_torrent))
            row.addWidget(button("Create torrent",self.create_torrent))
        elif self.page=="Scheduler": row.addWidget(button("Schedule link",self.link.setFocus))
        elif self.page=="Media downloader": row.addWidget(button("Paste media link",lambda:self.paste_review()))
        else:
            row.addWidget(button("Pause",lambda:self.batch("pause"),code=0xe769))
            row.addWidget(button("Resume",lambda:self.batch("resume"),code=0xe768))
            if self.page!="Dashboard":
                files=button("Files",self.selection_files,code=0xe8b7)
                row.addWidget(files)
                undo_button=button("",self.undo_history,code=0xe7a7)
                undo_button.setAccessibleName("Undo history removal")
                undo_button.setToolTip("Restore the last hidden transfer records")
                undo_button.setFixedWidth(34)
                row.addWidget(undo_button)
        self.layout_.addLayout(row)
        self.tree=QTreeWidget()
        self.tree.setHeaderLabels(["Transfer","Status","Progress","Size / Rate"])
        self.tree.header().setStretchLastSection(False)
        self.tree.setRootIsDecorated(False)
        self.tree.setItemDelegate(TransferRows(self.tree))
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setAlternatingRowColors(False)
        self.tree.header().setSectionResizeMode(0,QHeaderView.Stretch)
        self.tree.setColumnWidth(1,130)
        self.tree.setColumnWidth(2,139)
        self.tree.setColumnWidth(3,106)
        self.context_shortcut=QShortcut(QKeySequence("Shift+F10"),self.tree)
        self.context_shortcut.setContext(Qt.WidgetShortcut)
        self.context_shortcut.activated.connect(lambda:self.context(self.tree.visualItemRect(self.tree.currentItem()).center()) if self.tree.currentItem() else None)
        self.tree.itemDoubleClicked.connect(lambda item,col:self.detail(item.data(0,Qt.UserRole)))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.transfer_stack=QStackedWidget()
        self.transfer_stack.addWidget(self.tree)
        shell=surface()
        empty_box=QVBoxLayout(shell)
        empty_box.setContentsMargins(24,16,24,16)
        empty_box.setSpacing(7)
        empty_box.addStretch()
        empty_icon=QLabel()
        empty_icon.setPixmap(icon(0xe8b7,"#b49a63",30).pixmap(30,30))
        empty_icon.setAlignment(Qt.AlignCenter)
        empty_box.addWidget(empty_icon)
        self.empty_title=label("","section")
        self.empty_title.setAlignment(Qt.AlignCenter)
        empty_box.addWidget(self.empty_title)
        self.empty=label("","muted")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignCenter)
        empty_box.addWidget(self.empty)
        empty_box.addStretch()
        self.transfer_stack.addWidget(shell)
        self.layout_.addWidget(self.transfer_stack,1)
    def undo_history(self):
        from file_management import undo
        restored=undo(self.db)
        self.refresh()
        self.statusBar().showMessage(f"{restored} records restored." if restored else "No history removal to undo.",4000)
    def selection_files(self):
        ids=[item.data(0,Qt.UserRole) for item in self.tree.selectedItems()]
        if ids:
            current=self.tree.currentItem() or self.tree.selectedItems()[0]
            self.job_menu(ids,current.data(0,Qt.UserRole),self.tree.mapToGlobal(self.tree.rect().topRight()))
        else:
            self.statusBar().showMessage("Select one or more transfers to manage their files.",4000)

    def matches(self,j):
        p=self.page
        filt=self.status_filter.currentText() if p in ("All downloads","Dashboard") else p
        state=j["state"]
        if filt=="Active" and state not in ACTIVE: return False
        if filt=="Queued" and state not in READY: return False
        if filt=="Paused" and state not in ("Paused","Pausing","Storage paused"): return False
        if filt=="Completed" and state!="Completed": return False
        if filt=="Failed" and state not in HALTED-{"Paused"}: return False
        if p in ("Media downloader","Media converter","Torrent manager") and j["kind"]!={"Media downloader":"Media","Media converter":"Conversion","Torrent manager":"Torrent"}[p]: return False
        opts=json.loads(j["opts"])
        if p=="Scheduler" and not any(opts.get(k) for k in ("after","depends","network","days","free_gib")): return False
        return not self.search.text() or self.search.text().casefold() in (j["name"]+" "+state+" "+j["kind"]).casefold()
    def context(self,pos):
        item=self.tree.itemAt(pos)
        if not item:return
        if not item.isSelected():
            self.tree.clearSelection()
            self.tree.setCurrentItem(item)
        ids=[x.data(0,Qt.UserRole) for x in self.tree.selectedItems()]
        self.job_menu(ids,item.data(0,Qt.UserRole),self.tree.viewport().mapToGlobal(pos))

    def job_menu(self,ids,id,position):
        m=Menu(self)
        j=self.db.get(id)
        manage_menu(self,m,ids,j)
        m.addSeparator()
        if j["state"]=="Completed" and j["final"]:
            from file_tools import defender,signature
            path=Path(j["final"])
            def inspection(fn,title):
                self.background(lambda stop:fn(path,stop),lambda result:QMessageBox.information(self,title,result))
            m.addAction("Scan with Defender",lambda:inspection(defender,"Microsoft Defender"))
            if path.is_file():
                m.addAction("Inspect digital signature",lambda:inspection(signature,"Windows signature"))
                if not self.db.rows("select 1 from file_manifest where job=? and role='Output'",(id,)):
                    from file_tools import move_completed
                    def legacy_move():
                        folder=QFileDialog.getExistingDirectory(self,"Move verified legacy output to")
                        if folder:
                            self.background(lambda stop:move_completed(self.db,id,folder,stop),lambda path:self.statusBar().showMessage("Moved to "+path,5000))
                    m.addAction("Move verified legacy output",legacy_move)
        if j["kind"]=="HTTP" and j["state"]=="Paused":
            def relocate():
                from relocate import move_paused
                dest=QFileDialog.getExistingDirectory(self,"Move verified partial to")
                if dest:self.background(lambda stop:move_paused(self.queue,id,dest,stop),lambda _:self.refresh())
            m.addAction("Move paused download",relocate)
        states={self.db.get(item)["state"] for item in ids}
        if states & (ACTIVE|READY):
            m.addAction("Pause selected",lambda:self.apply_jobs(ids,"pause"))
        if states & (HALTED|{"Waiting for connection"}):
            m.addAction("Resume or retry selected",lambda:self.apply_jobs(ids,"resume"))
        if j["state"] in READY:
            m.addAction("Move to front",lambda:self.db.update(id,priority=int(time.time())))
        if self.db.setting("advanced",False):
            m.addAction("Power action after selected transfers",self.configure_power)
        if j["kind"]=="HTTP" and j["state"] in HALTED:
            m.addAction("Replace link",lambda:self.replace_link(id))
        if j["kind"]=="HTTP":
            def resolve():
                review(self,[protect(j["secret"],True)])
            m.addAction("Resolve source",resolve)
        if j["state"]=="Waiting for connection":
            m.addAction("Retry now",lambda:self.queue.resume(id))
        if self.db.get(id)["kind"]=="HTTP" and self.db.get(id)["state"] in HALTED:
            m.addAction("Start a separate copy",lambda:self.restart_copy(id))
            m.addAction("Set HTTP credentials",lambda:self.credentials(id))
            m.addAction("Configure mirrors",lambda:self.mirrors(id))
        m.exec(position)
    def credentials(self,id):
        j=self.db.get(id)
        src=urlsplit(protect(j["secret"],True))
        if src.scheme!="https": return self.error("Credentialed downloads require HTTPS.")
        user,ok=QInputDialog.getText(self,"HTTP authentication","Username for "+src.hostname)
        if not ok: return
        pwd,ok=QInputDialog.getText(self,"HTTP authentication","Password",QLineEdit.Password)
        if not ok: return
        opts=json.loads(j["opts"])
        opts.update(login=protect(user+":"+pwd),login_host=src.netloc)
        self.db.update(id,opts=json.dumps(opts))
        self.queue.resume(id)
    def mirrors(self,id):
        from storage import check_url
        j=self.db.get(id)
        opts=json.loads(j["opts"])
        if not opts.get("checksum"):
            return self.error("Provide a publisher checksum when creating a transfer to enable cross-source resume.")
        data,ok=QInputDialog.getMultiLineText(self,"Alternate mirrors","Direct URLs, one per line (tried on network retries)")
        if ok:
            try: urls=[check_url(s.strip()) for s in data.splitlines() if s.strip()]
            except ValueError as exc: return self.error(str(exc))
            opts["mirrors"]=protect(json.dumps(urls))
            self.db.update(id,opts=json.dumps(opts))
    def configure_power(self):
        from power_actions import ACTIONS
        if self.power_plan:
            self.cancel_power()
            return
        selected={item.data(0,Qt.UserRole) for item in self.tree.selectedItems()} if self.tree else set()
        if not selected:return self.error("Select the transfers that must complete first.")
        action,ok=QInputDialog.getItem(self,"After selected transfers","Action for this session",ACTIONS,0,False)
        if not ok:return
        prompt=f"{action} this PC only after all {len(selected)} selected transfers finish and the app is idle? A 60-second countdown will let you cancel."
        if QMessageBox.question(self,"Arm power action",prompt)!=QMessageBox.Yes:return
        self.power_plan=(action,selected,None)
        self.statusBar().showMessage(f"{action} armed. Use the tray menu to cancel.")

    def cancel_power(self):
        self.power_plan=None
        if self.power_dialog is not None:
            self.power_dialog.hide()
            self.power_dialog.deleteLater()
            self.power_dialog=None
        self.statusBar().clearMessage()

    def check_power(self,jobs):
        if not self.power_plan:return
        from power_actions import eligible,invoke_power
        action,selected,until=self.power_plan
        with self.queue.lock:
            busy=bool(self.workers or self.queue.maintenance or any(thread.is_alive() for _,thread in self.queue.running.values()))
            busy=busy or any(j["state"] in ACTIVE|READY|{"Moving","Relocating","Pausing"} for j in jobs)
            if not eligible(selected,jobs,busy):
                if until is not None:self.cancel_power()
                return
            if until is None:
                self.restore()
                dlg=QDialog(self)
                dlg.setWindowTitle("JS Downloader power action")
                dlg.setWindowFlag(Qt.WindowStaysOnTopHint)
                box=QVBoxLayout(dlg)
                self.power_text=label("","section")
                box.addWidget(self.power_text)
                box.addWidget(button("Cancel power action",self.cancel_power,True))
                dlg.rejected.connect(self.cancel_power)
                self.power_dialog=dlg
                until=time.monotonic()+60
                self.power_plan=(action,selected,until)
                dlg.show()
            left=max(0,int(until-time.monotonic()+.999))
            self.power_text.setText(f"{action} in {left} seconds")
            if left:return
            self.cancel_power()
            self.queue.maintenance=True
        def run(stop):
            try:invoke_power(action)
            finally:
                with self.queue.lock:self.queue.maintenance=False
        self.background(run,lambda _:None)

    def restart_copy(self,id):
        if QMessageBox.question(self,"Restart transfer","Download the full file into a separate job and keep the existing partial?")!=QMessageBox.Yes: return
        j=self.db.get(id)
        opts=json.loads(j["opts"])
        for key in ("import_part","import_size","group","after","depends"): opts.pop(key,None)
        opts["restart"]=time.time_ns()
        self.db.add(protect(j["secret"],True),"HTTP",j["dest"],j["name"],opts)
    def replace_link(self,id):
        src,ok=QInputDialog.getText(self,"Replace link","New authorized URL",QLineEdit.PasswordEchoOnEdit)
        if ok:
            try: self.queue.replace(id,src.strip())
            except ValueError as exc: self.error(str(exc))
    def batch(self,method,all=False):
        ids=[j["id"] for j in self.db.jobs()] if all else [x.data(0,Qt.UserRole) for x in self.tree.selectedItems()] if self.tree else []
        if not ids and not all:
            self.statusBar().showMessage("Select a transfer first.",2500)
        self.apply_jobs(ids,method)
    def apply_jobs(self,ids,method):
        for id in ids:
            try:getattr(self.queue,method)(id)
            except ValueError as exc:self.error(str(exc))
        self.refresh()
    def detail(self,id):
        j=self.db.get(id)
        d,box,f=dialog(self,"Transfer details")
        opts=json.loads(j["opts"])
        for key,val in [("Name",j["name"]),("Engine",j["kind"]),("Status",j["state"]),("Destination",j["final"] or j["dest"]),("Progress",human(j["done"])+" / "+human(j["total"])),("Resume",("Validated byte ranges" if j["ranged"] else "Unavailable or unconfirmed") if j["kind"]=="HTTP" else "Engine managed"),("Retry count",j["tries"]),("Preserved on resume",human(j["recovered"])),("SHA-256",j["sha"] or "Pending"),("Starts",time.ctime(opts["after"]) if opts.get("after") else "When ready"),("Note",j["message"])]:
            w=label(str(val))
            w.setWordWrap(True)
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
            f.addRow(key,w)
        if j["kind"] in ("HTTP","Media","Torrent","FTP"):
            source=QLineEdit(protect(j["secret"],True))
            source.setEchoMode(QLineEdit.Password)
            source.setReadOnly(True)
            f.addRow("Source",source)
            f.addRow(button("Reveal source",lambda:source.setEchoMode(QLineEdit.Normal)))
        if stats:=self.queue.live(id):
            for name,key in (("Connections","connections"),("Seeders","numSeeders"),("Pieces","numPieces"),("Discovery policy","privacy")):
                if key in stats:f.addRow(name,label(str(stats[key])))
            if j["kind"]=="Torrent":
                tracker_groups=stats.get("bittorrent",{}).get("announceList",[])
                tracker_hosts=sorted({p.hostname for group in tracker_groups for url in group if (p:=urlsplit(url)).hostname})
                if tracker_hosts:
                    trackers=label(", ".join(tracker_hosts))
                    trackers.setWordWrap(True)
                    f.addRow("Configured trackers",trackers)
                if stats.get("peers"):
                    peer_text=QPlainTextEdit("\n".join(f"{peer.get('ip','?')}:{peer.get('port','?')}  ↓ {human(int(peer.get('downloadSpeed',0)))}/s  ↑ {human(int(peer.get('uploadSpeed',0)))}/s" for peer in stats["peers"]))
                    peer_text.setReadOnly(True)
                    peer_text.setMaximumHeight(116)
                    f.addRow("Current peers (snapshot)",peer_text)
            for name,key in (("Receive rate","downloadSpeed"),("Upload rate","uploadSpeed")):
                if key in stats:f.addRow(name,label(human(int(stats[key]))+"/s"))
        if j["kind"]=="HTTP":
            rate=self.rates.get(id,0)
            remaining=max(0,j["total"]-j["done"]) if j["total"]>=0 else -1
            f.addRow("Remaining",label(human(remaining)))
            f.addRow("Receive rate",label(human(rate)+"/s"))
            f.addRow("Session peak",label(human(self.job_peaks.get(id,0))+"/s"))
            f.addRow("ETA",label(f"{remaining/rate:.0f} s" if rate>0 and remaining>=0 else "Unavailable"))
            if j["total"]>0:
                from range_map import coverage,RangeMap
                def ranges():
                    def loaded(parts):
                        if d.isVisible() and parts:f.addRow("Durable ranges",RangeMap(parts,d))
                    self.background(lambda stop:coverage(self.db,id,j["total"],stop),loaded)
                f.addRow(button("Show byte coverage",ranges))
            count=self.db.rows("select count(*) n from blocks where job=?",(id,))[0]["n"]
            f.addRow("Verified write checkpoints",label(str(count)))
        events=self.db.rows("select * from events where job=? order by at desc limit 30",(id,))
        log=QPlainTextEdit("\n".join(time.strftime("%H:%M:%S",time.localtime(e["at"]))+"  "+e["state"]+" "+e["message"] for e in events))
        log.setReadOnly(True)
        f.addRow("Activity",log)
        box.addWidget(button("Close",d.accept))
        d.exec()
    def refresh(self,*args):
        jobs=self.db.jobs()
        now=time.monotonic()
        elapsed=now-self.last_time
        if elapsed>=.9:
            bytes_by_job={r["job"]:r["n"] for r in self.db.rows("select job,sum(bytes) n from traffic group by job")}
            previous=self.traffic_last or {}
            self.rates={id:max(0,n-previous.get(id,n if self.traffic_last is None else 0))/elapsed for id,n in bytes_by_job.items()}
            for id,rate_ in self.rates.items(): self.job_peaks[id]=max(self.job_peaks.get(id,0),rate_)
            speed=sum(self.rates.values())
            self.traffic_last=bytes_by_job
            if self.traffic_begin is None: self.traffic_begin=sum(bytes_by_job.values())
            self.samples=(self.samples+[speed])[-60:]
            self.peak=max(self.peak,speed)
            if self.db.setting("notify",True) and self.tray.isVisible():
                changed=[j for j in jobs if j["id"] in self.last and self.last[j["id"]][1]!=j["state"] and j["state"] in ("Completed","Failed","Integrity failed","Link unavailable","Storage paused","Needs attention")]
                if changed:
                    self.tray.showMessage("JS Downloader",changed[0]["name"]+" · "+changed[0]["state"] if len(changed)==1 else f"{len(changed)} transfers updated")
                    self.play_feedback("complete" if any(j["state"]=="Completed" for j in changed) else "attention")
            self.last={j["id"]:(j["done"],j["state"]) for j in jobs}
            self.last_time=now
        active=sum(j["state"] in ACTIVE for j in jobs)
        rate=human(self.samples[-1] if self.samples else 0)+"/s"
        gaming=" · Gaming cap" if getattr(self.queue,"gaming_active",False) else ""
        self.tray.setToolTip(f"JS Downloader · {active} active · {rate} HTTP"+gaming)
        engine_reports=[self.queue.live(j["id"]) for j in jobs if j["state"] in ACTIVE]
        upwards=[int(m["uploadSpeed"]) for m in engine_reports if "uploadSpeed" in m]
        downwards=sum(int(m.get("downloadSpeed",0)) for m in engine_reports)
        combined=human((self.samples[-1] if self.samples else 0)+downwards)+"/s"
        self.rail_profile.setText(("Gaming cap" if gaming else self.db.setting("profile","Balanced"))+" profile")
        if self.dashboard_count:
            queued=sum(j["state"] in READY for j in jobs)
            retained=sum(j["recovered"] for j in jobs)
            self.dashboard_count.setText(f"{queued} in queue   ·   {sum(j['state']=='Paused' for j in jobs)} paused")
            self.recovery_label.setText(human(retained)+" recovered from checkpoints" if retained else "Durable HTTP checkpoints enabled")
            self.refresh_capacity(now)
            capacity=self.capacity
            self.capacity_label.setText(human(capacity.free)+" free on "+Path(self.destination()).anchor if capacity else "Destination capacity unavailable")
        for widget,value in zip(self.metrics,[combined,human(sum(upwards))+"/s" if upwards else "—",str(active),str(sum(j["state"]=="Completed" for j in jobs))]):
            widget.setText(value)
        if self.graph:
            self.graph.points.clear()
            self.graph.points.extend(self.samples)
            self.graph.update()
        if self.tree is not None:
            filtered=[j for j in jobs if self.matches(j)]
            if self.order is not None:
                sort=self.order.currentText()
                key={"Newest":lambda j:-j["created"],"Name":lambda j:j["name"].casefold(),"Largest":lambda j:-j["total"]}.get(sort)
                if key:filtered.sort(key=key)
            self.refresh_coverage(filtered,now)
            existing={self.tree.topLevelItem(i).data(0,Qt.UserRole):self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())}
            for n,j in enumerate(filtered):
                item=existing.pop(j["id"],None)
                if item is None:
                    item=QTreeWidgetItem()
                    self.tree.insertTopLevelItem(n,item)
                    item.setData(0,Qt.UserRole,j["id"])
                    item.setIcon(0,icon({"HTTP":0xe896,"Torrent":0xe968,"Media":0xe8b2,"Conversion":0xe8ab,"Archive":0xe838}.get(j["kind"],0xe7c3),"#c49afa",22))
                ix=self.tree.indexOfTopLevelItem(item)
                if ix!=n: self.tree.insertTopLevelItem(n,self.tree.takeTopLevelItem(ix))
                item.setText(0,j["name"])
                item.setToolTip(0,j["message"] or j["name"])
                item.setSizeHint(0,QSize(100,34 if self.db.setting("compact",False) else 54))
                if j["state"]=="Waiting for connection":
                    seconds=max(0,int(j["next"]-time.time()+.999))
                    item.setText(1,f"Retry in {seconds//60}:{seconds%60:02d}")
                    item.setToolTip(1,j["message"])
                else:
                    item.setText(1,j["state"])
                    item.setToolTip(1,j["message"])
                item.setForeground(1,QColor(SUCCESS if j["state"]=="Completed" else WARN if j["state"] in HALTED else "#d2b8ef"))
                percent=100*j["done"]/j["total"] if j["total"]>0 else 100 if j["state"]=="Completed" else None
                item.setText(2,f"{percent:.0f}%" if percent is not None else "—")
                rate_now=self.rates.get(j["id"],0) if j["kind"]=="HTTP" else int(self.queue.live(j["id"]).get("downloadSpeed",0))
                active_now=j["state"] in ACTIVE
                left=max(0,j["total"]-j["done"])
                eta=f"{round(left/rate_now/60):,} min" if rate_now and left/rate_now>=60 else f"{round(left/rate_now)} s" if rate_now and j["total"]>0 else ""
                removed=j["state"] in ("Output removed","Partial removed","Removal interrupted")
                if removed:
                    percent=None
                    self.coverage_cache.pop(j["id"],None)
                    item.setText(2,"—")
                visual={"kind":j["kind"],"category":category(j["name"]),"percent":percent,"state":j["state"],
                        "recoverable":bool(j["ranged"] and j["kind"]=="HTTP" and not removed),
                        "coverage":self.coverage_cache.get(j["id"],[]) if j["done"]>0 and not removed else [],
                        "size":human(j["total"]),"rate":human(rate_now)+"/s" if rate_now and active_now else "",
                        "active":active_now,"eta":eta,"done":human(j["done"])}
                for col in range(4):item.setData(col,Qt.UserRole+1,visual)
                item.setText(3,human(j["total"]) if j["total"]>=0 else "—")
                item.setToolTip(2,f"{human(j['done'])} written · {eta}" if eta else f"{human(j['done'])} written")
            for key,item in existing.items():
                if key not in self.retiring:self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
            self.transfer_stack.setCurrentIndex(0 if filtered or self.retiring else 1)
            if not filtered:
                query=self.search.text().strip()
                title,desc={
                    "Torrent manager":("No torrents yet","Open a .torrent file or add a magnet link."),
                    "Media downloader":("No media transfers yet","Add an authorized media link to inspect formats."),
                    "Media converter":("No conversions yet","Choose local media with Convert files."),
                    "Scheduler":("No scheduled downloads","Choose a start time when adding a download."),
                    "Paused":("No paused transfers","A paused download remains here until you resume it."),
                    "Completed":("No completed downloads","Verified files appear here when they are published."),
                    "Failed":("No transfers need attention","Errors and recovery actions appear here."),
                }.get(self.page,("No transfers in this view","Paste a link above to add a download."))
                self.empty_title.setText("No matching transfers" if query else title)
                self.empty.setText("Search by a shorter filename, engine or status." if query else desc)
        if self.page=="Statistics": self.update_stats(jobs)
        if self.groups is not None: self.update_groups(jobs)
        self.auto_archives(jobs)
        if self.power_plan:self.check_power(self.db.jobs())
        if self.page=="Link grabber": self.read_inbox()
    def refresh_capacity(self,now):
        if now-self.capacity_at<12:return
        self.capacity_at=now
        drive=Path(self.destination()).anchor
        def read(_):
            import shutil
            try:return shutil.disk_usage(drive)
            except OSError:return None
        self.background(read,lambda value:setattr(self,"capacity",value))

    def refresh_coverage(self,jobs,now):
        if self.coverage_pending or now-self.coverage_time<2.8 or self.isMinimized() or not self.isVisible():return
        pending=[(j["id"],j["total"],j["done"]) for j in jobs if j["kind"]=="HTTP" and j["state"] in ACTIVE and j["total"]>0 and j["done"]>0][:8]
        self.coverage_time=now
        if not pending:return
        self.coverage_pending=True
        def calculate(stop):
            from range_map import coverage
            from transfer import Stopped
            result={}
            try:
                for id,total,done in pending:
                    result[id]=[round(saved/(right-left),3) for left,right,saved in coverage(self.db,id,total,stop,30)]
            except Stopped:
                pass
            return result
        def update(result):
            self.coverage_cache=result
            self.coverage_pending=False
        self.background(calculate,update)

    def create_torrent(self):
        from torrents import create
        src,_=QFileDialog.getOpenFileName(self,"Select a file you own to share")
        if not src: return
        tracker,ok=QInputDialog.getText(self,"Create torrent","HTTP(S) tracker announce URL")
        if not ok or not tracker: return
        out,_=QFileDialog.getSaveFileName(self,"Save torrent metadata",src+".torrent","Torrent (*.torrent)")
        if not out: return
        private=QMessageBox.question(self,"Tracker settings","Mark this torrent as private and restrict discovery to the tracker?")==QMessageBox.Yes
        self.background(lambda stop:create(src,out,tracker,private,stop),lambda path:self.statusBar().showMessage("Created "+path,5000))
    def open_torrent(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Open torrent or metalink","","Descriptors (*.torrent *.meta4 *.metalink)")
        if paths: review(self,paths)
    def paste_review(self):
        data=links(QApplication.clipboard().text())
        if data: review(self,data)
        else: self.link.setFocus()
    def clipboard_update(self):
        if self.db.setting("clipboard",False):
            found=links(QApplication.clipboard().text())
            if found:
                self.browser_pending=list(dict.fromkeys(self.browser_pending+found))[-2000:]
                if self.page=="Link grabber": self.read_inbox()
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls() or e.mimeData().hasText(): e.acceptProposedAction()
    def dropEvent(self,e):
        if e.mimeData().hasUrls():
            found=[]
            for u in e.mimeData().urls():
                if u.isLocalFile() and u.toLocalFile().lower().endswith(".txt"): found+=self.read_text(u.toLocalFile())
                else: found.append(u.toLocalFile() if u.isLocalFile() else u.toString())
        else: found=links(e.mimeData().text())
        if found: review(self,found)
    def read_text(self,path):
        if Path(path).stat().st_size>4*1024**2:
            self.error("Link lists must be smaller than 4 MiB.")
            return []
        return links(Path(path).read_text(encoding="utf-8-sig",errors="replace"))
    def grabber(self):
        self.grab=QPlainTextEdit()
        draft=self.db.setting("grabber_draft")
        if draft: self.grab.setPlainText(protect(draft,True))
        self.grab.setPlaceholderText("Paste links or text containing URLs here…")
        self.layout_.addWidget(self.grab,1)
        self.filter=QLineEdit()
        self.filter.setPlaceholderText("Filter links by domain or extension")
        self.layout_.addWidget(self.filter)
        row=QHBoxLayout()
        row.addWidget(button("Paste clipboard",lambda:self.grab.appendPlainText(QApplication.clipboard().text())))
        def imp():
            path,_=QFileDialog.getOpenFileName(self,"Import link list","","Text files (*.txt *.list);;All files (*)")
            if path: self.grab.appendPlainText("\n".join(self.read_text(path)))
        row.addWidget(button("Import text file",imp))
        row.addWidget(button("Recover partial",self.import_partial))
        def page():
            from discovery import page_links
            src,ok=QInputDialog.getText(self,"Inspect webpage","Page to inspect for linked files")
            if ok and src:
                self.background(lambda stop:page_links(src,stop),lambda urls:self.grab.appendPlainText("\n".join(urls)) if self.page=="Link grabber" else self.browser_pending.extend(urls))
        row.addWidget(button("Inspect webpage",page))
        row.addStretch()
        row.addWidget(button("Review links",lambda:review(self,[s for s in links(self.grab.toPlainText()) if self.filter.text().lower() in s.lower()]),True))
        self.layout_.addLayout(row)
    def import_partial(self):
        from storage import check_url
        path,_=QFileDialog.getOpenFileName(self,"Import contiguous browser partial")
        if not path: return
        src,ok=QInputDialog.getText(self,"Recover partial","Direct URL for the same file")
        if not ok: return
        digest,ok=QInputDialog.getText(self,"Verify file identity","Publisher's SHA-256 or SHA-512 for the complete file")
        if not ok: return
        try:
            check_url(src)
            digest=digest.strip().lower()
            if not re.fullmatch(r"[a-f0-9]{64}|[a-f0-9]{128}",digest): raise ValueError("A full SHA-256 or SHA-512 checksum is required.")
            p=Path(path)
            name=re.sub(r"\.(crdownload|part|partial)$","",p.name,flags=re.I)
            self.db.add(src,name=name,opts={"import_part":str(p),"import_size":p.stat().st_size,"checksum":digest})
            self.show_page("All downloads")
        except (ValueError,OSError) as exc: self.error(str(exc))
    def read_inbox(self):
        files=list((ROOT/"inbox").glob("*.links"))[:50]
        for path in files:
            try:
                data=json.loads(protect(path.read_text(),True))
                found=[s for s in data if isinstance(s,str)]
                draft=self.grab.toPlainText()+"\n"+"\n".join(found)
                if len(draft)>2*1024**2: break
                self.db.save("grabber_draft",protect(draft))
                self.grab.setPlainText(draft)
                path.unlink()
            except (OSError,ValueError): pass
        if self.browser_pending:
            self.grab.appendPlainText("\n".join(dict.fromkeys(self.browser_pending)))
            self.browser_pending.clear()
    def archive_page(self):
        row=QHBoxLayout()
        row.addWidget(button("Extract local archive",self.pick_archive,True))
        row.addStretch()
        self.layout_.addLayout(row)
        self.groups=QTreeWidget()
        self.groups.setHeaderLabels(["Package / part","Progress","Size","Rate","ETA","Known gaps"])
        self.groups.itemDoubleClicked.connect(lambda item,col:self.detail(item.data(0,Qt.UserRole)) if item.data(0,Qt.UserRole) else item.setExpanded(not item.isExpanded()))
        self.groups.setContextMenuPolicy(Qt.CustomContextMenu)
        def group_menu(pos):
            item=self.groups.itemAt(pos)
            if not item:return
            ids=[item.data(0,Qt.UserRole)] if item.data(0,Qt.UserRole) else [item.child(i).data(0,Qt.UserRole) for i in range(item.childCount())]
            if ids:self.job_menu(ids,ids[0],self.groups.viewport().mapToGlobal(pos))
        self.groups.customContextMenuRequested.connect(group_menu)
        self.groups.header().setSectionResizeMode(0,QHeaderView.Stretch)
        self.layout_.addWidget(self.groups)
        self.layout_.addWidget(label("Packages use matching volume names, source folder and intake batch.","fine"))
    def pick_archive(self):
        src,_=QFileDialog.getOpenFileName(self,"Select the first archive volume")
        if src:
            pwd,ok=QInputDialog.getText(self,"Archive password","Password (leave blank for unencrypted archives)",QLineEdit.Password)
            if ok:
                try: self.db.add(src,"Archive",name=Path(src).name+" extracted",opts={"password":protect(pwd)} if pwd else {})
                except ValueError as exc: self.error(str(exc))
                self.show_page("All downloads")
    def group_data(self,jobs):
        groups={}
        for j in jobs:
            g=json.loads(j["opts"]).get("group")
            if g and volume(j["name"]): groups.setdefault(g,[]).append(j)
        return groups
    def update_groups(self,jobs):
        groups=self.group_data(jobs)
        key=[(j["id"],j["done"],j["state"]) for parts in groups.values() for j in parts]
        if self.last_groups==key: return
        expanded={self.groups.topLevelItem(i).text(0) for i in range(self.groups.topLevelItemCount()) if self.groups.topLevelItem(i).isExpanded()}
        self.last_groups=key
        self.groups.clear()
        for parts in groups.values():
            nums={volume(j["name"])[1] for j in parts}
            missing=sorted(set(range(1,min(max(nums),10000)+1))-nums)
            total=sum(j["total"] for j in parts) if all(j["total"]>=0 for j in parts) else -1
            done=sum(j["done"] for j in parts)
            rate=sum(self.rates.get(j["id"],0) for j in parts)
            failed=sum(j["state"] in HALTED-{"Paused"} for j in parts)
            status=f"{sum(j['state']=='Completed' for j in parts)} / {len(parts)} complete"
            if failed:status+=f" · {failed} failed"
            parent=QTreeWidgetItem([volume(parts[0]["name"])[0],status,human(total),human(rate)+"/s",f"{(total-done)/rate:.0f} s" if rate and total>=0 else "—",", ".join(map(str,missing[:40])) or "No known gaps"])
            self.groups.addTopLevelItem(parent)
            parent.setExpanded(parent.text(0) in expanded)
            for j in parts:
                child=QTreeWidgetItem([j["name"],j["state"],human(j["total"]),human(self.rates.get(j["id"],0))+"/s"])
                child.setData(0,Qt.UserRole,j["id"])
                parent.addChild(child)
        if not groups: self.groups.addTopLevelItem(QTreeWidgetItem(["No multipart packages in the library","",""]))
    def auto_archives(self,jobs):
        if not self.db.setting("auto_extract",False): return
        for j in jobs:
            if j["kind"]!="HTTP" or j["state"]!="Completed" or volume(j["name"]) or Path(j["name"]).suffix.lower() not in (".zip",".rar",".7z"): continue
            marker="extracted_"+j["id"]
            if self.db.setting(marker,False): continue
            try: self.db.add(j["final"],"Archive",j["dest"],name=j["name"]+" extracted")
            except ValueError: pass
            self.db.save(marker,True)
        for key,parts in self.group_data(jobs).items():
            if not all(j["state"]=="Completed" for j in parts) or self.db.setting("extracted_"+key,False): continue
            nums=sorted(volume(j["name"])[1] for j in parts)
            if nums[0]!=1 or nums[-1]!=len(set(nums)): continue
            first=next(j for j in parts if volume(j["name"])[1]==1)
            manifest = [[j["final"],j["name"],j["sha"]] for j in parts]
            try: self.db.add(first["final"],"Archive",first["dest"],name=volume(first["name"])[0]+" extracted",opts={"volumes":manifest})
            except ValueError: pass
            self.db.save("extracted_"+key,True)
    def statistics(self):
        self.stat_label=label("","muted")
        self.stat_label.setWordWrap(True)
        self.layout_.addWidget(self.stat_label)
        self.breakdown=QTreeWidget()
        self.breakdown.setHeaderLabels(["Measure","Group","Amount"])
        self.breakdown.header().setSectionResizeMode(1,QHeaderView.Stretch)
        self.layout_.addWidget(self.breakdown,1)
        self.breakdown_key=None
        def export():
            path,_=QFileDialog.getSaveFileName(self,"Export history","downloads.csv","CSV (*.csv)")
            if path:
                with open(path,"w",encoding="utf-8-sig",newline="") as f:
                    wr=csv.writer(f)
                    wr.writerow(["Name","Engine","State","Bytes","Size"])
                    for j in self.db.jobs(): wr.writerow([("'"+j["name"]) if j["name"][:1] in "=+-@" else j["name"],j["kind"],j["state"],j["done"],j["total"]])
        self.layout_.addWidget(button("Export download history",export))
    def update_stats(self,jobs):
        row=self.db.rows("select sum(case when day=date('now','localtime') then bytes end) today,sum(case when day>=date('now','localtime','-6 days') then bytes end) week,sum(case when day>=date('now','localtime','start of month') then bytes end) month from traffic")[0]
        self.stat_label.setText("\n\n".join([f"Today     {human(row['today'] or 0)}     ·     Last 7 days     {human(row['week'] or 0)}     ·     This month     {human(row['month'] or 0)}",f"Peak this session     {human(self.peak)}/s     ·     Preserved on resume     {human(sum(j['recovered'] for j in jobs))}","Traffic counts bytes committed by the HTTP engine. Disk usage and conversion output are excluded."]))
        key=tuple((j["id"],j["done"],j["state"]) for j in jobs)
        if self.breakdown_key!=key:
            self.breakdown_key=key
            groups={}
            for j in jobs:
                groups[("Jobs by engine",j["kind"])]=groups.get(("Jobs by engine",j["kind"]),0)+1
                if j["kind"]!="HTTP": continue
                amount=(self.traffic_last or {}).get(j["id"],0)
                host=urlsplit(protect(j["secret"],True)).hostname or "Unknown"
                for tag,val in (("Received by source",host),("Received by category",category(j["name"]))):
                    groups[(tag,val)]=groups.get((tag,val),0)+amount
            for r in self.db.rows("select day,sum(bytes) n from traffic group by day order by day desc limit 31"):groups[("Daily received",r["day"])]=r["n"]
            self.breakdown.clear()
            for (tag,val),n in groups.items(): self.breakdown.addTopLevelItem(QTreeWidgetItem([tag,val,str(n) if tag=="Jobs by engine" else human(n)]))
    def settings_page(self):
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        body=QWidget()
        f=QFormLayout(body)
        f.setVerticalSpacing(12)
        scroll.setWidget(body)
        body.setMaximumWidth(820)
        scroll.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        self.settings_filter=QLineEdit()
        self.settings_filter.setPlaceholderText("Search settings or keyboard shortcuts")
        self.settings_filter.setClearButtonEnabled(True)
        self.layout_.addWidget(self.settings_filter)
        self.layout_.addWidget(scroll,1)
        dest=QLineEdit(self.destination())
        row=QHBoxLayout()
        row.addWidget(dest)
        row.addWidget(button("Browse",lambda:dest.setText(QFileDialog.getExistingDirectory(self,"Download folder",dest.text()) or dest.text())))
        f.addRow("Download folder",row)
        favorites=QPlainTextEdit("\n".join(self.db.setting("favorite_destinations",[])))
        favorites.setMaximumHeight(78)
        favorites.setPlaceholderText("One absolute folder per line")
        f.addRow("Favourite destinations",favorites)
        from organization import edit_rules
        f.addRow("File organization",button("Edit destination rules",lambda:edit_rules(self)))
        profile=choice(["Balanced","Maximum Performance","Gaming","Streaming","Overnight","Data saver","Custom"])
        saved_profile=self.db.setting("profile","Balanced")
        profile.setCurrentText("Maximum Performance" if saved_profile=="Maximum speed" else saved_profile)
        f.addRow("Network profile",profile)
        controls={}
        for key,title,lo,hi,default in [("jobs","Concurrent jobs",1,8,2),("connections","Maximum HTTP connections per file",1,16,3),("speed","Shared HTTP limit (KiB/s)",0,10000000,0),("timeout","Read timeout (seconds)",3,120,15),("retries","Retry limit (0 = indefinite)",0,1000,0)]:
            controls[key]=spin(lo,hi,self.db.setting(key,default))
            f.addRow(title,controls[key])
        controls["host_limit"]=spin(1,16,self.db.setting("host_limit",6))
        f.addRow("Connections per HTTP host",controls["host_limit"])
        for key,title,lo,hi,default in [
            ("archive_gib","Archive extraction ceiling (GiB)",1,32768,250),
            ("archive_count","Maximum archive entries",1,100000,20000),
            ("archive_ratio","Archive review threshold (compression ratio)",1,100000,1000),
        ]:
            controls[key]=spin(lo,hi,self.db.setting(key,default))
            f.addRow(title,controls[key])
        controls["checkpoint_kib"]=spin(256,2048,self.db.setting("checkpoint_kib",1024))
        controls["checkpoint_kib"].setSingleStep(256)
        f.addRow("Durable checkpoint (KiB)",controls["checkpoint_kib"])
        def preset(name):
            if name in ("Custom","Overnight"): return
            jobs,conn,rate={"Maximum Performance":(3,8,0),"Balanced":(2,3,0),"Gaming":(1,1,512),"Streaming":(1,2,2048),"Data saver":(1,1,256)}[name]
            controls["checkpoint_kib"].setValue(2048 if name=="Maximum Performance" else 512 if name=="Gaming" else 1024)
            controls["host_limit"].setValue(8 if name=="Maximum Performance" else 6)
            for key,val in [("jobs",jobs),("connections",conn),("speed",rate)]: controls[key].setValue(val)
        profile.currentTextChanged.connect(preset)
        flags={}
        for key,title,default in [("advanced","Advanced mode",False),("compact","Compact transfer rows",False),("organize","Organize new jobs by file type",False),("auto_extract","Extract completed multipart packages",False),("clipboard","Collect clipboard links for review",False),("notify","Show transfer notifications",True),("background","Keep downloading in the tray when closed",False)]:
            flags[key]=Toggle(title)
            flags[key].setChecked(self.db.setting(key,default))
            f.addRow(flags[key])
        flags["preallocate"]=QCheckBox("Reserve HTTP file length before transferring")
        flags["preallocate"].setChecked(self.db.setting("preallocate",False))
        f.addRow(flags["preallocate"])
        animations=choice(["Full","Balanced","Reduced","Off"])
        animations.setCurrentText(self.db.setting("motion_quality","Reduced" if self.db.setting("reduced_motion",False) else "Balanced"))
        f.addRow("Motion quality",animations)
        flags["sound_feedback"]=Toggle("Play quiet sounds for important results")
        flags["sound_feedback"].setChecked(self.db.setting("sound_feedback",False))
        f.addRow(flags["sound_feedback"])
        accent=choice(["Lavender","Orchid","Mint","Sky"])
        colors={"Lavender":"#ad84f5","Orchid":"#d18bee","Mint":"#7ed5ba","Sky":"#8ebef8"}
        accent.setCurrentText(next((k for k,v in colors.items() if v==self.db.setting("accent")),"Lavender"))
        f.addRow("Accent",accent)
        games=QLineEdit(self.db.setting("game_processes",""))
        games.setPlaceholderText("e.g. game.exe, anothergame.exe")
        f.addRow("Apply gaming cap while running",games)
        controls["gaming_cap"]=spin(32,1000000,self.db.setting("gaming_cap",512))
        f.addRow("Gaming HTTP cap (KiB/s)",controls["gaming_cap"])
        watch=QLineEdit(self.db.setting("watch_folder",""))
        watch.setPlaceholderText("Optional folder; new .torrent files join the queue")
        f.addRow("Torrent watch folder",watch)
        startwin=QCheckBox("Open JS Downloader when I sign in")
        startwin.setChecked(self.db.setting("startup",False))
        f.addRow(startwin)
        proxy=QLineEdit(self.db.setting("proxy",""))
        proxy.setPlaceholderText("Optional HTTP proxy URL without credentials")
        f.addRow("HTTP proxy",proxy)
        key_edits={}
        if self.db.setting("advanced",False):
            for title,sc in self.shortcuts.items():
                key_edits[title]=QKeySequenceEdit(sc.key())
                f.addRow(title+" shortcut",key_edits[title])
        def save():
            shortcuts={k:w.keySequence().toString() for k,w in key_edits.items()}
            if shortcuts and (not all(shortcuts.values()) or len(set(shortcuts.values()))!=len(shortcuts)):
                return self.error("Each action needs a distinct shortcut.")
            if not Path(dest.text()).is_absolute(): return self.error("Select an absolute folder.")
            if proxy.text():
                from storage import check_url
                try: check_url(proxy.text(),("http","https"))
                except ValueError as exc: return self.error(str(exc))
            if watch.text() and not Path(watch.text()).is_dir(): return self.error("Choose an existing torrent watch folder.")
            from automation import startup
            if startwin.isChecked()!=self.db.setting("startup",False):
                try: startup(startwin.isChecked())
                except (OSError,ValueError) as exc:return self.error(str(exc))
            folders=list(dict.fromkeys(line.strip() for line in favorites.toPlainText().splitlines() if line.strip()))
            if any(not Path(folder).is_absolute() for folder in folders):
                return self.error("Favourite destinations must be absolute Windows paths.")
            self.db.save("favorite_destinations",folders)
            self.db.save("motion_quality",animations.currentText())
            self.db.save("reduced_motion",animations.currentText() in ("Reduced","Off"))
            self.db.save("startup",startwin.isChecked())
            if shortcuts:
                self.db.save("shortcuts",shortcuts)
                for k,v in shortcuts.items(): self.shortcuts[k].setKey(QKeySequence(v))
            self.db.save("game_processes",games.text())
            self.db.save("watch_folder",watch.text())
            for k,v in flags.items(): self.db.save(k,v.isChecked())
            for k,v in controls.items(): self.db.save(k,v.value())
            for k,v in [("profile",profile.currentText()),("accent",colors[accent.currentText()]),("destination",dest.text()),("proxy",proxy.text())]: self.db.save(k,v)
            QApplication.instance().setStyleSheet(theme(colors[accent.currentText()]))
            self.show_page("Settings")
            self.statusBar().showMessage("Settings saved.",2500)
        def filter_settings(value):
            query=value.casefold().strip()
            for index in range(f.rowCount()):
                labels=[]
                for role in (QFormLayout.LabelRole,QFormLayout.FieldRole,QFormLayout.SpanningRole):
                    item=f.itemAt(index,role)
                    widget=item.widget() if item else None
                    if widget and isinstance(widget,(QLabel,QCheckBox,QPushButton)):
                        labels.append(widget.text())
                f.setRowVisible(index,not query or query in " ".join(labels).casefold())
        self.settings_filter.textChanged.connect(filter_settings)
        controls_footer=QHBoxLayout()
        controls_footer.addStretch()
        controls_footer.addWidget(button("Save settings",save,True))
        self.layout_.addLayout(controls_footer)
    def system_page(self,name):
        if name=="Engine manager":
            for key,(version,url,digest,_) in PINS.items():
                card=surface()
                line=QHBoxLayout(card)
                line.addWidget(label(key,"section"))
                line.addWidget(label(active_version(key),"muted"))
                line.addStretch()
                exe=locate(key)
                line.addWidget(label("Installed" if exe else "Available","fine"))
                if not exe:
                    def get(_,k=key):
                        self.background(lambda stop:install(k),lambda _:self.show_page("Engine manager"))
                    line.addWidget(button("Install verified build",get))
                else:
                    line.addWidget(button("Check release",lambda checked=False,k=key:self.engine_release(k)))
                self.layout_.addWidget(card)
            self.layout_.addWidget(label("Downloads are checked against pinned SHA-256 values before installation.","fine"))
        elif name=="Browser integration":
            info=label("Load the extension from the distribution’s browser folder. Choose your browser below and register its native host. Right-click a page, link or selection to send it to Link grabber.","muted")
            info.setWordWrap(True)
            self.layout_.addWidget(info)
            b=choice(["Chrome","Edge","Firefox"])
            eid=QLineEdit()
            eid.setPlaceholderText("Chromium extension ID")
            self.layout_.addWidget(b)
            self.layout_.addWidget(eid)
            b.currentTextChanged.connect(lambda n:eid.setEnabled(n!="Firefox"))
            def connect():
                try: register(b.currentText(),eid.text().strip())
                except (OSError,ValueError) as e: return self.error(str(e))
                self.statusBar().showMessage("Native host registered for "+b.currentText(),4000)
            self.layout_.addWidget(button("Connect browser",connect,True))
        elif name=="Diagnostics":
            for k in PINS:
                self.layout_.addWidget(label(k+"    "+str(locate(k) or "Unavailable"),"muted"))
            self.layout_.addWidget(label("Queue database    "+str(self.db.root/"queue.sqlite"),"muted"))
            def test():
                result=self.db.rows("pragma quick_check")
                self.error(str(result[0]["quick_check"]))
            self.layout_.addWidget(button("Check database integrity",test))
            def export():
                path,_=QFileDialog.getSaveFileName(self,"Export diagnostics","js-downloader-diagnostics.json","JSON (*.json)")
                if not path:return
                from collections import Counter
                counts=Counter((j["kind"],j["state"]) for j in self.db.jobs())
                payload={
                    "application":QApplication.applicationVersion(),
                    "database_version":self.db.rows("pragma user_version")[0]["user_version"],
                    "available_engines":{key:active_version(key) if locate(key) else None for key in PINS},
                    "jobs":[{"engine":engine,"state":state,"count":n} for (engine,state),n in sorted(counts.items())],
                }
                try:Path(path).write_text(json.dumps(payload,indent=2),encoding="utf-8")
                except OSError:self.error("Could not write the diagnostics file.")
            self.layout_.addWidget(button("Export redacted diagnostics",export))
        else:
            self.layout_.addWidget(label("JS Downloader  "+QApplication.applicationVersion(),"section"))
            self.layout_.addWidget(label("Copyright © 2026 V - jsbell · GNU GPL v3.0 only","fine"))
            info=label("Windows x64 desktop edition. Direct HTTP transfers use durable range checkpoints and local SHA-256 verification. Engine licenses, operating instructions and the feature-status report accompany the executable.","muted")
            info.setWordWrap(True)
            self.layout_.addWidget(info)
        self.layout_.addStretch()
    def engine_release(self,key):
        if any(j["state"] in ACTIVE for j in self.db.jobs()) or self.workers:
            self.error("Finish active transfers and inspections before changing engines.")
            return
        def checked(release):
            ver=release[0]
            same=active_version(key).split("-")[0]==ver
            action="Repair" if same else "Install"
            question=f"{key} {ver} is available from its official distributor. {action} this verified build?"
            if QMessageBox.question(self,"Engine release",question)!=QMessageBox.Yes: return
            def update(stop):
                with self.queue.lock:
                    if any(t.is_alive() for _,t in self.queue.running.values()):
                        raise ValueError("A transfer started. Retry the update after it finishes.")
                    self.queue.maintenance=True
                try: install(key,release,repair=same)
                finally:
                    with self.queue.lock: self.queue.maintenance=False
            self.background(update,lambda _:self.show_page("Engine manager"))
        self.background(lambda stop:latest(key),checked)
    def exit_app(self):
        self.going=True
        self.close()
    def closeEvent(self,e):
        if not self.going and self.db.setting("background",False) and self.tray.isVisible():
            self.hide()
            e.ignore()
            return
        self.going=True
        self.cancel_power()
        self.timer.stop()
        if self.page=="Link grabber": self.db.save("grabber_draft",protect(self.grab.toPlainText()[:2*1024**2]))
        self.tray.hide()
        for stop in self.workers: stop.set()
        e.accept()
        QApplication.instance().quit()

