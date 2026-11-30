# Dependency inventory

The release SBOM records Python distribution names and versions, bundled native files and their digests, and external engine pins. The lock includes build dependencies as well as the runtime imports. The portable ZIP and Setup contain the same application runtime payload. Read [replacement and source instructions](DISTRIBUTION.md) and [third-party notices](../THIRD-PARTY.md) for redistribution details.

| Component | Version and license | Where it is used |
| --- | --- | --- |
| [CPython](https://www.python.org/downloads/release/python-31410/) | 3.14.10, PSF 2.0 and bundled notices | Required runtime and standard libraries. Source at [cpython v3.14.10](https://github.com/python/cpython/tree/v3.14.10). |
| [Qt](https://doc.qt.io/qt-6/) | 6.12.0, LGPLv3 for shipped modules | Required native interface libraries and plugins. [Qt source](https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.12.0) |
| [PySide6 Essentials and Shiboken](https://doc.qt.io/qtforpython-6/) | 6.12.0, LGPLv3 and GPLv3 alternatives | Required Python binding and runtime. [Release sources](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/) |
| [SQLite](https://sqlite.org/) | 3.50.4, public domain | Runtime library and durable transaction store. [Source](https://sqlite.org/src) |
| [OpenSSL](https://openssl-library.org/) | 3.5.9, Apache 2.0 | Native TLS and hashing via CPython. [Source](https://github.com/openssl/openssl/tree/openssl-3.5.9) |
| [Requests](https://requests.readthedocs.io/) | 2.34.2, Apache 2.0 | HTTP sessions and streaming. [Source](https://github.com/psf/requests) |
| [urllib3](https://urllib3.readthedocs.io/) | 2.8.0, MIT | HTTP connection pooling and transport. [Source](https://github.com/urllib3/urllib3) |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20, MPL 2.0 | Trusted certificate data from the unmodified wheel. [Source](https://github.com/certifi/python-certifi) |
| [charset-normalizer](https://charset-normalizer.readthedocs.io/) | 3.5.3, MIT | HTTP text decoding. [Source](https://github.com/jawah/charset_normalizer) |
| [idna](https://pypi.org/project/idna/) | 3.20, BSD 3-Clause | Internationalized DNS identifiers. [Source](https://github.com/kjd/idna) |
| [packaging](https://packaging.pypa.io/) | 26.4, Apache 2.0 or BSD 2-Clause | Packaging utilities and runtime hooks. [Source](https://github.com/pypa/packaging) |
| [setuptools](https://setuptools.pypa.io/) | 84.2.1, MIT | Build metadata and bundled hook support. [Source](https://github.com/pypa/setuptools) |
| [PyInstaller](https://pyinstaller.org/) | 6.22.3, GPL with bootloader exception | Build and frozen bootloader. [Source](https://github.com/pyinstaller/pyinstaller/tree/v6.22.3) |
| [PyInstaller hooks](https://pypi.org/project/pyinstaller-hooks-contrib/) | 2026.10, GPL 2+ with exception or Apache 2.0 as applicable | Build-only analysis. [Source](https://github.com/pyinstaller/pyinstaller-hooks-contrib) |
| [altgraph](https://altgraph.readthedocs.io/) | 0.17.5, MIT | Build-only PyInstaller graph analysis. [Source](https://github.com/ronaldoussoren/altgraph) |
| [pefile](https://pypi.org/project/pefile/) | 2024.8.26, MIT | Build-only Windows image analysis. [Source](https://github.com/erocarrera/pefile) |
| [pywin32-ctypes](https://pypi.org/project/pywin32-ctypes/) | 0.2.3, BSD 3-Clause | Build-only native tooling. [Source](https://github.com/enthought/pywin32-ctypes) |
| [Pillow](https://python-pillow.org/) | 13.0.0, HPND | QA and documentation captures. [Source](https://github.com/python-pillow/Pillow) |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | 7.1.1, Inno Setup license | Compiler and installer engine. [Source](https://github.com/jrsoftware/issrc/tree/is-7_1_1) |
| [Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) | 14.44 or newer, Microsoft terms | Required Windows-side prerequisite installed independently. |
| [Windows native APIs](https://learn.microsoft.com/en-us/windows/win32/) | Windows and .NET Framework 4.x | DPAPI, registry, Shell file operations, and native messaging host. OS components. |

The Python license includes the native component notices supplied with CPython, including standard-library dependencies. See the [official Windows package SBOM](https://www.python.org/downloads/release/python-31410/) for the larger upstream inventory. Qt's third-party attributions and texts are under [licenses](../licenses). The [asset notes](../ASSET-NOTES.md) record typeface licensing and original asset provenance.

Engine pins and hashes live in [engines.py](../engines.py). They are independently requested upstream downloads. FFmpeg and ffprobe use Gyan's GPLv3 build. yt-dlp's frozen Windows binary includes GPLv3+ dependencies while its upstream Python source is under the Unlicense. 7-Zip combines LGPL, BSD and unRAR restriction terms. Deno uses the MIT license and includes notices for third-party content. See [versions and official sources](../THIRD-PARTY.md).

QA dependencies serve test fixtures and UI automation. They are pinned in [requirements-qa.txt](../requirements-qa.txt). Ruff and pip-audit are developer-only dependencies. Review upstream security advisories when updating build pins. Package advisory checks cover PyPI packages. Native libraries, Windows, and external tools have separate release processes.
