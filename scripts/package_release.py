"""Build and inventory the Windows releases from a clean Git commit."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
QT = "https://download.qt.io/official_releases/"
QT_MODULES = QT + "qt/6.12/6.12.0/submodules/"
PYSIDE = QT + "QtForPython/pyside6/PySide6-6.12.0-src/"
QT_SOURCES = {
    "qtbase-everywhere-src-6.12.0.tar.xz": (
        QT_MODULES, "a951bd163c7b80fc6b8c88d7668fb56abf91c152373e13c10666763238131307"
    ),
    "qtimageformats-everywhere-src-6.12.0.tar.xz": (
        QT_MODULES, "0943132b5db8de6b6a7f1d162682173e8763c7ed94e80fd39113292845f67762"
    ),
    "qtsvg-everywhere-src-6.12.0.tar.xz": (
        QT_MODULES, "e4ab39534ec97987b1b9b60ef7f4d3253d5912a69f8c713a01753174a4029331"
    ),
    "pyside-setup-everywhere-src-6.12.0.tar.xz": (
        PYSIDE, "099c1a597cf33c1b000e11cf68a0b82d216fb802bf81726efc720394f10c7751"
    ),
}


def digest(file):
    with file.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def output(*command):
    return subprocess.check_output(command, text=True, encoding="utf-8").strip()


def version_check():
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Use a semantic release version.")
    dotted = ",".join(version.split(".")) + ",0"
    resource = Path("version.txt").read_text(encoding="utf-8")
    inputs = {
        "main.py": f'setApplicationVersion("{version}")',
        "version.txt": f"'{version}'",
        "CHANGELOG.md": version,
    }
    for path, expected in inputs.items():
        if expected not in Path(path).read_text(encoding="utf-8"):
            raise SystemExit(f"Version mismatch in {path}.")
    if f"filevers=({dotted})" not in resource or f"prodvers=({dotted})" not in resource:
        raise SystemExit("Windows numeric version does not match.")
    for manifest in Path("browser").glob("*/manifest.json"):
        if json.loads(manifest.read_text(encoding="utf-8"))["version"] != version:
            raise SystemExit(f"Version mismatch in {manifest}.")
    python_version = ".".join(map(str, sys.version_info[:3]))
    if python_version != Path(".python-version").read_text().strip():
        raise SystemExit("Use the CPython version recorded in .python-version.")
    return version


def check_build_environment():
    requirements = {}
    for line in ROOT.joinpath("requirements-runtime.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith("#"):
            name, version = line.split("==", 1)
            requirements[name.lower().replace("_", "-")] = version
    installed = {
        item.metadata["Name"].lower().replace("_", "-"): item.version
        for item in metadata.distributions()
    }
    installed.pop("pip", None)
    if installed != requirements:
        raise SystemExit("Use a separate, clean packaging environment with only requirements.txt installed.")


def collect_qt(path):
    path.mkdir(parents=True, exist_ok=True)
    for name, (base, expected) in QT_SOURCES.items():
        target = path / name
        if target.is_file() and digest(target) == expected:
            yield target
            continue
        pending = target.with_suffix(".partial")
        with urlopen(base + name, timeout=45) as response, pending.open("wb") as file:
            shutil.copyfileobj(response, file)
        if digest(pending) != expected:
            pending.unlink()
            raise ValueError(f"Qt corresponding-source checksum mismatch for {name}.")
        pending.replace(target)
        yield target


def qt_archive(target, source_dir):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as archive:
        for path in collect_qt(source_dir):
            archive.write(path, path.name)
        archive.write("docs/DISTRIBUTION.md", "README.md")
        archive.writestr(
            "UPSTREAM-SHA256SUMS.txt",
            "".join(f"{sha}  {name}\n" for name, (_, sha) in QT_SOURCES.items()),
        )


def signature(path):
    return subprocess.check_output([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "(Get-AuthenticodeSignature -LiteralPath $env:JSD_SIGNATURE_TARGET).Status.ToString()",
    ], env={**os.environ, "JSD_SIGNATURE_TARGET": str(path)}, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", type=Path, required=True)
    parser.add_argument("--qt-cache", type=Path, default=ROOT / "build" / "qt-sources")
    parser.add_argument("--demo", type=Path, help="Include a reviewed MP4 demonstration as a release asset.")
    args = parser.parse_args()
    os.chdir(ROOT)
    iscc = args.iscc.resolve(strict=True)
    version = version_check()
    check_build_environment()
    if output("git", "status", "--porcelain"):
        raise SystemExit("Build from a clean checkout with every proposed source file committed.")
    commit = output("git", "rev-parse", "HEAD")
    tag = output("git", "tag", "--points-at", commit)
    if tag and f"v{version}" not in tag.splitlines():
        raise SystemExit(f"The release tag must be v{version}.")
    built_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    subprocess.run([sys.executable, "build_windows.py", "--no-zip"], check=True)
    payload = ROOT / "dist" / f"v{version}" / "JSDownloader"
    release_dir = ROOT / "dist" / "release"
    release_dir.mkdir(parents=True, exist_ok=True)
    base = f"JSDownloader-v{version}"
    component_bom = release_dir / "SBOM.cdx.json"
    subprocess.run([
        sys.executable, "scripts/sbom.py", str(payload), str(component_bom), version, commit,
    ], check=True)
    shutil.copy2(component_bom, payload / component_bom.name)

    with tempfile.TemporaryDirectory(prefix="candidate-", dir=release_dir) as temp:
        stage = Path(temp)
        subprocess.run([
            iscc, f"/DVersion={version}", f"/DPayload={payload}", f"/DArtifactDir={stage}",
            "/DBrandIcon=" + str(ROOT / "build" / "obsidian-brand" / "obsidian.ico"),
            "/DProjectLicense=" + str(ROOT / "LICENSE"), str(ROOT / "installer" / "JSDownloader.iss"),
        ], check=True)
        with zipfile.ZipFile(stage / f"{base}-Windows-x64-Portable.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
            for file in sorted(payload.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(payload.parent))
        subprocess.run([
            "git", "archive", "--format=zip", f"--prefix={base}/",
            f"--output={stage / (base + '-Source.zip')}", commit,
        ], check=True)
        qt_archive(stage / f"{base}-Qt-6.12.0-Source.zip", args.qt_cache.resolve())
        if args.demo:
            shutil.copyfile(args.demo.resolve(strict=True), stage / f"{base}-Recovery-Demo.mp4")
        shutil.copy2(component_bom, stage / component_bom.name)
        files = [
            {"name": file.name, "bytes": file.stat().st_size, "sha256": digest(file)}
            for file in sorted(stage.iterdir())
        ]
        manifest = {
            "application": "JS Downloader — Obsidian Edition",
            "version": version,
            "git_commit": commit,
            "build_date_utc": built_at,
            "platform": "Windows 10 1809+ and Windows 11 x64",
            "signature_status": {
                "setup": signature(stage / f"{base}-Windows-x64-Setup.exe"),
                "desktop_exe": signature(payload / "JSDownloader.exe"),
                "native_host": signature(payload / "JSBrowserHost.exe"),
            },
            "files": files,
        }
        metadata = stage / "BUILD-MANIFEST.json"
        metadata.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (stage / "SHA256SUMS.txt").write_text(
            "".join(f"{item['sha256']}  {item['name']}\n" for item in files)
            + f"{digest(metadata)}  {metadata.name}\n", encoding="ascii",
        )
        for artifact in stage.iterdir():
            artifact.replace(release_dir / artifact.name)
    print(f"Prepared {len(files) + 2} release files for commit {commit}.")


if __name__ == "__main__":
    main()
