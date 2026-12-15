#!/usr/bin/env python3
"""Rename a folder of phone photos by the day they were taken.

    python3 photo_renamer.py plan  ~/Pictures/phone      # dry run, changes nothing
    python3 photo_renamer.py apply ~/Pictures/phone      # journal first, then rename
    python3 photo_renamer.py undo  ~/Pictures/phone      # put the last batch back
"""

import sys

from photo_renamer.cli import main

if __name__ == "__main__":
    sys.exit(main())
