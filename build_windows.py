"""Build the Windows folder distribution using the current environment."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import os
import zipfile

ROOT = Path(__file__).resolve().parent
PUBLIC_DOCS = (
    "README.md", "STATUS.md", "THIRD-PARTY.md", "CHANGELOG.md", "BENCHMARKS.md",
    "UPGRADE.md", "RELEASE-REPORT.md", "FILES.md", "ASSET-NOTES.md", "OBSIDIAN-REPORT.md",
    "LICENSE", "COPYRIGHT.md", "DISCLAIMER.md", "PRIVACY.md", "SECURITY.md", "SUPPORT.md",
    "CONTRIBUTING.md", "ROADMAP.md", "CODE_OF_CONDUCT.md",
)


def build(version, dist, release):
    brand = ROOT / "build" / "obsidian-brand"
    subprocess.run([sys.executable, "render_brand.py", str(brand)], check=True)
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
        "--name", "JSDownloader", "--icon", str(brand / "obsidian.ico"),
        "--version-file", "version.txt", "--add-data", "assets:assets",
        "--distpath", str(dist), "--workpath", str(ROOT / "build" / f"v{version}"),
    ]
    for module in (
        "PIL", "tkinter", "unittest", "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtQml",
        "pywinauto", "win32com", "comtypes", "paramiko", "cryptography", "bcrypt", "nacl", "cffi",
    ):
        command.extend(["--exclude-module", module])
    subprocess.run(command + ["main.py"], check=True)
    # This Qt Widgets application uses raster painting and does not use Mesa OpenGL.
    (release / "_internal" / "PySide6" / "opengl32sw.dll").unlink(missing_ok=True)
    # Use the Microsoft-installed Visual C++ runtime instead of redistributing DLLs.
    for dll in (release / "_internal").rglob("*.dll"):
        if dll.name.casefold().startswith(("msvcp140", "vcruntime140")):
            dll.unlink()
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([
        csc, "/nologo", "/optimize+", "/target:exe", "/reference:System.Security.dll",
        "/reference:System.Web.Extensions.dll", "/out:" + str(release / "JSBrowserHost.exe"),
        str(ROOT / "browser" / "NativeHost.cs"),
    ], check=True)
    for family in ("chromium", "firefox"):
        dest = release / "browser" / family
        dest.mkdir(exist_ok=True, parents=True)
        for asset in ("background.js", "options.html", "options.js"):
            shutil.copy(ROOT / "browser" / asset, dest)
        shutil.copy(ROOT / "browser" / family / "manifest.json", dest)
        for size in (16, 32, 48, 128):
            shutil.copy2(brand / f"obsidian-{size}.png", dest)
    subprocess.run([sys.executable, "package_notices.py", str(release)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Refresh documentation in an existing build.")
    parser.add_argument("--no-zip", action="store_true", help="Leave ZIP creation to the release packager.")
    args = parser.parse_args()
    os.chdir(ROOT)
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    dist = ROOT / "dist" / f"v{version}"
    release = dist / "JSDownloader"
    if not args.refresh:
        build(version, dist, release)
    elif not (release / "JSDownloader.exe").is_file():
        raise SystemExit("Build the executable before refreshing the package.")
    for name in PUBLIC_DOCS:
        shutil.copy(name, release)
    shutil.copytree(ROOT / "docs", release / "docs", dirs_exist_ok=True)
    if not args.no_zip:
        archive = dist / f"JSDownloader-v{version}-Windows-x64-Portable.zip"
        pending = archive.with_suffix(".new")
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as bundle:
            for file in sorted(release.rglob("*")):
                if file.is_file():
                    bundle.write(file, file.relative_to(dist))
        pending.replace(archive)


if __name__ == "__main__":
    main()
