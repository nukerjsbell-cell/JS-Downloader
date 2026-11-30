import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import socket
import threading
import time
from urllib.parse import urlsplit
import requests
from archives import extract
from engines import ROOT, locate
from processes import execute
from queue_service import artifact_hash
from storage import check_url, clean_name, protect, stage
from transfer import Issue, available, check, publish, response

def engine(name):
    path=locate(name)
    if path is None:
        raise Issue("Failed",f"Install {name} in Engine manager.")
    return path

def ytdlp():
    args=[engine("yt-dlp"),"--ignore-config","--no-plugin-dirs","--no-remote-components","--socket-timeout","15","--no-warnings","--no-cache-dir"]
    if deno:=locate("Deno"):
        args+=["--js-runtimes","deno:"+str(deno)]
    if ff:=locate("FFmpeg"):
        args+=["--ffmpeg-location",str(ff.parent)]
    return args

def preview(url,stop):
    check_url(url)
    code,data=execute(ytdlp()+["--dump-single-json","--skip-download","--playlist-end","50","--flat-playlist","--",url],stop,cap=32*1024**2,timeout=120)
    if code:
        raise Issue("Failed","The extractor could not inspect this source. Check access, availability and engine version.")
    info=json.loads(data)
    thumb=info.get("thumbnail")
    if thumb:
        try:
            check_url(thumb)
            with response(thumb,{},stop,{}) as image:
                if image.status_code==200 and image.headers.get("Content-Type","").split(";")[0] in ("image/jpeg","image/png","image/webp"):
                    buf=bytearray()
                    for block in image.iter_content(65536):
                        check(stop)
                        buf.extend(block)
                        if len(buf)>2*1024**2: break
                    if len(buf)<=2*1024**2: info["_preview_bytes"]=bytes(buf)
        except (ValueError,requests.RequestException,Issue): pass
    return info

def media(db,job,stop,prefs):
    opts=json.loads(job["opts"])
    src=protect(job["secret"],True)
    folder=stage(job)/"media"
    folder.mkdir(exist_ok=True,parents=True)
    args=ytdlp()+["--windows-filenames","--restrict-filenames","--trim-filenames","155","--no-overwrites","--continue","--abort-on-error","--abort-on-unavailable-fragments","--fragment-retries","3","--retry-sleep","fragment:exp=1:8","--newline","--progress","--progress-template","download:JSD %(progress.downloaded_bytes)s %(progress.total_bytes)s %(info.vcodec)s %(info.acodec)s","-P",str(folder),"-o","%(title).110s [%(id).35s].%(ext)s"]
    if opts.get("items"):
        args+=["--yes-playlist","--playlist-items",opts["items"]]
    else:
        args+=["--no-playlist"]
    if opts.get("format"):
        args+=["-f",opts["format"]]
    if opts.get("audio"):
        args+=["-x","--audio-format","mp3"]
    if opts.get("subs"):
        args+=["--write-subs","--embed-subs"]
    if opts.get("thumb"):
        args+=["--write-thumbnail"]
    if opts.get("metadata"):
        args+=["--embed-metadata","--embed-chapters"]
    if opts.get("limit"):
        args+=["--limit-rate",str(opts["limit"])+"K"]
    if opts.get("section"):
        args+=["--download-sections","*"+opts["section"]]
    db.update(job["id"],state="Downloading")
    tail=b""
    names=set()
    previous={str(path) for path in folder.rglob("*") if path.is_file()}
    def progress(chunk):
        nonlocal tail
        lines=(tail+chunk).split(b"\n")
        tail=lines.pop()[-4096:]
        for line in lines:
            if m:=re.search(rb"JSD (\d+) (\d+|NA) (\S+) (\S+)",line):
                state="Downloading audio" if m[3]==b"none" and m[4] not in (b"none",b"NA") else "Downloading video" if m[4]==b"none" and m[3] not in (b"none",b"NA") else "Downloading"
                db.update(job["id"],state=state,done=int(m[1]),total=int(m[2]) if m[2].isdigit() else -1)
            elif marker:=re.match(rb"\[(?:download|ExtractAudio)\] Destination: (.+)",line):
                raw=marker[1].strip().decode("utf-8",errors="replace")
                output=Path(raw)
                if not output.is_absolute():
                    output=folder/output
                for suffix in ("",".part",".ytdl",".part.ytdl"):
                    names.add(str(output)+suffix)
            elif b"[Merger]" in line:
                db.update(job["id"],state="Merging",message="Combining downloaded audio and video")
            elif b"[ExtractAudio]" in line:
                db.update(job["id"],state="Converting",message="Extracting the audio track")
    try:
        code,_=execute(args+["--",src],stop,folder,sink=progress)
        if code:
            raise Issue("Failed","Media extraction failed. Check format availability, access and engine version. Partial media is retained.")
        package(db,job,folder,stop)
    finally:
        from file_management import track_engine_paths
        track_engine_paths(db,job,names,previous)

def package(db,job,folder,stop):
    files=[p for p in folder.rglob("*") if p.is_file()]
    if not files or any(f.suffix.lower() in (".aria2",".part",".ytdl") for f in files):
        raise Issue("Needs attention","The engine left incomplete output in the staging folder.")
    size=sum(f.stat().st_size for f in files)
    db.update(job["id"],state="Verifying",done=size,total=size)
    members=[]
    digest=artifact_hash(folder,stop,members)
    check(stop)
    publish(db,job,folder,digest,members)


_routing_lock=threading.Lock()

def routing_cache(folder,restore):
    """Copy aria2 routing tables between its private process directory and the shared cache."""
    with _routing_lock:
        shared=ROOT/"torrent-routing"
        for name in ("dht.dat","dht6.dat"):
            source,target=(shared/name,folder/name) if restore else (folder/name,shared/name)
            if not source.is_file() or restore and target.exists():continue
            try:
                target.parent.mkdir(exist_ok=True,parents=True)
                temp=target.with_suffix(".new")
                shutil.copyfile(source,temp)
                temp.replace(target)
            except OSError:
                pass

def fetch_descriptor(url,folder,kind,stop,prefs,db,job):
    from http_policy import representation
    output=folder/("source.torrent" if kind=="Torrent" else "source.meta4")
    if output.is_file():return str(output)
    with response(url,{},stop,prefs) as res:
        if res.status_code!=200:
            raise Issue("Needs attention","The descriptor server did not return a complete file.")
        contents=bytearray()
        for chunk in res.iter_content(65536):
            check(stop)
            contents.extend(chunk)
            if len(contents)>16*1024**2:
                raise Issue("Needs attention","The descriptor exceeds 16 MiB.")
        if representation(res.headers,bytes(contents[:8192]))=="HTML":
            raise Issue("Needs attention","The descriptor link returned a webpage.")
    temporary=output.with_suffix(".new")
    with temporary.open("wb") as f:
        f.write(contents)
        f.flush()
        os.fsync(f.fileno())
    temporary.rename(output)
    from file_management import track_engine_file
    track_engine_file(db,job,output)
    return str(output)

def aria(db,job,stop,prefs):
    src=protect(job["secret"],True)
    folder=stage(job)/"files"
    folder.mkdir(exist_ok=True,parents=True)
    opts=json.loads(job["opts"])
    if job["kind"] in ("Torrent","Metalink") and src.startswith(("http://","https://")):
        src=fetch_descriptor(src,stage(job),job["kind"],stop,prefs,db,job)
    if job["kind"] in ("FTP","SFTP") and any(folder.iterdir()):
        raise Issue("Needs attention","FTP partial identity cannot be established automatically.")
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    token=secrets.token_urlsafe(32)
    args=[engine("aria2"),"--no-conf","--check-certificate=true","--enable-rpc=true","--rpc-listen-all=false",f"--rpc-listen-port={port}","--rpc-secret="+token,"--stop-with-process="+str(os.getpid()),"--dir="+str(folder),"--file-allocation=none","--auto-save-interval=1","--allow-overwrite=false","--auto-file-renaming=false","--check-integrity=true","--seed-time=0","--bt-enable-lpd=false","--enable-dht=false","--enable-dht6=false","--enable-peer-exchange=false","--dht-file-path="+str(stage(job)/"dht.dat"),"--save-session-interval=1","--max-tries=2","--retry-wait=2","--summary-interval=0","--console-log-level=error","--follow-torrent=false","--follow-metalink=false"]
    args+=["--max-download-result=20000"]
    magnet=src.startswith("magnet:")
    public=False
    if magnet:
        args[args.index("--follow-torrent=false")]="--follow-torrent=mem"
        args+=["--bt-save-metadata=true","--bt-load-saved-metadata=true"]
    elif job["kind"]=="Torrent":
        from torrent_metadata import public_metadata
        descriptor=stage(job)/"torrent-source.torrent"
        if not descriptor.is_file():
            with Path(src).open("rb") as stream:
                data=stream.read(16*1024**2+1)
            if len(data)>16*1024**2:
                raise Issue("Needs attention","Torrent metadata exceeds 16 MiB.")
            temp=descriptor.with_suffix(".new")
            with temp.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            temp.rename(descriptor)
            from file_management import track_engine_file
            track_engine_file(db,job,descriptor)
        src=str(descriptor)
        public=public_metadata(descriptor.read_bytes())
    if public:
        routing_cache(stage(job),True)
        args+=["--dht-file-path6="+str(stage(job)/"dht6.dat")]
        args[args.index("--enable-dht=false")]="--enable-dht=true"
        args[args.index("--enable-peer-exchange=false")]="--enable-peer-exchange=true"
        args[args.index("--bt-enable-lpd=false")]="--bt-enable-lpd="+str(bool(opts.get("lpd"))).lower()
        args[args.index("--enable-dht6=false")]="--enable-dht6="+str(bool(opts.get("ipv6"))).lower()
    args+=["--bt-max-peers="+str(max(4,min(80,int(opts.get("peers",40))))),"--bt-tracker-connect-timeout=12","--bt-tracker-timeout=30"]
    if opts.get("files"):
        args+=["--select-file="+opts["files"]]
    if opts.get("limit"):
        args+=["--max-download-limit="+str(opts["limit"])+"K"]
    args+=["--max-upload-limit="+str(opts.get("upload",128))+"K"]
    # RPC stays alive after the last transfer. stop-on-download-complete is handled by polling.
    private_input=None
    if job["kind"]=="SFTP":
        if not re.fullmatch(r"[0-9a-f]{40}",opts.get("hostkey","")):
            raise Issue("Needs attention","A pinned SSH server fingerprint is required.")
        user=protect(opts["sshuser"],True)
        password=protect(opts["sshpassword"],True)
        if any(re.search(r"[\x00-\x1f\x7f]",value) or value!=value.strip() for value in (user,password)):
            raise Issue("Authentication required","The engine cannot represent these login characters safely.")
        private_input=(src+"\n  ssh-host-key-md=sha-1="+opts["hostkey"]+"\n  ftp-user="+user+"\n  ftp-passwd="+password+"\n").encode("utf-8")
        args+=["--input-file=-"]
    else:
        args+=["--",src]
    if opts.get("seed",0)>0 and job["kind"]=="Torrent":
        args[args.index("--seed-time=0")]="--seed-time="+str(opts["seed"])
        args.insert(1,"--seed-ratio="+str(opts.get("ratio",1)))
    db.update(job["id"],state="Downloading")
    rpc_session=requests.Session()
    rpc_session.trust_env=False
    def rpc(method,*params):
        res=rpc_session.post(f"http://127.0.0.1:{port}/jsonrpc",json={"jsonrpc":"2.0","id":"jsd","method":"aria2."+method,"params":["token:"+token,*params]},timeout=1)
        return res.json().get("result")
    last=0
    outcome=None
    selected_files={}
    previous={str(path) for path in folder.rglob("*") if path.is_file()}
    engine_files=set()
    start_time=time.monotonic()
    last_download=0
    last_change=start_time
    peer_refresh=0
    peers=[]
    # Password-bearing options travel only through the child process's inherited pipe.
    def pulse():
        nonlocal last,outcome,last_download,last_change,peer_refresh,peers
        if time.monotonic()-last<.6:
            return
        last=time.monotonic()
        try:
            check(stop)
            keys=["gid","status","completedLength","totalLength","connections","numSeeders","downloadSpeed","uploadSpeed","followedBy","errorCode","seeder","verifyIntegrityPending","verifiedLength","bittorrent","infoHash","numPieces","pieceLength","bitfield"]
            active=rpc("tellActive",keys)
            if active:
                row=active[0]
                now=time.monotonic()
                done=int(row.get("completedLength",0))
                connections=int(row.get("connections",0))
                received=int(row.get("downloadSpeed",0))
                getting_metadata=magnet and not row.get("bittorrent",{}).get("info",{}).get("name")
                if done!=last_download:
                    last_change,last_download=now,done
                if row.get("seeder")=="true":state="Seeding"
                elif getting_metadata:state="Retrieving metadata"
                elif received:state="Downloading"
                elif job["kind"]=="Torrent":
                    if row.get("verifyIntegrityPending")=="true" or "verifiedLength" in row:state="Checking pieces"
                    elif connections:state="Connecting to peers" if now-last_change<12 else "Stalled"
                    elif now-start_time<8:state="Connecting to trackers"
                    elif now-start_time<30:state="Searching for peers"
                    else:state="Waiting for peers"
                    if state!="Checking pieces" and now-last_change>max(60,int(opts.get("discovery_timeout",180))):
                        raise Issue("Needs attention","No torrent progress before the discovery deadline. Check trackers, peer availability and firewall settings.")
                else:state="Downloading"
                if getting_metadata and now-start_time>180:
                    raise Issue("Needs attention","Magnet metadata timed out. Try a trusted .torrent descriptor or an active tracker.")
                privacy="Public" if public else "Discovery restricted"
                message=f"{connections} connections · {row.get('numSeeders','—')} seeders"
                if job["kind"]=="Torrent":message+=" · "+privacy
                if telemetry:=prefs.get("telemetry"):
                    if job["kind"]=="Torrent" and now-peer_refresh>=4:
                        peer_refresh=now
                        peers=(rpc("getPeers",row["gid"]) or [])[:50]
                        for record in rpc("getFiles",row["gid"]) or ():
                            filepath=record.get("path")
                            if filepath:
                                engine_files.update((filepath,filepath+".aria2"))
                    row["peers"]=peers
                    row["state"]=state
                    row["privacy"]=privacy
                    telemetry(row)
                db.update(job["id"],state=state,done=0 if getting_metadata else done,total=-1 if getting_metadata else int(row.get("totalLength",0)) or -1,message=message)
            elif active==[] and not rpc("tellWaiting",0,1,keys):
                stats=rpc("getGlobalStat") or {}
                count=int(stats.get("numStoppedTotal",0))
                if not count:return
                if int(stats.get("numStopped",0))!=count or count>20000:
                    raise Issue("Needs attention","The complete engine result history is unavailable. All staged files were retained.")
                stopped=[]
                for offset in range(0,count,100):
                    check(stop)
                    batch=rpc("tellStopped",offset,min(100,count-offset),keys)
                    if not isinstance(batch,list):return
                    stopped.extend(batch)
                if stopped:
                    outcome=len(stopped)==count and len({x["gid"] for x in stopped})==count and all(x["status"]=="complete" for x in stopped)
                    if outcome:
                        for result in stopped:
                            check(stop)
                            if result.get("followedBy"): continue
                            records=rpc("getFiles",result["gid"])
                            if not records:
                                outcome=False
                                break
                            for record in records:
                                if record.get("selected")=="true":
                                    selected_files[record["path"]]=int(record["length"])
                    rpc("shutdown")
        except (requests.RequestException,ValueError):
            pass
    def graceful():
        try:
            rpc("shutdown")
            time.sleep(1.5)
        except requests.RequestException:
            pass
    try:
        code,_=execute(args,stop,folder,pulse=pulse,grace=graceful,stdin=private_input)
    finally:
        rpc_session.close()
        if outcome is not True or stop.is_set():
            from file_management import track_engine_paths
            track_engine_paths(db,job,engine_files,previous)
        if public:routing_cache(stage(job),False)
    if code or outcome is not True:
        raise Issue("Failed","aria2 could not confirm completion. Check source files, tracker access and disk space.")
    if not selected_files:
        raise Issue("Needs attention","The engine returned no completed selected files.")
    with tempfile.TemporaryDirectory(dir=stage(job)) as tmp:
        verified=Path(tmp)/"selected"
        verified.mkdir()
        for name,size in selected_files.items():
            path=Path(name).resolve()
            if not path.is_relative_to(folder.resolve()) or not path.is_file() or path.stat().st_size!=size:
                raise Issue("Integrity failed","A selected engine output is unavailable or incomplete.")
            dest=verified/path.relative_to(folder.resolve())
            dest.parent.mkdir(parents=True,exist_ok=True)
            try: os.link(path,dest)
            except OSError: shutil.copyfile(path,dest)
        package(db,job,verified,stop)
    # Preserve unselected boundary pieces, unknown files and engine control files.
    for name in selected_files:
        path=Path(name).resolve()
        if path.is_relative_to(folder.resolve()):
            try: path.unlink()
            except OSError: pass
    from file_management import track_engine_paths
    track_engine_paths(db,job,engine_files,previous)
    try: folder.rmdir()
    except OSError: pass

FORMATS={"mp4":("libx264","aac"),"mkv":("libx264","aac"),"webm":("libvpx-vp9","libopus"),"mov":("libx264","aac"),"avi":("mpeg4","libmp3lame"),"mp3":(None,"libmp3lame"),"aac":(None,"aac"),"m4a":(None,"aac"),"wav":(None,"pcm_s16le"),"flac":(None,"flac"),"ogg":(None,"libvorbis"),"opus":(None,"libopus"),"gif":("gif",None),"jpg":("mjpeg",None)}
def hardware_encoders(stop):
    exe=engine("FFmpeg")
    code,listed=execute([exe,"-hide_banner","-encoders"],stop,timeout=20)
    usable=[]
    for enc in ("h264_nvenc","h264_qsv","h264_amf","h264_mf"):
        check(stop)
        if enc.encode() not in listed: continue
        hardware=["-hw_encoding","1"] if enc=="h264_mf" else []
        command=[exe,"-loglevel","error","-f","lavfi","-i","color=size=128x128:rate=1","-frames:v","1","-c:v",enc]
        code,_=execute(command+hardware+["-f","null","-"],stop,timeout=20)
        if not code: usable.append(enc)
    return usable

def convert(db,job,stop,prefs):
    src=Path(protect(job["secret"],True))
    opts=json.loads(job["opts"])
    ext=opts["ext"]
    video,audio=FORMATS[ext]
    folder=stage(job)
    folder.mkdir(exist_ok=True,parents=True)
    out=folder/("converted."+ext)
    exe=engine("FFmpeg")
    probe=locate("FFmpeg","ffprobe.exe")
    code,data=execute([probe,"-v","error","-protocol_whitelist","file,pipe","-show_entries","format=duration","-of","json",src],stop,timeout=60)
    if code:
        raise Issue("Failed","ffprobe could not read the source.")
    duration=float(json.loads(data)["format"].get("duration",0))
    args=[exe,"-hide_banner","-loglevel","error","-nostdin","-y","-protocol_whitelist","file,pipe"]
    if opts.get("start"):
        args+=["-ss",str(opts["start"])]
    args+=["-i",src]
    second=opts.get("extra_audio")
    subtitle=opts.get("subtitle")
    if second: args+=["-protocol_whitelist","file,pipe","-i",second]
    if subtitle: args+=["-protocol_whitelist","file,pipe","-i",subtitle]
    if second or subtitle:
        if video: args+=["-map","0:v:0"]
        if audio: args+=["-map","1:a:0" if second else "0:a:0?"]
        if subtitle: args+=["-map",str(2 if second else 1)+":s:0"]
    if opts.get("duration"):
        args+=["-t",str(opts["duration"])]
    if opts.get("copy"):
        args+=["-c","copy"]
    else:
        selected=opts.get("encoder") if video=="libx264" else None
        args+=["-c:v",selected or video] if video else ["-vn"]
        if selected=="h264_mf":args+=["-hw_encoding","1"]
        args+=["-c:a",audio] if audio else ["-an"]
        if opts.get("bitrate") and audio:
            args+=["-b:a",str(opts["bitrate"])+"k"]
        if opts.get("height") and video:
            args+=["-vf","scale=-2:"+str(opts["height"])]
        if opts.get("fps") and video:
            args+=["-r",str(opts["fps"])]
        if opts.get("normalize") and audio:
            args+=["-af","loudnorm"]
        if ext=="jpg":
            args+=["-frames:v","1"]
    if subtitle: args+=["-c:s","mov_text" if ext in ("mov","mp4") else "srt"]
    if opts.get("quality") in ("High","Compact") and video=="libx264" and not opts.get("copy") and not opts.get("encoder"):
        args+=["-crf","18" if opts["quality"]=="High" else "28"]
    if opts.get("title"):
        args+=["-metadata","title="+opts["title"]]
    db.update(job["id"],state="Converting",message="Encoding media")
    target=float(opts.get("duration") or max(0,duration-float(opts.get("start",0))))
    def progress(chunk):
        times=re.findall(rb"out_time_us=(\d+)",chunk)
        if times and target>0:
            db.update(job["id"],message=f"Encoding · {min(99,100*int(times[-1])/1e6/target):.0f}%")
    code,_=execute(args+["-progress","pipe:1",out],stop,folder,sink=progress)
    if code and opts.get("encoder") and opts["encoder"] in args:
        args[args.index(opts["encoder"])]=video
        if "-hw_encoding" in args:
            index=args.index("-hw_encoding")
            del args[index:index+2]
        db.update(job["id"],message="Hardware encoder unavailable. Retrying on CPU.")
        code,_=execute(args+["-progress","pipe:1",out],stop,folder,sink=progress)
    if code or not out.is_file() or not out.stat().st_size:
        raise Issue("Failed","FFmpeg could not produce this format with the selected settings.")
    code,_=execute([probe,"-v","error","-show_entries","format=format_name","-of","json",out],stop,timeout=60)
    if code:
        raise Issue("Integrity failed","ffprobe could not validate the converted output.")
    size=out.stat().st_size
    db.update(job["id"],state="Verifying",done=size,total=size)
    publish(db,job,out,artifact_hash(out,stop))

ADAPTERS={"Media":media,"Conversion":convert,"Torrent":aria,"Metalink":aria,"FTP":aria,"SFTP":aria,"Archive":extract}

