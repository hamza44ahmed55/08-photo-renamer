/* The page's engine: the same reading and naming rules as the Python package.

   It reads a JPEG's EXIF block, works out the name a photo should have, and
   puts a whole plan together, all in the browser. It never uploads anything:
   the files are read where they are, and the page cannot rename them, which is
   what the plan is for. */
'use strict';

const EXIF_HEADER = [0x45, 0x78, 0x69, 0x66, 0x00, 0x00];
const TOKENS = ['date', 'time', 'place', 'seq', 'ext', 'name'];
const DEFAULT_TEMPLATE = '{date}_{time}{place}{seq}{ext}';
const FORBIDDEN = /[\\/:*?"<>|\u0000-\u001f]/g;
const MAX_LENGTH = 180;
const PHOTO_SUFFIXES = ['.jpg', '.jpeg', '.jpe', '.png', '.heic', '.heif', '.gif', '.webp'];

function error(code, detail) {
  const problem = new Error(code);
  problem.code = code;
  problem.detail = detail === undefined ? '' : String(detail);
  return problem;
}

function container(bytes) {
  const starts = (signature) => signature.every((byte, index) => bytes[index] === byte);
  if (starts([0xff, 0xd8])) return 'jpeg';
  if (starts([0x89, 0x50, 0x4e, 0x47])) return 'png';
  if (starts([0x47, 0x49, 0x46, 0x38])) return 'gif';
  if (bytes[4] === 0x66 && bytes[5] === 0x74 && bytes[6] === 0x79 && bytes[7] === 0x70) {
    const brand = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]);
    return ['heic', 'heix', 'mif1', 'msf1'].includes(brand) ? 'heic' : 'mp4';
  }
  return 'unknown';
}

/* The EXIF block of a JPEG, or null when the file has none. */
function findExifBlock(bytes) {
  if (container(bytes) !== 'jpeg') return null;
  let offset = 2;
  while (offset + 4 <= bytes.length) {
    if (bytes[offset] !== 0xff) return null;
    const marker = bytes[offset + 1];
    if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) {
      offset += 2;
      continue;
    }
    if (marker === 0xda) return null;
    const length = (bytes[offset + 2] << 8) | bytes[offset + 3];
    if (length < 2) throw error('bad_block_length');
    if (marker === 0xe1 && EXIF_HEADER.every((byte, index) => bytes[offset + 4 + index] === byte)) {
      return bytes.subarray(offset + 10, offset + 2 + length);
    }
    offset += 2 + length;
  }
  return null;
}

function readIfd(view, start, little) {
  if (start + 2 > view.byteLength) throw error('directory_past_end');
  const count = view.getUint16(start, little);
  const entries = new Map();
  const sizes = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8 };
  for (let index = 0; index < count; index += 1) {
    const at = start + 2 + index * 12;
    if (at + 12 > view.byteLength) throw error('directory_past_end');
    const tag = view.getUint16(at, little);
    const kind = view.getUint16(at + 2, little);
    const number = view.getUint32(at + 4, little);
    const size = sizes[kind];
    if (size === undefined) continue;
    const total = size * number;
    let valueAt = at + 8;
    if (total > 4) {
      valueAt = view.getUint32(at + 8, little);
      if (valueAt + total > view.byteLength) throw error('value_past_end', tag);
    }
    entries.set(tag, { kind, number, at: valueAt, total });
  }
  return entries;
}

function readText(view, entry) {
  let text = '';
  for (let index = 0; index < entry.total; index += 1) {
    const byte = view.getUint8(entry.at + index);
    if (byte === 0) break;
    text += String.fromCharCode(byte);
  }
  return text.trim();
}

function readCoordinate(view, valueEntry, refEntry, little) {
  if (!valueEntry || !refEntry) return null;
  const parts = [];
  for (let index = 0; index < Math.min(valueEntry.total, 24); index += 8) {
    const numerator = view.getUint32(valueEntry.at + index, little);
    const denominator = view.getUint32(valueEntry.at + index + 4, little);
    parts.push(denominator ? numerator / denominator : 0);
  }
  if (parts.length < 2) return null;
  let degrees = parts[0] + parts[1] / 60 + (parts.length > 2 ? parts[2] / 3600 : 0);
  const reference = readText(view, refEntry).toUpperCase();
  if (reference === 'S' || reference === 'W') degrees = -degrees;
  return Math.round(degrees * 1e6) / 1e6;
}

/* The date, the place and the orientation, from a JPEG's EXIF block. */
function readExif(bytes) {
  const block = findExifBlock(bytes);
  if (!block) throw error('no_exif');
  if (block.length < 8) throw error('block_too_short');
  const order = String.fromCharCode(block[0], block[1]);
  if (order !== 'II' && order !== 'MM') throw error('unknown_byte_order');
  const little = order === 'II';
  const view = new DataView(block.buffer, block.byteOffset, block.byteLength);
  if (view.getUint16(2, little) !== 42) throw error('not_tiff');
  const directory = readIfd(view, view.getUint32(4, little), little);

  let takenAt = '';
  const orientationEntry = directory.get(0x0112);
  const orientation = orientationEntry ? view.getUint16(orientationEntry.at, little) : 1;

  const exifPointer = directory.get(0x8769);
  if (exifPointer) {
    const exifDirectory = readIfd(view, view.getUint32(exifPointer.at, little), little);
    const takenEntry = exifDirectory.get(0x9003);
    if (takenEntry) takenAt = readText(view, takenEntry);
  }
  if (!takenAt) {
    const fileEntry = directory.get(0x0132);
    if (fileEntry) takenAt = readText(view, fileEntry);
  }

  let latitude = null;
  let longitude = null;
  const gpsPointer = directory.get(0x8825);
  if (gpsPointer) {
    const gps = readIfd(view, view.getUint32(gpsPointer.at, little), little);
    latitude = readCoordinate(view, gps.get(0x0002), gps.get(0x0001), little);
    longitude = readCoordinate(view, gps.get(0x0004), gps.get(0x0003), little);
  }
  return { takenAt, latitude, longitude, orientation };
}

function placeToken(latitude, longitude) {
  if (latitude === null || longitude === null || latitude === undefined || longitude === undefined) return '';
  const northSouth = latitude >= 0 ? 'N' : 'S';
  const eastWest = longitude >= 0 ? 'E' : 'W';
  return '_' + Math.abs(latitude).toFixed(2) + northSouth + '_' + Math.abs(longitude).toFixed(2) + eastWest;
}

function checkTemplate(template) {
  if (!template || !template.trim()) throw error('template_empty');
  const found = new Set();
  const pattern = /\{([a-z]+)\}/g;
  let match = pattern.exec(template);
  while (match) {
    found.add(match[1]);
    match = pattern.exec(template);
  }
  const unknown = [...found].filter((token) => !TOKENS.includes(token));
  if (unknown.length) throw error('template_unknown', unknown.join(','));
  if (!found.has('date')) throw error('template_no_date');
  if (!found.has('ext')) throw error('template_no_ext');
  return template;
}

function sanitise(name) {
  let cleaned = String(name).replace(FORBIDDEN, '-').replace(/[\r\n]/g, '');
  cleaned = cleaned.replace(/\s+/g, '_').replace(/^[ .]+|[ .]+$/g, '');
  if (!cleaned || !/[a-z0-9\u0600-\u06ff]/i.test(cleaned)) throw error('name_empty');
  const dot = cleaned.lastIndexOf('.');
  if (dot > 0 && cleaned.length - dot <= 6) {
    return cleaned.slice(0, dot).slice(0, MAX_LENGTH) + cleaned.slice(dot);
  }
  return cleaned.slice(0, MAX_LENGTH);
}

function render(template, values) {
  checkTemplate(template);
  let out = template;
  TOKENS.forEach((token) => {
    out = out.split('{' + token + '}').join(values[token] === undefined ? '' : values[token]);
  });
  return sanitise(out);
}

function withSequence(name, taken) {
  const lowered = new Set([...taken].map((item) => item.toLowerCase()));
  if (!lowered.has(name.toLowerCase())) return name;
  const dot = name.lastIndexOf('.');
  const stem = dot > 0 ? name.slice(0, dot) : name;
  const suffix = dot > 0 ? name.slice(dot) : '';
  let counter = 2;
  for (;;) {
    const candidate = stem + '_' + counter + suffix;
    if (!lowered.has(candidate.toLowerCase())) return candidate;
    counter += 1;
  }
}

function pad(number, width) {
  return String(number).padStart(width, '0');
}

/* A camera's date, 2026:03:14 15:30:12, as numbers. */
function parseExifTime(text) {
  const match = /^(\d{4})[:\-](\d{2})[:\-](\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/.exec(String(text || '').trim());
  if (!match) return null;
  const parts = match.slice(1).map((part) => Number(part || 0));
  const [year, month, day, hour, minute, second] = parts;
  const date = new Date(Date.UTC(year, month - 1, day, hour, minute, second));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return { year, month, day, hour, minute, second };
}

function isoDate(parts) {
  return parts.year + '-' + pad(parts.month, 2) + '-' + pad(parts.day, 2);
}

function clock(parts) {
  return pad(parts.hour, 2) + pad(parts.minute, 2) + pad(parts.second, 2);
}

/* One file in: when it was taken, where, and where that came from. No name yet,
   because names are numbered in the order of the day, not the order read. */
function analyse(item) {
  const kind = container(item.bytes);
  let moment = null;
  let place = '';
  let note = '';
  let source = 'file time';
  if (kind === 'jpeg') {
    try {
      const data = readExif(item.bytes);
      place = placeToken(data.latitude, data.longitude);
      moment = parseExifTime(data.takenAt);
      if (moment) source = 'exif';
      else note = data.takenAt ? 'EXIF date is not a date' : 'EXIF has no usable date';
    } catch (problem) {
      note = problem.code === 'no_exif' ? 'no EXIF block in this file' : 'EXIF unreadable';
    }
  } else {
    note = 'no EXIF in a ' + kind + ' file';
  }
  if (!moment) {
    const when = new Date(item.mtime);
    moment = { year: when.getFullYear(), month: when.getMonth() + 1, day: when.getDate(),
      hour: when.getHours(), minute: when.getMinutes(), second: when.getSeconds() };
  }
  return { moment, place, note, source };
}

function stamp(moment) {
  return Date.UTC(moment.year, moment.month - 1, moment.day, moment.hour, moment.minute, moment.second);
}

/* The whole plan: read every file, sort by the moment it was taken, then name
   them in that order. A name already in the folder only blocks a new name when
   the file holding it is staying, so two photos that carry each other's names
   are a swap rather than a clash. Nothing is written. */
function buildPlan(items, template) {
  checkTemplate(template);
  const skipped = [];
  const decided = [];
  items.forEach((item) => {
    const dot = item.name.lastIndexOf('.');
    const extension = dot > 0 ? item.name.slice(dot).toLowerCase() : '';
    if (!PHOTO_SUFFIXES.includes(extension)) {
      skipped.push(item.name);
      return;
    }
    const decision = analyse(item);
    const stem = dot > 0 ? item.name.slice(0, dot) : item.name;
    const base = render(template, {
      date: isoDate(decision.moment),
      time: clock(decision.moment),
      place: decision.place,
      ext: extension,
      name: stem,
    });
    decided.push({ item, decision, base });
  });

  decided.sort((left, right) => {
    const difference = stamp(left.decision.moment) - stamp(right.decision.moment);
    if (difference !== 0) return difference;
    return left.item.name < right.item.name ? -1 : left.item.name > right.item.name ? 1 : 0;
  });

  const staying = new Set(skipped.map((name) => name.toLowerCase()));
  decided.forEach(({ item, base }) => {
    if (base.toLowerCase() === item.name.toLowerCase()) staying.add(item.name.toLowerCase());
  });
  const taken = new Set(staying);
  const entries = [];
  const unchanged = [];
  decided.forEach(({ item, decision, base }) => {
    if (base.toLowerCase() === item.name.toLowerCase()) {
      unchanged.push(item.name);
      return;
    }
    const name = withSequence(base, taken);
    taken.add(name.toLowerCase());
    entries.push({ from: item.name, to: name, source: decision.source, note: decision.note,
      takenAt: decision.moment });
  });
  return { entries, problems: [], unchanged, skipped };
}

const renamer = {
  DEFAULT_TEMPLATE, TOKENS, PHOTO_SUFFIXES, container, findExifBlock, readExif, placeToken,
  checkTemplate, sanitise, render, withSequence, parseExifTime, analyse, buildPlan,
};

if (typeof module !== 'undefined' && module.exports) {
  module.exports = renamer;
}
