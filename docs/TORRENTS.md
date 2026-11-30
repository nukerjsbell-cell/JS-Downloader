# Torrent manager

Install **aria2** using [Engine manager](ENGINES.md), then open **Torrent manager**. Paste a magnet link or select a local `.torrent` descriptor. A descriptor usually makes metadata and file choices available sooner. Choose wanted files and set the destination, maximum download and upload rates, or seed target where the review offers these controls. For public transfers, Canonical's official Ubuntu torrent is a practical, authorized example.

Trackers announce the torrent to peers. Seeders offer complete content, and peers can supply individual pieces. aria2 checks piece hashes and preserves its control files for resume. Explicitly private torrent descriptors restrict discovery. Public descriptors can enable DHT and peer exchange. Local discovery and IPv6 are opt-in. Unclassified magnets use a restricted discovery policy until sufficient metadata is available and work best with an active tracker or descriptor.

The manager shows live connection, peer and rate telemetry when aria2 responds. Use the job menu to inspect files and state, pause, or retry. A job with no peers may sit at zero even with a correct tracker. Add a reachable official tracker provided by the publisher or retry with its descriptor. Exact tracker response reports, per-file priority, and timed upload scheduling are unavailable.

BitTorrent participants and trackers may see your public IP address and transfer activity. Upload can occur while downloading. Inspect the seed and upload options before adding a transfer. **Create torrent** builds metadata for a single file you own using an HTTP(S) tracker you provide. Its private flag changes discovery policy. It does not provide a tracker or hosting service.
