import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import winreg
from engines import HIDDEN

def startup(enabled):
    if not getattr(sys,"frozen",False):
        if enabled: raise ValueError("Enable startup from the packaged application.")
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        if enabled:
            winreg.SetValueEx(key,"JS Downloader",0,winreg.REG_SZ,'"'+sys.executable+'"')
        else:
            try: winreg.DeleteValue(key,"JS Downloader")
            except FileNotFoundError: pass

class Conditions:
    def __init__(self):
        self.cache={}
    def gaming(self,profile,configured):
        games={item.strip().casefold() for item in configured.split(",") if item.strip()}
        detected=bool(games and games & self.processes())
        now=time.monotonic()
        if detected:self.gaming_until=now+45
        return profile=="Gaming" or now<getattr(self,"gaming_until",0)

    def cached(self,key,func):
        now=time.monotonic()
        if key not in self.cache or now-self.cache[key][0]>30:
            try: value=func()
            except (OSError,ValueError,subprocess.SubprocessError): value=set()
            self.cache[key]=(now,value)
        return self.cache[key][1]
    def networks(self):
        def read():
            shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
            cmd="[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); ConvertTo-Json -InputObject @((Get-NetConnectionProfile -ErrorAction Stop).Name) -Compress"
            proc=subprocess.run([shell,"-NoProfile","-NonInteractive","-Command",cmd],capture_output=True,check=True,creationflags=HIDDEN,timeout=8)
            return set(json.loads(proc.stdout.decode("utf-8-sig")))
        return self.cached("network",read)
    def processes(self):
        def read():
            tasklist=Path(os.environ["SystemRoot"])/"System32/tasklist.exe"
            res=subprocess.run([tasklist,"/FO","CSV","/NH"],capture_output=True,creationflags=HIDDEN,check=True,timeout=8)
            return {row[0].casefold() for row in csv.reader(io.StringIO(res.stdout.decode(errors="replace"))) if row}
        return self.cached("process",read)

