# Runtime components and sources

See the [dependency inventory](docs/DEPENDENCIES.md) for exact versions and roles in the Windows distribution. The [runtime source and replacement guide](docs/DISTRIBUTION.md) explains the separate Qt source asset and how to replace compatible libraries.

JS Downloader uses dynamically loaded Qt 6.12.0, PySide6 Essentials and Shiboken 6.12.0 under LGPL v3. Qt is copyright The Qt Company Ltd. and contributors. The package includes the LGPL v3 and GPL v3 texts. Users may replace the compatible Qt libraries in _internal or rebuild the application from its supplied Python sources. Reverse engineering for debugging modifications to those libraries is permitted. Source and building instructions are available from the maintainers. [Qt licensing](https://doc.qt.io/qt-6/lgpl.html) · [Qt source](https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.12.0) · [Qt for Python 6.12.0 source archives](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/)

The licenses directory contains the Python distribution notice and notices from the installed Requests, urllib3, certifi, idna, charset-normalizer, packaging, setuptools, PyInstaller and Qt wheels. The app uses the unmodified PyInstaller bootloader with its distribution exception. [PyInstaller documentation](https://pyinstaller.org/en/stable/usage.html) · [Requests documentation](https://requests.readthedocs.io/en/latest/user/advanced/)

Optional engines are installed separately. The engine manager downloads specific upstream assets and verifies SHA-256 before unpacking. Version pins are documented in engines.py and match the distributor packages indexed by Microsoft. The FFmpeg project links to Gyan’s Windows builds. [WinGet manifests](https://github.com/microsoft/winget-pkgs) · [FFmpeg Windows distributions](https://ffmpeg.org/download.html)

| Optional component | Distribution and license reference |
| --- | --- |
| aria2 1.37.0 | [Official release and source](https://github.com/aria2/aria2/releases/tag/release-1.37.0) · [Command and RPC manual](https://aria2.github.io/manual/en/html/aria2c.html) |
| yt-dlp 2026.11.23 | [Upstream source, bundled executable licenses and supported extraction behavior](https://github.com/yt-dlp/yt-dlp) |
| FFmpeg and ffprobe 9.0.2 | [Gyan release](https://github.com/GyanD/codexffmpeg/releases/tag/9.0.2) · [FFmpeg license](https://ffmpeg.org/legal.html) · [FFmpeg manual](https://ffmpeg.org/ffmpeg.html) |
| 7-Zip 26.06 | [Official binaries and source](https://github.com/ip7z/7zip/releases/tag/26.06) · [License and unRAR restriction](https://www.7-zip.org/license.txt) |
| Deno 2.9.8 | [Official source and MIT license](https://github.com/denoland/deno/tree/v2.9.8) |

HTTP implementation follows the validator, range and representation semantics in RFC 9110. Browser integration follows the native-messaging specifications. [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html) · [Chrome native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) · [Firefox native messaging](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Native_messaging)

The Obsidian edition bundles Cinzel and Inter under the SIL Open Font License 1.1. Both font license and copyright texts ship in the assets/fonts directory. Refer to ASSET-NOTES.md for the original illustration, shell icon and synthesized audio cues.

Setup uses Inno Setup by Jordan Russell and Martijn Laan. Its license ships under licenses/Inno-Setup.txt. [Inno Setup](https://jrsoftware.org/isinfo.php)

