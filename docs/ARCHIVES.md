# Archive manager

**Archive manager** groups recognized multipart names from a matching download source, destination and intake batch. Expand a group for individual parts, progress, total size when known and gaps within the observed range. Check the publisher's manifest for trailing volumes that the group cannot infer. Keep names and order intact.

Select **Extract local archive**, open the first volume, and enter a password if needed. Install the Engine Manager's **7-Zip** for supported external formats. A local ZIP can use the Python extractor. Test a suspicious or incomplete package against the publisher's checksum first. The backend inspects archive entries, rejects unsafe paths and link-like entries, and checks configured size, file count, compression ratio and available space. Output is staged before it is published. A wrong password, unsupported format, missing volume or integrity failure leaves an error you can view from the job.

Enable **Extract completed multipart packages** to admit eligible complete jobs automatically. Also confirm you trust their contents. The extractor retains originals and does not automatically discard archives. Use **Files** after reviewing verified output and associated volumes. Cancelling a queued extraction preserves its original archive. See [policy defaults](SETTINGS.md) and [current test limits](../STATUS.md).
