"""Rename a folder of phone photos by the day they were taken.

The package is split by what each part is allowed to do:

- exif       reads the few fields a name needs, and refuses the rest safely
- naming     turns a moment and a place into a safe name, and keeps names apart
- plan       reads a folder and decides, writing nothing at all
- journal    records what moved, so it can be moved back
- formatting the lines a person reads
- cli        arguments, exit codes, and the order the other parts are called in
"""

__version__ = "1.0.0"
