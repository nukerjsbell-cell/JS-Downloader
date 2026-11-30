"""Durable HTTP ranges. Files reach their visible names only after verification."""
import concurrent.futures as futures
from contextlib import contextmanager, nullcontext
import hashlib
import base64
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time
from urllib.parse import urlsplit
import requests
from urllib3.exceptions import HTTPError as TransportError
from storage import check_url, hash_file, protect, stage, unused
from http_policy import TEMPORARY, INTERVENTION, representation, retry_after, retry_delay

BLOCK = 256 * 1024
SPAN = 16 * 1024 * 1024
_hosts = {}
_cooldowns = {}
_host_lock = threading.Condition()

class Issue(Exception):
    def __init__(self, state, detail, retry_after=0, http_status=None, cooldown_only=False):
        super().__init__(detail)
        self.state = state
        self.retry_after = retry_after
        self.http_status = http_status
        self.cooldown_only = cooldown_only

class Stopped(Exception):
    pass

def check(stop):
    if stop.is_set():
        raise Stopped()

class StopEither:
    def __init__(self,job,worker):
        self.job=job
        self.worker=worker
    def is_set(self):
        return self.job.is_set() or self.worker.is_set()
    def wait(self,seconds):
        until=time.monotonic()+seconds
        while not self.is_set():
            remaining=until-time.monotonic()
            if remaining<=0:return False
            self.job.wait(min(.1,remaining))
        return True

def available(folder, need):
    if shutil.disk_usage(folder).free < need + 1024*1024:
        raise Issue("Storage paused","Free more space on the destination drive, then resume.")

@contextmanager
def host_slot(host,origin,limit,stop):
    with _host_lock:
        while True:
            check(stop)
            deadline,reason,status=_cooldowns.get(origin,(0,"",None))
            left=deadline-time.monotonic()
            if left>0:
                raise Issue("Waiting for connection",reason,left,status,cooldown_only=True)
            _cooldowns.pop(origin,None)
            if _hosts.get(host,0)<limit:
                _hosts[host]=_hosts.get(host,0)+1
                break
            _host_lock.wait(.2)
    try:
        yield
    finally:
        with _host_lock:
            _hosts[host]-=1
            if not _hosts[host]: del _hosts[host]
            _host_lock.notify_all()

class TransferSession(requests.Session):
    def resolve_redirects(self,*args,**kwargs):
        # Requests otherwise drains redirect bodies while computing Response.next.
        return iter(())

@contextmanager
def response(url, headers, stop, prefs, connection=None):
    with (nullcontext(connection) if connection is not None else TransferSession()) as session:
        session.trust_env=False
        if proxy:=prefs.get("proxy"):
            session.proxies={"http":proxy,"https":proxy}
        for _ in range(9):
            check(stop)
            check_url(url)
            target=urlsplit(url)
            origin=(target.scheme,target.hostname,target.port or (443 if target.scheme=="https" else 80))
            with host_slot(target.hostname,origin,prefs.get("host_limit",6),stop):
                request_headers={"Accept-Encoding":"identity", **headers}
                if prefs.get("login") and urlsplit(url).scheme=="https" and urlsplit(url).netloc==prefs.get("login_host"):
                    request_headers["Authorization"]="Basic "+base64.b64encode(protect(prefs["login"],True).encode()).decode()
                res = session.get(url, headers=request_headers,stream=True,allow_redirects=False,timeout=(8, prefs.get("timeout",15)))
                if res.is_redirect:
                    url = requests.compat.urljoin(url,res.headers["Location"])
                    res.close()
                    continue
                with res:
                    code = res.status_code
                    if code in (401,407):
                        raise Issue("Authentication required",f"HTTP {code}. Supply an authorized direct link.")
                    if code in (403,404,410):
                        raise Issue("Link unavailable",f"HTTP {code}. Check or replace the link.")
                    if code in TEMPORARY:
                        delay=retry_delay(prefs.get("attempt",0)+1,retry_after(res.headers.get("Retry-After","")))
                        message=f"HTTP {code} · {TEMPORARY[code]}."
                        with _host_lock:
                            now=time.monotonic()
                            for key,(expiry,_,_) in tuple(_cooldowns.items()):
                                if expiry<=now: _cooldowns.pop(key)
                            if _cooldowns.get(origin,(0,None,None))[0]<now+delay:
                                _cooldowns[origin]=(now+delay,message,code)
                        raise Issue("Waiting for connection",message,delay,code)
                    if code in INTERVENTION:
                        raise Issue("Needs attention",f"HTTP {code} · {INTERVENTION[code]}.",http_status=code)
                    if code not in (200,206,416):
                        raise Issue("Failed",f"HTTP {code}.")
                    if res.headers.get("Content-Encoding","identity").lower() != "identity":
                        raise Issue("Needs attention","The server changed the requested byte representation.")
                    yield res
                    return
        raise Issue("Failed","Too many redirects.")

def length(res):
    value = res.headers.get("Content-Length")
    if value is None:
        return -1
    if not re.fullmatch(r"\d+",value) or int(value)>2**63-1:
        raise Issue("Needs attention","Invalid content length.")
    return int(value)

def validate_range(res, a, b, total):
    if res.status_code != 206 or res.headers.get("Content-Range","").lower() != f"bytes {a}-{b}/{total}" or length(res) not in (-1,b-a+1):
        raise Issue("Needs attention","Server did not confirm the exact requested byte range. Partial data is preserved.")

def identity(url):
    return hashlib.sha256(url.encode()).hexdigest()

def direct(db, job, stop, prefs):
    id = job["id"]
    url = protect(job["secret"],True)
    opts = json.loads(job["opts"])
    prefs=dict(prefs,attempt=job["tries"])
    if opts.get("login"):
        prefs.update(login=opts["login"],login_host=opts["login_host"])
    if opts.get("mirrors") and job["tries"]:
        sources=[url]+json.loads(protect(opts["mirrors"],True))
        url=sources[job["tries"]%len(sources)]
    folder = stage(job)
    part = folder/"transfer.part"
    done = db.rows("select coalesce(sum(size),0) n from blocks where job=?",(id,))[0]["n"]
    if done and not part.exists():
        raise Issue("Storage paused","The partial file is unavailable. Reconnect its original drive.")
    folder.mkdir(exist_ok=True, parents=True)
    if not part.exists():
        with part.open("xb"):
            pass
        from file_management import track_new_partial
        track_new_partial(db,job,part)
    if job["sha"] and job["final"] and not Path(job["final"]).exists():
        with part.open("rb") as staged:
            if not opts.get("save_html") and representation({},staged.read(8192))=="HTML":
                raise Issue("Needs attention","Staged bytes contain HTML. Review the source before publishing.")
        if hash_file(part,check=lambda:check(stop)) == job["sha"]:
            check(stop)
            part.rename(job["final"])
            from file_management import published
            published(db,id)
            return
    # Checkpoints account only for bytes flushed before the database commit.
    if done and job["total"] == done and job["total"] >= 0:
        return finish(db,job,part,stop)
    if done and not job["ranged"]:
        raise Issue("Needs attention","This server did not provide a safe resume validator. Partial data is preserved. Start a separate copy to restart.")
    with response(url,{"Range":"bytes=0-0"},stop,prefs) as probe:
        ranged = probe.status_code == 206
        tag = probe.headers.get("ETag","")
        strong = bool(re.fullmatch(r'"[^"\x00-\x20]*"',tag))
        resource = identity(probe.url)
        if ranged:
            match = re.fullmatch(r"bytes 0-0/(\d+)",probe.headers.get("Content-Range",""),re.I)
            if not match:
                raise Issue("Needs attention","Invalid range probe.")
            total = int(match[1])
            if total < 1 or total > 2**63-1:
                raise Issue("Needs attention","Invalid resource size.")
            validate_range(probe,0,0,total)
            try:
                prefix=probe.raw.read(2)
            except TransportError as exc:
                raise Issue("Waiting for connection","The range probe was interrupted.") from exc
            if len(prefix)!=1:
                raise Issue("Waiting for connection","Incomplete range probe.")
        elif probe.status_code == 416 and probe.headers.get("Content-Range")=="bytes */0":
            total = 0
        elif probe.status_code == 200:
            total = length(probe)
        else:
            raise Issue("Needs attention","Server rejected the range probe.")
        if probe.status_code!=416 and representation(probe.headers,b"")=="HTML" and not opts.get("save_html"):
            raise Issue("Needs attention","The server returned a webpage. Use Resolve source to inspect links or explicitly save the HTML.")
        safe = ranged and strong
        if done and (not safe or job["total"] != total or job["etag"] != tag or (resource != job["identity"] and not opts.get("checksum"))):
            raise Issue("Needs attention","Remote file identity changed or could not be confirmed. Partial data is preserved.")
        if total>=2**32:
            import ctypes
            filesystem=ctypes.create_unicode_buffer(64)
            if ctypes.windll.kernel32.GetVolumeInformationW(str(folder.anchor),None,0,None,None,None,filesystem,64) and filesystem.value.upper() in ("FAT","FAT32"):
                raise Issue("Storage paused","This file exceeds the destination filesystem's maximum file size.")
        # File length can include sparse gaps. Reserve checks use committed bytes unless
        # this job explicitly requested full-length allocation.
        allocated=part.stat().st_size if prefs.get("preallocate") else done
        available(folder,max(0,total-allocated))
        if prefs.get("preallocate") and not done and total>0 and part.stat().st_size==0:
            with part.open("r+b") as reserve:
                reserve.truncate(total)
                reserve.flush()
                os.fsync(reserve.fileno())
        db.update(id,total=total,etag=tag if strong else "",identity=resource,ranged=int(safe),state="Downloading",recovered=max(job["recovered"],done),message="")
        if opts.get("import_part"):
            original=Path(opts["import_part"])
            if not safe or len(opts.get("checksum","")) not in (64,128):
                raise Issue("Needs attention","Browser partial import requires a strong range validator and the publisher's SHA-256 or SHA-512.")
            imported=opts["import_size"]
            if not 0 < imported <= total:
                raise Issue("Needs attention","Partial file length exceeds the server representation.")
            if done<imported:
                if original.stat().st_size!=imported:
                    raise Issue("Needs attention","The source partial file size has changed.")
                with original.open("rb") as inp,part.open("r+b",buffering=0) as out:
                    inp.seek(done)
                    out.seek(done)
                    while done<imported:
                        check(stop)
                        data=inp.read(min(BLOCK,imported-done))
                        if not data or out.write(data)!=len(data):
                            raise OSError("Incomplete partial copy.")
                        os.fsync(out.fileno())
                        db.commit_block(id,done,data,network=False)
                        done+=len(data)
                db.update(id,recovered=max(imported,job["recovered"]))
        lock = threading.Lock()
        rate = int(opts.get("limit",0))*1024
        start = time.monotonic()
        added = 0
        checkpoint = max(BLOCK,min(2*1024**2,int(prefs.get("checkpoint_kib",1024))*1024))
        shared = prefs.get("bandwidth")
        def write_stream(res,offset,end,local_stop=None):
            nonlocal added
            write_stop=StopEither(stop,local_stop) if local_stop is not None else stop
            pos = offset
            with part.open("r+b",buffering=0) as stream:
                stream.seek(offset)
                def chunks():
                    buf=bytearray()
                    try:
                        flush_at=time.monotonic()+.8
                        while True:
                            check(stop)
                            if local_stop and local_stop.is_set():
                                raise Stopped()
                            piece=res.raw.read1(min(65536,checkpoint-len(buf)),decode_content=False)
                            if not piece:
                                if buf: yield bytes(buf)
                                return
                            buf.extend(piece)
                            if len(buf)==checkpoint or len(buf)>=BLOCK and time.monotonic()>=flush_at:
                                yield bytes(buf)
                                buf.clear()
                                flush_at=time.monotonic()+.8
                    except TransportError as exc:
                        if buf: yield bytes(buf)
                        raise Issue("Waiting for connection","The connection interrupted a byte range.") from exc
                for data in chunks():
                    check(stop)
                    if local_stop and local_stop.is_set():
                        raise Stopped()
                    if pos==0 and not opts.get("save_html") and representation(res.headers,data[:8192])=="HTML":
                        raise Issue("Needs attention","The server returned a webpage. Use Resolve source or explicitly save the HTML.")
                    if end>=0 and pos+len(data)>end:
                        raise Issue("Needs attention","Response exceeded its advertised byte range.")
                    if shared and not shared.acquire(len(data),write_stop):
                        raise Stopped()
                    available(folder,len(data))
                    pending = memoryview(data)
                    while pending:
                        count = stream.write(pending)
                        if not count:
                            raise OSError("Destination stopped accepting bytes.")
                        pending = pending[count:]
                    os.fsync(stream.fileno())
                    db.commit_block(id,pos,data)
                    pos += len(data)
                    with lock:
                        added += len(data)
                        wait = added / rate - (time.monotonic()-start) if rate else 0
                    if wait>0 and write_stop.wait(wait):
                        raise Stopped()
                if end>=0 and pos!=end:
                    raise Issue("Waiting for connection","The connection ended before the advertised size.")
            return pos
        if probe.status_code == 200:
            if total < 0 and "chunked" not in probe.headers.get("Transfer-Encoding","").lower():
                raise Issue("Needs attention","The response has no verifiable end or length.")
            size = write_stream(probe,0,total)
            db.update(id,total=size)
        elif total == 0:
            pass
    if ranged and not safe:
        with response(url,{},stop,prefs) as whole:
            if whole.status_code != 200 or length(whole) not in (-1,total):
                raise Issue("Needs attention","Server cannot provide a consistent whole file.")
            write_stream(whole,0,total)
    elif safe:
        gaps = []
        cur = 0
        for row in db.blocks(id):
            if row["start"] < cur or row["start"]+row["size"]>total:
                raise Issue("Needs attention","Stored byte ranges are inconsistent.")
            if row["start"]>cur:
                gaps.append((cur,row["start"]))
            cur = row["start"]+row["size"]
        if cur < total:
            gaps.append((cur,total))
        parallel = max(1,min(16,int(prefs.get("connections",3)),int(prefs.get("host_limit",6)))-min(15,job["tries"]))
        target=min(parallel,2) if parallel>2 else parallel
        # Increase by one only if the latest throughput sample improved.
        sample_at=time.monotonic()
        sample_bytes=0
        best_rate=0
        probing=False
        sessions=[]
        local=threading.local()
        span = max(BLOCK, min(SPAN, ((total//parallel+BLOCK-1)//BLOCK)*BLOCK))
        halted = threading.Event()
        def fetch(a,b):
            if not hasattr(local,"session"):
                local.session=TransferSession()
                with lock: sessions.append(local.session)
            with response(url,{"Range":f"bytes={a}-{b-1}","If-Range":tag},StopEither(stop,halted),prefs,local.session) as res:
                validate_range(res,a,b-1,total)
                if res.headers.get("ETag") != tag or identity(res.url)!=resource:
                    raise Issue("Needs attention","File identity changed during transfer.")
                write_stream(res,a,b,halted)
        work = ((a,min(a+span,hi)) for lo,hi in gaps for a in range(lo,hi,span))
        with futures.ThreadPoolExecutor(parallel) as pool:
            pending = set()
            try:
                while True:
                    if parallel>2 and not rate:
                        now=time.monotonic()
                        with lock: sample=added
                        if now-sample_at>=.55 and sample>sample_bytes:
                            speed=(sample-sample_bytes)/(now-sample_at)
                            if probing and speed<best_rate*1.04:
                                target=max(2,target-1)
                                probing=False
                                parallel=target
                            elif target<parallel:
                                best_rate=speed
                                target+=1
                                probing=True
                            sample_at,sample_bytes=now,sample
                    while len(pending)<target and (item:=next(work,None)) is not None:
                        pending.add(pool.submit(fetch,*item))
                    if not pending:
                        break
                    finished,pending = futures.wait(pending,return_when=futures.FIRST_COMPLETED)
                    for f in finished:
                        f.result()
            finally:
                halted.set()
                pool.shutdown(wait=True)
                for session in sessions: session.close()
    finish(db,db.get(id),part,stop)

def finish(db,job,part,stop):
    db.update(job["id"],state="Verifying")
    opts = json.loads(job["opts"])
    digest = hashlib.sha256()
    supplied = opts.get("checksum","")
    algo = {32:"md5",64:"sha256",128:"sha512"}.get(len(supplied),"sha256")
    expected = digest if algo=="sha256" else hashlib.new(algo)
    pos = 0
    with part.open("rb") as stream:
        if not opts.get("save_html") and representation({},stream.read(8192))=="HTML":
            raise Issue("Needs attention","Downloaded bytes contain HTML. Review the source before publishing.")
        stream.seek(0)
        for row in db.blocks(job["id"]):
            check(stop)
            chunk = stream.read(row["size"])
            if pos!=row["start"] or len(chunk)!=row["size"] or hashlib.sha256(chunk).hexdigest()!=row["hash"]:
                raise Issue("Integrity failed","A saved block differs from its checkpoint. The partial file was retained.")
            digest.update(chunk)
            if expected is not digest: expected.update(chunk)
            pos += len(chunk)
        if pos != job["total"] or stream.read(1):
            raise Issue("Integrity failed","The final size differs from the verified range map.")
    if supplied and supplied.lower()!=expected.hexdigest():
        raise Issue("Integrity failed","The supplied checksum does not match. The partial file was retained.")
    check(stop)
    publish(db,job,part,digest.hexdigest())

def publish(db,job,part,digest,members=None):
    from file_management import publishing,published
    base = Path(job["dest"])/job["name"]
    while True:
        final = unused(base)
        publishing(db,job,part,final,digest,members)
        try:
            part.rename(final)  # Windows rename is atomic and refuses an existing target.
        except FileExistsError:
            continue
        published(db,job["id"])
        return

