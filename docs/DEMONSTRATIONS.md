# Reproducing demonstrations

Use a fixture library and an isolated Windows desktop when recording. Capture only the test window. Review every frame before sharing. See the [gallery](media/README.md) for the captured release UI.

| Scenario | Reproduction |
| --- | --- |
| Overview and design | scripts/capture_gallery.py captures the packaged UI. qa_obsidian.py exercises page transitions and scaling. |
| Install and first launch | Run Setup in a separate account or with an isolated install and library directory. Open the installed application. |
| Large direct transfer | qa_large.py streams deterministic data and checks the final hash. |
| Adaptive acceleration | benchmark_http.py measures bounded HTTP worker configurations. |
| Connection interruption | Run `python -m unittest test_recovery -v`. |
| Termination and restart | Run `python qa_packaged.py dist/v0.3.0/JSDownloader`. It terminates after a durable block, checks the resume range and verifies the final hash. Install FFmpeg for its conversion check. |
| Public Ubuntu torrent | Use `python qa_public.py --mode torrent` to take an authorized bounded sample. |
| Browser capture | Use the [Chrome, Edge, or Firefox guide](BROWSER.md) with a public authorized link. The packaged test checks native-origin authorization. |
| Media download and conversion | test_integration.py exercises generated DASH and test_tools.py checks local conversion. |
| Multipart archives | test_tools.py exercises multipart and malformed fixtures. |
| Managed removal | qa_file_ui.py and test_file_management.py exercise real Windows file operations with isolated files. |
| Storage manager | Open the gallery fixture and inspect the storage breakdown and cleanup review. |
| Gaming mode | test_v020.py reproduces process cap changes and retained HTTP ranges. |
| Obsidian motion | qa_obsidian.py supports source UI transition capture. |

The release's `JSDownloader-v0.3.0-Recovery-Demo.mp4` shows an actual process termination and continuation from the committed offset. The recording harness checks the resumed range and full SHA-256 before creating the clip. Run `python scripts/record_recovery.py dist/v0.3.0/JSDownloader build/recovery-demo.mp4` to reproduce it with the FFmpeg engine installed. Use the test scripts for the other scenarios while video coverage expands.
