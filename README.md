# تسمية الصور بالتاريخ / Photo renamer

Project 8 of 100. The idea: **command line arguments**.

Live page: https://hamza44ahmed55.github.io/08-photo-renamer/ (the same plan in the
browser, in Arabic and English, for a phone).

A phone saves every photo as `IMG_1234`. After a year there are nine hundred files with names that
say nothing, and the only thing that would make them findable, the day they were taken, is sitting
inside the file where nobody looks.

**One idea: the program that moves three hundred files has to be a program you can read before it
moves anything, so the dry run is the command and the rename is the flag.** It would be used for
real by anyone whose phone has filled up, by a family archiving a wedding or a funeral, and by a
small office that has to hand over photos of a finished job in an order that makes sense.

## Nothing leaves the device

Photos are personal: a face, a room, a place somebody stood. The page reads them in the browser and
sends nothing anywhere, and the command line reads a local folder and writes to that same folder.
Every example in this repo, in the tests and on the page is a made-up file built byte by byte in
`tests/support.py`; no real photo is stored here.

## What it does

```bash
python3 photo_renamer.py plan  ~/Pictures/phone        # what would change, and nothing changes
python3 photo_renamer.py apply ~/Pictures/phone        # write the journal, then rename
python3 photo_renamer.py undo  ~/Pictures/phone        # put the last batch back
```

- The date comes from the photo's own EXIF block (DateTimeOriginal). When that is missing or
  damaged the file's own time is used, and the plan marks every name that rests on it.
- The place comes from the GPS block when location was on: `2026-03-14_153012_24.09N_32.90E.jpg`.
  Coordinates, not a town name, because turning coordinates into a name needs a map service and
  this program does not call one.
- Photos taken in the same second get `_2`, `_3`, and are numbered in the order of the day rather
  than the order of the alphabet.
- A file that is not a photo is left alone and listed. A photo already named correctly is left
  alone and listed.
- `apply` checks the whole plan, writes the journal, and only then moves anything, so a crash in
  the middle still leaves a written record of every name. Files move through a staging directory
  made fresh for that run, in two passes, so two photos that carry each other's names are swapped
  rather than one overwriting the other. If a move fails, everything already moved goes back.
- `undo` puts back the last batch the same way, two passes through its own staging directory, so
  undoing a swap is itself a swap. A file that has since been moved or deleted is reported, not
  treated as a failure of the whole undo.

Exit codes, because a script has to tell the difference: `0` done, `1` done with files that could
not be read (they are listed), `2` nothing was done (no such folder, a template that cannot work, a
name clash). An error is one line on stderr, never a traceback over somebody's photo folder.

## The template

`--template "{date}_{time}{place}{seq}{ext}"` is the default. The tokens are `{date}`, `{time}`,
`{place}`, `{seq}`, `{ext}` and `{name}` (the original stem). A template must contain `{date}` and
`{ext}`, and anything else is refused with the list of real tokens, before a single file is read.

## The arguments are the lesson

The command line is deliberately built as three verbs with one shape:

| Verb | Reads | Writes | Why it is separate |
| --- | --- | --- | --- |
| `plan` | the folder | nothing at all | the whole safety story: you can look before anything moves |
| `apply` | the folder | the journal, then the names | the journal is written first, so the way back exists before the change |
| `undo` | the journal | the names | a mistake is a reversible event, not a disaster |

Every option is one of these three verbs plus `--template`, `--journal`, `--lang` and `--json`. There
is no mode that renames without planning, because a program that can rename three hundred files
needs to be unable to do it by accident.

## The page

`docs/index.html`, one file plus two scripts, no build step, no network. Pick photos (or press the
example button) and it shows the name each one would get, with a green tag when the date came from
the photo and an amber one when it came from the file time. It also downloads the plan as CSV. It
cannot rename your files, and it says so: a browser cannot touch your folder, so the last step is
the command line, and the page tells you the two commands.

## What it does not do

- It does not read HEIC or PNG metadata. A photo in those containers is named from the file time
  and marked as such; the plan says "no EXIF in a heic file" rather than guessing.
- It does not turn coordinates into a place name. That needs a map service, and the point of this
  tool is that it runs with no network at all.
- It does not sort photos into folders. One folder in, the same folder out, with better names.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # 70 tests: exif, naming, plan, journal, command line
node tests/test_renamer_js.js                          # browser engine, 33 checks
python3 tests/generate_expected.py                     # rewrites tests/expected-renames.json
```

The test suite builds its own JPEGs with EXIF, byte by byte, so it needs no camera and no photo:
a photo with a place, a photo without, a truncated block, a PNG, and two photos taken in the same
second. The browser suite replays a fixture the Python side generates, so the page and the command
line cannot disagree about a name without a test failing.

## Licence

MIT. See `LICENSE`.
