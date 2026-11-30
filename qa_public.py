"""Opt-in, bounded comparison on Canonical's public Ubuntu server torrent."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import requests

URL="https://releases.ubuntu.com/24.04/ubuntu-24.04.5-live-server-amd64.iso.torrent"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=Path.cwd())
    parser.add_argument("--seconds",type=int,default=60)
    parser.add_argument("--mode",choices=["torrent","magnet","http"],default="torrent")
    args=parser.parse_args()
    sys.path.insert(0,str(args.source.absolute()))
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        os.environ["JSD_HOME"]=str(root/"library")
        from adapters import ADAPTERS
        from queue_service import Queue
        from storage import Store
        from torrent_metadata import public_metadata
        with requests.get(URL,timeout=25) as r:
            r.raise_for_status()
            descriptor=r.content
        assert public_metadata(descriptor)
        path=(root/"ubuntu.torrent")
        path.write_bytes(descriptor)
        from torrents import describe
        listing=describe(path,threading.Event())
        if args.mode=="magnet":
            import re
            from urllib.parse import quote
            digest=re.search(r"\b[a-f0-9]{40}\b",listing,re.I).group()
            url="magnet:?xt=urn:btih:"+digest+"&tr="+quote("https://torrent.ubuntu.com/announce",safe="")
        else:
            url=URL if args.mode=="http" else str(path)
        db=Store()
        opts={"limit":1024,"upload":96}
        if args.mode=="http":opts["checksum"]=hashlib.sha256(descriptor).hexdigest()
        queue=Queue(db,ADAPTERS)
        id=db.add(url,"HTTP" if args.mode=="http" else "Torrent",root/"output","Ubuntu metadata" if args.mode=="http" else "Ubuntu ISO",opts)
        queue.start()
        start=time.monotonic()
        highest_bytes=peak_receive=peak_connections=0
        states=[]
        try:
            while time.monotonic()-start<args.seconds:
                job=db.get(id)
                state=job["state"]
                if state not in states:states.append(state)
                stats=queue.live(id) if hasattr(queue,"live") else {}
                highest_bytes=max(highest_bytes,job["done"])
                peak_receive=max(peak_receive,int(stats.get("downloadSpeed",0)))
                peak_connections=max(peak_connections,int(stats.get("connections",0)))
                if state in ("Completed","Failed","Needs attention"):break
                time.sleep(.35)
        finally:
            queue.close()
            job=db.get(id)
            elapsed=time.monotonic()-start
            print(json.dumps(dict(mode=args.mode,limit_seconds=args.seconds,seconds=round(elapsed,1),engine=queue.db.get(id)["kind"],states=states,highest_engine_completed_bytes=highest_bytes,peak_receive_Bps=peak_receive,peak_connections=peak_connections,final_state=job["state"],final_note=job["message"],sha256=job["sha"])))
            db.db.close()
if __name__=="__main__":main()
