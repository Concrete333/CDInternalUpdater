"""Read the Crimson Desert archive index and derive its payload key.

Adapted from CDMW Full's cdmw/core/archive_format.py, copyright 2026 Ratrider.
See LICENSE-CDMW.txt and original-manifest.json for license and revision.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ArchiveEntry:
    path: str
    pamt_path: Path
    paz_file: Path
    offset: int
    comp_size: int
    orig_size: int
    flags: int
    paz_index: int


def read_u32_le(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


CHACHA20_HASH_INITVAL = 0x000C5EDE


CHACHA20_IV_XOR = 0x60616263


CHACHA20_XOR_DELTAS = (
    0x00000000,
    0x0A0A0A0A,
    0x0C0C0C0C,
    0x06060606,
    0x0E0E0E0E,
    0x0A0A0A0A,
    0x06060606,
    0x02020202,
)


def _rot32(value: int, shift: int) -> int:
    value &= 0xFFFFFFFF
    return ((value << shift) | (value >> (32 - shift))) & 0xFFFFFFFF


def _add32(a: int, b: int) -> int:
    return (a + b) & 0xFFFFFFFF


def _sub32(a: int, b: int) -> int:
    return (a - b) & 0xFFFFFFFF


def _finalize_lookup3(a: int, b: int, c: int) -> Tuple[int, int, int]:
    c = _sub32(c ^ b, _rot32(b, 14))
    a = _sub32(a ^ c, _rot32(c, 11))
    b = _sub32(b ^ a, _rot32(a, 25))
    c = _sub32(c ^ b, _rot32(b, 16))
    a = _sub32(a ^ c, _rot32(c, 4))
    b = _sub32(b ^ a, _rot32(a, 14))
    c = _sub32(c ^ b, _rot32(b, 24))
    return a, b, c


def hashlittle(data: bytes, initval: int = 0) -> int:
    length = len(data)
    remaining = length
    a = b = c = _add32(0xDEADBEEF + length, initval)
    offset = 0

    while remaining > 12:
        a = _add32(a, struct.unpack_from("<I", data, offset)[0])
        b = _add32(b, struct.unpack_from("<I", data, offset + 4)[0])
        c = _add32(c, struct.unpack_from("<I", data, offset + 8)[0])
        a = _sub32(a, c)
        a ^= _rot32(c, 4)
        c = _add32(c, b)
        b = _sub32(b, a)
        b ^= _rot32(a, 6)
        a = _add32(a, c)
        c = _sub32(c, b)
        c ^= _rot32(b, 8)
        b = _add32(b, a)
        a = _sub32(a, c)
        a ^= _rot32(c, 16)
        c = _add32(c, b)
        b = _sub32(b, a)
        b ^= _rot32(a, 19)
        a = _add32(a, c)
        c = _sub32(c, b)
        c ^= _rot32(b, 4)
        b = _add32(b, a)
        offset += 12
        remaining -= 12

    tail = data[offset:] + (b"\x00" * 12)
    if remaining >= 12:
        c = _add32(c, struct.unpack_from("<I", tail, 8)[0])
    elif remaining >= 9:
        c = _add32(c, struct.unpack_from("<I", tail, 8)[0] & (0xFFFFFFFF >> (8 * (12 - remaining))))
    if remaining >= 8:
        b = _add32(b, struct.unpack_from("<I", tail, 4)[0])
    elif remaining >= 5:
        b = _add32(b, struct.unpack_from("<I", tail, 4)[0] & (0xFFFFFFFF >> (8 * (8 - remaining))))
    if remaining >= 4:
        a = _add32(a, struct.unpack_from("<I", tail, 0)[0])
    elif remaining >= 1:
        a = _add32(a, struct.unpack_from("<I", tail, 0)[0] & (0xFFFFFFFF >> (8 * (4 - remaining))))
    elif remaining == 0:
        return c

    c = _sub32(c ^ b, _rot32(b, 14))
    a = _sub32(a ^ c, _rot32(c, 11))
    b = _sub32(b ^ a, _rot32(a, 25))
    c = _sub32(c ^ b, _rot32(b, 16))
    a = _sub32(a ^ c, _rot32(c, 4))
    b = _sub32(b ^ a, _rot32(a, 14))
    c = _sub32(c ^ b, _rot32(b, 24))
    return c


def derive_chacha20_key_iv(filename: str) -> Tuple[bytes, bytes]:
    basename = Path(filename).name.lower().encode("utf-8", errors="replace")
    seed = hashlittle(basename, CHACHA20_HASH_INITVAL)
    nonce = struct.pack("<I", seed) * 4
    key_base = seed ^ CHACHA20_IV_XOR
    key = b"".join(struct.pack("<I", key_base ^ delta) for delta in CHACHA20_XOR_DELTAS)
    return key, nonce


class VfsPathResolver:
    def __init__(self, name_block: bytes, *, max_cache_entries: int = 200_000, compact: bool = False) -> None:
        self._name_block = name_block
        self._compact = compact
        self._path_cache: Dict[int, str] = {0xFFFFFFFF: ""}
        self._max_cache_entries = max(1, int(max_cache_entries))

    def get_full_path(self, offset: int) -> str:
        if self._compact:
            return self._get_compact_path(offset)
        if offset == 0xFFFFFFFF or offset >= len(self._name_block):
            return ""
        cached = self._path_cache.get(offset)
        if cached is not None:
            return cached
        parts: List[Tuple[int, str]] = []
        current_offset = offset
        base = ""
        seen_offsets: set[int] = set()
        while current_offset != 0xFFFFFFFF:
            if current_offset in seen_offsets:
                break
            seen_offsets.add(current_offset)
            cached = self._path_cache.get(current_offset)
            if cached is not None:
                base = cached
                break
            pos = current_offset
            if pos + 5 > len(self._name_block):
                break
            parent_offset = struct.unpack_from("<I", self._name_block, pos)[0]
            part_len = self._name_block[pos + 4]
            if pos + 5 + part_len > len(self._name_block):
                break
            part = self._name_block[pos + 5 : pos + 5 + part_len].decode("utf-8", errors="replace")
            parts.append((current_offset, part))
            current_offset = parent_offset
            if len(parts) > 255:
                break
        built = base
        for part_offset, part in reversed(parts):
            built = f"{built}{part}"
            if len(self._path_cache) < self._max_cache_entries:
                self._path_cache[part_offset] = built
        return self._path_cache.get(offset, built)

    def _get_compact_path(self, offset: int) -> str:
        parts = []
        current = offset
        while current not in self._path_cache:
            pos = current
            distance = 0
            for shift in range(0, 35, 7):
                if pos >= len(self._name_block):
                    raise ValueError("Compact VFS parent distance is truncated.")
                value = self._name_block[pos]
                pos += 1
                distance |= (value & 0x7F) << shift
                if value < 0x80:
                    break
            else:
                raise ValueError("Compact VFS parent distance is too large.")
            if distance > current or distance > 0xFFFFFFFF:
                raise ValueError("Compact VFS parent precedes the name block.")
            if pos >= len(self._name_block):
                raise ValueError("Compact VFS text length is truncated.")
            length = self._name_block[pos]
            pos += 1
            if pos + length > len(self._name_block):
                raise ValueError("Compact VFS text is truncated.")
            parts.append((current, self._name_block[pos:pos + length].decode("utf-8")))
            current = current - distance if distance else 0xFFFFFFFF
            if len(parts) > 255:
                raise ValueError("Compact VFS path depth exceeds 255 records.")
        built = self._path_cache[current]
        for part_offset, part in reversed(parts):
            built += part
            if len(self._path_cache) < self._max_cache_entries:
                self._path_cache[part_offset] = built
        return built


def _pamt_extensions(data: bytes, file_table_end: int) -> Optional[Tuple[str, ...]]:
    """Read a sized, NUL-separated extension table; the last NUL is optional."""
    if file_table_end == len(data):
        return None
    if len(data) - file_table_end < 5:
        raise ValueError("PAMT extension table is truncated.")
    length = struct.unpack_from("<I", data, file_table_end)[0]
    table = data[file_table_end + 4:]
    if length != len(table) or not table.startswith(b"\x00"):
        raise ValueError("PAMT extension table has invalid bounds or terminators.")
    # A final delimiter adds no extra slot; without it the checked length ends
    # the last extension. Never drop that extension's final character.
    parts = table.split(b"\x00")
    if parts[-1] == b"":
        parts.pop()
    extensions = tuple(part.decode("ascii") for part in parts)
    if len(extensions) > 256 or any(not ext.startswith(".") or "/" in ext or "\\" in ext for ext in extensions[1:]):
        raise ValueError("PAMT extension table contains an invalid extension.")
    return extensions


def _parse_archive_pamt_bytes(data: bytes, pamt_path: Path, paz_dir: Optional[Path] = None) -> List[ArchiveEntry]:
    resolved_paz_dir = paz_dir if paz_dir is not None else pamt_path.parent
    size = len(data)
    if size < 12:
        raise ValueError(f"{pamt_path} is too small to be a valid .pamt file.")

    off = 0
    _header_crc, paz_count, _unknown = struct.unpack_from("<III", data, off)
    off += 12

    paz_table_size = paz_count * 12
    if off + paz_table_size > size:
        raise ValueError(f"{pamt_path.name} paz table is truncated.")
    paz_ids = [struct.unpack_from("<I", data, off + index * 12)[0] for index in range(paz_count)]
    if len(set(paz_ids)) != paz_count or any(index > 0xFFFF for index in paz_ids):
        raise ValueError(f"{pamt_path.name} has duplicate or invalid PAZ identifiers.")
    off += paz_table_size

    if off + 4 > size:
        raise ValueError(f"{pamt_path.name} directory block length is truncated.")
    dir_block_size = read_u32_le(data, off)
    off += 4
    directory_data = data[off : off + dir_block_size]
    if len(directory_data) != dir_block_size:
        raise ValueError(f"{pamt_path.name} directory block is truncated.")
    off += dir_block_size

    if off + 4 > size:
        raise ValueError(f"{pamt_path.name} file-name block length is truncated.")
    file_name_block_size = read_u32_le(data, off)
    off += 4
    file_names = data[off : off + file_name_block_size]
    if len(file_names) != file_name_block_size:
        raise ValueError(f"{pamt_path.name} file-name block is truncated.")
    off += file_name_block_size

    if off + 4 > size:
        raise ValueError(f"{pamt_path.name} folder table length is truncated.")
    folder_count = read_u32_le(data, off)
    off += 4
    folder_table_size = folder_count * 16
    if off + folder_table_size > size:
        raise ValueError(f"{pamt_path.name} folder table is truncated.")
    folder_table = memoryview(data)[off : off + folder_table_size]
    off += folder_table_size

    if off + 4 > size:
        raise ValueError(f"{pamt_path.name} file table length is truncated.")
    file_count = read_u32_le(data, off)
    off += 4
    file_table_size = file_count * struct.calcsize("<IIIIHH")
    if off + file_table_size > size:
        raise ValueError(f"{pamt_path.name} file table is truncated.")
    file_table = memoryview(data)[off : off + file_table_size]

    extensions = _pamt_extensions(data, off + file_table_size)
    resolver = VfsPathResolver(file_names, compact=extensions is not None)
    dir_resolver = VfsPathResolver(directory_data, max_cache_entries=50_000, compact=extensions is not None)
    folder_ranges = sorted(
        (
            file_start_index,
            file_start_index + folder_file_count,
            dir_resolver.get_full_path(name_offset).replace("\\", "/").strip("/"),
        )
        for _folder_hash, name_offset, file_start_index, folder_file_count in struct.iter_unpack("<IIII", folder_table)
        if folder_file_count > 0
    )
    paz_files = {index: resolved_paz_dir / f"{index}.paz" for index in paz_ids}

    entries: List[ArchiveEntry] = []
    folder_cursor = 0
    for entry_index, (name_offset, paz_offset, comp_size, orig_size, paz_index, flags) in enumerate(struct.iter_unpack("<IIIIHH", file_table)):
        relative_path = resolver.get_full_path(name_offset).replace("\\", "/").strip("/")
        if extensions is not None:
            extension_index = flags >> 8
            if extension_index >= len(extensions):
                raise ValueError(f"{pamt_path.name} has an invalid extension index {extension_index}.")
            relative_path += extensions[extension_index]
        guessed_dir = ""
        while folder_cursor < len(folder_ranges) and entry_index >= folder_ranges[folder_cursor][1]:
            folder_cursor += 1
        if folder_cursor < len(folder_ranges):
            start, end, candidate_dir = folder_ranges[folder_cursor]
            if start <= entry_index < end:
                guessed_dir = candidate_dir
        full_path = f"{guessed_dir}/{relative_path}".strip("/") if guessed_dir else relative_path
        if paz_index not in paz_files:
            raise ValueError(f"Invalid PAZ index {paz_index} for {pamt_path}")
        entries.append(
            ArchiveEntry(
                path=full_path,
                pamt_path=pamt_path,
                paz_file=paz_files[paz_index],
                offset=paz_offset,
                comp_size=comp_size,
                orig_size=orig_size,
                flags=flags,
                paz_index=paz_index,
            )
        )

    return entries


def parse_archive_pamt(path: Path) -> list[ArchiveEntry]:
    return _parse_archive_pamt_bytes(path.read_bytes(), path)
