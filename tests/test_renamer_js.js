/* The page's engine has to agree with the Python package, file for file.
   Run with:  node tests/test_renamer_js.js */
'use strict';

const assert = require('assert');
const path = require('path');

const renamer = require(path.join(__dirname, '..', 'docs', 'renamer.js'));
const expected = require(path.join(__dirname, 'expected-renames.json'));

let checks = 0;
function is(actual, want, message) {
  assert.deepStrictEqual(actual, want, message);
  checks += 1;
}

const items = expected.items.map((item) => ({
  name: item.name,
  bytes: Uint8Array.from(Buffer.from(item.bytes, 'base64')),
  mtime: expected.mtime,
}));

const plan = renamer.buildPlan(items, expected.template);
// Names, order and the source of every date are compared exactly. The note is
// not: each side writes its own sentence there, and the test only insists that
// a name built on the file time always carries one.
is(plan.entries.map((entry) => ({ from: entry.from, to: entry.to, source: entry.source })),
   expected.entries.map((entry) => ({ from: entry.from, to: entry.to, source: entry.source })),
   'the browser plan matches the Python plan, name for name and in the same order');
is(plan.entries.every((entry) => entry.source === 'exif' || entry.note.length > 0), true,
   'every name built on the file time says so');
is(plan.unchanged, expected.unchanged, 'the same files are already named correctly');
is(plan.skipped, expected.skipped, 'the same files are skipped');
is(plan.problems, expected.problems, 'the same files are problems');

const withPlace = items.find((item) => item.name === 'IMG_0002.jpg');
const data = renamer.readExif(withPlace.bytes);
is(data.takenAt, '2026:03:14 09:05:00', 'the shutter date is read');
is(Math.abs(data.latitude - 24.09) < 0.001, true, 'the latitude is read');
is(Math.abs(data.longitude - 32.9) < 0.001, true, 'the longitude is read');
is(renamer.placeToken(data.latitude, data.longitude), '_24.09N_32.90E', 'the place token');
is(renamer.placeToken(-33.9, -70.6), '_33.90S_70.60W', 'the southern hemisphere is kept');
is(renamer.placeToken(null, null), '', 'no fix means no place');

let noExif = null;
try { renamer.readExif(items.find((item) => item.name === 'shot.png').bytes); }
catch (problem) { noExif = problem.code; }
is(noExif, 'no_exif', 'a file with no EXIF block says so');

let broken = null;
try { renamer.readExif(items.find((item) => item.name === 'broken.jpg').bytes); }
catch (problem) { broken = problem.code; }
is(broken, 'directory_past_end', 'a truncated block is refused, not guessed at');

is(renamer.container(items[0].bytes), 'jpeg', 'a JPEG is a JPEG');
is(renamer.container(items[5].bytes), 'png', 'a PNG is a PNG');
is(renamer.container(Uint8Array.from([0, 0, 0, 0x18, 0x66, 0x74, 0x79, 0x70, 0x68, 0x65, 0x69, 0x63])), 'heic',
   'a HEIC is named as one');

is(renamer.render(renamer.DEFAULT_TEMPLATE, { date: '2026-03-14', time: '153012', place: '', ext: '.jpg' }),
   '2026-03-14_153012.jpg', 'the default template');
is(renamer.render('{date} {name}{ext}', { date: '2026-03-14', time: '', place: '', ext: '.jpg', name: 'IMG 42' }),
   '2026-03-14_IMG_42.jpg', 'spaces become underscores');
let unknownToken = null;
try { renamer.checkTemplate('{date}_{nope}{ext}'); } catch (problem) { unknownToken = problem.code; }
is(unknownToken, 'template_unknown', 'an unknown token is refused');
let noDate = null;
try { renamer.checkTemplate('{time}{ext}'); } catch (problem) { noDate = problem.code; }
is(noDate, 'template_no_date', 'a template without a date is refused');
let noExt = null;
try { renamer.checkTemplate('{date}_{time}'); } catch (problem) { noExt = problem.code; }
is(noExt, 'template_no_ext', 'a template without an extension is refused');

is(renamer.sanitise('a/b:c*d?e.jpg'), 'a-b-c-d-e.jpg', 'path characters are replaced');
let empty = null;
try { renamer.sanitise('///'); } catch (problem) { empty = problem.code; }
is(empty, 'name_empty', 'a name with nothing in it is refused');
is(renamer.withSequence('a.jpg', new Set(['a.jpg'])), 'a_2.jpg', 'a taken name gets a number');
is(renamer.withSequence('a.jpg', new Set(['a.jpg', 'a_2.jpg'])), 'a_3.jpg', 'and the next number after that');
is(renamer.withSequence('A.JPG', new Set(['a.jpg'])), 'A_2.JPG', 'the comparison ignores case');

is(renamer.parseExifTime('2026:02:30 10:00:00'), null, 'an impossible EXIF date is refused');
is(renamer.parseExifTime('0000:00:00 00:00:00'), null, 'an empty EXIF date is refused');

// The plan the page hands out as CSV must not carry a formula, even when a file
// is called something a spreadsheet would run.
const app = require(path.join(__dirname, '..', 'docs', 'app.js'));
const csv = app.toCsv({ entries: [
  { from: '=cmd.jpg', to: '2026-03-14_153012.jpg', source: 'exif', note: '' },
  { from: 'IMG_2.jpg', to: '-danger.jpg', source: 'exif', note: '' },
] });
is(csv.split('\n')[0], 'from,to,source,note', 'the CSV header');
is(csv.includes("'=cmd.jpg"), true, 'a file name that looks like a formula is written as text');
is(csv.includes("'-danger.jpg"), true, 'and so is a proposed name that starts with a minus');

// Two photos that carry each other's names are a swap, not a clash.
const swapItems = [
  { name: '2026-01-01_000000.jpg', bytes: Uint8Array.from(Buffer.from(expected.items[0].bytes, 'base64')), mtime: expected.mtime },
  { name: '2026-05-05_050505.jpg', bytes: Uint8Array.from(Buffer.from(expected.items[2].bytes, 'base64')), mtime: expected.mtime },
];
const swapPlan = renamer.buildPlan(swapItems, expected.template);
is(swapPlan.entries.length, 2, 'both photos are renamed');
is(swapPlan.entries.every((entry) => !entry.to.includes('_2')), true,
   'a swap does not need a number when the other file is moving too');

console.log(`browser engine: ${checks} checks passed`);
