/* The page: pick photos, see the names they would get, download the plan.

   The page cannot rename a file on your computer, and it does not pretend to.
   It does the reading and the deciding where the photos already are, shows the
   plan a person can check, and hands them the command that carries it out. */
'use strict';

const TEXT = {
  ar: {
    title: 'تسمية الصور بالتاريخ',
    lede: 'صور الموبايل بتتجمع باسم IMG_1234 ومش بتتلاقى تاني. هنا بتشوف الاسم اللي كل صورة هتاخده من تاريخ تصويرها ومكانها، قبل ما أي حاجة تتغير.',
    pickHeading: 'اختار صور',
    pickTitle: 'اضغط لاختيار صور',
    pickHint: 'أو اسحبهم هنا. الصور بتتقرا جوه المتصفح.',
    privacy: 'مفيش أي صورة بتترفع أو بتتبعت لأي مكان.',
    templateHeading: 'شكل الاسم',
    templateNote: 'اضغط على أي كلمة تحت تضيفها. لازم {date} و{ext}.',
    planHeading: 'الخطة',
    photos: 'صور',
    renames: 'هتتسمى',
    unchanged: 'اسمها صح',
    skipped: 'مش صور',
    now: 'الاسم الحالي',
    becomes: 'الاسم الجديد',
    from: 'التاريخ من',
    exif: 'الصورة',
    fileTime: 'وقت الملف',
    download: 'نزّل الخطة كـ CSV',
    planFoot: 'الصفحة مش بتغيّر أسماء الملفات. نزّل الخطة، أو استخدم سطر الأوامر على جهازك: photo_renamer.py plan ثم apply.',
    errorTemplate: 'شكل الاسم ده مش هيشتغل: ',
    errorUnknown: 'كلمة مش معروفة',
    errorNoDate: 'لازم {date}',
    errorNoExt: 'لازم {ext}',
    errorEmpty: 'الاسم فاضي',
    noPhotos: 'اختار صور الأول.',
  },
  en: {
    title: 'Name photos by the day they were taken',
    lede: 'Phone photos pile up as IMG_1234 and cannot be found again. Here is the name each one would get, from the day it was taken and the place it was taken, before anything is changed.',
    pickHeading: 'Choose photos',
    pickTitle: 'Tap to choose photos',
    pickHint: 'Or drop them here. They are read inside the browser.',
    privacy: 'No photo is uploaded or sent anywhere.',
    templateHeading: 'Name template',
    templateNote: 'Tap a token to add it. {date} and {ext} are required.',
    planHeading: 'The plan',
    photos: 'Photos',
    renames: 'Would be renamed',
    unchanged: 'Already correct',
    skipped: 'Not photos',
    now: 'Now',
    becomes: 'Becomes',
    from: 'Date from',
    exif: 'the photo',
    fileTime: 'the file time',
    download: 'Download the plan as CSV',
    planFoot: 'The page cannot rename your files. Download the plan, or run the command on your own machine: photo_renamer.py plan, then apply.',
    errorTemplate: 'That template cannot work: ',
    errorUnknown: 'unknown token',
    errorNoDate: 'it needs {date}',
    errorNoExt: 'it needs {ext}',
    errorEmpty: 'the name would be empty',
    noPhotos: 'Choose some photos first.',
  },
};

const DEMO = [
  { name: 'IMG_0042.jpg', mtime: 1772000000000, bytes: "/9j/4QDGRXhpZgAASUkqAAgAAAADABIBAwABAAAAAQAAAGmHBAABAAAAMgAAACWIBAABAAAAWAAAAAAAAAABAAOQAgAUAAAARAAAAAAAAAAyMDI2OjAzOjE0IDE1OjMwOjEyAAQAAQACAAIAAABOAAAAAgAFAAMAAACOAAAAAwACAAIAAABFAAAABAAFAAMAAACmAAAAAAAAAICpAwAQJwAAUMMAABAnAACAqQMAECcAAADiBAAQJwAAUBYIABAnAADAJwkAECcAAP/Z" },
  { name: 'IMG_0043.jpg', mtime: 1772000060000, bytes: "/9j/4QDGRXhpZgAASUkqAAgAAAADABIBAwABAAAAAQAAAGmHBAABAAAAMgAAACWIBAABAAAAWAAAAAAAAAABAAOQAgAUAAAARAAAAAAAAAAyMDI2OjAzOjE0IDE1OjMxOjQwAAQAAQACAAIAAABOAAAAAgAFAAMAAACOAAAAAwACAAIAAABFAAAABAAFAAMAAACmAAAAAAAAAICpAwAQJwAAUMMAABAnAACAqQMAECcAAADiBAAQJwAAUBYIABAnAADAJwkAECcAAP/Z" },
  { name: 'IMG_0044.jpg', mtime: 1772000120000, bytes: "/9j/4QBURXhpZgAASUkqAAgAAAACABIBAwABAAAAAQAAAGmHBAABAAAAJgAAAAAAAAABAAOQAgAUAAAAOAAAAAAAAAAyMDI2OjA3OjAyIDA4OjEwOjAwAP/Z" },
  { name: 'screenshot.png', mtime: 1772000180000, bytes: "iVBORw0KGgoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==" },
];

const state = { lang: 'ar', items: [], plan: null };

function text() {
  return TEXT[state.lang];
}

function el(id) {
  return document.getElementById(id);
}

function sayError(message) {
  const box = el('error');
  if (!message) {
    box.classList.add('hidden');
    box.textContent = '';
    return;
  }
  box.classList.remove('hidden');
  box.textContent = message;
}

function describe(problem) {
  const t = text();
  if (problem.code === 'template_unknown') return t.errorUnknown + ' {' + problem.detail + '}';
  if (problem.code === 'template_no_date') return t.errorNoDate;
  if (problem.code === 'template_no_ext') return t.errorNoExt;
  if (problem.code === 'name_empty') return t.errorEmpty;
  return problem.message || String(problem);
}

function renderChips() {
  const box = el('chips');
  box.innerHTML = '';
  renamer.TOKENS.forEach((token) => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'chip';
    chip.textContent = '{' + token + '}';
    chip.addEventListener('click', () => {
      const field = el('template');
      field.value = field.value + '{' + token + '}';
      rebuild();
    });
    box.appendChild(chip);
  });
}

function digits(value) {
  const text = String(value);
  if (state.lang !== 'ar') return text;
  return text.replace(/[0-9]/g, (character) => '٠١٢٣٤٥٦٧٨٩'[Number(character)]);
}

function renderPlan() {
  const plan = state.plan;
  const t = text();
  if (!plan) {
    el('plan-card').classList.add('hidden');
    return;
  }
  el('plan-card').classList.remove('hidden');
  el('summary').innerHTML = [
    [state.items.length, t.photos],
    [plan.entries.length, t.renames],
    [plan.unchanged.length, t.unchanged],
    [plan.skipped.length, t.skipped],
  ].map(([value, label]) => '<div class="stat"><b>' + digits(value) + '</b><span>' + label + '</span></div>').join('');

  if (!plan.entries.length) {
    el('plan-table').innerHTML = '<p class="note">' + t.unchanged + ': ' + digits(plan.unchanged.length) + '</p>';
    return;
  }
  // One card per photo rather than a table: a file name is long, and at phone
  // width a column of them wraps into something nobody can read.
  const items = plan.entries.map((entry) => {
    const tag = entry.source === 'exif'
      ? '<span class="tag exif">' + t.exif + '</span>'
      : '<span class="tag file">' + t.fileTime + '</span>';
    const note = entry.note ? '<div class="note">' + entry.note + '</div>' : '';
    return '<div class="item"><div class="to">' + entry.to + '</div>'
      + '<div class="from">' + entry.from + '</div>'
      + '<div class="meta">' + tag + note + '</div></div>';
  }).join('');
  el('plan-table').innerHTML = '<div class="items">' + items + '</div>';
}

function rebuild() {
  const template = el('template').value;
  sayError('');
  try {
    renamer.checkTemplate(template);
  } catch (problem) {
    sayError(describe(problem));
    el('plan-card').classList.add('hidden');
    return;
  }
  state.plan = renamer.buildPlan(state.items, template);
  renderPlan();
}

function toCsv(plan) {
  const lines = ['from,to,source,note'];
  plan.entries.forEach((entry) => {
    const cells = [entry.from, entry.to, entry.source, entry.note].map((value) => {
      let text = String(value === undefined ? '' : value);
      // A file named =something.jpg would otherwise be a formula the moment the
      // plan is opened in a spreadsheet.
      if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;

      return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
    });
    lines.push(cells.join(','));
  });
  return lines.join('\n') + '\n';
}

function download() {
  if (!state.plan) return;
  const blob = new Blob([toCsv(state.plan)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'rename-plan.csv';
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

const READ_LIMIT = 262144; // the same 256 KB the command line reads

async function readFiles(fileList) {
  const items = [];
  for (const file of fileList) {
    // Only the front of the file: EXIF lives there, and a phone album can hold
    // gigabytes that this page has no reason to pull into memory.
    const buffer = await file.slice(0, READ_LIMIT).arrayBuffer();
    items.push({ name: file.name, bytes: new Uint8Array(buffer), mtime: file.lastModified });
  }
  state.items = items;
  rebuild();
}

function applyLanguage() {
  const t = text();
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === 'ar' ? 'rtl' : 'ltr';
  el('lang-button').textContent = state.lang === 'ar' ? 'EN' : 'ع';
  el('title').textContent = t.title;
  el('lede').textContent = t.lede;
  el('pick-heading').textContent = t.pickHeading;
  el('pick-title').textContent = t.pickTitle;
  el('pick-hint').textContent = t.pickHint;
  el('privacy').textContent = t.privacy;
  el('template-heading').textContent = t.templateHeading;
  el('template-note').textContent = t.templateNote;
  el('plan-heading').textContent = t.planHeading;
  el('download').textContent = t.download;
  el('plan-foot').textContent = t.planFoot;
  renderPlan();
}

function start() {
  const params = new URLSearchParams(window.location.search);
  const asked = params.get('lang');
  if (asked === 'ar' || asked === 'en') state.lang = asked;
  el('template').value = renamer.DEFAULT_TEMPLATE;
  renderChips();
  el('lang-button').addEventListener('click', () => {
    state.lang = state.lang === 'ar' ? 'en' : 'ar';
    applyLanguage();
  });
  el('demo').addEventListener('click', () => {
    state.items = DEMO.map((item) => ({
      name: item.name,
      mtime: item.mtime,
      bytes: Uint8Array.from(atob(item.bytes), (character) => character.charCodeAt(0)),
    }));
    rebuild();
  });
  el('files').addEventListener('change', (event) => {
    readFiles(event.target.files);
  });
  el('template').addEventListener('input', rebuild);
  el('download').addEventListener('click', download);

  const drop = el('pick-title').closest('label');
  drop.addEventListener('dragover', (event) => { event.preventDefault(); });
  drop.addEventListener('drop', (event) => {
    event.preventDefault();
    if (event.dataTransfer && event.dataTransfer.files.length) readFiles(event.dataTransfer.files);
  });
  applyLanguage();
  // ?demo=1 opens the page on the made-up example, so a link can show the plan.
  if (params.get('demo') === '1') el('demo').click();
}

if (typeof document !== 'undefined') {
  document.addEventListener('DOMContentLoaded', start);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { toCsv, digits };
}
