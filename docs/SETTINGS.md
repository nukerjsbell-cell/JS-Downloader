# Settings, scheduling, and automation

Open **Settings**, use the search field to find controls, and select **Save settings** when finished. Changes generally take effect in the current application. New queue and transport settings apply as jobs are admitted or re-evaluated. A running engine process can keep its launch options. If app startup is enabled, Windows uses the currently registered installed executable at the next sign-in.

| Setting | Default and accepted values | Effect |
| --- | --- | --- |
| Download folder | Downloads/JS Downloader. Absolute path. | Default destination for newly added jobs. |
| Favourite destinations | Empty. One absolute path per line. | Offers frequently used destinations in review. |
| Network profile | Balanced. Maximum Performance, Gaming, Streaming, Overnight, Data saver or Custom. | Presets adjust concurrency and shared HTTP caps. Overnight affects job admission. |
| Concurrent jobs | 2. Range 1–8. | Bounds concurrent work. Additional jobs can compete for disk and network. |
| Maximum HTTP connections per file | 3. Range 1–16. | Adaptive worker ceiling. Start with the default. |
| Shared HTTP limit | 0. Range 0–10,000,000 KiB/s. | Zero is unlimited. Limits concurrent direct HTTP traffic. |
| Read timeout | 15 s. Range 3–120 s. | Bounds blocked HTTP reads. Increase for slow sources. |
| Retry limit | 0. Range 0–1,000. | Zero allows indefinite transient retries. |
| Connections per HTTP host | 6. Range 1–16. | Restricts pressure on one origin. |
| Archive extraction ceiling | 250 GiB. Range 1–32,768. | Limits expansion. Raise only with a trusted package and available room. |
| Maximum archive entries | 20,000. Range 1–100,000. | Limits entry accounting and extraction. |
| Archive review threshold | Ratio 1,000. Range 1–100,000. | Checks large expansion ratios. |
| Durable checkpoint | 1,024 KiB. Range 256–2,048. | Larger units reduce flushes. Smaller units can retain more recent progress after interruption. |
| Advanced mode | Off. | Shows additional pages and shortcut controls. |
| Compact transfer rows | Off. | Reduces row height. |
| Organize new jobs by file type | Off. | Routes new jobs into category folders. |
| Extract completed multipart packages | Off. | Queues eligible archive extraction. |
| Collect clipboard links for review | Off. | Adds detected clipboard URLs to Link grabber review. |
| Show transfer notifications | On. | Shows applicable desktop notifications when the tray is available. |
| Keep downloading in the tray when closed | Off. | Close hides the app. Exit from the tray to stop it. |
| Reserve HTTP file length before transferring | Off. | Reserves staging space for known sizes and can reduce fragmentation. |
| Motion quality | Balanced. Full, Balanced, Reduced, Off. | Controls animation scope and duration. |
| Play quiet sounds for important results | Off. | Enables synthesized feedback. Suppressed by gaming mode. |
| Accent | Lavender. Orchid, Mint, or Sky also available. | Changes UI accent color. |
| Apply gaming cap while running | Empty. Comma-separated executable names. | Detects selected processes and enables the temporary HTTP cap. |
| Gaming HTTP cap | 512 KiB/s. Range 32–1,000,000. | Reduces gaming bandwidth impact. New gaming transfers use one connection and smaller commits. |
| Torrent watch folder | Empty. An existing directory. | Admits detected torrent descriptors. |
| Open JS Downloader when I sign in | Off. | Registers this application for the Windows user. Packaged edition required. |
| HTTP proxy | Empty. Valid HTTP or HTTPS URL. | Routes supported direct HTTP traffic through the configured proxy. |
| Keyboard shortcuts | Factory mappings shown in Advanced settings. | Rebind using distinct nonempty key sequences. Keep familiar bindings for frequent commands. |

Use **Scheduler** to review delayed and dependent jobs. Set the start time, dependency, network profile requirement or storage criteria in intake where available. Gaming mode can come from profile selection or process detection. Overnight admission and dependency state can keep an item queued. **Power action after selected transfers** can arm a session-only, cancellable completion action. Verify selected tasks and use the countdown or tray action to cancel when needed. See [tested limits](../STATUS.md).
