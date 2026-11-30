"""Exercise the Windows installer and uninstaller against isolated fixture data."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import winreg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from storage import Store
from qa_packaged import wait

UNINSTALL_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{8E2F91EE-8C4F-4E3C-9EFD-01D0A57395F2}_is1"
)


def registered():
    for flags in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ | winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, flags):
                return True
        except FileNotFoundError:
            pass
    return False


def find_link():
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/JS Downloader.lnk"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("setup", type=Path)
    args = parser.parse_args()
    setup = args.setup.resolve(strict=True)
    link = find_link()
    if registered() or link.exists():
        raise SystemExit("Run this installer test in a Windows account without an existing installation.")
    with tempfile.TemporaryDirectory(prefix="JSD-Installer-Test-") as tmp:
        base = Path(tmp)
        target = base / "Installed"
        library = base / "Library"
        downloads = base / "Downloads"
        downloads.mkdir()
        fixture = downloads / "retained-demo.txt"
        fixture.write_bytes(b"retained file")
        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
        db = Store(library)
        db.save("destination", str(downloads))
        db.save("notify", False)
        db.save("release-test", "preserved")
        key = db.add("http://127.0.0.1:1/fixture.bin", name="retained-partial.bin")
        db.update(key, state="Paused")
        db.db.close()
        staging = base / "retained-checkpoint.part"
        staging.write_bytes(b"fixture checkpoint")
        env = {**os.environ, "JSD_HOME": str(library), "JSD_ENGINES": str(base / "Engines")}
        env.pop("QT_QPA_PLATFORM", None)
        flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        app = target / "JSDownloader.exe"
        try:
            for round_number in (1, 2):
                subprocess.run([setup, *flags, f"/DIR={target}", "/TASKS=", f"/LOG={base / f'install-{round_number}.log'}"],
                               check=True, env=env, timeout=160)
                assert app.is_file() and registered() and link.is_file(), "Missing installer output"
                assert (target / "LICENSE").is_file()
                print(f"Installer run {round_number} finished with license, Windows uninstaller and Start menu entry.", flush=True)
                if round_number == 1:
                    from capture_gallery import find_owned
                    from pywinauto import Desktop
                    exe = subprocess.Popen([app], env=env)
                    try:
                        find_owned(Desktop(backend="uia"), exe, "JS Downloader").close()
                        exe.wait(timeout=20)
                    finally:
                        if exe.poll() is None:
                            exe.kill()
                            exe.wait()
        finally:
            uninstall = next(target.glob("unins*.exe"), None)
            if uninstall:
                subprocess.run([uninstall, *flags], check=True, env=env, timeout=60)
                wait(lambda: not target.exists() or not any(target.iterdir()), 30)
        wait(lambda: not app.exists() and not registered() and not link.exists(), 25)
        assert hashlib.sha256(fixture.read_bytes()).hexdigest() == digest
        assert staging.read_bytes() == b"fixture checkpoint"
        db = Store(library)
        assert db.setting("release-test") == "preserved" and db.get(key)["state"] == "Paused"
        db.db.close()
        print("Installed EXE launched. Reinstall and uninstall preserved fixture library and downloads.", flush=True)


if __name__ == "__main__":
    main()
