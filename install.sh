#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
HOST_SCRIPT="$ROOT_DIR/host/local_fonts_host.py"
XPI_FILE="$ROOT_DIR/local-font-access.xpi"

case "$(uname -s)" in
  Darwin)
    MANIFEST_DIR="$HOME/Library/Application Support/Mozilla/NativeMessagingHosts"
    ;;
  Linux)
    MANIFEST_DIR="$HOME/.mozilla/native-messaging-hosts"
    ;;
  *)
    echo "Unsupported OS for install.sh. On Windows, run install.ps1 in PowerShell." >&2
    exit 1
    ;;
esac

MANIFEST_FILE="$MANIFEST_DIR/local_font_access_bridge.json"

chmod +x "$HOST_SCRIPT"
mkdir -p "$MANIFEST_DIR"

cat > "$MANIFEST_FILE" <<EOF
{
  "name": "local_font_access_bridge",
  "description": "Local Font Access API Native Messaging Host for Firefox",
  "path": "$HOST_SCRIPT",
  "type": "stdio",
  "allowed_extensions": [
    "local-font-access@leohearts.com"
  ]
}
EOF

rm -f "$XPI_FILE"
(cd "$ROOT_DIR/extension" && zip -q -r "$XPI_FILE" .)

echo "Installed Native Messaging host manifest: $MANIFEST_FILE"
echo "Built Firefox extension package: $XPI_FILE"
