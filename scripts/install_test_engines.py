"""Install the verified engines required by the Windows fixture tests."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engines import HOME, install, locate


def main():
    for name in ("aria2", "yt-dlp", "FFmpeg", "7-Zip"):
        install(name)
        if locate(name) is None:
            raise SystemExit(f"{name} is missing after verified installation in {HOME}.")
        print(f"{name} installed", flush=True)


if __name__ == "__main__":
    main()
