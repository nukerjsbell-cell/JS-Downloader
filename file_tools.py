import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from engines import HIDDEN
from processes import execute
from storage import hash_file,unused,stage
import hashlib
from transfer import available,check,Issue

def signature(path,stop):
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    # Supply the path on stdin as JSON. Only the fixed program below is parsed as PowerShell.
    cmd="$p=[Console]::In.ReadToEnd() | ConvertFrom-Json; $s=Get-AuthenticodeSignature -LiteralPath $p.path; [Console]::WriteLine([string]$s.Status); if($s.SignerCertificate){[Console]::WriteLine($s.SignerCertificate.Subject)}"
    code,data=execute([shell,"-NoProfile","-NonInteractive","-Command",cmd],stop,stdin=json.dumps({"path":str(path)}).encode("ascii"),timeout=60)
    if code: raise ValueError("Windows could not inspect this signature.")
    return data.decode(errors="replace").strip()

def defender(path,stop):
    roots=[Path(os.environ["ProgramFiles"])/"Windows Defender"/"MpCmdRun.exe"]
    platform=Path(os.environ["ProgramData"])/"Microsoft/Windows Defender/Platform"
    roots=sorted(platform.glob("*/MpCmdRun.exe"),reverse=True)+roots
    tool=next((p for p in roots if p.is_file()),None)
    if not tool: raise ValueError("Microsoft Defender's command-line scanner is unavailable.")
    code,_=execute([tool,"-Scan","-ScanType","3","-File",path,"-DisableRemediation"],stop,timeout=3600)
    return "Defender finished the requested scan with exit code 0." if code==0 else f"Defender returned {code}. Review Windows Security for detection or scan errors."

def move_completed(db,id,folder,stop):
    j=db.get(id)
    source=Path(j["final"])
    if j["state"]!="Completed" or not source.is_file():
        raise ValueError("Choose a completed single-file output.")
    if source.parent.resolve()==Path(folder).resolve():
        return str(source)
    target=Path(folder)
    if not db.audit_update(j,"Completed","Moving","Copying and verifying the completed file."):
        raise ValueError("Another operation is already checking or moving this output.")
    try:
        return copy_verified(db,j,source,target,stop)
    except Issue as exc:
        if exc.state=="Integrity failed": db.audit_update(j,"Moving","Integrity failed",str(exc))
        raise
    finally:
        db.audit_update(j,"Moving","Completed","Original location retained.")

def copy_verified(db,j,source,target,stop):
    id=j["id"]
    available(target,source.stat().st_size)
    original=source.stat()
    with tempfile.TemporaryDirectory(dir=target) as temp:
        copy=Path(temp)/"moving.part"
        with source.open("rb") as inp,copy.open("xb") as out:
            while data:=inp.read(1024*1024):
                check(stop)
                out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if hash_file(copy,check=lambda:check(stop))!=j["sha"]:
            raise Issue("Integrity failed","Source differs from the recorded completion hash. Move cancelled.")
        dest=unused(target/source.name)
        copy.rename(dest)
        db.update(id,state="Completed",final=str(dest),dest=str(target),message="Moved and verified.")
        # A crash after publication can leave the old copy. Never remove an edited file.
        current=source.stat()
        if (current.st_ino,current.st_size,current.st_mtime_ns)==(original.st_ino,original.st_size,original.st_mtime_ns):
            source.unlink()
        return str(dest)

