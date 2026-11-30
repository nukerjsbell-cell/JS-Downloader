![JS Downloader — Obsidian Edition](docs/media/banner.png)

# JS Downloader — Obsidian Edition

JS Downloader is an open-source Windows download manager with a custom HTTP engine, verified download recovery, and tools for torrents, media, archives, and local storage.

A dropped connection can cost hours on a large transfer. JS Downloader saves and verifies blocks as it works so that it can request only the missing ranges when the server and file still match. Its queue brings direct downloads, optional engines, and file management into one desktop application.

**Windows 10 (1809+) and Windows 11 · x64 · GPL-3.0-only**

[![Windows checks](https://github.com/nukerjsbell-cell/JS-Downloader/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nukerjsbell-cell/JS-Downloader/actions/workflows/ci.yml)

[Download](#download) · [Quick start](#quick-start) · [Screenshots](docs/media/README.md) · [Features](#features) · [Documentation](#documentation) · [Performance](#performance-and-reliability) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

![The Obsidian dashboard showing transfer speed, queue status, and checkpoint coverage](docs/media/dashboard.png)

## Download

Open the [v0.3.0 prerelease](https://github.com/nukerjsbell-cell/JS-Downloader/releases/tag/v0.3.0) for release notes, checksums and all assets.

| File | Use it when |
| --- | --- |
| [Windows x64 installer](https://github.com/nukerjsbell-cell/JS-Downloader/releases/download/v0.3.0/JSDownloader-v0.3.0-Windows-x64-Setup.exe) | You want the recommended installation, a Start Menu shortcut, and Windows uninstallation. |
| [Portable ZIP](https://github.com/nukerjsbell-cell/JS-Downloader/releases/download/v0.3.0/JSDownloader-v0.3.0-Windows-x64-Portable.zip) | You want to extract the complete application to a folder you choose. Settings and history still use LocalAppData. |
| [Source code ZIP](https://github.com/nukerjsbell-cell/JS-Downloader/releases/download/v0.3.0/JSDownloader-v0.3.0-Source.zip) | You want to inspect, modify, or compile the application. Follow the [build guide](docs/DEVELOPMENT.md). |

Direct HTTP transfers work without optional engines. Both Windows packages use Microsoft's Visual C++ x64 runtime and include Python and Qt. Install optional engines through **Engine manager** for torrents, media processing, and some archive formats. The Windows binaries are unsigned. Compare the download's SHA-256 before running it. [Checksums](https://github.com/nukerjsbell-cell/JS-Downloader/releases/download/v0.3.0/SHA256SUMS.txt) · [Installation guide](docs/GETTING-STARTED.md)

## Quick start

1. Run Setup or extract the entire portable archive and open **JSDownloader.exe**.
2. Open **Settings**, choose an absolute download folder, and select **Save settings**.
3. Paste an authorized HTTP or HTTPS link into the top bar and select **Add download**.
4. Check the name, destination, and source in **Review download**, then select **Add to queue**.
5. Open **All downloads** to pause, resume, or view file properties. Open **Engine manager** to add optional tools.

## Features

| Area | What you can do |
| --- | --- |
| [Direct downloads](docs/DOWNLOADS.md) | Queue, prioritize, and review links. Parallelize eligible HTTP transfers, share a speed limit, and let retries respect server cooldowns. |
| [Download Rescue](docs/RESCUE.md) | Continue from verified ranges after a disconnect or crash. Replace an expired link when the stored identity and new response agree. |
| [Torrents](docs/TORRENTS.md) | Add a torrent file or magnet, see telemetry and files, and manage upload or seeding through aria2. |
| [Media and conversion](docs/MEDIA.md) | Inspect authorized media, choose formats, merge streams, or convert local files with FFmpeg. |
| [Archives](docs/ARCHIVES.md) | Group multipart downloads, check the archive, and extract to a fresh destination under size and path checks. |
| [Files and storage](FILES.md) | Review owned files before recycling or deletion, move tracked output, and identify retained space. |
| [Browser integration](docs/BROWSER.md) | Send links to Link grabber from Chrome, Edge, or Firefox. Chromium and Firefox extensions are supplied as source. |
| [Automation and settings](docs/SETTINGS.md) | Control queue admission, scheduled and dependent jobs, gaming caps, notifications, keyboard shortcuts, and motion. |

## Documentation

[Getting started](docs/GETTING-STARTED.md) · [Settings and scheduler](docs/SETTINGS.md) · [Engines](docs/ENGINES.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Demonstrations](docs/DEMONSTRATIONS.md) · [Implementation and build](docs/DEVELOPMENT.md) · [Dependencies and attribution](THIRD-PARTY.md)

```mermaid
flowchart LR
    B[Browser extension] --> N[Native messaging host]
    N --> I[Encrypted handoff]
    I --> U[Obsidian desktop UI]
    U --> Q[Queue and policy]
    Q --> H[Custom HTTP engine]
    Q --> E[Optional external engines]
    Q --> D[(SQLite library)]
    H --> D
    H --> F[Staging and verified output]
    E --> F
    F --> S[Managed files and storage]
```

## Performance and reliability

In one same-machine test with a **384 MiB** loopback HTTP fixture, v0.3.0 delivered **86.60 MiB/s** compared with **85.51 MiB/s** in v0.2.0. Both results include final SHA-256 verification. A separate UI test measured a **16.44 ms** p95 interval on a 16 ms Qt timer in both versions. Internet throughput and responsiveness depend on your source, computer, and storage. [Methods and benchmark results](BENCHMARKS.md)

The packaged executable recovered a deliberately interrupted HTTP fixture from the exact saved offset and produced the expected full-file SHA-256. See [the verification status and feature limits](STATUS.md).

## Project and support

[Support](SUPPORT.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Privacy](PRIVACY.md) · [Responsible use](DISCLAIMER.md) · [Third-party acknowledgments](THIRD-PARTY.md)

Copyright © 2026 V - jsbell. Original code is licensed under GNU GPL version 3 only. [Copyright and license scope](COPYRIGHT.md)
