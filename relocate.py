from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import tempfile
from storage import stage
from transfer import available,check,Issue

def move_paused(queue,id,new_dest,stop):
    db=queue.db
    with queue.lock:
        if id in queue.file_busy:
            raise ValueError("A file operation is using this transfer.")
        j=db.get(id)
        if j["kind"]!="HTTP" or j["state"]!="Paused" or j["final"]:
            raise ValueError("Pause a direct transfer before moving its partial file.")
        old_dir=stage(j)
        new_dir=stage(dict(j,dest=new_dest))
        if old_dir==new_dir:return str(new_dir)
        if new_dir.exists():raise ValueError("The target already has a staging directory for this job.")
        db.update(id,state="Relocating",message="Copying verified partial ranges")
    old_part=old_dir/"transfer.part"
    try:
        available(Path(new_dest),j["done"])
        from file_management import RECOVERY,LIVE,observed,record_tuple
        import windows_files as win
        with ExitStack() as stack:
            original=stack.enter_context(win.locked(old_part,mutate=True)) if old_part.exists() else None
            with tempfile.TemporaryDirectory(dir=new_dest) as tmp:
                directory=Path(tmp)/"staging"
                directory.mkdir()
                if original:
                    _,src,_=original
                    with (directory/"transfer.part").open("xb") as dst:
                        for block in db.blocks(id):
                            check(stop)
                            src.seek(block["start"])
                            data=src.read(block["size"])
                            if len(data)!=block["size"] or hashlib.sha256(data).hexdigest()!=block["hash"]:
                                raise Issue("Integrity failed","A saved block failed verification during relocation.")
                            dst.seek(block["start"])
                            dst.write(data)
                        dst.flush()
                        os.fsync(dst.fileno())
                    with (directory/"transfer.part").open("rb") as dst:
                        for block in db.blocks(id):
                            check(stop)
                            dst.seek(block["start"])
                            if hashlib.sha256(dst.read(block["size"])).hexdigest()!=block["hash"]:
                                raise Issue("Integrity failed","Copied data differs from its checkpoint.")
                elif j["done"]:
                    raise ValueError("Reconnect the drive that contains the partial file.")
                check(stop)
                directory.rename(new_dir)
            stamp=observed(new_dir/"transfer.part")
            with db.lock,db.db:
                known=db.db.execute("select identity from file_manifest where job=? and role=?",(id,RECOVERY)).fetchone()
                db.db.execute("update jobs set dest=?,state='Paused',message=? where id=?",
                              (str(Path(new_dest)),"Partial file moved and verified.",id))
                db.log_event(id,"Paused","Partial file moved and verified.")
                if original and known and known["identity"]==original[2].identity:
                    db.db.execute("delete from file_manifest where job=? and role=?",(id,RECOVERY))
                    if stamp:
                        path=new_dir/"transfer.part"
                        db.db.execute("insert into file_manifest values(?,?,?,?,?,?,?,?,?)",record_tuple(id,path,RECOVERY,stamp,"",LIVE))
            if original and (j["done"] or known and known["identity"]==original[2].identity):
                try:win.delete_open(original[0])
                except OSError:db.update(id,message="Partial moved and verified. An original copy remains.")
        try: old_dir.rmdir()
        except OSError: pass
        return str(new_dir)
    except BaseException:
        if db.get(id)["state"]=="Relocating":
            db.update(id,state="Paused",message="Move interrupted. Original checkpoint location retained.")
        raise

