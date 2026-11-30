# Troubleshooting

| Symptom | Check |
| --- | --- |
| Stuck at zero | Check **All downloads**, its tooltip or properties, the schedule, dependency, network profile, free space, and pause state. Verify access from the same Windows account. |
| HTTP 403 | Check authorization and whether the direct link expired. Obtain a fresh authorized URL and use **Replace link** when identity can still be verified. |
| HTTP 429 | Allow the displayed Retry-After countdown or remove pressure by lowering per-host concurrency. |
| HTTP 520, 503, or a network error | Check service availability and let the configured cooldown expire. Use an approved mirror for identical data when available. |
| HTML returned for a binary | Inspect the response and look for a sign-in/interstitial in the browser. Use the actual file link. Save HTML explicitly when it is the intended file. |
| Torrent peers or seeders at zero | Verify the official descriptor and seed availability. Unknown magnets can be slow with restricted discovery. Review the configured tracker and applicable firewall rules. |
| Playback or extraction fails | Check extractor output and engine availability. Try a known authorized source or a compatible format. An authenticated or DRM-dependent service can fail even with current engines. |
| Engine missing | Open **Engine manager** and install or repair the verified build. Review the reported digest or access error. |
| Firewall policy | Review the Windows or organization rules for the app and relevant engine. A managed policy may require administrator assistance. |
| Storage error | Confirm the destination and staging volume are online, writable, and have room. Resume after reconnecting. Keep partial data while diagnosing failures. |
| Corrupt or incomplete archive | Compare publisher hashes, check volume numbers and password, and re-fetch affected parts. Review expansion limits. |
| A file cannot be deleted | Close programs holding the file. Review ownership and other job references. Legacy and externally replaced files may require manual Windows management. |
| SmartScreen prompt | Check that the asset came from the release, compare SHA-256, and use Windows policy and reputation signals when deciding whether to run it. |
| Browser integration fails | Reload the source add-on, verify the registered browser and extension ID, and connect again if the exe moved. Try manual send first. |
| Database concerns | Run **Diagnostics → Check database integrity**. Exit and make a private copy before any restore. Restore a consistent SQLite backup; keep matching checkpoint data where possible. |

For reproducible issues, include a minimal synthetic example and an exported redacted diagnostic. [Support](../SUPPORT.md)
