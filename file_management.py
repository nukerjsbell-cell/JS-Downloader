"""Ownership, queue coordination, and transactional file-removal receipts."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import uuid

from storage import clean_name, protect, stage
import windows_files as win

OUTPUT = "Output"
RECOVERY = "HTTP checkpoint"
TEMP = "Engine temporary"
LIVE = "Present"

@dataclass
class Report:
    succeeded: list[str] = field(default_factory=list)
    skipped: list[tuple[str,str]] = field(default_factory=list)
    cancelled: bool = False
    hidden: list[str] = field(default_factory=list)

def record_tuple(job,path,role,stamp,digest,status=LIVE):
    return job,str(path),win.key(path),role,stamp.identity,stamp.bytes,stamp.modified,digest,status

def observed(path):
    try:return win.inspect(path)
    except (OSError,ValueError):return None

def publishing(db,job,part,target,digest,members=None):
    """Store candidate identities before renaming. Older/unverifiable files stay read-only."""
    rows=[]
    if members is not None:
        for relative,written,stamp in members:
            if stamp:
                rows.append(record_tuple(job["id"],target/relative,OUTPUT,stamp,written,"Publishing"))
    elif stamp:=observed(part):
        rows.append(record_tuple(job["id"],target,OUTPUT,stamp,digest,"Publishing"))
    with db.lock,db.db:
        db.db.execute("update jobs set sha=?,final=? where id=?",(digest,str(target),job["id"]))
        db.db.execute("delete from file_manifest where job=? and role=?",(job["id"],OUTPUT))
        db.db.executemany("insert into file_manifest values(?,?,?,?,?,?,?,?,?)",rows)

def published(db,id):
    with db.lock,db.db:
        db.db.execute("update file_manifest set availability=? where job=? and availability='Publishing'",(LIVE,id))
        db.db.execute("delete from file_manifest where job=? and role=?",(id,RECOVERY))
    for row in db.rows("select path,pathkey from file_manifest where job=? and role=?",(id,TEMP)):
        if not Path(row["path"]).exists():
            db.write("delete from file_manifest where job=? and pathkey=?",(id,row["pathkey"]))

def track_new_partial(db,job,path):
    if stamp:=observed(path):
        db.write("insert or ignore into file_manifest values(?,?,?,?,?,?,?,?,?)",
                 record_tuple(job["id"],path,RECOVERY,stamp,"","Writing"))

def seal_partial(db,id):
    for row in db.rows("select * from file_manifest where job=? and role=?",(id,RECOVERY)):
        stamp=observed(row["path"])
        if stamp and stamp.identity==row["identity"] and row["availability"] in ("Writing","Present"):
            db.write("update file_manifest set bytes=?,modified=?,availability=? where job=? and pathkey=?",
                     (stamp.bytes,stamp.modified,LIVE,id,row["pathkey"]))

def track_engine_file(db,job,filepath):
    """Accept only a concrete path reported by the engine in its newly created workspace."""
    path=Path(filepath)
    container=stage(job).absolute()
    if not path.is_absolute() or not path.is_relative_to(container):
        return
    if stamp:=observed(path):
        row=record_tuple(job["id"],path,TEMP,stamp,"")
        db.write("""insert into file_manifest values(?,?,?,?,?,?,?,?,?)
                    on conflict(job,pathkey) do update set bytes=excluded.bytes,modified=excluded.modified
                    where file_manifest.identity=excluded.identity and file_manifest.availability='Present'""",row)

def track_engine_paths(db,job,paths,previous):
    for path in paths:
        if path not in previous or db.rows("select 1 from file_manifest where job=? and pathkey=?",(job["id"],win.key(path))):
            track_engine_file(db,job,path)

def timeline(db,include_hidden=False):
    return db.jobs(include_hidden=include_hidden)

def related(db,ids,associations=True):
    jobs={j["id"]:j for j in timeline(db,True)}
    result={id for id in ids if id in jobs}
    if not associations:return result
    meta={id:json.loads(j["opts"]) for id,j in jobs.items()}
    while True:
        groups={meta[id].get("group") for id in result}-{None,""}
        outputs={win.key(jobs[id]["final"]) for id in result if jobs[id]["final"]}
        members=set()
        for id,j in jobs.items():
            if j["kind"]!="Archive":continue
            paths={win.key(r[0]) for r in meta[id].get("volumes",[]) if r}
            try:paths.add(win.key(protect(j["secret"],True)))
            except (OSError,ValueError):pass
            if id in result:
                members.update(k for k,other in jobs.items() if other["final"] and win.key(other["final"]) in paths)
            elif paths & outputs:
                members.add(id)
        members.update(id for id,opts in meta.items() if opts.get("group") in groups)
        if not (members-result):return result
        result.update(members)

def list_files(db,ids):
    result=[]
    for id in ids:
        result.extend(db.rows("select * from file_manifest where job=? and availability in ('Present','Writing') order by lower(path)",(id,)))
    return sorted(result,key=lambda r:(r["role"]!=OUTPUT,r["pathkey"]))

def referenced(db,row):
    key=row["pathkey"]
    for other in db.rows("select job from file_manifest where job<>? and (identity=? or pathkey=?) and availability in ('Present','Publishing','Writing')",
                         (row["job"],row["identity"],key)):
        return True
    for job in db.jobs(include_hidden=True):
        if job["id"]==row["job"]:continue
        final=job["final"]
        if final and job["state"]!="Output removed":
            saved=Path(final)
            candidate=Path(row["path"])
            if win.key(saved)==key or win.key(candidate).startswith(win.key(saved).rstrip("\\")+"\\"):
                return True
        if job["kind"] in ("Archive","Conversion","Torrent","Metalink") and job["state"]!="Output removed":
            opts=json.loads(job["opts"])
            try:source=protect(job["secret"],True)
            except (OSError,ValueError):
                raise win.SafetyError("Another input is unreadable, so shared ownership could not be checked.") from None
            inputs=[source,opts.get("extra_audio") or "",opts.get("subtitle") or ""]
            inputs.extend(r[0] for r in opts.get("volumes",[]) if r)
            for value in inputs:
                if not value:continue
                if win.key(value)==key:return True
                path=Path(value)
                if not path.is_absolute() or not path.drive or path.drive.startswith("\\\\"):
                    continue
                try:
                    if win.key(path.resolve(strict=True))==key:return True
                except (OSError,ValueError):
                    continue
    return False

def verify_locked(row,stamp,stream,db,stop):
    if stamp.identity!=row["identity"]:
        raise win.SafetyError("An external file replaced the recorded output.")
    if row["availability"]!="Present" or (stamp.bytes,stamp.modified)!=(row["bytes"],row["modified"]):
        raise win.SafetyError("The file changed after its last recorded checkpoint.")
    if row["digest"] and win.digest(stream,stop)!=row["digest"]:
        raise win.SafetyError("The file no longer matches its published SHA-256.")
    if row["role"]==RECOVERY:
        from transfer import check
        for block in db.blocks(row["job"]):
            check(stop)
            stream.seek(block["start"])
            data=stream.read(block["size"])
            if len(data)!=block["size"] or hashlib.sha256(data).hexdigest()!=block["hash"]:
                raise win.SafetyError("The retained bytes do not match their checkpoint hashes.")

def protect_path(db,path):
    path=win.path_from(path)
    forbidden=(db.root,os.environ.get("SystemRoot"),os.environ.get("ProgramFiles"),os.environ.get("ProgramFiles(x86)"))
    for place in forbidden:
        if place and (win.key(path)==win.key(place) or win.key(path).startswith(win.key(place).rstrip("\\")+"\\")):
            raise win.SafetyError("The file is inside a protected application or Windows directory.")
    if any(component.casefold() in ("$recycle.bin","system volume information") for component in path.parts):
        raise win.SafetyError("Windows system storage is protected.")
    return path

@contextmanager
def exclusive(queue,id,stop):
    """Pause a live worker, wait outside the queue lock, and reserve its job."""
    from queue_service import ACTIVE, READY
    from transfer import check
    db=queue.db
    with queue.lock:
        if id in queue.file_busy:
            raise win.SafetyError("Another file operation is already using this transfer.")
        queue.file_busy.add(id)
        try:
            state=db.get(id)["state"]
            if state in ("Moving","Relocating"):
                raise win.SafetyError("Finish the existing relocation first.")
            worker=queue.running.get(id)
            if worker and worker[1].is_alive():
                queue.pause(id)
                worker[0].set()
            elif state in READY:
                queue.pause(id)
            elif state in ACTIVE or state=="Pausing":
                raise win.SafetyError("Wait for the current integrity check to finish.")
        except BaseException:
            queue.file_busy.discard(id)
            raise
    try:
        if worker:
            while worker[1].is_alive():
                check(stop)
                worker[1].join(.15)
        check(stop)
        yield db.get(id)
    finally:
        with queue.lock:
            queue.file_busy.discard(id)

def hide(queue,ids,stop,completed_only=False):
    db=queue.db
    batch=uuid.uuid4().hex
    report=Report()
    from transfer import Stopped
    for id in ids:
        try:
            with exclusive(queue,id,stop) as job:
                if completed_only and list_files(db,[id]):
                    raise win.SafetyError("One or more recorded files remain.")
                db.write("insert or ignore into hidden_history values(?,?,?)",(id,batch,time.time()))
                report.succeeded.append(job["name"])
                report.hidden.append(id)
        except Stopped:
            report.cancelled=True
            break
        except (OSError,ValueError) as exc:
            report.skipped.append((db.get(id)["name"],str(exc)))
    return report

def undo(db):
    batch=db.rows("select batch from hidden_history order by at desc limit 1")
    if not batch:return 0
    with db.lock,db.db:
        return db.db.execute("delete from hidden_history where batch=?",(batch[0]["batch"],)).rowcount

def settle_delete(db,row,reason,token=None):
    with db.lock,db.db:
        db.db.execute("update file_manifest set availability='Removed' where job=? and pathkey=?",(row["job"],row["pathkey"]))
        if row["role"] in (RECOVERY,TEMP):
            db.db.execute("update jobs set state='Partial removed',message=?,next=0 where id=? and state not in ('Completed','Output removed')",(reason,row["job"]))
            if row["role"]==RECOVERY:
                db.db.execute("delete from blocks where job=?",(row["job"],))
                db.db.execute("update jobs set done=0 where id=? and state='Partial removed'",(row["job"],))
        else:
            db.db.execute("update jobs set state='Output removed',message=?,next=0 where id=?",(reason,row["job"]))
        db.log_event(row["job"],"Files removed",reason)
        if token:
            db.db.execute("delete from file_journal where token=?",(token,))

def journal(db,row,temp,mode):
    token=uuid.uuid4().hex
    db.write("insert into file_journal values(?,?,?,?,?,?,?)",(token,row["job"],row["path"],str(temp),row["identity"],mode,time.time()))
    return token

def restore_staged(db,entry):
    original,temp=Path(entry["path"]),Path(entry["temporary"])
    with win.locked(temp,mutate=True) as (handle,_,stamp):
        if stamp.identity!=entry["identity"]:
            raise win.SafetyError("The recovery copy has an unexpected identity.")
        with win.parents(original):
            win.rename_open(handle,original)
    db.write("delete from file_journal where token=?",(entry["token"],))
    if entry["mode"]=="Recycle":
        try:temp.parent.rmdir()
        except OSError:pass

def interrupted(db,token=None):
    rows=db.rows("select * from file_journal where token=?",(token,)) if token else db.rows("select * from file_journal order by created")
    for entry in rows:
        try:
            original=observed(entry["path"])
            if entry["mode"]=="Rename":
                manifest=db.rows("select 1 from file_manifest where job=? and pathkey=? and identity=? and availability='Present'",
                                 (entry["job"],win.key(entry["temporary"]),entry["identity"]))
                if manifest:
                    db.write("delete from file_journal where token=?",(entry["token"],))
                    continue
            if original and original.identity==entry["identity"]:
                db.write("delete from file_journal where token=?",(entry["token"],))
            elif entry["temporary"] and observed(entry["temporary"]):
                restore_staged(db,entry)
            else:
                db.update(entry["job"],state="Removal interrupted",
                          message="A previous removal could not be confirmed. Check the Recycle Bin and original path.")
        except (OSError,ValueError):
            db.update(entry["job"],state="Removal interrupted",
                      message="A recovery copy could not be restored. Review it in Associated files.")
    return db.rows("select * from file_journal order by created")

def erase_one(db,row,permanent,stop):
    from transfer import check
    path=protect_path(db,row["path"])
    if referenced(db,row):
        raise win.SafetyError("Another job references this file. It was kept.")
    if not permanent:win.recycle_preflight(path)
    temp=None
    token=None
    try:
        with win.locked(path,mutate=True) as (handle,stream,stamp):
            verify_locked(row,stamp,stream,db,stop)
            check(stop)
            if permanent:
                token=journal(db,row,"","Permanent")
                win.delete_open(handle)
            else:
                folder=path.parent/(".jsd-recycle-"+uuid.uuid4().hex)
                folder.mkdir()
                temp=folder/path.name
                token=journal(db,row,temp,"Recycle")
                with win.parents(temp):
                    win.rename_open(handle,temp)
        if temp is not None:
            # The shell processes only this isolated, identity-checked file.
            with win.parents(temp):
                if win.inspect(temp).identity!=row["identity"]:
                    raise win.SafetyError("The staged file changed before recycling.")
                win.recycle(temp)
        elif observed(path):
            raise win.SafetyError("Windows did not finish deleting the selected file.")
        settle_delete(db,row,"Permanently deleted." if permanent else "Moved to the Windows Recycle Bin.",token)
    except BaseException:
        if token:
            interrupted(db,token)
        raise
    finally:
        if temp is not None:
            try:temp.parent.rmdir()
            except OSError:pass

def delete(queue,rows,permanent,remove_history,history_ids,stop,progress=lambda i,n,p:None):
    from transfer import Stopped
    db=queue.db
    report=Report()
    groups={}
    for row in rows:
        groups.setdefault(row["job"],[]).append(row)
    attempted=0
    history_batch=uuid.uuid4().hex
    for id,files in groups.items():
        try:
            with exclusive(queue,id,stop):
                job_failed=False
                for row in files:
                    attempted+=1
                    progress(attempted,len(rows),Path(row["path"]).name)
                    try:
                        latest=db.rows("select * from file_manifest where job=? and pathkey=?",(id,row["pathkey"]))
                        if not latest or latest[0]["identity"]!=row["identity"] or latest[0]["availability"]!=LIVE:
                            raise win.SafetyError("The file changed since it was selected.")
                        current=latest[0]
                        if row["availability"]==LIVE and (current["bytes"],current["modified"])!=(row["bytes"],row["modified"]):
                            raise win.SafetyError("The file changed since it was selected.")
                        erase_one(db,current,permanent,stop)
                        report.succeeded.append(row["path"])
                    except (OSError,ValueError) as exc:
                        report.skipped.append((row["path"],str(exc)))
                        job_failed=True
                if remove_history and id in history_ids and not job_failed:
                    db.write("insert or ignore into hidden_history values(?,?,?)",(id,history_batch,time.time()))
                    report.hidden.append(id)
        except Stopped:
            report.cancelled=True
            break
        except (OSError,ValueError) as exc:
            report.skipped.extend((r["path"],str(exc)) for r in files)
    return report
