"""Verify local release checksums, manifest parity, and expected archive contents."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile


def check_archive(file, required):
    with zipfile.ZipFile(file) as archive:
        names = set(archive.namelist())
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                raise ValueError(f"Unsafe archive entry in {file.name}")
            if any(part in (".git", ".venv", "evidence", "checkpoints") for part in path.parts):
                raise ValueError(f"Unexpected development data in {file.name}")
            if path.suffix.lower() in (".sqlite", ".db", ".log", ".pfx", ".p12", ".part", ".links"):
                raise ValueError(f"Unexpected personal-data file in {file.name}")
        if required - names:
            raise ValueError(f"Incomplete archive {file.name}")
        bad = archive.testzip()
        if bad:
            raise ValueError(f"Invalid archive data in {file.name}: {bad}")


def verify(root):
    manifest = json.loads((root / "BUILD-MANIFEST.json").read_text(encoding="utf-8"))
    lines = (root / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    sums = {name: digest for digest, name in (line.split("  ", 1) for line in lines)}
    files = {item["name"]: item for item in manifest["files"]}
    if set(sums) != {*files, "BUILD-MANIFEST.json"}:
        raise ValueError("Manifest and checksum inventory differ.")
    for name, digest in sums.items():
        if name != Path(name).name:
            raise ValueError("The checksum inventory must refer to files in its directory.")
        file = root / name
        with file.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Checksum mismatch for {name}.")
        if name in files and (digest != files[name]["sha256"] or file.stat().st_size != files[name]["bytes"]):
            raise ValueError(f"Manifest mismatch for {name}.")
    base = f"JSDownloader-v{manifest['version']}"
    check_archive(root / f"{base}-Windows-x64-Portable.zip", {
        "JSDownloader/JSDownloader.exe", "JSDownloader/JSBrowserHost.exe",
        "JSDownloader/LICENSE", "JSDownloader/THIRD-PARTY.md",
        "JSDownloader/docs/DISTRIBUTION.md", "JSDownloader/SBOM.cdx.json",
    })
    check_archive(root / f"{base}-Source.zip", {
        f"{base}/LICENSE", f"{base}/main.py", f"{base}/browser/NativeHost.cs",
        f"{base}/installer/JSDownloader.iss", f"{base}/requirements.lock",
    })
    check_archive(root / f"{base}-Qt-6.12.0-Source.zip", {
        "qtbase-everywhere-src-6.12.0.tar.xz", "qtimageformats-everywhere-src-6.12.0.tar.xz",
        "qtsvg-everywhere-src-6.12.0.tar.xz", "pyside-setup-everywhere-src-6.12.0.tar.xz",
        "UPSTREAM-SHA256SUMS.txt", "README.md",
    })
    print(f"Verified {len(sums)} artifact checksums and all three ZIP files for {manifest['git_commit']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
