#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
HOST_SCRIPT="$ROOT_DIR/host/local_fonts_host.py"
MANIFEST_DIR="$HOME/.mozilla/native-messaging-hosts"
MANIFEST_FILE="$MANIFEST_DIR/local_font_access_bridge.json"
XPI_FILE="$ROOT_DIR/local-font-access.xpi"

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

(cd "$ROOT_DIR/extension" && zip -q -r "$XPI_FILE" .)

echo "Installed Native Messaging host manifest: $MANIFEST_FILE"
echo "Built Firefox extension package: $XPI_FILE"
