"""Capture Windows screenshots of the packaged app with synthetic demo data."""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import threading
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pywinauto import timings
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import win32con
import win32gui
import win32ui

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qa_packaged import wait
from queue_service import Queue
from storage import Store, protect
from test_recovery import DATA, Handler, Server, SHA
from window import NAV

PAGES = [name for _, entries in NAV for name, _ in entries]
PRINT_WINDOW = ctypes.windll.user32.PrintWindow
PRINT_WINDOW.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
PRINT_WINDOW.restype = wintypes.BOOL


def shot(window, target, crop_footer=False):
    """Print one application-owned window without capturing other applications."""
    handle = window.handle
    left, top, right, bottom = win32gui.GetWindowRect(handle)
    width, height = right - left, bottom - top
    handle_dc = win32gui.GetWindowDC(handle)
    source = win32ui.CreateDCFromHandle(handle_dc)
    canvas = source.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(source, width, height)
    canvas.SelectObject(bitmap)
    try:
        if not PRINT_WINDOW(handle, canvas.GetSafeHdc(), 2):
            raise OSError("Windows could not capture this window")
        image = Image.frombytes(
            "RGB", (width, height), bitmap.GetBitmapBits(True), "raw", "BGRX", 0, 1
        )
        if not image.getbbox():
            raise ValueError("Windows returned a blank window image")
        if crop_footer:
            image = image.crop((7, 0, width - 7, height - 40))
        image.save(target, optimize=True)
    finally:
        canvas.DeleteDC()
        win32gui.ReleaseDC(handle, handle_dc)
        win32gui.DeleteObject(bitmap.GetHandle())


def banner(out, distribution):
    image = ImageOps.fit(Image.open(ROOT / "assets" / "obsidian-seal.png").convert("RGB"), (1280, 330))
    shade = Image.new("RGBA", image.size)
    gradient = ImageDraw.Draw(shade)
    for x in range(800):
        gradient.line((x, 0, x, image.height), fill=(12, 8, 19, 211 * (800 - x) // 800))
    image = Image.alpha_composite(image.convert("RGBA"), shade)
    emblem = Image.open(distribution / "browser" / "chromium" / "obsidian-128.png").convert("RGBA")
    emblem.thumbnail((100, 100), Image.Resampling.LANCZOS)
    image.alpha_composite(emblem, (68, 52))
    title = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Cinzel.ttf"), 59)
    small = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Inter.ttf"), 23)
    draw = ImageDraw.Draw(image)
    draw.text((70, 164), "JS Downloader", font=title, fill="#f1e9fb")
    draw.line((74, 249, 154, 249), fill="#b69a68", width=2)
    draw.text((73, 270), "OBSIDIAN EDITION", font=small, fill="#d6bafb")
    image.convert("RGB").save(out / "banner.png", optimize=True)


def activate(control):
    element = control.wrapper_object()
    try:
        element.iface_invoke.Invoke()
    except AttributeError:
        try:
            element.iface_toggle.Toggle()
        except AttributeError:
            element.click_input()


def find_owned(desk, proc, name):
    import win32process

    def find():
        handles = []

        def check(handle, _):
            if (win32gui.IsWindowVisible(handle) and win32gui.GetWindowText(handle) == name
                    and win32process.GetWindowThreadProcessId(handle)[1] == proc.pid):
                handles.append(handle)

        win32gui.EnumWindows(check, None)
        return handles[0] if handles else None

    return desk.window(handle=wait(find, 15))


def details(desk, proc, win, name):
    win.child_window(title_re=r"Search\s+Ctrl\+K", control_type="Button").invoke()
    search = find_owned(desk, proc, "Search JS Downloader")
    search.set_focus()
    wait(lambda: win32gui.GetForegroundWindow() == search.handle, 5)
    send_keys(name + "{ENTER}", with_spaces=True)
    return find_owned(desk, proc, "Transfer details")


def fixture(db, base, server):
    db.save("advanced", True)
    db.save("notify", False)
    db.save("motion_quality", "Reduced")
    db.save("connections", 1)
    db.save("destination", str(base / "Downloads"))
    db.save("grabber_draft", protect(
        "http://127.0.0.1:8765/reference-textures.bin\nhttp://127.0.0.1:8765/sample-media.webm"
    ))
    url = f"http://127.0.0.1:{server.server_port}"
    queue = Queue(db)
    try:
        for segment, title, opts in (
            ("reference", "Reference textures.bin", {"checksum": SHA}),
            ("first-volume", "Workshop samples.7z.001", {"group": "studio-demo"}),
            ("second-volume", "Workshop samples.7z.002", {"group": "studio-demo"}),
        ):
            job = db.add(url + "/" + segment, name=title, opts=opts)
            queue.work(job, threading.Event())
            assert db.get(job)["state"] == "Completed"
    finally:
        queue.close()
    db.add(url + "/active", name="Studio resource pack.bin", opts={"limit": 144, "checksum": SHA})
    db.add(url + "/portfolio", name="Portfolio export.bin", opts={"limit": 152})
    db.add(url + "/scheduled", name="Evening source package.bin", opts={"after": time.time() + 5 * 3600})
    paused = db.add(url + "/paused", name="Paused workshop materials.bin")
    db.update(paused, state="Paused")
    error = db.add(url + "/error", name="Unavailable mirror.bin")
    db.update(error, state="Needs attention", message="The fixture server returned a webpage instead of a file.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distribution", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "media")
    parser.add_argument("--banner-only", action="store_true")
    parser.add_argument("--dialogs-only", action="store_true")
    args = parser.parse_args()
    distribution = args.distribution.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    banner(args.out, distribution)
    if args.banner_only:
        return
    synthetic_root = Path(os.environ["PUBLIC"]) / "Documents"
    with tempfile.TemporaryDirectory(prefix="JSDownloader-Demo-", dir=synthetic_root) as tmp:
        base = Path(tmp)
        env = os.environ.copy()
        env.update(JSD_HOME=str(base / "Library"), JSD_ENGINES=str(base / "Engines"), QT_SCALE_FACTOR="1")
        for key in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM", "QT_SCREEN_SCALE_FACTORS", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        db = Store(env["JSD_HOME"])
        with Server(("127.0.0.1", 0), Handler) as server:
            server.mode, server.tag, server.slow, server.requests = "ok", '"demo-v1"', False, []
            threading.Thread(target=server.serve_forever, daemon=True).start()
            fixture(db, base, server)
            proc = subprocess.Popen([distribution / "JSDownloader.exe"], cwd=base, env=env)
            desk = Desktop(backend="uia")
            try:
                win = find_owned(desk, proc, "JS Downloader")
                win32gui.MoveWindow(win.handle, 30, 20, 1260, 870, True)
                wait(lambda: any(0 < job["done"] < len(DATA) for job in db.jobs()), 25)
                for page in ([] if args.dialogs_only else PAGES):
                    if page != "Dashboard":
                        nav = win.child_window(title=page, control_type="CheckBox")
                        if not nav.exists(timeout=0.8):
                            nav = win.child_window(title=page, control_type="Button")
                        activate(nav)
                    time.sleep(0.65)
                    name = page.lower().replace(" ", "-")
                    shot(win, args.out / (name + ".png"), crop_footer=True)
                    print(page, flush=True)
                transfer = details(desk, proc, win, "Unavailable mirror.bin")
                shot(transfer, args.out / "error-details.png")
                send_keys("{ESC}")
                transfer = details(desk, proc, win, "Studio resource pack.bin")
                transfer.child_window(title="Show byte coverage", control_type="Button").invoke()
                time.sleep(0.6)
                shot(transfer, args.out / "recovery-details.png")
                send_keys("{ESC}")
                try:
                    capture_deletion(desk, proc, win, args.out)
                except (RuntimeError, timings.TimeoutError):
                    print("The packaged deletion review could not be opened by desktop automation.", flush=True)
                win.close()
                proc.wait(timeout=20)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                server.shutdown()
                db.db.close()


def capture_deletion(desk, proc, win, out):
    completed = win.child_window(title="Completed", control_type="CheckBox")
    if not completed.exists(timeout=0.8):
        completed = win.child_window(title="Completed", control_type="Button")
    activate(completed)
    tree = win.child_window(control_type="Tree")
    tree.click_input(coords=(115, 55), button="right")

    def deletion_action():
        for popup in desk.windows(process=proc.pid, visible_only=True):
            for item in popup.descendants(control_type="MenuItem"):
                if item.window_text().startswith("Delete downloaded files"):
                    return item
        return None

    wait(deletion_action, 5).invoke()
    review = find_owned(desk, proc, "Review file deletion")
    shot(review, out / "deletion-review.png")
    send_keys("{ESC}")


if __name__ == "__main__":
    main()
