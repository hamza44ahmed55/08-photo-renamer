#!/usr/bin/env python3
"""Write the fixture the browser test replays.

The Python package is the reference. This script builds a handful of tiny
synthetic JPEGs, works out the plan the Python side produces for them, and
writes both the plan and the bytes into one JSON file. The browser test then
feeds the same bytes to the page's engine and fails when the two disagree.
"""

import base64
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import support  # noqa: E402
from photo_renamer import naming, plan as planner  # noqa: E402

# A fixed moment for the file time of the fixtures that have no EXIF, so the
# fixture does not change with the clock.
FIXED_MTIME = 1_772_000_000

ITEMS = [
    ("IMG_0001.jpg", support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")),
    ("IMG_0002.jpg", support.jpeg_with_exif(taken_at="2026:03:14 09:05:00", latitude=24.09, longitude=32.9)),
    ("IMG_0003.jpg", support.jpeg_with_exif(taken_at="2026:03:14 09:05:00")),
    ("2026-01-02_030405.jpg", support.jpeg_with_exif(taken_at="2026:01:02 03:04:05")),
    ("broken.jpg", support.broken_exif()),
    ("shot.png", support.png()),
]


def main() -> None:
    """Build the plan with the Python package and write the fixture."""
    folder = tempfile.mkdtemp()
    for name, data in ITEMS:
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(data)
        os.utime(path, (FIXED_MTIME, FIXED_MTIME))

    plan = planner.build_plan(folder, naming.DEFAULT_TEMPLATE)
    entries = [
        {"from": entry.old_name, "to": entry.new_name, "source": entry.source, "note": entry.note}
        for entry in plan.entries
    ]
    payload = {
        "template": naming.DEFAULT_TEMPLATE,
        "mtime": FIXED_MTIME * 1000,
        "items": [
            {"name": name, "bytes": base64.b64encode(data).decode("ascii")}
            for name, data in ITEMS
        ],
        "entries": entries,
        "unchanged": plan.unchanged,
        "skipped": plan.skipped,
        "problems": [{"file": problem.path, "reason": problem.reason} for problem in plan.problems],
    }
    path = os.path.join(HERE, "expected-renames.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(f"wrote {path} with {len(entries)} renames")


if __name__ == "__main__":
    main()
