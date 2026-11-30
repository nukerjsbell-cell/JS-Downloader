# Build and test

Use Windows x64, Git, 64-bit CPython 3.14.10, and the Windows .NET Framework compiler at %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe. Install Inno Setup 7.1.1 to compile Setup. Extract GitHub's source ZIP or clone the repository using the HTTPS URL in GitHub's **Code** menu.

~~~powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:JSD_HOME = Join-Path $env:TEMP 'jsd-dev-library'
$env:JSD_ENGINES = Join-Path $env:JSD_HOME 'engines'
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe scripts/install_test_engines.py
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m ruff check .
py -3.14 -m venv .venv-runtime
.\.venv-runtime\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-runtime\Scripts\python.exe build_windows.py
~~~

The distribution appears under dist/v0.3.0/JSDownloader. It includes the .NET native host compiled from browser/NativeHost.cs, the extension sources, and the GUI. Use separate library paths for simultaneous instances. In a clean Git checkout, build the release artifacts using the actual path to the Inno compiler.

~~~powershell
.\.venv-runtime\Scripts\python.exe scripts/package_release.py --iscc 'C:\Program Files (x86)\Inno Setup 7\ISCC.exe'
~~~

The release folder contains Setup, a complete portable archive, a Git-source archive, verified upstream Qt source archives, an SBOM, and SHA-256 and commit metadata. The source ZIP without a Git worktree supports the desktop build. Release packaging uses Git to record its commit and export original source. Standard builds pin inputs and preserve an inventory. Compilers and archive metadata can make outputs differ byte for byte.

## Implementation map

| Entry point | Responsibility |
| --- | --- |
| main.py, window.py | Initialize Qt, acquire the library lock, start the queue and render the main pages. Worker results return through Qt signals. |
| intake.py, resolvers.py, discovery.py | Classify input, inspect representations, list candidates and collect job controls. |
| queue_service.py, automation.py, bandwidth.py | Admit jobs, supervise stop events, share limits and enforce schedule and dependency constraints. |
| transfer.py, range_map.py, checkpoint.py, http_policy.py | Probe representations, allocate missing ranges, adapt worker counts, synchronize data and verify publication. |
| storage.py | SQLite and DPAPI. Jobs, blocks, settings, traffic and events hold transfer state. File manifests, journals and hidden history are additive schema v1 tables. |
| adapters.py, processes.py, engines.py | Validate tools and inputs, supervise subprocesses and interpret engine output. |
| browser/, browser.py | Validate allowed origins and length-prefixed JSON, write encrypted inbox files, and register the host in HKCU. |
| archives.py, file_management.py, windows_files.py | Validate archive paths, track file identity, stage reviewed removal and reconcile interrupted operations. |
| visuals.py, obsidian.py, motions.py, transfer_rows.py | Draw the interface, theme and brand. Render bounded transitions and transfer status. |

~~~mermaid
sequenceDiagram
    participant Q as Queue
    participant H as HTTP engine
    participant D as SQLite
    participant F as File
    Q->>H: Admit job with stop event
    H->>D: Read committed ranges
    H->>F: Validate saved bytes
    H->>H: Confirm source identity and request gaps
    H->>F: Write and synchronize block
    H->>D: Commit offset, size and SHA-256
    H->>F: Verify and publish output
    H->>D: Record result and ownership
~~~

~~~mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Downloading
    Downloading --> Paused
    Downloading --> Waiting
    Downloading --> Attention
    Downloading --> Verifying
    Paused --> Queued
    Waiting --> Queued
    Attention --> Queued: explicit retry
    Verifying --> Completed
~~~

The diagram shows a common HTTP path. Engine-specific work has additional states. Check Queue.work and the adapters for the full error and state mapping. The local events table records recent state changes and the diagnostics view can export aggregate status. The staging file retains synchronized data before a transaction records its block. Managed operations check identity before moving or removing verified files. See [file operations](../FILES.md).

## Extending the application

- Add a narrowly scoped provider matcher in resolvers.py and use its bounded document fetch. Return direct URL candidates for review. Cover success, malformed metadata and unrelated hosts with loopback fixtures.
- Reuse theme, button, accessible-name and surface helpers in GUI changes. Keep slow work in the queue or background bridge. Check keyboard focus and 100% and 150% Windows display scaling.
- Put deterministic test cases in the relevant Windows unittest module. Verify observed bytes, hashes, or states using isolated paths.
- Follow the [release guide](RELEASING.md) and keep the application, manifest, installer and tag versions in sync.
