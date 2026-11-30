# Files and storage

Right-click a transfer or select transfers and choose **Files**. The menu is also available with Shift+F10. Open associated files to see what each job published, plus recognized recovery files and original inputs. Files written by earlier builds appear as legacy results. Those results can still be opened, verified against a saved checksum, or kept when you remove a history entry.

- **Remove from download history** hides the record and keeps downloaded files and checkpoints. Undo the most recent history removal using the arrow beside **Files**. A transfer paused for a history operation stays paused after undo.
- **Delete downloaded files** opens a review of application-owned files. The Recycle Bin is the default. The review lists each checked name, location, role and size. Check **Remove selected transfer records after successful deletion** if you also want to hide those records.
- **Delete associated files** includes verified members of a multipart group and published items such as extracted files, subtitles and thumbnails. Pick individual files or use **Select all eligible**. Associated records are hidden only when they were also selected for history removal.
- **Delete partial data** pauses the relevant engine before showing retained files. Removing an HTTP checkpoint also removes its saved block map after the filesystem operation succeeds. The partial cannot resume after its data is deleted.
- **Permanently delete** requires typing **DELETE**. Only checked files are considered. Existing file references, identity, content and Windows locking rules still apply.
- **Rename**, **Move to another folder**, **Verify integrity**, and **Scan with Defender** work from the same menu where applicable. Managed moves cover single-file outputs. Paused HTTP transfers have a separate checkpoint relocation command. To open an executable, use its containing folder and Windows Explorer.
- **Storage manager** scans recorded locations, installed engines, SQLite files and job workspaces. It shows allocated bytes where Windows reports them. Sparse and compressed files may occupy less disk space than their apparent sizes. Cleanup candidates are dormant tracked temporary or recovery records. Every deletion still requires review.

## File ownership

The new build creates file manifests when a transfer publishes its output. A managed file is checked against its Windows file ID, canonical path, size, modified time and saved digest. HTTP partials are additionally checked against their committed block hashes. A replaced file, a different file occupying its name, a hard link, a junction, or an unrelated file in the same directory remains untouched. Jobs that refer to an output as an input can also prevent its removal.

The app deletes individual files and keeps directories that contain unrelated data. Malformed, missing, busy, inaccessible and unsupported files produce individual results. Recycle operations stage one identity-checked file in an adjacent recovery folder and ask the Windows Shell to recycle it. If the Shell rejects the request, the app attempts to restore the source without replacement. A restored item from the Windows Recycle Bin can return to that staging folder and can then be moved to the original location. An interrupted operation is recorded and recovered without continuing a destructive command on startup.

Files from older builds may lack the identity needed for managed deletion. Local source inputs, unverified engine artifacts and files added outside JS Downloader are kept. See STATUS.md for filesystem coverage and other limitations.

Windows file operations use canonical handle checks and write/delete sharing restrictions on the selected file. Permanent removal uses the verified open handle. Recycling uses Windows Shell’s recycle-specific operation flag, and the journal records only the exact item being processed. [Windows file handles](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle) · [Windows Shell file operation flags](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-setoperationflags)
