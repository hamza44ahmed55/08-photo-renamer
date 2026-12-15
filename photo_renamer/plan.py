"""Looking at a folder and deciding, without touching anything, what to rename.

The plan is the whole safety story of this program. It reads, it decides, and it
writes nothing: a person reads the plan, and only then does `apply` move a file.
A folder of three hundred photos is a folder somebody would be upset to lose, so
the dry run is not a nicety, it is the default.
"""

from __future__ import annotations

import datetime
import os
import tempfile
from dataclasses import dataclass, field

from photo_renamer import exif, naming

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".jpe", ".png", ".heic", ".heif", ".gif", ".webp"}
READ_LIMIT = 262_144  # EXIF lives at the front; a 40 MB photo is not read whole


@dataclass(frozen=True)
class Entry:
    """One file that will be renamed, and why it gets that name."""

    path: str
    old_name: str
    new_name: str
    taken_at: datetime.datetime
    source: str          # "exif" or "file time"
    place: str = ""
    note: str = ""


@dataclass(frozen=True)
class Problem:
    """One file that cannot be renamed, and the reason in words."""

    path: str
    reason: str


@dataclass
class Plan:
    """Everything a dry run found."""

    folder: str
    template: str
    entries: list[Entry] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def renames(self) -> int:
        """How many files would actually move."""
        return len(self.entries)

    def sources(self) -> dict[str, int]:
        """How many names come from the photo itself, and how many from the file."""
        counts: dict[str, int] = {}
        for entry in self.entries:
            counts[entry.source] = counts.get(entry.source, 0) + 1
        return dict(sorted(counts.items()))


def _parse_exif_time(text: str) -> datetime.datetime | None:
    """The camera's own format: 2026:03:14 15:30:12."""
    for pattern in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M"):
        try:
            return datetime.datetime.strptime(text.strip(), pattern)
        except ValueError:
            continue
    return None


def _file_time(path: str) -> datetime.datetime:
    """The modification time, in local time, for a photo with no usable EXIF."""
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


def read_taken_at(path: str) -> tuple[datetime.datetime, str, str, str]:
    """When the photo was taken, where that came from, the place, and a note.

    A photo whose EXIF is damaged is not an error: the file time is used and the
    note says so, so the plan shows which names rest on a guess.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(READ_LIMIT)
    except OSError as error:
        raise OSError(f"cannot read the file: {error.strerror or error}") from error

    kind = exif.container(head)
    if kind != "jpeg":
        return _file_time(path), "file time", "", f"no EXIF in a {kind} file"
    if len(head) >= READ_LIMIT and exif.find_exif_block(head) is None:
        # Only the front of a large file is read, so say that rather than
        # claiming the photo has no metadata at all.
        return _file_time(path), "file time", "", "no EXIF in the first 256 KB of the file"

    try:
        data = exif.read_exif(head)
    except exif.ExifError as error:
        return _file_time(path), "file time", "", f"EXIF unreadable: {error}"

    moment = _parse_exif_time(data.taken_at) if data.taken_at else None
    place = naming.place_token(data.latitude, data.longitude)
    if moment is None:
        note = "EXIF has no usable date" if not data.taken_at else f"EXIF date {data.taken_at!r} is not a date"
        return _file_time(path), "file time", place, note
    return moment, "exif", place, ""


def build_plan(folder: str, template: str = naming.DEFAULT_TEMPLATE) -> Plan:
    """Read a folder and work out what every photo should be called."""
    naming.check_template(template)
    if not os.path.isdir(folder):
        raise ValueError(f"{folder} is not a folder")

    plan = Plan(folder=folder, template=template)
    names = sorted(os.listdir(folder))
    pending: list[tuple[datetime.datetime, str, str, str, str]] = []

    for name in names:
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        _stem, suffix = os.path.splitext(name)
        if suffix.lower() not in PHOTO_SUFFIXES:
            plan.skipped.append(name)
            continue
        try:
            moment, source, place, note = read_taken_at(path)
        except OSError as error:
            plan.problems.append(Problem(name, str(error)))
            continue
        pending.append((moment, name, source, place, note))

    # Sorted by the moment the photo was taken, so sequence numbers follow the
    # order of the day rather than the alphabet.
    pending.sort(key=lambda item: (item[0], item[1]))

    bases = []
    for moment, name, source, place, note in pending:
        stem, suffix = os.path.splitext(name)
        base = naming.render(
            template,
            date=moment.strftime("%Y-%m-%d"),
            time=moment.strftime("%H%M%S"),
            place=place,
            ext=suffix.lower(),
            name=stem,
        )
        bases.append((moment, name, source, place, note, base))

    # A name already in the folder only blocks a new name when the file holding
    # it is staying. Two photos that carry each other's names are a swap, not a
    # clash, and the two-pass rename in apply_plan carries it out.
    staying = {name.lower() for name in plan.skipped}
    staying |= {name.lower() for _m, name, _s, _p, _n, base in bases if base.lower() == name.lower()}
    taken: set[str] = set(staying)

    for moment, name, source, place, note, base in bases:
        if base.lower() == name.lower():
            plan.unchanged.append(name)
            continue
        new_name = naming.with_sequence(base, taken)
        taken.add(new_name.lower())
        plan.entries.append(Entry(os.path.join(folder, name), name, new_name, moment, source, place, note))

    return plan


def validate_plan(plan: Plan) -> None:
    """Refuse a plan that cannot be carried out, before anything is written.

    The caller writes the journal before it renames, so the plan has to be
    checked first: a journal full of renames that never happened would make undo
    report files that were never there.
    """
    staying = {name.lower() for name in plan.unchanged} | {name.lower() for name in plan.skipped}
    targets = [entry.new_name.lower() for entry in plan.entries]
    if len(set(targets)) != len(targets):
        raise ValueError("two files in this plan would end up with the same name")
    for target in targets:
        if target in staying:
            raise ValueError(f"{target} is already in the folder and is not being renamed")


def apply_plan(plan: Plan) -> list[Entry]:
    """Rename every entry and return the ones that moved.

    Two passes, because a rename can be a chain: A becomes B's old name while B
    becomes something else. Everything moves into a private directory inside the
    folder first, then out to its final name, so no step can collide with a file
    that is still waiting and nothing can be overwritten by a guessed name.
    """
    validate_plan(plan)
    holding = tempfile.mkdtemp(prefix=".renaming-", dir=plan.folder)
    staged: list[tuple[Entry, str]] = []
    moved: list[Entry] = []

    try:
        for index, entry in enumerate(plan.entries):
            holding_path = os.path.join(holding, str(index))
            os.rename(entry.path, holding_path)
            staged.append((entry, holding_path))
    except OSError:
        _roll_back(staged, holding)
        raise

    try:
        for entry, holding_path in staged:
            target = os.path.join(plan.folder, entry.new_name)
            if os.path.exists(target):
                raise ValueError(f"{entry.new_name} appeared in the folder while the plan was running")
            os.rename(holding_path, target)
            moved.append(entry)
    except (OSError, ValueError):
        # Put back everything that has not reached its new name yet, then report:
        # a half-renamed folder is the one outcome this program must not leave.
        _roll_back([item for item in staged if item[0] not in moved], holding)
        raise
    finally:
        try:
            os.rmdir(holding)
        except OSError:
            pass
    return moved


def _roll_back(staged: list[tuple[Entry, str]], holding: str) -> None:
    """Move staged files back to the names they came from, best effort."""
    for entry, holding_path in staged:
        try:
            if os.path.exists(holding_path):
                os.rename(holding_path, entry.path)
        except OSError:
            continue
    try:
        os.rmdir(holding)
    except OSError:
        pass
