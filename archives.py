import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
import zipfile
from engines import locate
from processes import execute
from storage import clean_name, protect, stage
from transfer import Issue, available, check, publish
from queue_service import artifact_hash

GIB = 1024**3
DEFAULT_GIB = 250
DEFAULT_COUNT = 20000
DEFAULT_RATIO = 1000

def volume(name):
    for pattern in (r"(.+)\.part(\d+)\.rar",r"(.+\.(?:zip|7z))\.(\d+)"):
        if m:=re.fullmatch(pattern,name,re.I):
            return m[1],int(m[2])
    return None

def member(name):
    # Require ordinary relative Windows paths and ordinary, losslessly representable names.
    path = PureWindowsPath(name)
    parts = re.split(r"[/\\]",name.rstrip("/\\"))
    if path.anchor or not parts or any(p in ("",".","..") or clean_name(p)!=p for p in parts):
        raise Issue("Failed","Archive contains an unsafe or ambiguous Windows path.")
    return Path(*parts)

def validate(entries,free,policy=None,source_size=None):
    policy=policy or {}
    count=int(policy.get("archive_count",DEFAULT_COUNT))
    limit=int(policy.get("archive_gib",DEFAULT_GIB))
    ratio=int(policy.get("archive_ratio",DEFAULT_RATIO))
    if len(entries)>count:
        raise Issue("Needs attention",f"The archive exceeds the configured {count:,}-entry safety limit.")
    keys=set()
    total=0
    for name,size,isdir in entries:
        key=str(member(name)).casefold()
        if key in keys:
            raise Issue("Failed","Archive contains conflicting file names.")
        keys.add(key)
        total+=size
    if total>limit*GIB:
        raise Issue("Needs attention",f"Estimated output exceeds the configured {limit:,} GiB extraction limit.")
    if source_size and ratio and total>=GIB and total/source_size>ratio:
        raise Issue("Needs attention",f"Estimated extraction ratio is {total/source_size:,.0f}:1. Review this archive and the configured safety threshold.")
    available(free,total)
    return total

def extract(db,job,stop,prefs):
    source=Path(protect(job["secret"],True))
    if (vol:=volume(source.name)) and vol[1]!=1 and not json.loads(job["opts"]).get("volumes"):
        raise Issue("Failed","Select the first archive volume. Keep all volumes together.")
    folder=stage(job)
    folder.mkdir(parents=True,exist_ok=True)
    opts=json.loads(job["opts"])
    password=protect(opts["password"],True) if opts.get("password") else ""
    policy={key:db.setting(key,default) for key,default in (("archive_count",DEFAULT_COUNT),("archive_gib",DEFAULT_GIB),("archive_ratio",DEFAULT_RATIO))}
    if opts.get("volumes"):
        compressed=sum(Path(record[0]).stat().st_size for record in opts["volumes"])
    elif part:=volume(source.name):
        compressed=sum(p.stat().st_size for p in source.parent.iterdir() if (candidate:=volume(p.name)) and candidate[0].casefold()==part[0].casefold() and p.is_file())
    else:
        compressed=source.stat().st_size
    written=0
    db.update(job["id"],state="Extracting",done=0,total=-1,message="Inspecting archive")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        if opts.get("volumes"):
            inputs = Path(tmp)/"volumes"
            inputs.mkdir()
            for actual,name,digest in opts["volumes"]:
                check(stop)
                if clean_name(name)!=name or not volume(name):
                    raise Issue("Failed","Invalid recorded volume name.")
                path=Path(actual)
                if artifact_hash(path,stop)!=digest:
                    raise Issue("Integrity failed","A package volume changed after download.")
                target=inputs/name
                try:
                    os.link(path,target)
                except OSError:
                    with path.open("rb") as inp,target.open("xb") as out:
                        while data:=inp.read(1024*1024):
                            check(stop)
                            available(inputs,len(data))
                            out.write(data)
                if volume(name)[1]==1:
                    source=target
        output=Path(tmp)/"contents"
        output.mkdir()
        def writer(path,size):
            nonlocal written
            target=output/member(path)
            target.parent.mkdir(parents=True,exist_ok=True)
            out=target.open("xb")
            count=0
            def put(chunk):
                nonlocal count,written
                check(stop)
                if count+len(chunk)>size:
                    raise Issue("Failed","Archive exceeded a declared file size.")
                available(output,len(chunk))
                out.write(chunk)
                count+=len(chunk)
                written+=len(chunk)
            return out,put,lambda:count==size
        if source.suffix.lower()==".zip":
            try:
                with zipfile.ZipFile(source) as z:
                    files=z.infolist()
                    total=validate([(i.filename,i.file_size,i.is_dir()) for i in files],output,policy,compressed)
                    db.update(job["id"],total=total,message="Checking CRC while extracting")
                    for i in files:
                        check(stop)
                        mode=stat.S_IFMT(i.external_attr>>16)
                        if mode not in (0,stat.S_IFREG,stat.S_IFDIR) or i.external_attr & 0x400:
                            raise Issue("Failed","Archive links and special entries are unsupported.")
                        if i.is_dir():
                            (output/member(i.filename)).mkdir(parents=True,exist_ok=True)
                            continue
                        with z.open(i,pwd=password.encode() or None) as src:
                            out,put,complete=writer(i.filename,i.file_size)
                            with out:
                                while chunk:=src.read(262144):
                                    put(chunk)
                            if not complete():
                                raise Issue("Integrity failed","Archive member is incomplete.")
                        db.update(job["id"],done=written)
            except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as exc:
                raise Issue("Failed","Could not verify ZIP data or password.") from exc
        else:
            exe=locate("7-Zip")
            if not exe:
                raise Issue("Failed","Install 7-Zip in Engine manager.")
            inp=(password+"\n").encode() if password else None
            common=[str(exe),"l","-slt","-ba","-sccUTF-8","-spd","--",str(source)]
            code,listing=execute(common,stop,stdin=inp,timeout=120)
            if code:
                raise Issue("Failed","7-Zip could not list the archive. Check the password and all volumes.")
            records=[]
            for item in re.split(r"\r?\n\r?\n",listing.decode("utf-8","strict").strip()):
                fields=dict(line.split(" = ",1) for line in item.splitlines() if " = " in line)
                if "Path" not in fields or not fields.get("Size","").isdigit():
                    raise Issue("Failed","This archive listing cannot be verified safely.")
                if any(fields.get(k) for k in ("Symbolic Link","Hard Link","Alternate Stream")) or fields.get("Anti")=="+":
                    raise Issue("Failed","Archive contains a link or special entry.")
                records.append((fields["Path"],int(fields["Size"]),fields.get("Folder")=="+" or fields.get("Attributes","").startswith("D")))
            total=validate(records,output,policy,compressed)
            db.update(job["id"],total=total,message="Testing archive integrity")
            code,_=execute([exe,"t","-bd","-bso0","--",source],stop,timeout=3600,stdin=inp)
            if code:
                raise Issue("Integrity failed","Archive integrity test failed. Check all volumes and the password.")
            for name,size,isdir in records:
                check(stop)
                if isdir:
                    (output/member(name)).mkdir(parents=True,exist_ok=True)
                    continue
                out,put,complete=writer(name,size)
                with out:
                    code,_=execute([exe,"x","-so","-spd","-bd","--",source,name],stop,sink=put,stdin=inp,timeout=3600)
                if code or not complete():
                    raise Issue("Integrity failed","Could not verify extracted archive member.")
                db.update(job["id"],done=written)
        members=[]
        digest=artifact_hash(output,stop,members)
        check(stop)
        publish(db,job,output,digest,members)

