"""Check browser manifests, JavaScript syntax, and local documentation links."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def check_browser(payload):
    source = ROOT / "browser"
    for family, version in (("chromium", 3), ("firefox", 2)):
        manifest = json.loads((source / family / "manifest.json").read_text())
        if manifest["manifest_version"] != version:
            raise ValueError(f"Unexpected manifest version for {family}")
        if set(manifest["permissions"]) != {"contextMenus", "nativeMessaging", "storage"}:
            raise ValueError(f"Unexpected required browser permissions for {family}")
        if manifest["optional_permissions"] != ["downloads"]:
            raise ValueError(f"Unexpected optional browser permissions for {family}")
        if payload:
            extension = payload / "browser" / family
            for path in [*manifest["icons"].values(), "manifest.json", "background.js", "options.html", "options.js"]:
                if not (extension / path).is_file():
                    raise ValueError(f"Missing extension content in {family}: {path}")
    for file in sorted(source.glob("*.js")):
        subprocess.run(["node", "--check", str(file)], check=True)


def check_links():
    files = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
    missing = []
    for file in files:
        text = file.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            link = urlsplit(target)
            if link.scheme or not link.path or re.fullmatch(r"(\.\./)+(releases|issues|discussions)(/.*)?", link.path):
                continue
            if not (file.parent / unquote(link.path)).exists():
                missing.append((file.relative_to(ROOT), target))
    for file, link in missing:
        print(f"{file}: missing {link}")
    if missing:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path)
    args = parser.parse_args()
    check_browser(args.payload)
    check_links()
    print("Browser and local documentation checks passed.")


if __name__ == "__main__":
    main()
