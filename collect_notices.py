"""Collect tagged Qt third-party notices alongside unmodified dynamically linked DLLs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import requests

root=Path("licenses/Qt-third-party")
def fetch(item):
    repo,path=item
    dest=root/repo/path
    if dest.exists(): return
    url=f"https://raw.githubusercontent.com/qt/{repo}/v6.12.0/{path}"
    r=requests.get(url,timeout=35)
    r.raise_for_status()
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_bytes(r.content)

if __name__=="__main__":
    items=[]
    for repo in ("qtbase","qtsvg","qtimageformats"):
        r=requests.get(f"https://api.github.com/repos/qt/{repo}/git/trees/v6.12.0",params={"recursive":1},timeout=40)
        r.raise_for_status()
        for entry in r.json()["tree"]:
            path=entry["path"]
            filename=Path(path).name
            if entry["type"]!="blob" or not (path.startswith("src/3rdparty/") or path.startswith("LICENSES/")): continue
            if path.startswith("LICENSES/") or re.match(r"(?i)^(?:licen[sc]e|copying|copyright|ftl\.txt|notice|qt_attribution\.json)",filename):
                items.append((repo,path))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch,items))
    print("Collected",len(items),"tagged license and attribution files.")

