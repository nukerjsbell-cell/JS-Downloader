"""Read-only inventory scoped to recorded outputs and application workspaces."""
from collections import defaultdict
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import stat
import time
from engines import HOME
from storage import category,stage
from transfer import check
from windows_files import kernel,key,signature

size_on_disk=signature(kernel.GetCompressedFileSizeW,[wt.LPCWSTR,ct.POINTER(wt.DWORD)],wt.DWORD)

@dataclass
class Item:
    name: str
    path: str
    category: str
    size: int
    time: float
    job: str=""
    candidate: bool=False

def safe_stat(path):
    try:
        value=path.lstat()
        if value.st_file_attributes&0x400:return None
        return value
    except OSError:
        return None

def disk_bytes(path,value):
    high=wt.DWORD()
    ct.set_last_error(0)
    low=size_on_disk(str(path),ct.byref(high))
    if low==0xFFFFFFFF and ct.get_last_error():return value.st_size
    return (high.value<<32)|low

def files_under(root,stop):
    root=Path(root)
    first=safe_stat(root)
    if not first:return
    if stat.S_ISREG(first.st_mode):
        yield root,first
        return
    if not stat.S_ISDIR(first.st_mode):return
    folders=[root]
    while folders:
        check(stop)
        folder=folders.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    check(stop)
                    try:
                        value=entry.stat(follow_symlinks=False)
                    except OSError:continue
                    if value.st_file_attributes&0x400:continue
                    if stat.S_ISDIR(value.st_mode):
                        folders.append(Path(entry.path))
                    elif stat.S_ISREG(value.st_mode):
                        yield Path(entry.path),value
        except OSError:
            continue

def scan(db,stop):
    from file_management import OUTPUT,RECOVERY,TEMP
    from queue_service import ACTIVE,READY
    records=db.jobs(include_hidden=True)
    recorded=defaultdict(list)
    for row in db.rows("select * from file_manifest where availability in ('Present','Writing')"):
        recorded[row["job"]].append(row)
    occupied=set()
    totals=defaultdict(int)
    rows=[]
    drives={}
    def measure(path,value):
        unique=(value.st_dev,value.st_ino) if value.st_ino else key(path)
        if unique in occupied:return 0
        occupied.add(unique)
        return disk_bytes(path,value)
    def contribute(name,root,kind,id="",candidate=False):
        size=0
        age=0
        for p,value in files_under(root,stop):
            size+=measure(p,value)
            age=max(age,value.st_mtime)
        if size:
            rows.append(Item(name,str(root),kind,size,age,id,candidate))
            totals[kind]+=size
    for job in records:
        check(stop)
        id=job["id"]
        final=Path(job["final"]) if job["final"] else None
        named=job["name"]
        waiting=job["state"] in ACTIVE|READY or job["state"] in {"Paused","Pausing"}
        own=recorded.get(id,[])
        output=0
        most_recent=0
        for row in own:
            check(stop)
            path=Path(row["path"])
            value=safe_stat(path)
            if not value or not stat.S_ISREG(value.st_mode):continue
            allocated=measure(path,value)
            if row["role"]==OUTPUT:
                output+=allocated
                most_recent=max(most_recent,value.st_mtime)
            else:
                kind="Recovery data" if row["role"]==RECOVERY else "Engine temporary"
                candidate=not waiting and job["state"] in ("Completed","Output removed","Partial removed")
                rows.append(Item(path.name,str(path),kind,allocated,value.st_mtime,id,candidate))
                totals[kind]+=allocated
        if output:
            kind={"Archive":"Extracted content","Conversion":"Converted media","Media":"Downloaded media","Torrent":"Torrent content"}.get(
                job["kind"],"Archives" if category(named)=="Archives" else "Completed files")
            rows.append(Item(named,str(final),kind,output,most_recent,id,False))
            totals[kind]+=output
        elif final and job["state"]=="Completed" and not own:
            contribute(named,final,"Legacy output (read only)",id)
        contribute(named,stage(job),"Unverified workspaces",id)
    contribute("Installed engines",HOME,"Installed engines")
    for path in db.root.glob("queue*"):
        contribute(path.name,path,"Library database and logs")
    for folder in [db.root,HOME,*[Path(row["dest"]) for row in records],*(Path(item.path) for item in rows)]:
        drive=Path(folder).anchor
        if not drive or drive in drives:continue
        try:drives[drive]=shutil.disk_usage(drive)
        except OSError:drives[drive]=None
    return rows,dict(totals),drives
