"""Reading the few EXIF fields that name a photo, with no libraries at all.

A phone photo carries the moment it was taken and, if location was on, where.
That is the whole point of this program: the file name is the only part of a
photo that a person can search, and the camera never fills it in.

Only three fields are read: DateTimeOriginal (when the shutter went), the GPS
latitude and longitude, and the orientation, which decides whether a rotated
photo is stored sideways. Everything else in the block is skipped, because a
field nobody uses is a field that can be wrong without anyone noticing.

Nothing here trusts its input. A truncated block, a wrong byte order mark, an
offset pointing outside the file: each one comes back as a Problem with the
reason, because a photo that cannot be read is not a reason to stop renaming
the other three hundred.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

JPEG_SOI = b"\xff\xd8"
APP1 = 0xE1  # the marker byte after 0xFF, not the two-byte code
EXIF_HEADER = b"Exif\x00\x00"

TAG_EXIF_IFD = 0x8769
TAG_GPS_IFD = 0x8825
TAG_DATETIME_ORIGINAL = 0x9003
TAG_DATETIME = 0x0132
TAG_ORIENTATION = 0x0112
TAG_GPS_LATITUDE_REF = 0x0001
TAG_GPS_LATITUDE = 0x0002
TAG_GPS_LONGITUDE_REF = 0x0003
TAG_GPS_LONGITUDE = 0x0004

TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


@dataclass(frozen=True)
class ExifData:
    """What was found, and what was missing."""

    taken_at: str = ""          # "2026:03:14 15:30:12", as the camera wrote it
    latitude: float | None = None
    longitude: float | None = None
    orientation: int = 1

    @property
    def has_place(self) -> bool:
        """True when the photo carries coordinates."""
        return self.latitude is not None and self.longitude is not None


class ExifError(ValueError):
    """The block exists but cannot be read."""


def find_exif_block(data: bytes) -> bytes | None:
    """The EXIF block of a JPEG, or None when the file has none."""
    if not data.startswith(JPEG_SOI):
        return None
    offset = 2
    while offset + 4 <= len(data):
        if data[offset] != 0xFF:
            return None
        marker = data[offset + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            offset += 2
            continue
        if marker == 0xDA:  # start of scan: no more metadata after this
            return None
        length = int.from_bytes(data[offset + 2:offset + 4], "big")
        if length < 2:
            raise ExifError("a metadata block declares a length that is too short")
        block = data[offset + 4:offset + 2 + length]
        if marker == APP1 and block.startswith(EXIF_HEADER):
            return block[len(EXIF_HEADER):]
        offset += 2 + length
    return None


def _read_ifd(tiff: bytes, offset: int, order: str) -> dict[int, tuple[int, int, int, bytes]]:
    """One image file directory: tag -> (type, count, value offset, raw value bytes)."""
    if offset + 2 > len(tiff):
        raise ExifError("a directory starts past the end of the block")
    count = struct.unpack(order + "H", tiff[offset:offset + 2])[0]
    entries: dict[int, tuple[int, int, int, bytes]] = {}
    for index in range(count):
        start = offset + 2 + index * 12
        if start + 12 > len(tiff):
            raise ExifError("a directory ends past the end of the block")
        tag, kind, number = struct.unpack(order + "HHI", tiff[start:start + 8])
        size = TYPE_SIZES.get(kind)
        if size is None:
            continue
        total = size * number
        if total <= 4:
            value = tiff[start + 8:start + 8 + total]
        else:
            where = struct.unpack(order + "I", tiff[start + 8:start + 12])[0]
            if where + total > len(tiff):
                raise ExifError(f"tag {tag:#06x} points outside the block")
            value = tiff[where:where + total]
        entries[tag] = (kind, number, start + 8, value)
    return entries


def _text(value: bytes) -> str:
    """An ASCII field, cut at the terminating zero."""
    return value.split(b"\x00", 1)[0].decode("ascii", "replace").strip()


def _rationals(value: bytes, order: str) -> list[float]:
    """Degrees/minutes/seconds, each a fraction of two 32-bit numbers."""
    out = []
    for index in range(0, len(value), 8):
        if index + 8 > len(value):
            break
        numerator, denominator = struct.unpack(order + "II", value[index:index + 8])
        out.append(numerator / denominator if denominator else 0.0)
    return out


def _coordinate(entries, value_tag: int, ref_tag: int, order: str) -> float | None:
    """A GPS coordinate in decimal degrees, or None when it is not there."""
    if value_tag not in entries or ref_tag not in entries:
        return None
    parts = _rationals(entries[value_tag][3], order)
    if len(parts) < 2:
        return None
    degrees = parts[0] + parts[1] / 60 + (parts[2] / 3600 if len(parts) > 2 else 0)
    reference = _text(entries[ref_tag][3]).upper()
    if reference in ("S", "W"):
        degrees = -degrees
    return round(degrees, 6)


def read_exif(data: bytes) -> ExifData:
    """Read the date, the place and the orientation out of a JPEG's EXIF block."""
    block = find_exif_block(data)
    if block is None:
        raise ExifError("no EXIF block in this file")
    if len(block) < 8:
        raise ExifError("the EXIF block is too short to read")
    order = ">" if block[:2] == b"MM" else "<"
    if block[:2] not in (b"MM", b"II"):
        raise ExifError("the EXIF block does not say which byte order it uses")
    magic, first_ifd = struct.unpack(order + "HI", block[2:8])
    if magic != 42:
        raise ExifError("the EXIF block is not a TIFF structure")
    directory = _read_ifd(block, first_ifd, order)

    taken_at = ""
    orientation = 1
    if TAG_ORIENTATION in directory:
        orientation = struct.unpack(order + "H", directory[TAG_ORIENTATION][3][:2])[0] or 1

    if TAG_EXIF_IFD in directory:
        pointer = struct.unpack(order + "I", directory[TAG_EXIF_IFD][3][:4])[0]
        exif_directory = _read_ifd(block, pointer, order)
        if TAG_DATETIME_ORIGINAL in exif_directory:
            taken_at = _text(exif_directory[TAG_DATETIME_ORIGINAL][3])
    if not taken_at and TAG_DATETIME in directory:
        # The file's own date, not the shutter's: better than nothing, and the
        # plan says which one it used.
        taken_at = _text(directory[TAG_DATETIME][3])

    latitude = longitude = None
    if TAG_GPS_IFD in directory:
        pointer = struct.unpack(order + "I", directory[TAG_GPS_IFD][3][:4])[0]
        gps = _read_ifd(block, pointer, order)
        latitude = _coordinate(gps, TAG_GPS_LATITUDE, TAG_GPS_LATITUDE_REF, order)
        longitude = _coordinate(gps, TAG_GPS_LONGITUDE, TAG_GPS_LONGITUDE_REF, order)

    return ExifData(taken_at=taken_at, latitude=latitude, longitude=longitude, orientation=orientation)


def looks_like_jpeg(data: bytes) -> bool:
    """True for a file that starts the way a JPEG starts."""
    return data.startswith(JPEG_SOI)


def container(data: bytes) -> str:
    """The container, for the message a person reads when a file is skipped."""
    if data.startswith(JPEG_SOI):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[4:8] == b"ftyp":
        brand = data[8:12].decode("ascii", "replace")
        return "heic" if brand in ("heic", "heix", "mif1", "msf1") else "mp4"
    if data.startswith(b"GIF8"):
        return "gif"
    return "unknown"
