# Privacy

## Local library

The default application library is `%LOCALAPPDATA%\JS Downloader`. Its SQLite database records job names, destinations, states, options, hashes and checkpoint ranges. Windows DPAPI protects stored sensitive source data, HTTP credentials and the browser-to-app inbox. Job names, other job metadata and output paths can remain readable to software with access to your Windows profile. Treat database backups and staging folders as private.

JS Downloader contacts download sources, mirrors, supported resolver APIs, and pages you ask it to inspect. Engine Manager contacts GitHub and upstream engine distributors when you request installation or a release check. You choose whether to use the external engines. They can contact sites, CDNs, and trackers, and may disclose your IP address to BitTorrent peers. The application implements no analytics or crash-upload service.

## Browser extension

The extension needs context menus, native messaging and local preference storage. It requests the optional downloads permission if you enable browser download interception. Enabled capture can share a link after its filters pass. Handoff uses the local host allowlist and encrypted local inbox. Review queued links before starting transfers. Clipboard collection is opt-in.

## Retention and reporting

Recorded items and recovery data persist across sessions. Use **Files** to hide history entries, remove verified data, or discard selected partial data. History hiding is reversible and retains the record. For a complete local library reset, exit all JS Downloader processes, back up anything you need, and remove the library using Windows Explorer. Separately remove any downloaded files or browser extension and host registrations you no longer want. Windows or browser backups may retain copies.

**Diagnostics → Export redacted diagnostics** writes a local JSON containing the application and database versions, engine versions, and counts by job kind and state. It has no URLs, paths, or job names. Review any screenshots or additional attachments before sharing.
