"""Building tiny JPEG files with EXIF, so the tests need no camera and no photo.

Every fixture in this repository is made here: a few hundred bytes of header
with a date and, when a test asks for it, coordinates. Nothing real is copied
into the repo, and the files are small enough to keep the tests instant.
"""

from __future__ import annotations

import struct

JPEG_SOI = b"\xff\xd8"
JPEG_EOI = b"\xff\xd9"
EXIF_HEADER = b"Exif\x00\x00"

TYPE_ASCII = 2
TYPE_SHORT = 3
TYPE_LONG = 4
TYPE_RATIONAL = 5


def _ifd(order: str, entries: list[tuple[int, int, int, bytes]], start: int) -> bytes:
    """One directory: the entries, then the values that did not fit in four bytes."""
    count = len(entries)
    data_start = start + 2 + 12 * count + 4
    out = struct.pack(order + "H", count)
    extra = b""
    for tag, kind, number, payload in entries:
        if len(payload) <= 4:
            value = payload.ljust(4, b"\x00")
        else:
            value = struct.pack(order + "I", data_start + len(extra))
            extra += payload
            if len(extra) % 2:
                extra += b"\x00"
        out += struct.pack(order + "HHI", tag, kind, number) + value
    out += struct.pack(order + "I", 0)
    return out + extra


def _ascii(text: str) -> bytes:
    return text.encode("ascii") + b"\x00"


def _rational(value: float) -> bytes:
    """One fraction of two 32-bit numbers: 8 bytes, as EXIF defines it."""
    return struct.pack("<II", round(value * 10000), 10000)


def _dms(value: float) -> list[float]:
    """Degrees, minutes and seconds, the three numbers EXIF stores."""
    degrees = int(value)
    minutes_full = (value - degrees) * 60
    minutes = int(minutes_full)
    seconds = (minutes_full - minutes) * 60
    return [degrees, minutes, seconds]


def _rationals(values: list[float]) -> bytes:
    return b"".join(_rational(value) for value in values)


def _size(entries: list[tuple[int, int, int, bytes]]) -> int:
    """How many bytes a directory takes, including the values that do not fit inline."""
    extra = 0
    for _tag, _kind, _number, payload in entries:
        if len(payload) > 4:
            extra += len(payload) + (len(payload) % 2)
    return 2 + 12 * len(entries) + 4 + extra


def build_exif(
    taken_at: str | None = "2026:03:14 15:30:12",
    latitude: float | None = None,
    longitude: float | None = None,
    orientation: int = 1,
    file_date: str | None = None,
) -> bytes:
    """A TIFF block holding just the fields the renamer reads."""
    exif_entries: list[tuple[int, int, int, bytes]] = []
    if taken_at is not None:
        payload = _ascii(taken_at)
        exif_entries.append((0x9003, TYPE_ASCII, len(payload), payload))

    gps_entries: list[tuple[int, int, int, bytes]] = []
    if latitude is not None and longitude is not None:
        lat = abs(latitude)
        lon = abs(longitude)
        gps_entries = [
            (0x0001, TYPE_ASCII, 2, _ascii("N" if latitude >= 0 else "S")),
            (0x0002, TYPE_RATIONAL, 3, _rationals(_dms(lat))),
            (0x0003, TYPE_ASCII, 2, _ascii("E" if longitude >= 0 else "W")),
            (0x0004, TYPE_RATIONAL, 3, _rationals(_dms(lon))),
        ]

    ifd0_count = 1 + (1 if exif_entries else 0) + (1 if gps_entries else 0) + (1 if file_date else 0)
    ifd0_entries: list[tuple[int, int, int, bytes]] = [
        (0x0112, TYPE_SHORT, 1, struct.pack("<H", orientation)),
    ]
    if file_date:
        payload = _ascii(file_date)
        ifd0_entries.append((0x0132, TYPE_ASCII, len(payload), payload))
    if exif_entries:
        ifd0_entries.append((0x8769, TYPE_LONG, 1, struct.pack("<I", 0)))  # pointer filled below
    if gps_entries:
        ifd0_entries.append((0x8825, TYPE_LONG, 1, struct.pack("<I", 0)))
    assert len(ifd0_entries) == ifd0_count

    ifd0_start = 8
    exif_start = ifd0_start + _size(ifd0_entries)
    gps_start = exif_start + (_size(exif_entries) if exif_entries else 0)

    filled: list[tuple[int, int, int, bytes]] = []
    for tag, kind, number, payload in ifd0_entries:
        if tag == 0x8769:
            payload = struct.pack("<I", exif_start)
        elif tag == 0x8825:
            payload = struct.pack("<I", gps_start)
        filled.append((tag, kind, number, payload))

    tiff = b"II" + struct.pack("<HI", 42, ifd0_start) + _ifd("<", filled, ifd0_start)
    if exif_entries:
        tiff += _ifd("<", exif_entries, exif_start)
    if gps_entries:
        tiff += _ifd("<", gps_entries, gps_start)
    return tiff


def jpeg_with_exif(**kwargs) -> bytes:
    """A JPEG that carries an EXIF block and nothing else."""
    tiff = build_exif(**kwargs)
    payload = EXIF_HEADER + tiff
    app1 = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return JPEG_SOI + app1 + JPEG_EOI


def jpeg_without_exif() -> bytes:
    """A JPEG with no metadata at all, as a screenshot or a re-saved photo has."""
    return JPEG_SOI + b"\xff\xdb" + struct.pack(">H", 4) + b"\x00\x00" + JPEG_EOI


def broken_exif() -> bytes:
    """A JPEG whose EXIF block claims to be a TIFF and then points nowhere."""
    payload = EXIF_HEADER + b"II" + struct.pack("<HI", 42, 8) + struct.pack("<H", 3) + b"\x00" * 20
    app1 = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return JPEG_SOI + app1 + JPEG_EOI


def png() -> bytes:
    """A PNG, which carries no EXIF the renamer can use."""
    return b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
