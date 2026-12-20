#!/usr/bin/env python3
"""Cross-platform Native Messaging host for Local Font Access Bridge (Firefox).

Supports Linux, macOS, and Windows using only the Python 3 standard library:
- Linux: enumerates scalable fonts via fontconfig (fc-list), with filesystem fallback.
- macOS / Windows: scans standard system and user font directories and parses
  SFNT/TTC `name` tables directly in pure Python.

Only font paths discovered during enumeration are readable, and font bytes are
streamed in 512 KiB base64 chunks to stay within Firefox's 1 MiB message limit.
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

MAX_CHUNK = 720 * 1024  # 720 KiB raw -> ~960 KiB base64 (< 1 MiB native limit)
ALLOWED_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc"}

_FONT_MAP: dict[str, tuple[Path, int]] = {}

if sys.platform == "win32":
    import msvcrt

    msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
    msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)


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


def _parse_sfnt_face_names(fh, face_offset: int) -> dict[int, str]:
    """Parse SFNT `name` table records for one font face."""
    fh.seek(face_offset)
    header = fh.read(12)
    if len(header) < 12:
        return {}
    sfnt_version, num_tables = struct.unpack(">4sH", header[:6])
    if sfnt_version not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
        return {}
    if num_tables > 256:
        return {}

    name_offset = None
    name_length = 0
    table_dir = fh.read(num_tables * 16)
    for i in range(0, len(table_dir), 16):
        if i + 16 > len(table_dir):
            break
        tag, _chk, offset, length = struct.unpack(">4sIII", table_dir[i : i + 16])
        if tag == b"name":
            name_offset = offset
            name_length = length
            break

    if name_offset is None or name_length < 6 or name_length > 4 * 1024 * 1024:
        return {}

    fh.seek(name_offset)
    table = fh.read(name_length)
    if len(table) < 6:
        return {}
    _fmt, count, string_offset = struct.unpack(">HHH", table[:6])

    # Keep highest-priority decoded string per nameID:
    # priority 3 = Windows Unicode EN-US, 2 = Windows/Unicode UTF-16BE, 1 = Mac Roman
    best: dict[int, tuple[int, str]] = {}
    wanted_ids = {1, 2, 4, 6, 16, 17}
    for i in range(count):
        rec_off = 6 + i * 12
        if rec_off + 12 > len(table):
            break
        platform_id, encoding_id, lang_id, name_id, length, str_off = struct.unpack(
            ">HHHHHH", table[rec_off : rec_off + 12]
        )
        if name_id not in wanted_ids or length == 0:
            continue
        start = string_offset + str_off
        end = start + length
        if end > len(table):
            continue
        raw = table[start:end]
        text = ""
        prio = 0
        if platform_id == 3 and encoding_id in (1, 10):
            try:
                text = raw.decode("utf-16-be")
                prio = 3 if lang_id == 0x0409 else 2
            except UnicodeDecodeError:
                continue
        elif platform_id == 0:
            try:
                text = raw.decode("utf-16-be")
                prio = 2
            except UnicodeDecodeError:
                continue
        elif platform_id == 1 and encoding_id == 0:
            try:
                text = raw.decode("mac_roman")
                prio = 1
            except UnicodeDecodeError:
                continue
        text = text.replace("\x00", "").strip()
        if not text:
            continue
        prev = best.get(name_id)
        if prev is None or prio > prev[0]:
            best[name_id] = (prio, text)
    return {k: v[1] for k, v in best.items()}


def _extract_font_faces(path: Path) -> list[dict[str, str]]:
    """Extract metadata for all faces inside a TTF/OTF/TTC/OTC file."""
    faces: list[dict[str, str]] = []
    try:
        with path.open("rb") as fh:
            magic = fh.read(4)
            if magic == b"ttcf":
                hdr = fh.read(8)
                if len(hdr) < 8:
                    return []
                _major, _minor, num_fonts = struct.unpack(">HHI", hdr)
                num_fonts = min(num_fonts, 64)
                offsets_raw = fh.read(num_fonts * 4)
                offsets = struct.unpack(f">{len(offsets_raw) // 4}I", offsets_raw)
            else:
                offsets = (0,)

            for face_index, off in enumerate(offsets):
                names = _parse_sfnt_face_names(fh, off)
                family = names.get(16) or names.get(1) or path.stem
                style = names.get(17) or names.get(2) or "Regular"
                full_name = names.get(4) or f"{family} {style}".strip()
                ps_name = names.get(6) or f"{family}-{style}".replace(" ", "")
                faces.append(
                    {
                        "family": family,
                        "style": style,
                        "fullName": full_name,
                        "postscriptName": ps_name,
                        "faceIndex": face_index,
                    }
                )
    except OSError:
        return []
    return faces


def _default_font_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        return [
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
            home / "Library" / "Fonts",
        ]
    if sys.platform == "win32":
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        local = os.environ.get("LOCALAPPDATA")
        dirs = [windir / "Fonts"]
        if local:
            dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
        return dirs
    return [
        home / ".local" / "share" / "fonts",
        home / ".fonts",
        Path("/usr/local/share/fonts"),
        Path("/usr/share/fonts"),
    ]


def _pick_fc_name(raw: str) -> str:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts[0] if parts else ""


def _scan_fonts_fontconfig() -> list[tuple[dict[str, str], Path, int]] | None:
    try:
        proc = subprocess.run(
            [
                "fc-list",
                ":scalable=true",
                "--format=%{family}\t%{style}\t%{fullname}\t%{postscriptname}\t%{file}\t%{index}\n",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None

    items: list[tuple[dict[str, str], Path, int]] = []
    for line in proc.stdout.splitlines():
        cols = line.split("\t")
        if len(cols) < 5:
            continue
        fam_raw, style_raw, full_raw, ps_raw, file_raw = cols[:5]
        idx_raw = cols[5].strip() if len(cols) >= 6 else "0"
        try:
            face_index = max(0, int(idx_raw))
        except ValueError:
            face_index = 0
        path = Path(file_raw.strip())
        if path.suffix.lower() not in ALLOWED_SUFFIXES or not path.is_file():
            continue
        family = _pick_fc_name(fam_raw) or path.stem
        style = _pick_fc_name(style_raw) or "Regular"
        full_name = _pick_fc_name(full_raw) or f"{family} {style}".strip()
        ps_name = _pick_fc_name(ps_raw) or f"{family}-{style}".replace(" ", "")
        items.append(
            (
                {
                    "family": family,
                    "style": style,
                    "fullName": full_name,
                    "postscriptName": ps_name,
                },
                path,
                face_index,
            )
        )
    return items


def _scan_fonts_dirs() -> list[tuple[dict[str, str], Path, int]]:
    items: list[tuple[dict[str, str], Path, int]] = []
    for root in _default_font_dirs():
        if not root.is_dir():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                path = Path(dirpath) / name
                if path.suffix.lower() not in ALLOWED_SUFFIXES:
                    continue
                for face in _extract_font_faces(path):
                    face_index = int(face.pop("faceIndex", 0))
                    items.append((face, path, face_index))
    return items


def _scan_fonts() -> list[dict]:
    _FONT_MAP.clear()
    raw_items = None
    if sys.platform.startswith("linux"):
        raw_items = _scan_fonts_fontconfig()
    if raw_items is None:
        raw_items = _scan_fonts_dirs()

    seen: set[tuple[str, str, int]] = set()
    fonts: list[dict] = []
    for meta, path, face_index in raw_items:
        dedup_key = (meta["postscriptName"], str(path), face_index)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        font_id = hashlib.sha256(
            f"{meta['postscriptName']}\0{path}\0{face_index}".encode("utf-8")
        ).hexdigest()[:24]
        _FONT_MAP[font_id] = (path, face_index)
        fonts.append({"id": font_id, **meta})

    fonts.sort(key=lambda item: (item["family"].casefold(), item["style"].casefold()))
    return fonts


def _extract_sfnt_face_bytes(path: Path, face_index: int) -> bytes:
    """Return standalone SFNT bytes for a font file, unpacking one face if TTC/OTC."""
    with path.open("rb") as fh:
        magic = fh.read(4)
        if magic != b"ttcf":
            fh.seek(0)
            return fh.read()
        hdr = fh.read(8)
        if len(hdr) < 8:
            fh.seek(0)
            return fh.read()
        _major, _minor, num_fonts = struct.unpack(">HHI", hdr)
        if num_fonts == 0:
            fh.seek(0)
            return fh.read()
        offsets = struct.unpack(f">{num_fonts}I", fh.read(num_fonts * 4))
        face_offset = offsets[face_index if 0 <= face_index < num_fonts else 0]
        fh.seek(face_offset)
        sfnt_hdr = fh.read(12)
        if len(sfnt_hdr) < 12:
            fh.seek(0)
            return fh.read()
        _ver, num_tables = struct.unpack(">4sH", sfnt_hdr[:6])
        dir_raw = fh.read(num_tables * 16)
        tables: list[tuple[bytes, int, int, int]] = []
        for i in range(num_tables):
            rec = dir_raw[i * 16 : (i + 1) * 16]
            tag, chk, off, length = struct.unpack(">4sIII", rec)
            tables.append((tag, chk, off, length))

        out = bytearray(sfnt_hdr)
        cur_offset = 12 + num_tables * 16
        table_blobs: list[bytes] = []
        for tag, chk, off, length in tables:
            fh.seek(off)
            blob = fh.read(length)
            out.extend(struct.pack(">4sIII", tag, chk, cur_offset, length))
            pad = (-length) & 3
            table_blobs.append(blob + (b"\x00" * pad))
            cur_offset += length + pad
        for blob in table_blobs:
            out.extend(blob)
        return bytes(out)


def _get_font_bytes(font_id: str) -> bytes | None:
    if not _FONT_MAP:
        _scan_fonts()
    entry = _FONT_MAP.get(font_id)
    if entry is None:
        return None
    path, face_index = entry
    if not path.is_file():
        return None
    return _extract_sfnt_face_bytes(path, face_index)


def _stream_font(font_id: str, stream_id: str, chunk_size: int) -> None:
    data = _get_font_bytes(font_id)
    if data is None:
        _send_msg({"ok": False, "streamId": stream_id, "eof": True, "error": "Font not found"})
        return
    size = len(data)
    step = max(1, min(MAX_CHUNK, int(chunk_size or MAX_CHUNK)))
    if size == 0:
        _send_msg({"ok": True, "streamId": stream_id, "data": "", "size": 0, "eof": True})
        return
    for offset in range(0, size, step):
        end = min(size, offset + step)
        _send_msg(
            {
                "ok": True,
                "streamId": stream_id,
                "data": base64.b64encode(data[offset:end]).decode("ascii"),
                "size": size,
                "eof": end >= size,
            }
        )


def _read_chunk(font_id: str, offset: int, chunk_size: int) -> dict:
    data = _get_font_bytes(font_id)
    if data is None:
        return {"ok": False, "error": "Font not found"}
    size = len(data)
    offset = max(0, int(offset))
    length = max(1, min(MAX_CHUNK, int(chunk_size or MAX_CHUNK)))
    chunk = data[offset : offset + length]
    return {
        "ok": True,
        "data": base64.b64encode(chunk).decode("ascii"),
        "offset": offset,
        "nextOffset": offset + len(chunk),
        "size": size,
        "eof": offset + len(chunk) >= size,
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
            elif op == "stream":
                _stream_font(
                    str(msg.get("id", "")),
                    str(msg.get("streamId", "")),
                    int(msg.get("chunkSize", MAX_CHUNK)),
                )
            elif op == "read":
                _send_msg(
                    _read_chunk(
                        str(msg.get("id", "")),
                        int(msg.get("offset", 0)),
                        int(msg.get("chunkSize", MAX_CHUNK)),
                    )
                )
            elif op == "ping":
                _send_msg({"ok": True, "pid": os.getpid(), "platform": sys.platform})
            else:
                _send_msg({"ok": False, "error": f"Unknown op: {op}"})
        except Exception as exc:
            _send_msg({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    main()
