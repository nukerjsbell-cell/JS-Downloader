# Windows transfer benchmarks

Each test streamed 384 MiB of generated, deterministic data from a loopback HTTP/1.1 server into an isolated destination, then verified the result against its separate SHA-256. Both builds used the same Python environment. The four-worker configuration uses a fixed limit in 0.1.0 and an adaptive maximum in 0.2.0. Timings include output verification. These are one-run observations on this workstation, not Internet throughput guarantees.

| Build | HTTP workers setting | Wall time | Throughput | CPU time | Peak working set | Process write I/O | Durable checkpoints |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.1.0 | 1 | 8.254 s | 46.52 MiB/s | 6.438 s | 36.24 MiB | 410.30 MiB | 1,536 |
| 0.2.0 | 1 | 6.270 s | 61.24 MiB/s | 5.469 s | 38.89 MiB | 390.46 MiB | 384 |
| 0.1.0 | 4 | 6.498 s | 59.09 MiB/s | 6.688 s | 39.16 MiB | 410.01 MiB | 1,536 |
| 0.2.0 | Up to 4 | 4.776 s | 80.40 MiB/s | 6.172 s | 46.78 MiB | 390.46 MiB | 384 |

Timed synchronization fell from 1.080 to 0.592 seconds at one worker. Timed SQLite block commits fell from 2.103 to 1.308 seconds. Verification fell from 3.588 to 2.456 seconds. With parallel workers, aggregate per-thread operation timing can exceed wall time because the operations overlap. Windows process counters include the synthetic server, socket operations and file activity, so they cannot isolate physical disk writes. GUI responsiveness was exercised interactively and in automated desktop tests. No independent frame-time, HDD saturation or device-level counters were collected.

## Authorized Ubuntu torrent sample

The v0.2.0 run on Canonical’s Ubuntu Server 24.04.5 torrent retained an observed high of 43,024,384 engine-reported bytes during the 55-second test. Peak telemetry was 31 connections and 2,435,513 B/s. The v0.1.0 run, with the same aria2 executable and SHA-compatible upstream torrent, observed 43,712,512 download bytes in its own 55-second window. Different peer availability and momentary rate spikes make these two runs unsuitable for declaring a throughput winner. The comparison used the preserved build, not a separately installed torrent client. The full ISO was not downloaded.

The same official torrent descriptor was separately downloaded through the direct HTTP engine and its 311,682 bytes matched SHA-256 `81d2234a304fbed595c78df9ec243ae7695263f591f3dabedcb808e5cd7615c8`.

Reproduce with benchmark_http.py and qa_public.py. Raw results are in the evidence folder and v0.1.0 checkpoint.

An authorized magnet for the same torrent used the configured tracker with public discovery restricted while privacy was unknown. It retrieved metadata and then received 21,872,640 reported bytes with up to 13 connections in its 45-second sample. The test did not publish or verify a complete ISO.

The 10 GiB test streamed and verified 10,737,418,259 bytes in 204.3 seconds. The result matched SHA-256 `0058e4afe4a98e89ec58ba4dd52cf5b7b2d2885a93c90d0f23b24def7b75bb6f`.

## Obsidian Edition comparison

The following runs used the preserved v0.2.0 source and the final v0.3.0 source on the same machine. The files and URLs were synthetic. Both 384 MiB downloads used the same adaptive HTTP settings and verified the final SHA-256.

| Version | Throughput | Wall time | CPU time | Peak working set | Durable checkpoints |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.2.0 | 85.51 MiB/s | 4.491 s | 5.578 s | 45.74 MiB | 384 |
| 0.3.0 | 86.60 MiB/s | 4.434 s | 5.250 s | 46.15 MiB | 384 |

This single comparison shows similar throughput. It does not establish a general speed improvement. The benchmark has no Qt window. Process-wide write counters were 390.46 and 390.52 MiB respectively.

A separate approximately 5.5-second desktop run measured a 16 ms Qt timer while two fixture transfers ran and the dashboard was visible at 100%. Its p95 interval was 16.44 ms in both versions. The slowest observed interval was 17.82 ms before and 22.58 ms after. Both runs committed the same total fixture bytes. These are event-loop timer readings, not a frame-rate benchmark. Screenshot capture and page transitions were verified separately with the visible app at 100% and 150%.
