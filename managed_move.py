"""Verified moves for single-file outputs, including copy-verify across volumes."""
import hashlib
import os
from pathlib import Path
import tempfile

from file_management import (OUTPUT,Report,exclusive,interrupted,journal,list_files,observed,
                             protect_path,record_tuple,referenced,verify_locked)
from storage import clean_name,unused
from transfer import Stopped,check,available
import windows_files as win

def commit_move(db,row,source,destination,stamp):
    with db.lock,db.db:
        db.db.execute("delete from file_manifest where job=? and pathkey=?",(row["job"],row["pathkey"]))
        db.db.execute("insert into file_manifest values(?,?,?,?,?,?,?,?,?)",
                      record_tuple(row["job"],destination,row["role"],stamp,row["digest"]))
        db.db.execute("update jobs set final=?,dest=?,name=?,message=? where id=? and final=?",
                      (str(destination),str(destination.parent),destination.name,"Moved and verified.",row["job"],str(source)))
        db.log_event(row["job"],"Files moved","Verified output was moved.")

def move(queue,id,folder,stop,new_name=None):
    db=queue.db
    if db.get(id)["state"]!="Completed":
        raise win.SafetyError("The transfer has no completed output to move.")
    with exclusive(queue,id,stop) as job:
        rows=[r for r in list_files(db,[id]) if r["role"]==OUTPUT]
        if job["state"]!="Completed" or len(rows)!=1 or rows[0]["path"]!=job["final"]:
            raise win.SafetyError("Choose a completed single-file output with a verified manifest.")
        row=rows[0]
        source=protect_path(db,row["path"])
        if referenced(db,row):
            raise win.SafetyError("Another job references this file.")
        if new_name is not None:
            if clean_name(new_name)!=new_name or not new_name:
                raise win.SafetyError("Enter a valid Windows filename.")
            target=protect_path(db,Path(folder)/new_name)
        else:
            target=protect_path(db,Path(folder)/source.name)
            if source.parent!=target.parent:
                target=unused(target)
        if win.key(source)==win.key(target):
            return str(source)
        if win.movable_on_same_volume(source,target):
            return rename(db,row,source,target,stop)
        return copy_across(db,row,source,target,stop)

def rename(db,row,source,target,stop):
    token=None
    try:
        with win.locked(source,mutate=True) as (handle,stream,initial):
            verify_locked(row,initial,stream,db,stop)
            check(stop)
            with win.parents(target):
                token=journal(db,row,target,"Rename")
                win.rename_open(handle,target)
                updated=win.stamp_info(win.ensure_path(handle,target))
                commit_move(db,row,source,target,updated)
                db.write("delete from file_journal where token=?",(token,))
    except BaseException:
        if token:
            interrupted(db,token)
        raise
    return str(target)

def copy_across(db,row,source,target,stop):
    available(target.parent,row["bytes"])
    with win.locked(source,mutate=True) as (original,stream,initial):
        verify_locked(row,initial,stream,db,stop)
        with tempfile.TemporaryDirectory(dir=target.parent,prefix=".jsd-move-") as folder:
            staging=Path(folder)/"data"
            stream.seek(0)
            with staging.open("xb") as out:
                while data:=stream.read(1024*1024):
                    check(stop)
                    out.write(data)
                out.flush()
                os.fsync(out.fileno())
            with win.locked(staging,mutate=True) as (copy,destination,_):
                if win.digest(destination,stop)!=row["digest"]:
                    raise win.SafetyError("The copied data failed SHA-256 verification.")
                check(stop)
                with win.parents(target):
                    win.rename_open(copy,target)
                    updated=win.stamp_info(win.ensure_path(copy,target))
                    # Leave the original intact if committing the new location fails.
                    commit_move(db,row,source,target,updated)
            try:
                win.delete_open(original)
            except OSError:
                db.update(row["job"],message="Moved and verified. Windows retained an original copy.")
    return str(target)

def verify(queue,ids,stop,progress=lambda i,n,p:None):
    from queue_service import artifact_hash
    from transfer import check
    db=queue.db
    report=Report()
    for i,id in enumerate(ids,1):
        job=db.get(id)
        progress(i,len(ids),job["name"])
        try:
            if job["state"]!="Completed":
                raise win.SafetyError("Only completed outputs can be verified.")
            with exclusive(queue,id,stop) as job:
                if job["state"]!="Completed" or not job["sha"] or not job["final"]:
                    raise win.SafetyError("A complete published checksum is unavailable.")
                path=protect_path(db,job["final"])
                rows=[r for r in list_files(db,[id]) if r["role"]==OUTPUT]
                if rows:
                    rel=hashlib.sha256()
                    order=sorted(rows,key=lambda r:Path(r["path"]))
                    for row in order:
                        check(stop)
                        path_to_keep=protect_path(db,row["path"])
                        with win.locked(path_to_keep) as (_,stream,stamp):
                            verify_locked(row,stamp,stream,db,stop)
                        if path.is_dir():
                            relative=path_to_keep.relative_to(path).as_posix()
                            rel.update(relative.encode()+b"\x00"+bytes.fromhex(row["digest"]))
                    if path.is_dir() and rel.hexdigest()!=job["sha"]:
                        raise win.SafetyError("The recorded package manifest does not cover the complete published output.")
                elif artifact_hash(path,stop)!=job["sha"]:
                    raise win.SafetyError("The legacy result no longer matches its checksum.")
                report.succeeded.append(job["name"])
        except Stopped:
            report.cancelled=True
            break
        except (OSError,ValueError) as exc:
            report.skipped.append((job["name"],str(exc)))
    return report

def bulk_move(queue,ids,folder,stop,progress=lambda i,n,p:None):
    report=Report()
    for i,id in enumerate(ids,1):
        job=queue.db.get(id)
        progress(i,len(ids),job["name"])
        try:
            report.succeeded.append(move(queue,id,folder,stop))
        except Stopped:
            report.cancelled=True
            break
        except (OSError,ValueError) as exc:
            report.skipped.append((job["name"],str(exc)))
    return report
