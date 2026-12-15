"""Turning a moment and a place into a file name, and keeping names apart.

A name is built from a template so the person can choose the shape once:

    {date}_{time}{place}{seq}{ext}      2026-03-14_153012_24.09N_32.90E.jpg

The tokens are the whole vocabulary, and an unknown one is an error with the
list of real ones, not a name with a stray brace in it. Nothing here touches the
disk: this module turns values into a string and nothing else, which is what
makes it testable without a single photo.
"""

from __future__ import annotations

import re

DEFAULT_TEMPLATE = "{date}_{time}{place}{seq}{ext}"
TOKENS = ("date", "time", "place", "seq", "ext", "name")

FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
SPACES = re.compile(r"\s+")
MAX_LENGTH = 180


class TemplateError(ValueError):
    """The template asks for something this program cannot fill in."""


def place_token(latitude: float | None, longitude: float | None) -> str:
    """A short, sortable place: 24.09N_32.90E. Empty when the photo has no fix."""
    if latitude is None or longitude is None:
        return ""
    north_south = "N" if latitude >= 0 else "S"
    east_west = "E" if longitude >= 0 else "W"
    return f"_{abs(latitude):.2f}{north_south}_{abs(longitude):.2f}{east_west}"


def sanitise(name: str) -> str:
    """A name that is safe on Windows, macOS and Linux alike."""
    cleaned = FORBIDDEN.sub("-", name).replace("\r", "").replace("\n", "")
    cleaned = SPACES.sub("_", cleaned).strip(" .")
    if not cleaned or not any(character.isalnum() for character in cleaned):
        # A name of nothing but separators cannot be searched for, which is the
        # one thing a photo name has to be good at.
        raise ValueError("that template produces a name with nothing in it")
    stem, dot, suffix = cleaned.rpartition(".")
    if dot and stem and len(suffix) <= 5:
        cleaned = stem[:MAX_LENGTH] + "." + suffix
    else:
        cleaned = cleaned[:MAX_LENGTH]
    return cleaned


def check_template(template: str) -> str:
    """Refuse a template that names a token which does not exist."""
    if not template.strip():
        raise TemplateError("the template is empty")
    found = set(re.findall(r"\{([a-z]+)\}", template))
    unknown = sorted(found - set(TOKENS))
    if unknown:
        raise TemplateError(
            "unknown token " + ", ".join("{" + name + "}" for name in unknown)
            + "; the tokens are " + ", ".join("{" + name + "}" for name in TOKENS)
        )
    if "date" not in found:
        raise TemplateError("the template must contain {date}, or the names cannot be sorted by day")
    if "ext" not in found:
        raise TemplateError("the template must contain {ext}, or the files lose their type")
    return template


def render(
    template: str,
    date: str,
    time: str,
    place: str = "",
    seq: str = "",
    ext: str = "",
    name: str = "",
) -> str:
    """Fill the template in, then make the result safe to store."""
    check_template(template)
    filled = (
        template.replace("{date}", date)
        .replace("{time}", time)
        .replace("{place}", place)
        .replace("{seq}", seq)
        .replace("{ext}", ext)
        .replace("{name}", name)
    )
    return sanitise(filled)


def with_sequence(name: str, taken: set[str], start: int = 2) -> str:
    """A name nobody has yet: photo.jpg, photo_2.jpg, photo_3.jpg.

    The comparison ignores case, because two files whose names differ only in
    case cannot both exist on a phone's own file system.
    """
    lowered = {item.lower() for item in taken}
    if name.lower() not in lowered:
        return name
    stem, dot, suffix = name.rpartition(".")
    if not dot:
        stem, suffix = name, ""
    counter = start
    while True:
        candidate = f"{stem}_{counter}" + (f".{suffix}" if suffix else "")
        if candidate.lower() not in lowered:
            return candidate
        counter += 1
