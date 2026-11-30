# Install JS Downloader

The Windows x64 build targets Windows 10 1809 and newer and Windows 11. It includes Python and Qt. The release was tested on Windows 10 x64. If Windows lacks the Microsoft Visual C++ v14 x64 runtime (14.44 or newer), install it from Microsoft before using either distribution. Leave room for the application, any engines you install, your downloads, and staging space. [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)

1. Open [GitHub Releases](../../../releases), choose a version, and download the asset ending in **Setup.exe**.
2. Download `SHA256SUMS.txt` alongside it. From PowerShell in the download folder, run `Get-FileHash -Algorithm SHA256 -LiteralPath .\JSDownloader-v0.3.0-Windows-x64-Setup.exe` and compare every character with the entry for Setup.
3. Run Setup, choose the install folder and whether to add a desktop shortcut, then use **JS Downloader** in Start. Setup installs per Windows user.
4. Open **Settings → Download folder**, choose a location, and save. Use **Engine manager** for optional tools. Paste your first link and check it in **Review download**.

Windows may show a reputation warning for the unsigned software. Check the publisher's repository and expected digest before proceeding. Leave Windows security protections enabled. A checksum downloaded from the same repository verifies transfer integrity and does not independently establish publisher identity.

## Portable ZIP

Verify the SHA-256 for the portable ZIP in the same way. Extract the entire archive and launch `JSDownloader.exe` from the extracted `JSDownloader` folder. Keep `_internal`, `browser`, and the executable together. The package needs no Setup. It still uses `%LOCALAPPDATA%\JS Downloader` and the same Windows user's DPAPI keys.

## Upgrade and rollback

Exit from the tray or close the application with tray mode disabled. Keep a private backup of the library and relevant staging directories. Install the new Setup to the same installation folder, or extract the new portable build side by side. Use only one running copy per user library. If the app moved, reconnect browser integration and reapply Windows sign-in startup if you use it. Keep the previous package until the upgrade is verified.

Uninstall from Windows **Installed apps**. The uninstaller removes installed binaries and shortcuts. Downloads, history, settings, and resumable data are left in their separate locations. For browser and startup cleanup, disable those features before uninstalling. Portable app removal is manual. For rollback, exit and launch your previous package. See [upgrade details](../UPGRADE.md) and [privacy](../PRIVACY.md).
