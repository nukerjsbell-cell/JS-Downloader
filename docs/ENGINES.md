# Engine Manager

Open **Engine manager** and select **Install verified build**. Each engine has a pinned upstream package and SHA-256. The manager verifies the complete asset before unpacking it into the current user's engine directory. Windows security software can independently inspect the resulting binaries.

| Engine | Role |
| --- | --- |
| aria2 | Torrents, Metalinks and engine-managed protocol downloads. |
| yt-dlp | Platform extraction, format inspection and media downloads. |
| FFmpeg and ffprobe | Conversion, merging, audio output and local media inspection. |
| 7-Zip | Archive handling beyond the built-in extractor. |
| Deno | JavaScript runtime for supported yt-dlp extraction workflows. |

**Check release** queries the upstream release endpoint for a recognized asset with published digest information. The prompt offers installation or repair if the version matches. Finish active work before changing an engine. Old engine folders let an already-started process finish with its existing version. Use **Diagnostics** to check availability. If verification fails, retry after checking the distributor or network. Avoid overriding a mismatched checksum. Versions, sources, licenses and redistribution scope are in [Third-party notices](../THIRD-PARTY.md).
