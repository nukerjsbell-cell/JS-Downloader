# Download Rescue

JS Downloader resumes eligible HTTP transfers after network loss, a restart, or a crash. In a download’s properties you can inspect committed amounts, validator information, the full-file digest when available, and recent state changes. **Resume or retry selected** checks the existing partial. **Replace link** can restore access to the same representation after a signed link expires. A paused HTTP job can be moved with **Move paused download**.

```mermaid
flowchart LR
    A[Receive block] --> B[Write into staging file]
    B --> C[Synchronize file data]
    C --> D[Commit offset, length and SHA-256 in SQLite]
    D --> E[Recheck stored bytes on resume]
    E --> F[Request missing ranges]
    F --> G[Hash and publish complete output]
```

Uncommitted bytes can exist on disk after interruption. The resume path counts committed blocks whose bytes verify. It compares the source identity, accepted validators, range behavior and length. A range response must cover the advertised request. A changed representation, stale validator, no compatible range support, an unrelated partial, or a missing source can require a fresh copy. The final locally calculated SHA-256 verifies continued content against the recorded result. A publisher-provided digest additionally checks that the completed file is the intended one.

To import an existing contiguous browser partial, open **Link grabber → Recover partial**, choose the file, give a direct URL, and enter the publisher's complete SHA-256 or SHA-512. Confirm the partial belongs to that file. This feature cannot infer the layout of a fragmented browser download.

When a drive goes away, reconnect it and verify the staging path before resuming. Leave valid checkpoints in place. **Delete partial data** deliberately removes the retained bytes and resumable map after review. External engines use their own recovery files and can expose different information. See [Files and storage](../FILES.md).
