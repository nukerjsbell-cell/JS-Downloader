# Upgrade and roll back

Use the [installation guide](docs/GETTING-STARTED.md#upgrade-and-rollback) to upgrade. Keep your original runtime folder or previous Setup and a private backup of the library. The SQLite schema version remains 1. Obsidian adds tables for recorded file ownership, file-operation receipts, and hidden history.

Only restore a database backup when its contents are needed. Stop the application first. A backup cannot restore physical output or newer checkpoint bytes. Use Windows Recycle Bin for items that were recycled and read [Files and storage](FILES.md) for recovery staging details.
