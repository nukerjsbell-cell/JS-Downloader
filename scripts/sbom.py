"""Write the CycloneDX inventory for a built Windows payload."""
import hashlib
from importlib import metadata
from compression import zstd
import json
from pathlib import Path
import platform
import pyexpat
import re
import sqlite3
import ssl
import sys
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engines import PINS

# Build requirements detected in the desktop runtime or its bootloader.
EMBEDDED = {
    "certifi", "charset-normalizer", "idna", "packaging", "pyinstaller", "pyside6-essentials",
    "requests", "setuptools", "shiboken6", "urllib3",
}
ENGINE_LICENSES = {
    "aria2": "GPL-2.0-or-later", "yt-dlp": "GPL-3.0-or-later", "FFmpeg": "GPL-3.0-only",
    "7-Zip": "LGPL-2.1-or-later AND BSD-3-Clause AND LicenseRef-unRAR", "Deno": "MIT",
}


def library(name, version, license_text, source, distribution, kind="library", **extra):
    result = {
        "type": kind,
        "bom-ref": f"{name}@{version}",
        "name": name,
        "version": version,
        "licenses": [{"expression": license_text}],
        "properties": [{"name": "js-downloader:distribution", "value": distribution}],
        **extra,
    }
    if source:
        result["externalReferences"] = [{"type": "vcs", "url": source}]
    return result


def wheel(name, version):
    info = metadata.metadata(name)
    license_text = info.get("License-Expression")
    if name == "pyinstaller":
        license_text = "GPL-2.0-or-later WITH PyInstaller-exception"
    elif name in ("pyside6-essentials", "shiboken6"):
        license_text = "LGPL-3.0-only"
    elif name == "certifi":
        license_text = "MPL-2.0"
    elif name == "requests":
        license_text = "Apache-2.0"
    ref = []
    for item in info.get_all("Project-URL") or []:
        label, _, url = item.partition(",")
        if label.strip().lower() in ("homepage", "source", "repository", "documentation") and url.strip().startswith("https://"):
            ref.append({"type": "website" if label.strip().lower() == "homepage" else "other", "url": url.strip()})
    result = library(name, version, license_text or "NOASSERTION", None,
                     "bundled" if name in EMBEDDED else "build only",
                     purl=f"pkg:pypi/{name}@{version}")
    if not license_text:
        result["licenses"] = [{"license": {"name": info.get("License") or "See upstream license"}}]
    if ref:
        result["externalReferences"] = ref
    return result


def file_entry(root, file):
    with file.open("rb") as content:
        sha = hashlib.file_digest(content, "sha256").hexdigest()
    relative = file.relative_to(root).as_posix()
    return {
        "type": "file", "bom-ref": "file:" + relative, "name": relative,
        "hashes": [{"alg": "SHA-256", "content": sha}],
    }


def main():
    payload, target, version, commit = sys.argv[1:]
    payload = Path(payload)
    project = library("JS Downloader", version, "GPL-3.0-only", None, "bundled", kind="application")
    project["properties"].append({"name": "js-downloader:git-commit", "value": commit})
    components = []
    for line in (ROOT / "requirements-runtime.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r"([\w.-]+)==([^\s]+)", line)
        if match:
            name, pinned = match.groups()
            components.append(wheel(name.lower().replace("_", "-"), pinned))
    components.extend([
        library("CPython", platform.python_version(), "PSF-2.0", "https://github.com/python/cpython", "bundled"),
        library("Qt", metadata.version("PySide6-Essentials"), "LGPL-3.0-only",
                "https://code.qt.io/cgit/qt/qtbase.git", "bundled"),
        library("SQLite", sqlite3.sqlite_version, "LicenseRef-SQLite-Public-Domain",
                "https://sqlite.org/src", "bundled"),
        library("OpenSSL", ssl.OPENSSL_VERSION.split()[1], "Apache-2.0",
                "https://github.com/openssl/openssl", "bundled"),
        library("Expat", pyexpat.EXPAT_VERSION.removeprefix("expat_"), "MIT",
                "https://github.com/libexpat/libexpat", "bundled"),
        library("zlib-ng", zlib.ZLIBNG_VERSION, "Zlib", "https://github.com/zlib-ng/zlib-ng", "bundled"),
        library("zstd", zstd.zstd_version, "BSD-3-Clause", "https://github.com/facebook/zstd", "bundled"),
        library("Visual C++ runtime x64", "14.44+", "LicenseRef-Microsoft-VC-Runtime",
                None, "external prerequisite"),
        library("Inno Setup", "7.1.1", "LicenseRef-Inno-Setup", "https://github.com/jrsoftware/issrc", "installer engine and build tool"),
    ])
    for name, (pinned, asset, sha, _) in PINS.items():
        repository = "https://github.com/" + asset.split("/releases/")[0]
        engine = library(name, pinned, ENGINE_LICENSES[name], repository, "optional separate download", kind="application")
        engine["externalReferences"].append({
            "type": "distribution", "url": "https://github.com/" + asset,
            "hashes": [{"alg": "SHA-256", "content": sha}],
        })
        components.append(engine)
    for file in sorted(payload.rglob("*")):
        if file.is_file() and file.suffix.lower() in (".exe", ".dll", ".pyd", ".ttf", ".wav"):
            components.append(file_entry(payload, file))

    output = {
        "$schema": "https://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "metadata": {"component": project},
        "components": components,
        "dependencies": [{
            "ref": project["bom-ref"],
            "dependsOn": [
                c["bom-ref"] for c in components
                if any(p["value"] in ("bundled", "external prerequisite") for p in c.get("properties", []))
            ],
        }],
    }
    Path(target).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
