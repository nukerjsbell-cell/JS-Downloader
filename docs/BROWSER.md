# Browser integration

The extensions ship as source in the installed application's **browser** folder. Register a host for each browser through the packaged desktop application. Moving the desktop executable can invalidate the registered path.

## Chrome

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Choose **Load unpacked**, select `browser/chromium`, and copy the extension's 32-character ID.
3. Open desktop **Browser integration**, choose **Chrome**, paste the ID and click **Connect browser**.

## Edge

1. Open `edge://extensions` and turn on **Developer mode**.
2. Choose **Load unpacked**, select `browser/chromium`, and copy the extension ID shown in Edge.
3. Repeat **Connect browser** using **Edge** and that ID.

## Firefox

1. Open `about:debugging#/runtime/this-firefox` and select **Load Temporary Add-on**.
2. Choose the `browser/firefox/manifest.json` file.
3. In **Browser integration**, choose **Firefox** and select **Connect browser**. JS Downloader uses its declared Firefox add-on ID. Reload the temporary add-on after Firefox restarts.

## Sending and intercepting links

Right-click a selected link, text, or page and choose **Review in JS Downloader**. Open **Link grabber** to see incoming links. Optional capture uses the downloads permission and is off by default. In the extension's options choose **Send matching browser downloads**, excluded domains, extensions, and minimum known size. Enable **Pause the browser transfer after desktop acceptance** only if you want the original paused after acknowledged handoff. **Disable for one hour** snoozes capture. Firefox can use the download item's source URL when redirect information is unavailable. Live capture coverage across all three browsers is pending.

The native host allows registered origins only, frames JSON on standard input/output, and writes sensitive URLs via Windows DPAPI to a local inbox. Browser cookies and account sessions do not transfer. If links vanish, reload the extension, reconnect the correct browser and extension ID, and test a plain authorized direct link. Managed browser policy can block developer mode or native messaging. Fully uninstalling the browser feature also involves removing the extension and its registration. [Privacy](../PRIVACY.md)
