# JS Downloader changelog

## 0.3.0 · Obsidian Edition

- Add independent output manifests, a recovery journal and reversible history visibility to SQLite without changing the core schema version.
- Add file review, Recycle Bin, explicit permanent deletion, bulk operations, associated output selection and Storage Manager.
- Replace the visual shell with the Obsidian design system, official open fonts, an engraved JS seal and a photographic header illustration.
- Add themed controls, configurable motion, optional original sound cues, global page and job search, searchable settings, and favourite folders.
- Show measured transfer rates, estimates and verified HTTP progress coverage in the new transfer rows.
- Preserve the v0.2.0 distribution and queue checkpoint format.

## 0.2.0

- Retry temporary Cloudflare origin errors, honor Retry-After, and show the next retry in the queue. Reuse per-origin cooldowns without charging jobs for requests they never sent.
- Classify source responses, reject disguised HTML before publication, and offer explicit HTML saving, page link selection and a browser handoff.
- Add documented resolvers for GitHub release assets, public Dropbox file shares and Internet Archive items.
- Stream into configurable durable checkpoints, reuse HTTP connections, adapt range concurrency and share a live HTTP bandwidth ceiling.
- Turn on DHT and peer exchange for verified public torrent descriptors, reuse cached metadata, distinguish discovery stages, and add peer and tracker snapshots.
- Replace the fixed archive limit with configurable bytes, entry counts and compression-ratio checks.
- Add distinct audio, video and merge states, require all media fragments, and force hardware encoding during the Media Foundation capability test.
- Improve download capture of redirected files and preserve the browser transfer by default.
- Add a live HTTP gaming cap with a cooldown, and optional one-shot power actions behind explicit confirmation and a visible cancellable countdown.
- Add measured upload telemetry, durable byte-coverage visualization and redacted diagnostics export.
- Keep the SQLite schema and checkpoint format compatible with v0.1.0. Ship in a separate distribution directory.
