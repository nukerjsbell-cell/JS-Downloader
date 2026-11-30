import json
import os
from pathlib import Path
import re
import sys
import winreg
from engines import ROOT

def register(browser,extension):
    if browser=="Firefox":
        extension="js-downloader@local"
    elif not re.fullmatch("[a-p]{32}",extension):
        raise ValueError("Enter the 32-letter ID shown on the extension details page.")
    host=(Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).parent/"release")/"JSBrowserHost.exe"
    if not host.is_file():
        raise ValueError("The packaged browser host is missing.")
    parent=ROOT/"browser"
    parent.mkdir(exist_ok=True,parents=True)
    name="org.jsdownloader.bridge"
    manifest={"name":name,"description":"Send links to JS Downloader for review","path":str(host),"type":"stdio"}
    origin=extension if browser=="Firefox" else f"chrome-extension://{extension}/"
    manifest["allowed_extensions" if browser=="Firefox" else "allowed_origins"]=[origin]
    dest=parent/(browser+".json")
    dest.write_text(json.dumps(manifest),encoding="utf-8")
    allowed=parent/"origins.txt"
    previous=allowed.read_text().splitlines() if allowed.exists() else []
    allowed.write_text("\n".join(sorted(set(previous+[origin]))),encoding="utf-8")
    vendor={"Firefox":r"Mozilla","Chrome":r"Google\Chrome","Edge":r"Microsoft\Edge"}[browser]
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,rf"Software\{vendor}\NativeMessagingHosts\{name}") as key:
        winreg.SetValueEx(key,"",0,winreg.REG_SZ,str(dest))

