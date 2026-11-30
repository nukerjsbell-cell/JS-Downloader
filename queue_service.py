import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import threading
import time

import requests
from storage import hash_file, stage, protect, check_url
from automation import Conditions
from http_policy import retry_delay
from bandwidth import Bandwidth
from transfer import direct, Issue, Stopped, check

ACTIVE = {"Connecting","Downloading","Verifying","Extracting","Converting","Inspecting","Seeding","Retrieving metadata","Connecting to trackers","Searching for peers","Waiting for peers","Connecting to peers","Stalled","Checking pieces","Downloading audio","Downloading video","Merging"}
READY = {"Queued","Waiting for connection"}
HALTED = {"Paused","Failed","Needs attention","Authentication required","Link unavailable","Integrity failed","Storage paused"}

def artifact_hash(path,stop,members=None):
    if path.is_file():
        return hash_file(path,check=lambda:check(stop))
    if not path.is_dir():
        raise FileNotFoundError()
    h = hashlib.sha256()
    for f in sorted(path.rglob("*")):
        check(stop)
        if f.is_file():
            relative=f.relative_to(path)
            h.update(relative.as_posix().encode())
            h.update(b"\x00")
            if members is not None:
                from file_management import observed
                prestamp=observed(f)
            digest=hash_file(f,check=lambda:check(stop))
            h.update(bytes.fromhex(digest))
            if members is not None:
                members.append((relative,digest,prestamp if prestamp and observed(f)==prestamp else None))
    return h.hexdigest()

class Queue:
    def __init__(self,store,adapters=None):
        self.db = store
        self.adapters = {"HTTP":direct,**(adapters or {})}
        self.running = {}
        self.lock = threading.RLock()
        self.halt = threading.Event()
        self.thread = None
        self.audit = None
        self.maintenance = False
        self.conditions=Conditions()
        self.watch_time=0
        self.bandwidth=Bandwidth()
        self.telemetry={}
        self.telemetry_lock=threading.Lock()
        self.checks=[]
        self.file_busy=set()

    def report(self,id,metrics):
        with self.telemetry_lock:
            self.telemetry[id]=metrics

    def live(self,id):
        with self.telemetry_lock:
            return self.telemetry.get(id,{})

    def start(self):
        self.thread = threading.Thread(target=self.loop,name="Queue scheduler",daemon=True)
        self.thread.start()

    def reconcile(self,jobs=None):
        for job in self.db.jobs() if jobs is None else jobs:
            if self.halt.is_set():
                return
            snapshot=job
            job=self.db.get(job["id"])
            if (job["final"],job["sha"],job["state"])!=(snapshot["final"],snapshot["sha"],snapshot["state"]):
                continue
            state = job["state"]
            final = Path(job["final"]) if job["final"] else None
            if final and job["sha"] and (state in ("Completed","Moving","Queued") or state in ACTIVE):
                if final.exists():
                    if not self.db.audit_update(job,state,"Verifying","Checking saved output"): continue
                    try:
                        actual = artifact_hash(final,self.halt)
                    except Stopped:
                        return
                    except OSError:
                        actual = None
                    ok = actual==job["sha"]
                    if self.db.audit_update(job,"Verifying","Completed" if ok else "Integrity failed","" if ok else "Saved output no longer matches its recorded hash.") and ok:
                        from file_management import published
                        published(self.db,job["id"])
                    continue
                if state in ("Completed","Moving"):
                    self.db.audit_update(job,state,"Storage paused","Completed output is unavailable. Restore the file or reconnect the drive.")
                    continue
            if state=="Relocating":
                self.db.update(job["id"],state="Paused",message="Relocation interrupted. Check the recorded destination.")
                continue
            if state in ACTIVE or state=="Pausing":
                self.db.update(job["id"],state="Paused" if state=="Pausing" else "Queued",message="Recovered after interruption.")

    def loop(self):
        from file_management import interrupted
        interrupted(self.db)
        jobs=self.db.jobs()
        historic=[j for j in jobs if j["state"]=="Completed"]
        self.reconcile([j for j in jobs if j["state"]!="Completed"])
        self.audit=threading.Thread(target=self.reconcile,args=(historic,),daemon=True)
        self.audit.start()
        while not self.halt.is_set():
            self.scan_watch()
            self.tick()
            self.halt.wait(.25)

    def scan_watch(self):
        if time.monotonic()-self.watch_time<20: return
        self.watch_time=time.monotonic()
        folder=self.db.setting("watch_folder","")
        if not folder:return
        try:
            for file in Path(folder).glob("*.torrent"):
                if self.halt.is_set(): return
                if file.is_file():
                    try: self.db.add(str(file.absolute()),"Torrent",name=file.stem)
                    except ValueError: pass
        except OSError: pass

    def http_limit(self):
        configured=self.db.setting("speed",0)
        if getattr(self,"gaming_active",False):
            cap=self.db.setting("gaming_cap",512)
            return min(configured or cap,cap)
        return configured

    def tick(self):
        # Discovery can wait for Windows. Keep it outside the queue command lock.
        self.gaming_active=self.conditions.gaming(self.db.setting("profile","Balanced"),self.db.setting("game_processes",""))
        self.bandwidth.set_limit(self.http_limit())
        pending=self.db.jobs()
        networks=self.conditions.networks() if any(json.loads(j["opts"]).get("network") and j["state"] in READY for j in pending) else set()
        with self.lock:
            for id,(_,thread) in list(self.running.items()):
                if not thread.is_alive():
                    del self.running[id]
            if self.maintenance:
                return
            limit = self.db.setting("jobs",2)
            now = time.time()
            for job in self.db.jobs():
                if len(self.running)>=limit or self.halt.is_set():
                    break
                if job["id"] in self.running or job["id"] in self.file_busy or job["state"] not in READY or job["next"]>now:
                    continue
                opts = json.loads(job["opts"])
                if opts.get("days") and time.localtime().tm_wday not in opts["days"]: continue
                if opts.get("network") and opts["network"] not in networks: continue
                if opts.get("free_gib"):
                    drive=Path(job["dest"]).anchor
                    try:
                        if shutil.disk_usage(drive).free<opts["free_gib"]*1024**3: continue
                    except OSError: continue
                if opts.get("depends") and self.db.get(opts["depends"])["state"]!="Completed":
                    continue
                if self.db.setting("profile","Balanced")=="Overnight" and 6<=time.localtime().tm_hour<23:
                    continue
                id = job["id"]
                stop = threading.Event()
                self.db.update(id,state="Connecting",message="")
                thread = threading.Thread(target=self.work,args=(id,stop),daemon=True)
                self.running[id] = (stop,thread)
                thread.start()

    def work(self,id,stop):
        job = self.db.get(id)
        retry_after=0
        http_status=None
        cooldown_only=False
        prefs = {k:self.db.setting(k,v) for k,v in {"connections":3,"timeout":15,"proxy":"","speed":0,"host_limit":6,"preallocate":False}.items()}
        try:
            check(stop)
            opts = json.loads(job["opts"])
            prefs["checkpoint_kib"]=self.db.setting("checkpoint_kib",1024)
            if getattr(self,"gaming_active",False) and job["kind"]=="HTTP":
                prefs["connections"]=1
                prefs["checkpoint_kib"]=min(512,prefs["checkpoint_kib"])
            if job["kind"]=="HTTP":
                self.bandwidth.set_limit(self.http_limit())
                prefs["bandwidth"]=self.bandwidth
            prefs["telemetry"]=lambda metrics:self.report(id,metrics)
            try:
                self.adapters[job["kind"]](self.db,job,stop,prefs)
            finally:
                self.report(id,{})
                if job["kind"]=="HTTP":
                    from file_management import seal_partial
                    seal_partial(self.db,id)
            self.db.update(id,state="Completed",message="",next=0)
            return
        except Stopped:
            state, msg = "Paused","Progress retained."
        except Issue as exc:
            state,msg = exc.state,str(exc)
            retry_after=exc.retry_after
            http_status=exc.http_status
            cooldown_only=exc.cooldown_only
        except requests.exceptions.SSLError:
            state,msg = "Failed","TLS certificate validation failed."
        except (requests.ConnectionError,requests.Timeout,requests.exceptions.ChunkedEncodingError):
            state,msg = "Waiting for connection","Connection interrupted. Saved progress is retained."
        except OSError:
            state,msg = "Storage paused","Could not read or write a required file. Check the destination and available space."
        except Exception as exc:
            state,msg = "Failed","Operation could not finish ("+type(exc).__name__+")."
        with self.lock:
            if stop.is_set():
                state,msg = ("Queued" if self.halt.is_set() and self.db.get(id)["state"]!="Pausing" else "Paused"),"Progress retained."
            changes = {}
            if state=="Waiting for connection" and cooldown_only:
                changes["next"]=time.time()+retry_after
            elif state=="Waiting for connection":
                tries = job["tries"]+1
                maximum = self.db.setting("retries",0)
                changes.update(tries=tries,next=time.time()+retry_delay(tries,retry_after))
                if (maximum and tries>=maximum) or (http_status==421 and tries>=3):
                    state,msg = "Needs attention",msg+" Check the source or retry manually."
                    changes["next"]=0
            self.db.update(id,state=state,message=msg,**changes)

    def pause(self,id):
        with self.lock:
            state = self.db.get(id)["state"]
            if id in self.running and self.running[id][1].is_alive() and state in ACTIVE:
                self.db.update(id,state="Pausing")
                self.running[id][0].set()
            elif state in READY:
                self.db.update(id,state="Paused")

    def resume(self,id):
        with self.lock:
            if id in self.file_busy:
                raise ValueError("A file operation is using this transfer.")
            job = self.db.get(id)
            if job["state"]=="Waiting for connection":
                self.db.update(id,state="Queued",next=0,message="Manual retry requested. Any server cooldown still applies.")
            elif job["state"] in HALTED:
                if job["final"] and job["sha"] and job["state"]=="Storage paused":
                    if not Path(job["final"]).exists():
                        raise ValueError("Restore the completed output at its recorded path first.")
                    # Recheck on the worker during startup recovery.
                    self.db.update(id,state="Verifying")
                    thread=threading.Thread(target=self.recheck,args=(job,),daemon=True)
                    self.checks.append(thread)
                    thread.start()
                else:
                    self.db.update(id,state="Queued",next=0,tries=0,message="")

    def recheck(self,job):
        try:
            ok = artifact_hash(Path(job["final"]),self.halt)==job["sha"]
        except Stopped:
            return
        except OSError:
            ok = False
        self.db.audit_update(job,"Verifying","Completed" if ok else "Integrity failed","" if ok else "Output verification failed.")

    def replace(self,id,source):
        with self.lock:
            if id in self.file_busy:
                raise ValueError("A file operation is using this transfer.")
            job = self.db.get(id)
            if job["kind"]!="HTTP" or job["state"] not in HALTED:
                raise ValueError("Pause a direct download before replacing its link.")
            check_url(source)
            self.db.update(id,secret=protect(source),state="Queued",next=0,tries=0,message="")

    def close(self):
        self.halt.set()
        with self.lock:
            threads = list(self.running.values())
            for stop,_ in threads:
                stop.set()
        for _,thread in threads:
            thread.join()
        if self.thread:
            self.thread.join()
        if self.audit:
            self.audit.join()
        for thread in self.checks:
            thread.join()

