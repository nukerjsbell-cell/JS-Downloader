"""Pinned Windows x64 engines. Pins come from Microsoft's winget-pkgs manifests."""
import hashlib
import json
import re
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
import requests

ROOT = Path(os.environ.get("JSD_HOME") or Path(os.environ["LOCALAPPDATA"]) / "JS Downloader")
HOME = Path(os.environ.get("JSD_ENGINES") or Path(os.environ["LOCALAPPDATA"]) / "JS Downloader" / "engines")
PINS = {
    "aria2": ("1.37.0", "aria2/aria2/releases/download/release-1.37.0/aria2-1.37.0-win-64bit-build1.zip", "67d015301eef0b612191212d564c5bb0a14b5b9c4796b76454276a4d28d9b288", "aria2c.exe"),
    "yt-dlp": ("2026.11.23", "yt-dlp/yt-dlp/releases/download/2026.11.23/yt-dlp.exe", "622ed48023cac1daa52a3bf3a6ac38f03514de214b5f0fa069389fd0f6d17e5c", "yt-dlp.exe"),
    "FFmpeg": ("9.0.2", "GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-essentials_build.zip", "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba", "ffmpeg.exe"),
    "7-Zip": ("26.06", "ip7z/7zip/releases/download/26.06/7z2606-x64.exe", "9b697f65ecc2d9b0152f5ee96d72dde522a7827690349d9307935dacf40f42ec", "7z.exe"),
    "Deno": ("2.9.8", "denoland/deno/releases/download/v2.9.8/deno-x86_64-pc-windows-msvc.zip", "cba84b26e0df5ae7f74fc66b86a95b866872a86292ebd84fa1e959927edd93bf", "deno.exe"),
}
_lock = threading.Lock()
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def active_version(name):
    marker=HOME/name/"active.txt"
    if marker.is_file():
        ver=marker.read_text(encoding="ascii").strip()
        if re.fullmatch(r"\d+(?:\.\d+){1,4}(?:-[a-z0-9]+)?",ver):
            return ver
    return PINS[name][0]

def locate(name, exe=None):
    ver=active_version(name)
    return next((HOME/name/ver).rglob(exe or PINS[name][3]),None)

def latest(name):
    released,source,old_hash,exe=PINS[name]
    repo=source.split("/releases/")[0]
    with requests.get(f"https://api.github.com/repos/{repo}/releases/latest",timeout=20) as r:
        r.raise_for_status()
        remote=r.json()
    tag=remote["tag_name"]
    version=tag.removeprefix("release-").removeprefix("v")
    if not re.fullmatch(r"\d+(?:\.\d+){1,4}",version):
        raise ValueError("The upstream release has an unsupported version identifier.")
    patterns={"aria2":r"aria2-[\d.]+-win-64bit-build1\.zip","yt-dlp":r"yt-dlp\.exe","FFmpeg":r"ffmpeg-[\d.]+-essentials_build\.zip","7-Zip":r"7z\d+-x64\.exe","Deno":r"deno-x86_64-pc-windows-msvc\.zip"}
    for asset in remote["assets"]:
        if not re.fullmatch(patterns[name],asset["name"]): continue
        expected=f"{repo}/releases/download/{tag}/{asset['name']}"
        if asset["browser_download_url"]!="https://github.com/"+expected: continue
        digest=(asset.get("digest") or "").removeprefix("sha256:")
        if expected==source: digest=old_hash
        if re.fullmatch(r"[0-9a-fA-F]{64}",digest):
            return version,expected,digest.lower(),exe
    raise ValueError("No matching release asset with a published SHA-256 was found.")

def install(name,release=None,repair=False):
    version, url, digest, exe = release or PINS[name]
    with _lock:
        if not repair and active_version(name)==version and locate(name):
            return
        parent = HOME / name
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            temp = Path(temp)
            pkg = temp / url.split("/")[-1]
            with requests.get("https://github.com/" + url, stream=True, timeout=(12, 45)) as res:
                res.raise_for_status()
                with pkg.open("xb") as out:
                    for block in res.iter_content(1024 * 1024):
                        out.write(block)
            with pkg.open("rb") as src:
                if hashlib.file_digest(src, "sha256").hexdigest() != digest:
                    raise ValueError("Engine package hash differs from the published pin.")
            target = temp / "payload"
            target.mkdir()
            if pkg.suffix == ".zip":
                with zipfile.ZipFile(pkg) as archive:
                    archive.extractall(target)
            elif name == "7-Zip":
                helper = temp / "7zr.exe"
                with requests.get("https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe", timeout=30) as r:
                    r.raise_for_status()
                    blob = r.content
                if hashlib.sha256(blob).hexdigest() != "e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc":
                    raise ValueError("7-Zip bootstrap checksum mismatch.")
                helper.write_bytes(blob)
                subprocess.run([str(helper), "x", "-y", "-o"+str(target), str(pkg)], check=True, timeout=90, creationflags=HIDDEN, stdout=subprocess.DEVNULL)
            else:
                shutil.copy2(pkg, target / exe)
            if not list(target.rglob(exe)):
                raise ValueError("Expected executable missing from package.")
            # Versioned payloads let running processes keep their original executable.
            target_name=version if not (parent/version).exists() else version+"-r"+os.urandom(4).hex()
            target.rename(parent/target_name)
            marker=parent/"active.new"
            marker.write_text(target_name,encoding="ascii")
            marker.replace(parent/"active.txt")

if __name__ == "__main__":
    for engine in sys.argv[1:] or PINS:
        try:
            install(engine)
            print(engine, locate(engine), flush=True)
        except Exception as exc:
            print(engine, type(exc).__name__, str(exc), flush=True)

