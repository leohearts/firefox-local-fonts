# Local Font Access Bridge for Firefox

A cross-platform Firefox WebExtension + lightweight Native Messaging host that implements the [Local Font Access API](https://developer.mozilla.org/en-US/docs/Web/API/Local_Font_Access_API) (`window.queryLocalFonts()`) with per-origin permission management.

## Features
- Polyfills `window.queryLocalFonts(options)` and `FontData.blob()` in Firefox.
- **Per-origin permission prompt**: sites must be explicitly approved (`Always Allow`, `Allow Once`, or `Deny`) before accessing local fonts.
- **Permission manager popup**: click the toolbar icon at any time to view, toggle, or revoke saved site permissions.
- **Cross-platform native host (Linux, macOS, Windows)** using only the Python 3 standard library:
  - Linux: `fc-list :scalable=true` (with filesystem SFNT fallback).
  - macOS & Windows: scans standard system/user font directories and parses SFNT/TTC `name` tables in pure Python.
  - Streams font bytes in 512 KiB chunks; arbitrary file paths are rejected.
- **Localized UI**: English (`en`, default) and Simplified Chinese (`zh_CN`) via WebExtension `_locales`.
- **Zero telemetry / data collection**.

## Installation

### 1. Install the Native Messaging Host

Requires Python 3.

#### Linux & macOS
```bash
git clone https://github.com/leohearts/firefox-local-fonts.git
cd firefox-local-fonts
./install.sh
```

- Linux manifest: `~/.mozilla/native-messaging-hosts/local_font_access_bridge.json`
- macOS manifest: `~/Library/Application Support/Mozilla/NativeMessagingHosts/local_font_access_bridge.json`

#### Windows (PowerShell)
```powershell
git clone https://github.com/leohearts/firefox-local-fonts.git
cd firefox-local-fonts
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This creates `%APPDATA%\LocalFontAccessBridge\local_font_access_bridge.json` and registers `HKCU:\Software\Mozilla\NativeMessagingHosts\local_font_access_bridge`.

### 2. Install the Firefox Extension
Install from Mozilla Add-ons (AMO), or load `extension/manifest.json` temporarily via `about:debugging#/runtime/this-firefox`.

## Notes for AMO Reviewers
1. Clone this repository on Linux, macOS, or Windows with Python 3 installed, and run `./install.sh` (Linux/macOS) or `.\install.ps1` (Windows).
2. Load the extension in Firefox.
3. Open any HTTP/HTTPS page and run `await window.queryLocalFonts()` in DevTools Console.
4. Approve the per-origin permission prompt; verify `FontData[]` and `await fonts[0].blob()` succeed.
5. Click the toolbar icon to inspect, toggle, or revoke saved origin permissions.
