# Local Font Access Bridge for Firefox

A Firefox WebExtension + lightweight Native Messaging host that implements the [Local Font Access API](https://developer.mozilla.org/en-US/docs/Web/API/Local_Font_Access_API) (`window.queryLocalFonts()`) with per-origin permission management.

## Features
- Polyfills `window.queryLocalFonts(options)` and `FontData.blob()` in Firefox.
- **Per-origin permission prompt**: sites must be explicitly approved (`Always Allow`, `Allow Once`, or `Deny`) before accessing local fonts.
- **Permission manager popup**: click the toolbar icon at any time to view, toggle, or revoke saved site permissions.
- **Safe native host**: only enumerates scalable fonts reported by `fc-list` and streams font bytes in 512 KiB chunks; arbitrary file paths are rejected.
- **No background daemon**: Firefox launches the Python host on demand via Native Messaging.
- **Zero telemetry / data collection**.

## Installation (Linux)

### 1. Install the Native Messaging host
Requires Python 3 and `fontconfig` (`fc-list`):

```bash
git clone https://github.com/leohearts/firefox-local-fonts.git
cd firefox-local-fonts
./install.sh
```

This registers `~/.mozilla/native-messaging-hosts/local_font_access_bridge.json` pointing to `host/local_fonts_host.py` and builds `local-font-access.xpi`.

### 2. Install the Firefox extension
Install from Mozilla Add-ons (AMO), or load `extension/manifest.json` temporarily via `about:debugging#/runtime/this-firefox`.

## Testing / Notes for AMO Reviewers
1. Clone this repository on Linux with `python3` and `fontconfig` (`fc-list`) installed, then run `./install.sh`.
2. Load the extension in Firefox.
3. Open any HTTPS/HTTP page (for example `https://leohearts.github.io/MijiaLabelStudio/web/`) and call `await window.queryLocalFonts()` in DevTools Console (or click "读取本机字体").
4. A permission prompt window opens for that origin. Clicking **始终允许** / **仅本次允许** returns `FontData[]` objects with working `await font.blob()`.
5. Click the extension toolbar icon to view, toggle, or remove saved origin permissions.
