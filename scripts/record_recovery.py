"""Record an isolated packaged crash and verified resume demonstration."""
import argparse
import hashlib
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import threading
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pywinauto import Desktop

from capture_gallery import ROOT, find_owned, shot
from engines import locate
from qa_packaged import wait
from storage import Store
from test_recovery import DATA, Handler, Server, SHA


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distribution", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    app = args.distribution.resolve() / "JSDownloader.exe"
    ffmpeg = locate("FFmpeg")
    if ffmpeg is None:
        raise SystemExit("Install the verified FFmpeg engine before recording.")
    output = args.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="JSDownloader-Demo-", dir=Path(os.environ["PUBLIC"]) / "Documents") as tmp:
        root = Path(tmp)
        env = {**os.environ, "JSD_HOME": str(root / "Library"), "JSD_ENGINES": str(root / "Engines")}
        env.pop("QT_QPA_PLATFORM", None)
        db = Store(env["JSD_HOME"])
        db.save("destination", str(root / "Downloads"))
        db.save("notify", False)
        db.save("connections", 1)
        title = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Inter.ttf"), 22)
        frames = root / "frames"
        frames.mkdir()
        rendered = root / "window.png"
        counter = 0

        def frame(window, caption, count=1):
            nonlocal counter
            if window:
                shot(window, rendered, crop_footer=True)
                screen = ImageOps.contain(Image.open(rendered).convert("RGB"), (1280, 672))
            else:
                screen = None
            image = Image.new("RGB", (1280, 720), "#100c16")
            if screen:
                image.paste(screen, ((1280 - screen.width) // 2, 0))
            draw = ImageDraw.Draw(image)
            draw.line((26, 672, 1254, 672), fill="#6646a0", width=2)
            draw.text((28, 685), caption, font=title, fill="#f6ecff")
            if screen is None:
                draw.text((28, 325), "JS Downloader — Obsidian Edition", font=title, fill="#ead1fd")
                draw.text((28, 366), "The running process was terminated for this recovery test.", font=title, fill="#dbcedf")
            path = frames / f"{counter:04d}.png"
            image.save(path)
            counter += 1
            for _ in range(count - 1):
                shutil.copyfile(path, frames / f"{counter:04d}.png")
                counter += 1

        with Server(("127.0.0.1", 0), Handler) as server:
            server.mode, server.tag, server.slow, server.requests = "ok", '"demo-v1"', True, []
            threading.Thread(target=server.serve_forever, daemon=True).start()
            key = db.add(
                f"http://127.0.0.1:{server.server_port}/resource-pack.bin",
                name="Studio resource pack.bin", opts={"checksum": SHA, "limit": 1250},
            )
            desktop = Desktop(backend="uia")

            def launch():
                return subprocess.Popen([app], env=env, cwd=root)

            process = launch()
            try:
                window = find_owned(desktop, process, "JS Downloader")
                frame(window, "A packaged Windows build downloads a deterministic 8 MiB fixture.", 12)
                wait(lambda: 0 < db.get(key)["done"] < len(DATA))
                for _ in range(5):
                    frame(window, "Completed blocks are synchronized, hashed, and saved in the local library.")
                process.kill()
                process.wait(timeout=15)
                saved = db.get(key)["done"]
                assert 0 < saved < len(DATA)
                frame(None, f"Forced stop at {saved:,} committed bytes.", 10)
                server.requests.clear()
                process = launch()
                window = find_owned(desktop, process, "JS Downloader")
                frame(window, "Restarting the same packaged application with the same fixture library.", 8)
                stop = time.monotonic() + 20
                while db.get(key)["state"] != "Completed" and time.monotonic() < stop:
                    frame(window, "The job checks saved blocks and requests the remaining bytes.")
                    time.sleep(0.14)
                job = db.get(key)
                assert job["state"] == "Completed", job["message"]
                assert (saved, len(DATA) - 1) in server.requests, server.requests
                with Path(job["final"]).open("rb") as result:
                    assert hashlib.file_digest(result, "sha256").hexdigest() == SHA
                frame(window, f"Completed. Resumed at byte {saved:,}; the full SHA-256 matched.", 20)
                window.close()
                process.wait(timeout=15)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                db.db.close()
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-framerate", "6", "-i",
            str(frames / "%04d.png"), "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", output,
        ], check=True)
        print(f"Recorded verified process recovery at byte {saved:,}.", flush=True)


if __name__ == "__main__":
    main()
