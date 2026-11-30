from pathlib import Path
import re
import uuid
import hashlib
from urllib.parse import urlsplit,unquote,parse_qs
from PySide6.QtCore import Qt,QDateTime
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,QCheckBox,QSpinBox,QDoubleSpinBox,QDateTimeEdit,QPushButton,QPlainTextEdit,QFileDialog,QScrollArea,QWidget,QListWidget,QListWidgetItem,QGroupBox,QMessageBox)
from adapters import preview, FORMATS
from archives import volume
from storage import check_url,clean_name,protect
from visuals import label,button,human

def links(text):
    return list(dict.fromkeys(re.findall(r"""(?:https?://|s?ftp://|magnet:\?)[^\s<>"']+""",text,re.I)))

def detect(src):
    path=Path(src)
    if not src.startswith(("https://","http://","ftp://","sftp://","magnet:")):
        if path.is_file():
            return {".torrent":"Torrent",".meta4":"Metalink",".metalink":"Metalink"}.get(path.suffix.lower(),"Archive")
        raise ValueError("Paste an HTTP, HTTPS, FTP or magnet link, or select a local file.")
    p=urlsplit(src)
    if p.scheme=="magnet": return "Torrent"
    if p.scheme in ("ftp","sftp"): return p.scheme.upper()
    check_url(src)
    hosts="youtube.com youtu.be tiktok.com instagram.com reddit.com redd.it x.com twitter.com facebook.com fb.watch twitch.tv vimeo.com dailymotion.com soundcloud.com bandcamp.com".split()
    if any(p.hostname==h or p.hostname.endswith("."+h) for h in hosts) or p.path.lower().endswith((".m3u8",".mpd")):
        return "Media"
    return "HTTP"

def dialog(parent,title):
    d=ObsidianDialog(parent)
    d.setWindowTitle(title)
    d.resize(550,520)
    box=QVBoxLayout(d)
    from obsidian import Hero
    box.addWidget(Hero(title,""))
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    body=QWidget()
    form=QFormLayout(body)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    scroll.setWidget(body)
    box.addWidget(scroll)
    return d,box,form

def spin(lo,hi,val):
    s=QSpinBox()
    s.setRange(lo,hi)
    s.setValue(val)
    return s

from motions import Choice,ObsidianDialog

def choice(items):
    b=Choice()
    b.addItems(items)
    return b

def actions(box,d,text):
    buttons=QDialogButtonBox(QDialogButtonBox.Cancel)
    ok=buttons.addButton(text,QDialogButtonBox.AcceptRole)
    ok.setObjectName("primary")
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    box.addWidget(buttons)
    return ok

def src_requires_inspection(url):
    host=urlsplit(url).hostname
    if host in ("127.0.0.1","localhost","::1"):
        return not Path(urlsplit(url).path).suffix
    return True

def review(window,sources,resolved=None,checked=True):
    try:
        kinds=[detect(s) for s in sources]
    except (ValueError,OSError) as exc:
        window.error(str(exc))
        return
    if not sources: return
    d,box,f=dialog(window,"Review download" if len(sources)==1 else f"Review {len(sources)} downloads")
    first=sources[0]
    resolved=resolved or {}
    names=[]
    for src,k in zip(sources,kinds):
        p=urlsplit(src)
        if k=="Torrent" and src.startswith("magnet:"):
            name=parse_qs(p.query).get("dn",["Magnet download"])[0]
        else:
            name=unquote(p.path.rsplit("/",1)[-1]) if "://" in src else Path(src).name
        names.append(clean_name((resolved[src].name if src in resolved else name) or p.hostname or "Download"))
    selected=QListWidget()
    for src,name,k in zip(sources,names,kinds):
        item=QListWidgetItem(f"{name}   ·   {k}")
        item.setToolTip(src)
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        selected.addItem(item)
    selected.setMaximumHeight(44 if len(sources)==1 else 120)
    f.addRow("Items",selected)
    mode=choice(["Auto","HTTP","Media"] if all(x in ("HTTP","Media") for x in kinds) else ["Auto"])
    f.addRow("Engine",mode)
    name_edit=QLineEdit(names[0])
    if len(sources)==1: f.addRow("Output name",name_edit)
    dest=QLineEdit(window.destination())
    destrow=QHBoxLayout()
    destrow.addWidget(dest)
    destrow.addWidget(button("Browse",lambda:dest.setText(QFileDialog.getExistingDirectory(d,"Destination",dest.text()) or dest.text())))
    favorites=window.db.setting("favorite_destinations",[])
    if favorites:
        quick=choice(["Favourites"]+favorites)
        quick.setMaximumWidth(160)
        quick.currentIndexChanged.connect(lambda i:dest.setText(favorites[i-1]) if i>0 else None)
        destrow.addWidget(quick)
    f.addRow("Save to",destrow)
    note=label("","muted")
    note.setWordWrap(True)
    f.addRow(note)
    file_meta={}
    page_actions=QWidget()
    page_row=QHBoxLayout(page_actions)
    page_row.setContentsMargins(0,0,0,0)
    save_html=QCheckBox("Save this page as HTML")
    if kinds==["HTTP"]:
        def open_browser():
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl(first))
        page_row.addWidget(button("Open in browser",open_browser))
        def show_links(entries,preselected=True):
            if not d.isVisible():return
            if not entries:
                note.setText("No downloadable links were found. Use your browser to start the transfer.")
                return
            d.reject()
            review(window,list(entries),entries,checked=preselected)
        def follow_page():
            from discovery import page_links
            from resolvers import Link
            def scan(stop):
                return {url:Link(url,unquote(urlsplit(url).path.rsplit("/",1)[-1])) for url in page_links(first,stop)}
            window.background(scan,lambda entries:show_links(entries,False))
        page_row.addWidget(button("Inspect page links",follow_page))
        def file_info():
            from discovery import inspect_http
            from resolvers import resolve
            from transfer import Issue
            note.setText("Inspecting source…")
            def inspect(stop):
                try:
                    entries=resolve(first,stop) if first not in resolved else None
                    return entries,{} if entries is not None else inspect_http(first,stop)
                except Issue as exc:
                    return None,{"error":str(exc)}
                except (OSError,ValueError):
                    return None,{"error":"Could not inspect the response. Start through your browser or retry inspection."}
            def loaded(result):
                if not d.isVisible():return
                entries,data=result
                if entries is not None:
                    show_links({link.url:link for link in entries})
                    return
                if data.get("error"):
                    note.setText(data["error"])
                    return
                file_meta.update(data)
                if data["name"] and name_edit.text()==names[0]:name_edit.setText(data["name"])
                kind=data["kind"]
                if kind=="HTML":
                    note.setText("The server returned a webpage. Inspect its links, launch the browser capture, or explicitly save the page.")
                    page_actions.show()
                    save_html.show()
                    ok.setEnabled(save_html.isChecked() or mode.currentText()=="Media")
                elif kind=="Media":
                    mode.setCurrentText("Media")
                    show_preview()
                elif kind in ("Torrent","Metalink"):
                    note.setText(f"{kind} descriptor detected. Queue to download its referenced files.")
                else:
                    note.setText(f"{human(data['size'])} · {data['type'] or 'File'} · "+("range probe accepted" if data["ranges"] else "range support unconfirmed"))
            window.background(inspect,loaded)
        f.addRow("File metadata",button("Resolve or inspect source",file_info))
        f.addRow(page_actions)
        f.addRow(save_html)
        page_actions.hide()
        save_html.hide()
    formats=QComboBox()
    formats.addItem("Best available","")
    media_widgets=[]
    def addmedia(title,widget):
        f.addRow(title,widget)
        media_widgets.append((f.labelForField(widget),widget))
    art=QLabel()
    art.setMaximumHeight(125)
    art.setAlignment(Qt.AlignCenter)
    def show_preview():
        note.setText("Inspecting available formats…")
        def loaded(info):
            if not d.isVisible(): return
            if info.get("_preview_bytes"):
                from PySide6.QtGui import QImageReader,QPixmap
                from PySide6.QtCore import QBuffer,QByteArray,QIODevice,QSize
                buf=QBuffer()
                buf.setData(QByteArray(info["_preview_bytes"]))
                buf.open(QIODevice.ReadOnly)
                reader=QImageReader(buf)
                dims=reader.size()
                if dims.isValid() and dims.width()*dims.height()<=16000000:
                    reader.setScaledSize(dims.scaled(QSize(360,120),Qt.KeepAspectRatio))
                    art.setPixmap(QPixmap.fromImage(reader.read()))
                    art.show()
            formats.clear()
            formats.addItem("Best available","")
            for fmt in reversed(info.get("formats") or []):
                if fmt.get("has_drm") or not fmt.get("url"): continue
                fid=str(fmt["format_id"])
                if not re.fullmatch(r"[\w.-]+",fid): continue
                video=fmt.get("vcodec") not in (None,"none")
                aud=fmt.get("acodec") not in (None,"none")
                has_audio=any(x.get("acodec") not in (None,"none") and x.get("vcodec")=="none" for x in info.get("formats",[]))
                extra="+bestaudio/"+fid if video and not aud and has_audio else ""
                size=fmt.get("filesize") or fmt.get("filesize_approx")
                parts=[fmt.get("resolution") or ("Audio only" if aud and fmt.get("vcodec")=="none" else "Source format"),fmt.get("ext") or "",fmt.get("vcodec") if video else fmt.get("acodec")]
                if video and fmt.get("fps"):parts.append(f"{fmt['fps']} fps")
                if fmt.get("dynamic_range"):parts.append(fmt["dynamic_range"])
                if size:parts.append("≈ "+human(size))
                formats.addItem(" · ".join(str(x) for x in parts if x),fid+extra)
            name_edit.setText(clean_name(info.get("title") or names[0]))
            note.setText(" · ".join(str(x) for x in [info.get("title"),info.get("uploader"),f"{info['duration']} s" if info.get("duration") else "",f"{len(info['entries'])} entries previewed" if info.get("entries") else ""] if x))
        window.background(lambda stop:preview(first,stop),loaded)
    f.addRow(art)
    art.hide()
    inspect=button("Inspect formats",show_preview)
    addmedia("Media preview",inspect)
    addmedia("Quality / codec",formats)
    items=QLineEdit()
    items.setPlaceholderText("Example: 1,3,5-12")
    addmedia("Playlist items",items)
    audio=QCheckBox("Extract to MP3")
    subs=QCheckBox("Save and embed available subtitles")
    thumb=QCheckBox("Save thumbnail")
    meta=QCheckBox("Embed metadata and chapters")
    for widget in (audio,subs,thumb,meta): addmedia("",widget)
    section=QLineEdit()
    section.setPlaceholderText("00:00:30-00:01:45")
    addmedia("Time section",section)
    def update_mode():
        show=(mode.currentText()=="Media" or mode.currentText()=="Auto" and "Media" in kinds)
        for lab,widget in media_widgets:
            if lab: lab.setVisible(show)
            widget.setVisible(show)
        for i,(name,k) in enumerate(zip(names,kinds)):
            selected.item(i).setText(f"{name}   ·   "+(k if mode.currentText()=="Auto" else mode.currentText()))
        if show: note.setText("Choose a format for media you have permission to save.")
        elif "Torrent" in kinds: note.setText("BitTorrent shares your IP address with peers. Seeding stops when downloads finish.")
        else: note.setText("")
    mode.currentTextChanged.connect(update_mode)
    update_mode()
    if any(Path(n).suffix.lower() in (".exe",".msi",".cmd",".bat",".ps1",".js",".vbs",".scr") for n in names):
        note.setText("Executable content. Verify the publisher before opening the downloaded file.")
    files=QLineEdit()
    lpd=QCheckBox("Allow local peer discovery on public torrents")
    ipv6=QCheckBox("Allow IPv6 DHT on public torrents")
    peers=spin(4,80,40)
    hostkey=QLineEdit()
    username=QLineEdit()
    password=QLineEdit()
    password.setEchoMode(QLineEdit.Password)
    if "SFTP" in kinds:
        hostkey.setPlaceholderText("40 hex digits from the server administrator")
        f.addRow("SSH host key SHA-1",hostkey)
        f.addRow("SFTP username",username)
        f.addRow("SFTP password",password)
    upload=spin(1,100000,128)
    seeding=spin(0,10080,0)
    ratio=QDoubleSpinBox()
    ratio.setRange(.1,100)
    ratio.setValue(1)
    if "Torrent" in kinds:
        files.setPlaceholderText("All files, or indices such as 1,3-6")
        f.addRow("Torrent files",files)
        if window.db.setting("advanced",False):
            f.addRow("Upload limit (KiB/s)",upload)
            f.addRow("Seed for (minutes)",seeding)
            f.addRow("Target ratio",ratio)
        if len(sources)==1 and Path(first).suffix.lower()==".torrent":
            from torrents import describe
            def describe_torrent():
                window.background(lambda stop:describe(first,stop),lambda text:QMessageBox.information(d,"Torrent files",text[:12000]) if d.isVisible() else None)
            f.addRow(button("Inspect torrent files",describe_torrent))
        if window.db.setting("advanced",False):
            f.addRow("Peer limit",peers)
            f.addRow(lpd)
            f.addRow(ipv6)
    checksum=QLineEdit()
    checksum.setPlaceholderText("MD5, SHA-256 or SHA-512")
    if len(sources)==1 and kinds[0]=="HTTP": f.addRow("Expected checksum",checksum)
    limit=spin(0,10000000,0)
    limit.setSpecialValueText("Use profile")
    if window.db.setting("advanced",False): f.addRow("Limit (KiB/s)",limit)
    delayed=QCheckBox("Schedule a start time")
    f.addRow(delayed)
    start=QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
    start.setCalendarPopup(True)
    f.addRow("Start",start)
    start.setEnabled(False)
    delayed.toggled.connect(start.setEnabled)
    day_edit=QLineEdit()
    day_edit.setPlaceholderText("1=Mon … 7=Sun, e.g. 1,3,5")
    network=QLineEdit()
    network.setPlaceholderText("Windows network profile name")
    free=spin(0,100000,0)
    if window.db.setting("advanced",False):
        f.addRow("Allowed weekdays",day_edit)
        f.addRow("Approved network",network)
        f.addRow("Minimum free GiB",free)
    dependency=choice(["None"])
    for job in window.db.jobs():
        if job["state"]!="Completed": dependency.addItem(job["name"],job["id"])
    if window.db.setting("advanced",False): f.addRow("Start after",dependency)
    ok=actions(box,d,"Add to queue")
    if kinds==["HTTP"]:
        def html_choice():
            if file_meta.get("kind")=="HTML":
                ok.setEnabled(save_html.isChecked() or mode.currentText()=="Media")
        save_html.toggled.connect(html_choice)
        mode.currentTextChanged.connect(html_choice)
        if src_requires_inspection(first):
            window.later(160,lambda:file_info() if d.isVisible() else None)
    if kinds==["Media"]: window.later(120,lambda: show_preview() if d.isVisible() else None)
    if not d.exec(): return
    batch=uuid.uuid4().hex
    errors=[]
    for i,(src,k,name) in enumerate(zip(sources,kinds,names)):
        if selected.item(i).checkState()!=Qt.Checked: continue
        try:
            op={}
            if src in resolved:
                entry=resolved[src]
                op.update(size_hint=entry.size)
                if entry.checksum:op["checksum"]=entry.checksum
            if "size" in file_meta: op["size_hint"]=file_meta["size"]
            if mode.currentText()!="Auto": k=mode.currentText()
            elif k=="HTTP" and len(sources)==1 and file_meta.get("kind") in ("Torrent","Metalink"):
                k=file_meta["kind"]
            if len(sources)==1: name=clean_name(name_edit.text())
            if save_html.isChecked() and k=="HTTP":
                op["save_html"]=True
                if not name.lower().endswith((".htm",".html")):
                    name=clean_name(name[:150]+".html")
            if delayed.isChecked(): op["after"]=start.dateTime().toSecsSinceEpoch()
            if dependency.currentData(): op["depends"]=dependency.currentData()
            if network.text().strip(): op["network"]=network.text().strip()
            if free.value(): op["free_gib"]=free.value()
            if day_edit.text().strip():
                values=[x.strip() for x in day_edit.text().split(",")]
                if not all(x in ("1","2","3","4","5","6","7") for x in values): raise ValueError("Weekdays must be a list of numbers 1 through 7.")
                op["days"]=[int(x)-1 for x in values]
            if limit.value(): op["limit"]=limit.value()
            if k=="HTTP" and checksum.text().strip():
                digest=checksum.text().strip().lower()
                if not re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{64}|[0-9a-f]{128}",digest): raise ValueError("Invalid checksum.")
                op["checksum"]=digest
            if k=="Media":
                if items.text() and not re.fullmatch(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*",items.text()): raise ValueError("Invalid playlist selection.")
                if section.text() and not re.fullmatch(r"[\d:.]+-[\d:.]+",section.text()): raise ValueError("Invalid time section.")
                op.update(format=formats.currentData(),items=items.text(),subs=subs.isChecked(),audio=audio.isChecked(),thumb=thumb.isChecked(),metadata=meta.isChecked(),section=section.text())
            if k=="Torrent":
                if files.text() and not re.fullmatch(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*",files.text()): raise ValueError("Invalid file indices.")
                op.update(files=files.text(),lpd=lpd.isChecked(),ipv6=ipv6.isChecked(),peers=peers.value(),upload=upload.value(),seed=seeding.value(),ratio=ratio.value())
            if k=="SFTP":
                if not re.fullmatch(r"[a-fA-F0-9]{40}",hostkey.text().strip()) or not username.text():
                    raise ValueError("Enter the server’s SHA-1 host key fingerprint and username.")
                op.update(hostkey=hostkey.text().strip().lower(),sshuser=protect(username.text()),sshpassword=protect(password.text()))
            if volume(name) and k=="HTTP":
                origin=src.rsplit("/",1)[0]
                op["group"]=hashlib.sha256((batch+origin+volume(name)[0].casefold()).encode()).hexdigest()
            if not Path(dest.text()).is_absolute(): raise ValueError("Choose an absolute destination folder.")
            window.db.add(src,k,dest.text(),name,op)
        except (ValueError,OSError) as exc:
            errors.append(str(exc))
    window.refresh()
    if errors: window.error("\n".join(dict.fromkeys(errors)))

def conversion(window):
    paths,_=QFileDialog.getOpenFileNames(window,"Select media to convert")
    if not paths: return
    d,box,f=dialog(window,"Convert media")
    f.addRow("Inputs",label(f"{len(paths)} selected"))
    ext=choice(list(FORMATS))
    f.addRow("Output format",ext)
    bitrate=spin(0,1536,0)
    height=spin(0,4320,0)
    fps=spin(0,240,0)
    start=spin(0,1000000,0)
    dur=spin(0,1000000,0)
    for title,w in [("Audio bitrate (kb/s)",bitrate),("Height (px)",height),("Frame rate",fps),("Trim start (s)",start),("Duration (s)",dur)]:
        w.setSpecialValueText("Default")
        f.addRow(title,w)
    norm=QCheckBox("Normalize audio")
    copy=QCheckBox("Copy compatible streams")
    title=QLineEdit()
    f.addRow(norm)
    f.addRow(copy)
    f.addRow("Metadata title",title)
    quality=choice(["Balanced","High","Compact"])
    f.addRow("H.264 CPU quality",quality)
    encoder=choice(["CPU"])
    def probe_gpu():
        from adapters import hardware_encoders
        def ready(items):
            if not d.isVisible():return
            encoder.clear()
            encoder.addItems(["CPU"]+items)
            if not items:QMessageBox.information(d,"Hardware encoders","No tested H.264 hardware encoder was available.")
        window.background(hardware_encoders,ready)
    f.addRow("H.264 encoder",encoder)
    f.addRow(button("Test hardware encoders",probe_gpu))
    extras={}
    for key,caption in (("extra_audio","Alternate audio track"),("subtitle","Subtitle track")):
        field=QLineEdit()
        extras[key]=field
        row=QHBoxLayout()
        row.addWidget(field)
        row.addWidget(button("Choose",lambda checked=False,w=field,c=caption:w.setText(QFileDialog.getOpenFileName(d,c)[0] or w.text())))
        f.addRow(caption,row)
    actions(box,d,"Queue conversion")
    if d.exec():
        for src in paths:
            try:
                if extras["subtitle"].text() and ext.currentText() not in ("mkv","mp4","mov"):raise ValueError("Choose MKV, MP4 or MOV to embed subtitles.")
                window.db.add(src,"Conversion",name=Path(src).stem+"."+ext.currentText(),opts=dict(ext=ext.currentText(),bitrate=bitrate.value(),height=height.value(),fps=fps.value(),start=start.value(),duration=dur.value(),normalize=norm.isChecked(),copy=copy.isChecked(),title=title.text(),quality=quality.currentText(),encoder=encoder.currentText() if encoder.currentText()!="CPU" else "",**{k:w.text() for k,w in extras.items()}))
            except ValueError as exc: window.error(str(exc))
        window.refresh()

