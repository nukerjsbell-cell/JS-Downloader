# Runtime source and compatible library replacement

The application is distributed under GNU GPL v3.0 only. See [LICENSE](../LICENSE). The Windows distribution uses unmodified, installed Python wheels and loads Qt and Shiboken as separate libraries. Recipients can debug their modifications to those libraries and replace them with compatible builds under the respective library licenses.

Copy the application folder before attempting replacement. In the copy, substitute matching x64 Qt 6.12.0 DLLs and plugin files under _internal/PySide6. A PySide6 or Shiboken change can require rebuilding both parts against the chosen Qt build. Point a virtual environment at your replacement wheels and rerun build_windows.py to regenerate the directory distribution. The app does not verify the Qt DLLs at launch or impose signature checks that would prevent loading a compatible replacement.

The release's Qt source archive contains the upstream 6.12.0 PySide setup source (including Shiboken), Qt Base, SVG and Image Formats source with build files. Each upstream source archive is verified against the pinned public checksum. The application itself compiles none of these libraries and applies no modifications to them. See the source asset's README and original build instructions. [Qt build guide](https://doc.qt.io/qt-6.12/windows-building.html) · [Qt for Python build guide](https://doc.qt.io/qtforpython-6/building_from_source/index.html)

The Windows x64 Qt libraries report a dynamic release build with MSVC 2022. The PySide6 wheel reports Python's limited API. The upstream Windows wheel files are:

| Wheel | Published SHA-256 |
| --- | --- |
| pyside6_essentials-6.12.0-cp310-abi3-win_amd64.whl | `c9a95102aa23c1f86516a30d5a9be37552d324eee7e567eb7508973f1218cb42` |
| shiboken6-6.12.0-cp310-abi3-win_amd64.whl | `a1906cb8116869178c64b6bab52623bbc8b4ceed7b30bfc3c9aa0f6e67f6438e` |

The source bundles contain the upstream build scripts. The wheel provider's original CI invocation and all resolved build flags were not independently reproduced. [PySide6 Essentials files](https://pypi.org/project/PySide6-Essentials/6.12.0/#files) · [Shiboken files](https://pypi.org/project/shiboken6/6.12.0/#files)

Optional engines are downloaded from their respective upstreams by the user. The general distribution does not bundle those engines. The [component inventory](../THIRD-PARTY.md) explains their requirements and licenses.
