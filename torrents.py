"""Create v1 metadata for one user-selected file and inspect local descriptors."""
import hashlib
import os
from pathlib import Path
import tempfile
from engines import locate
from processes import execute
from storage import check_url
from transfer import check,Issue

def encode(value):
    if isinstance(value,dict):
        return b"d"+b"".join(encode(key)+encode(value[key]) for key in sorted(value))+b"e"
    if isinstance(value,int):
        return b"i"+str(value).encode()+b"e"
    if isinstance(value,str):
        value=value.encode("utf8")
    return str(len(value)).encode()+b":"+value

def create(source,output,announce,private,stop):
    check_url(announce)
    source,output=Path(source),Path(output)
    before=source.stat()
    piece_size=256*1024
    while before.st_size//piece_size>10000: piece_size*=2
    pieces=bytearray()
    with source.open("rb") as stream:
        while chunk:=stream.read(piece_size):
            check(stop)
            pieces.extend(hashlib.sha1(chunk).digest())
    after=source.stat()
    if (before.st_mtime_ns,before.st_size)!=(after.st_mtime_ns,after.st_size):
        raise ValueError("The source changed during torrent creation.")
    info={"length":before.st_size,"name":source.name,"piece length":piece_size,"pieces":bytes(pieces)}
    if private: info["private"]=1
    with tempfile.NamedTemporaryFile(dir=output.parent,delete=False) as tmp:
        path=Path(tmp.name)
        tmp.write(encode({"announce":announce,"created by":"JS Downloader","info":info}))
        tmp.flush()
        os.fsync(tmp.fileno())
    try: path.rename(output)
    finally: path.unlink(missing_ok=True)
    return str(output)

def describe(path,stop):
    exe=locate("aria2")
    if not exe: raise Issue("Failed","Install aria2 in Engine manager.")
    code,data=execute([exe,"--no-conf","--show-files=true","--",Path(path).absolute()],stop,cap=2*1024**2,timeout=40)
    if code: raise Issue("Failed","The torrent descriptor could not be read.")
    return data.decode("utf-8",errors="replace")

