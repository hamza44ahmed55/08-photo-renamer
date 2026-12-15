"""The list of what was renamed, so that a mistake can be undone.

A rename is easy to get wrong and hard to remember. Every apply writes a journal
first, and `undo` reads the last batch out of it and puts the names back. The
journal is a plain CSV so a person and a spreadsheet can both read it, and it
lives in the folder it describes unless the person says otherwise.
"""

from __future__ import annotations

import csv
import datetime
import os
import tempfile
from dataclasses import dataclass

JOURNAL_NAME = ".photo-renamer-journal.csv"
HEADER = ("when", "old_name", "new_name")


@dataclass(frozen=True)
class UndoRow:
    """One name that went back, or one that could not."""

    old_name: str
    new_name: str
    ok: bool
    reason: str = ""


def journal_path(folder: str, path: str | None = None) -> str:
    """Where the journal for this folder lives."""
    return path or os.path.join(folder, JOURNAL_NAME)


def write(folder: str, rows: list[tuple[str, str]], path: str | None = None) -> str:
    """Record what was renamed, appending to the journal rather than replacing it."""
    target = journal_path(folder, path)
    fresh = not os.path.exists(target)
    with open(target, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if fresh:
            writer.writerow(HEADER)
        # Microseconds, because two applies can happen in the same second and
        # the second one must not be mistaken for part of the first batch.
        stamp = datetime.datetime.now().isoformat(timespec="microseconds")
        for old_name, new_name in rows:
            writer.writerow((stamp, old_name, new_name))
    return target


def read(folder: str, path: str | None = None) -> list[tuple[str, str]]:
    """The last batch of renames in the journal: the ones an undo reverses."""
    source = journal_path(folder, path)
    if not os.path.exists(source):
        raise ValueError(f"there is no journal in {folder}, so there is nothing to undo")
    with open(source, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("the journal is empty, so there is nothing to undo")
    last = rows[-1]["when"]
    return [(row["old_name"], row["new_name"]) for row in rows if row["when"] == last]


def undo(folder: str, path: str | None = None) -> list[UndoRow]:
    """Put the names back. A file that moved or vanished is reported, not fatal.

    Two passes, for the same reason apply uses two: an undo of a swap is itself
    a swap, so a file can only be given its old name once the file holding that
    name has moved out of the way.
    """
    rows = read(folder, path)
    results: list[UndoRow] = []
    current_names = {new_name.lower() for _old, new_name in rows}
    movable: list[tuple[str, str]] = []

    for old_name, new_name in rows:
        current = os.path.join(folder, new_name)
        original = os.path.join(folder, old_name)
        if not os.path.exists(current):
            results.append(UndoRow(old_name, new_name, False, "the renamed file is not there any more"))
            continue
        if os.path.exists(original) and old_name.lower() not in current_names:
            results.append(UndoRow(old_name, new_name, False, f"{old_name} is taken again"))
            continue
        movable.append((old_name, new_name))

    if not movable:
        return results

    holding = tempfile.mkdtemp(prefix=".undoing-", dir=folder)
    staged: list[tuple[str, str]] = []
    try:
        for index, (old_name, new_name) in enumerate(movable):
            staged_path = os.path.join(holding, str(index))
            os.rename(os.path.join(folder, new_name), staged_path)
            staged.append((old_name, staged_path))
        for old_name, staged_path in staged:
            os.rename(staged_path, os.path.join(folder, old_name))
            results.append(UndoRow(old_name, old_name, True))
    except OSError as error:
        for old_name, staged_path in staged:
            if os.path.exists(staged_path):
                try:
                    os.rename(staged_path, os.path.join(folder, old_name))
                except OSError:
                    continue
        results.append(UndoRow("", "", False, f"undoing stopped: {error}"))
    finally:
        try:
            os.rmdir(holding)
        except OSError:
            pass
    return results
