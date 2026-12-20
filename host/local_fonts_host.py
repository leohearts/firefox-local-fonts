#!/usr/bin/env python3
"""Native Messaging host for Firefox Local Font Access API polyfill.

Enumerates local scalable fonts via fontconfig (fc-list) and serves font bytes
in 512 KiB base64 chunks so large CJK fonts stay within Firefox's 1 MiB limit.
Only font paths discovered by fc-list are ever readable.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

MAX_CHUNK = 512 * 1024  # 512 KiB raw -> ~683 KiB base64 (< 1 MiB native limit)
ALLOWED_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc"}

_FONT_MAP: dict[str, Path] = {}


def _read_msg() -> dict | None:
    raw_len = sys.stdin.buffer.read(4)
    if len(raw_len) < 4:
        return None
    msg_len = struct.unpack("=I", raw_len)[0]
    if msg_len == 0 or msg_len > 10 * 1024 * 1024:
        return None
    payload = sys.stdin.buffer.read(msg_len)
    if len(payload) < msg_len:
        return None
    return json.loads(payload.decode("utf-8"))


def _send_msg(obj: dict) -> None:
    encoded = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("=I", len(encoded)))
    sys.stdout.buffer.write(encoded)
    sys.stdout.buffer.flush()


def _pick_name(raw: str) -> str:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return ""
    for p in parts:
        if any("\u4e00" <= ch <= "\u9fff" for ch in p):
            return p
    return parts[0]


def _scan_fonts() -> list[dict]:
    _FONT_MAP.clear()
    proc = subprocess.run(
        [
            "fc-list",
            ":scalable=true",
            "--format=%{family}\t%{style}\t%{fullname}\t%{postscriptname}\t%{file}\n",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"fc-list failed: {proc.stderr.strip()}")

    seen: set[tuple[str, str]] = set()
    fonts: list[dict] = []
    for line in proc.stdout.splitlines():
        cols = line.split("\t")
        if len(cols) < 5:
            continue
        fam_raw, style_raw, full_raw, ps_raw, file_raw = cols[:5]
        path = Path(file_raw.strip())
        if path.suffix.lower() not in ALLOWED_SUFFIXES or not path.is_file():
            continue
        family = _pick_name(fam_raw) or path.stem
        style = _pick_name(style_raw) or "Regular"
        full_name = _pick_name(full_raw) or f"{family} {style}".strip()
        ps_name = (ps_raw.split(",")[0].strip() if ps_raw else "") or f"{family}-{style}".replace(" ", "")
        dedup_key = (ps_name, str(path))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        font_id = hashlib.sha256(f"{ps_name}\0{path}".encode("utf-8")).hexdigest()[:24]
        _FONT_MAP[font_id] = path
        fonts.append(
            {
                "id": font_id,
                "family": family,
                "style": style,
                "fullName": full_name,
                "postscriptName": ps_name,
            }
        )
    fonts.sort(key=lambda item: (item["family"].casefold(), item["style"].casefold()))
    return fonts


def _read_chunk(font_id: str, offset: int, chunk_size: int) -> dict:
    if not _FONT_MAP:
        _scan_fonts()
    path = _FONT_MAP.get(font_id)
    if path is None or not path.is_file():
        return {"ok": False, "error": "Font not found"}
    size = path.stat().st_size
    offset = max(0, int(offset))
    length = max(1, min(MAX_CHUNK, int(chunk_size or MAX_CHUNK)))
    with path.open("rb") as fh:
        fh.seek(offset)
        data = fh.read(length)
    return {
        "ok": True,
        "data": base64.b64encode(data).decode("ascii"),
        "offset": offset,
        "nextOffset": offset + len(data),
        "size": size,
        "eof": offset + len(data) >= size,
    }


def main() -> None:
    while True:
        msg = _read_msg()
        if msg is None:
            break
        try:
            op = msg.get("op")
            if op == "list":
                _send_msg({"ok": True, "fonts": _scan_fonts()})
            elif op == "read":
                _send_msg(
                    _read_chunk(
                        str(msg.get("id", "")),
                        int(msg.get("offset", 0)),
                        int(msg.get("chunkSize", MAX_CHUNK)),
                    )
                )
            elif op == "ping":
                _send_msg({"ok": True, "pid": os.getpid()})
            else:
                _send_msg({"ok": False, "error": f"Unknown op: {op}"})
        except Exception as exc:
            _send_msg({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    main()
