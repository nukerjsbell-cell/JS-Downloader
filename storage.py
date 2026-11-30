import base64
from contextlib import closing
import ctypes as ct
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit, unquote
import uuid
from engines import ROOT

class Blob(ct.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ct.c_void_p)]

def protect(value, decrypt=False):
    raw = base64.b64decode(value) if decrypt else value.encode()
    data = ct.create_string_buffer(raw)
    src, dest = Blob(len(raw), ct.addressof(data)), Blob()
    fn = ct.windll.crypt32.CryptUnprotectData if decrypt else ct.windll.crypt32.CryptProtectData
    if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(dest)):
        raise OSError("Windows could not access protected job information.")
    try:
        result = ct.string_at(dest.data, dest.size)
        return result.decode() if decrypt else base64.b64encode(result).decode()
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dest.data))

def clean_name(name):
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]', "_", name).strip(" .")[:155].rstrip(" .")
    if not name or re.match(r"(?i)^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]|conin\$|conout\$)(\.|$)", name):
        name = "_" + name
    return name

def check_url(url, schemes=("http", "https")):
    if len(url) > 16000 or re.search(r"[\x00-\x20\\]", url):
        raise ValueError("The link contains invalid characters.")
    p = urlsplit(url)
    if p.scheme not in schemes or (p.scheme != "magnet" and not p.hostname) or p.username is not None or p.password is not None:
        raise ValueError("Use a supported link without embedded login credentials.")
    return url

def category(name):
    ext = Path(name).suffix.lower().lstrip(".")
    for title, extensions in {"Videos":"mp4 mkv mov webm avi", "Music":"mp3 m4a aac flac wav ogg opus", "Archives":"7z zip rar gz xz 001 tar bz2", "Documents":"pdf docx txt epub csv", "Images":"png jpg jpeg gif webp", "Applications":"exe msi msix", "Torrents":"torrent"}.items():
        if ext in extensions.split() or title == "Archives" and re.search(r"\.(?:7z|zip)\.\d+$",name,re.I):
            return title
    return "Other"

class Store:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.root/"queue.sqlite", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        version = self.db.execute("pragma user_version").fetchone()[0]
        if version > 1:
            raise ValueError("This library needs a newer version of JS Downloader.")
        if version == 0:
            self.db.executescript("""
            BEGIN;
            CREATE TABLE jobs(id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE, secret TEXT, kind TEXT, name TEXT, dest TEXT, state TEXT, opts TEXT, created REAL, next REAL DEFAULT 0, tries INTEGER DEFAULT 0, done INTEGER DEFAULT 0, total INTEGER DEFAULT -1, message TEXT DEFAULT '', etag TEXT DEFAULT '', identity TEXT DEFAULT '', ranged INTEGER DEFAULT 0, sha TEXT DEFAULT '', final TEXT DEFAULT '', recovered INTEGER DEFAULT 0, priority INTEGER DEFAULT 0);
            CREATE TABLE blocks(job TEXT, start INTEGER, size INTEGER, hash TEXT, PRIMARY KEY(job,start));
            CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE traffic(day TEXT,job TEXT,bytes INTEGER,PRIMARY KEY(day,job));
            CREATE TABLE events(job TEXT, at REAL, state TEXT, message TEXT);
            PRAGMA user_version=1;
            COMMIT;
            """)
        with closing(sqlite3.connect(self.root/"queue.backup.sqlite")) as backup:
            self.db.backup(backup)
        self.db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS file_manifest(
                job TEXT NOT NULL,path TEXT NOT NULL,pathkey TEXT NOT NULL,role TEXT NOT NULL,
                identity TEXT NOT NULL,bytes INTEGER NOT NULL,modified TEXT NOT NULL,digest TEXT NOT NULL,
                availability TEXT NOT NULL,PRIMARY KEY(job,pathkey)
            );
            CREATE INDEX IF NOT EXISTS manifest_identity ON file_manifest(identity);
            CREATE TABLE IF NOT EXISTS file_journal(
                token TEXT PRIMARY KEY,job TEXT NOT NULL,path TEXT NOT NULL,temporary TEXT NOT NULL,
                identity TEXT NOT NULL,mode TEXT NOT NULL,created REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS hidden_history(job TEXT PRIMARY KEY,batch TEXT NOT NULL,at REAL NOT NULL);
            COMMIT;
        """)

    def rows(self, query, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(query,args)]

    def write(self, sql, args=()):
        with self.lock, self.db:
            self.db.execute(sql,args)

    def get(self, id):
        return self.rows("select * from jobs where id=?", (id,))[0]

    def jobs(self,include_hidden=False):
        query="select * from jobs"
        if not include_hidden:
            query+=" where id not in (select job from hidden_history)"
        return self.rows(query+" order by priority desc,created")

    def setting(self, key, default=None):
        rows = self.rows("select value from settings where key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def save(self, key, val):
        self.write("insert or replace into settings values(?,?)", (key,json.dumps(val)))

    def add(self, source, kind="HTTP", dest=None, name=None, opts=None):
        opts = dict(opts or {})
        if kind in ("HTTP","Media"):
            check_url(source)
        elif kind in ("Torrent","Metalink") and source.startswith(("http://","https://")):
            check_url(source)
        elif kind == "Torrent" and source.startswith("magnet:"):
            check_url(source, ("magnet",))
        elif kind in ("FTP","SFTP"):
            check_url(source, (kind.lower(),))
        elif kind not in ("Conversion","Archive","Torrent","Metalink"):
            raise ValueError("Unsupported job type.")
        name = clean_name(name or unquote(urlsplit(source).path.split("/")[-1]) or "Download")
        dest = Path(dest or self.setting("destination", str(Path.home()/"Downloads"/"JS Downloader")))
        from organization import apply_rules
        if self.setting("organize",False):
            dest /= category(name)
        name,dest=apply_rules(source,name,dest,opts,self.setting("rules",[]))
        duplicate_opts = {k:v for k,v in opts.items() if k not in ("group","after","password")}
        fp = hashlib.sha256(json.dumps([source,kind,str(dest),duplicate_opts],sort_keys=True).encode()).hexdigest()
        id = uuid.uuid4().hex
        try:
            self.write("insert into jobs(id,fingerprint,secret,kind,name,dest,state,opts,created,next) values(?,?,?,?,?,?,?,?,?,?)",(id,fp,protect(source),kind,name,str(dest.absolute()),"Queued",json.dumps(opts),time.time(),opts.get("after",0)))
        except sqlite3.IntegrityError:
            raise ValueError("This item is already in the library.") from None
        return id

    def update(self,id,**fields):
        with self.lock, self.db:
            if "state" in fields:
                state=self.db.execute("select state from jobs where id=?",(id,)).fetchone()[0]
                if state==fields["state"] or (state=="Pausing" and fields["state"] not in ("Paused","Queued","Completed","Failed")):
                    fields.pop("state")
            if not fields:return
            self.db.execute("update jobs set "+",".join(k+"=?" for k in fields)+" where id=?", (*fields.values(),id))
            if "state" in fields:
                self.log_event(id,fields["state"],fields.get("message",""))

    def log_event(self,id,state,message):
        self.db.execute("insert into events values(?,?,?,?)",(id,time.time(),state,message))
        self.db.execute("delete from events where rowid in (select rowid from events where job=? order by rowid desc limit -1 offset 256)",(id,))

    def audit_update(self,job,previous,state,message):
        with self.lock,self.db:
            changed=self.db.execute("update jobs set state=?,message=? where id=? and state=? and final=? and sha=?",(state,message,job["id"],previous,job["final"],job["sha"])).rowcount
            if changed:
                self.log_event(job["id"],state,message)
            return bool(changed)

    def commit_block(self,id,start,data,network=True):
        with self.lock, self.db:
            self.db.execute("insert into blocks values(?,?,?,?)",(id,start,len(data),hashlib.sha256(data).hexdigest()))
            self.db.execute("update jobs set done=done+? where id=?",(len(data),id))
            if network:
                self.db.execute("insert into traffic values(date('now','localtime'),?,?) on conflict(day,job) do update set bytes=bytes+excluded.bytes",(id,len(data)))

    def blocks(self,id):
        after = -1
        while True:
            batch = self.rows("select start,size,hash from blocks where job=? and start>? order by start limit 512",(id,after))
            if not batch:
                return
            yield from batch
            after = batch[-1]["start"]

def stage(job):
    return Path(job["dest"]) / (".jsd-"+job["id"])

def hash_file(path, algo="sha256", check=lambda:None):
    digest = hashlib.new(algo)
    with path.open("rb") as stream:
        while data := stream.read(1024*1024):
            check()
            digest.update(data)
    return digest.hexdigest()

def unused(path):
    path = Path(path)
    candidate = path
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate

