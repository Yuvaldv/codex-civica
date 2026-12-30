// What the site knows about Israeli texts beyond the text itself, and what it adds to their pages.
// The words about Israel's sources that stand on the pages are in src/countries/israel/.
'use strict';

const fs = require('fs');
const path = require('path');
const {futureStart} = require('../future-notes');
const {year, isoDay, shorten, headingName, summary} = require('../describe');

// Category slug -> Hebrew label
const CATEGORY_HE = {
  'administrative-law': 'דיני מינהל', 'agriculture': 'חקלאות',
  'asset-management': 'ניהול נכסים', 'aviation': 'תעופה',
  'basic-laws': 'חוקי יסוד', 'budget': 'תקציב',
  'citizenship': 'אזרחות', 'civil-law': 'משפט אזרחי',
  'commerce-industry': 'מסחר ותעשייה', 'communications': 'תקשורת',
  'consumer-protection': 'הגנת הצרכן', 'criminal-law': 'משפט פלילי',
  'defense': 'ביטחון', 'economic-arrangements': 'הסדרים כלכליים',
  'education': 'חינוך', 'employment': 'תעסוקה',
  'environment': 'איכות הסביבה', 'evidence-procedure': 'ראיות וסדר דין',
  'foreign-affairs': 'יחסי חוץ', 'heads-of-state': 'ראשי מדינה',
  'health': 'בריאות', 'holidays': 'חגים ומועדים',
  'housing-construction': 'דיור ובנייה', 'immigration': 'עלייה וקליטה',
  'infrastructure': 'תשתיות', 'judiciary': 'שפיטה',
  'knesset': 'כנסת', 'labor': 'עבודה',
  'local-authorities': 'רשויות מקומיות', 'maritime': 'ים ומשפט ימי',
  'personal-status': 'מעמד אישי', 'public-security': 'ביטחון הציבור',
  'real-estate': 'מקרקעין', 'religion': 'דת',
  'sports': 'ספורט', 'taxation': 'מיסוי',
  'tourism': 'תיירות', 'transportation': 'תחבורה',
  'welfare': 'רווחה',
  'elections': 'בחירות',
  'banking-finance': 'בנקאות וכספים',
  'science': 'מדע',
  'health-professions': 'מקצועות הבריאות',
  'development': 'פיתוח והשקעות',
  'insurance-pensions': 'פנסיה, ביטוח ושוק ההון',
  'public-service': 'שירות הציבור',
  'corporations': 'תאגידים',
  'planning': 'תכנון ובנייה',
  'culture': 'תרבות',
  'state-loans': 'מילווה למדינה',
  'technology': 'טכנולוגיה וסייבר',
  'emergency': 'מצב חירום',
};

// Ministry IDs of KNS_IsraelLawMinistry. The Knesset publishes no name table for them
// (KNS_GovMinistry uses other IDs), so each name was inferred from the laws carrying the
// ID, e.g. 16 has the VAT and budget laws. IDs without clear evidence are left out:
// 3, 12, 25, 33, 36, 45, 48.
const MINISTRY_HE = {
  5: 'המשרד לביטחון הפנים',
  6: 'המשרד להגנת הסביבה',
  13: 'המשרד לשירותי דת',
  15: 'הכנסת',
  16: 'משרד האוצר',
  17: 'משרד האנרגיה',
  19: 'משרד הביטחון',
  20: 'משרד הבינוי והשיכון',
  21: 'משרד הבריאות',
  26: 'משרד המדע',
  27: 'משרד החוץ',
  28: 'משרד החינוך',
  29: 'משרד החקלאות',
  31: 'משרד הכלכלה',
  35: 'משרד המשפטים',
  37: 'משרד העבודה',
  38: 'משרד העלייה והקליטה',
  40: 'משרד הפנים',
  42: 'משרד הרווחה',
  43: 'משרד התחבורה',
  44: 'משרד התיירות',
  46: 'משרד התקשורת',
  47: 'משרד התרבות והספורט',
  50: 'משרד ראש הממשלה',
};

// A law that was passed but has not started: {from, partly}, or null.
function starts({in_force_from: from, in_force_partly: partly}) {
  return from ? {from: isoDay(from), partly: Boolean(partly)} : null;
}

// The words under the title in search results.
const about = (name, content, kind) => summary(name, content, {
  kind, among: 'בהם', end: 'לקריאה חינם.',
  count: n => `${n} סעיפים`,
  skip: /^(?:הגדרות|הגדרה|פרשנות|השם|שם|תחילה|תחולה|תוקף|ביטול|פרסום|ביצוע|ביצוע ותקנות|דין המדינה|שמירת דינים|מטרה|תחילה ותחולה|בוטל|\(?בוטל\)?|\(נמחק\))$/,
});
const VERSION = {consolidated: 'נוסח משולב', as_enacted: 'הנוסח המקורי'};

// No register says which regulations are in force, so `status` is never set here.
function describeRegulation(frontMatter, content) {
  const name = headingName(frontMatter, content);
  const inName = name.match(/(\d{4})$/);
  return {
    name,
    type: 'regulation',
    kind: frontMatter.kind,
    year: year(frontMatter.publication_date) || (inName ? Number(inName[1]) : null),
    category: CATEGORY_HE[frontMatter.category] || 'אחר',
    enabling: frontMatter.enabling_laws || [],
    temporary: Boolean(frontMatter.temporary),
    ended: frontMatter.repealed
      ? {kind: 'repealed', label: 'בוטל', on: null, note: null}
      : frontMatter.expired
        ? {kind: 'expired', label: 'פקע', on: frontMatter.expired_on ? isoDay(frontMatter.expired_on) : null, note: null}
        : null,
    description: frontMatter.text_version === 'consolidated'
      ? about(name, content, `נוסח משולב${CATEGORY_HE[frontMatter.category] ? ` בנושא ${CATEGORY_HE[frontMatter.category]}` : ''}`) : shorten(frontMatter.description),
  };
}

// The ministry marks repealed bylaws; nothing says the others are in force.
function describeBylaw(frontMatter, content) {
  const inName = frontMatter.title.match(/(\d{4})$/);
  const {title: name, authority, authority_type: authorityType, district, subject: category} = frontMatter;
  return {
    name,
    type: 'municipal',
    year: year(frontMatter.publication_date) || (inName ? Number(inName[1]) : null),
    category, authority, authorityType, district,
    temporary: Boolean(frontMatter.temporary),
    ended: frontMatter.repealed ? {kind: 'repealed', label: 'בוטל', on: null, note: frontMatter.repealed_note ?? null} : null,
    description: frontMatter.missing_text ? frontMatter.description : about(name, content, `${VERSION[frontMatter.text_version] ?? 'נוסח משולב'} של חוק עזר של ${authority} בנושא ${category}`),
  };
}

// The ministry's list names no force either, but it marks the orders that were cancelled.
function describeExtensionOrder({title: name, year: signed, subjects, repealed, recognised, missing_text: missing, description}) {
  return {
    name,
    type: 'extension-order',
    kind: 'צו הרחבה',
    year: signed || null,
    category: subjects.join(' · '),
    subjects,
    recognised: Boolean(recognised),
    ended: repealed ? {kind: 'repealed', label: 'בוטל', on: null, note: null} : null,
    description: missing ? description : shorten(`${name}: הטקסט המלא של צו ההרחבה לפי חוק הסכמים קיבוציים, לקריאה חינם ב-Codex Civica.`),
  };
}

const hebrewDay = value => value && new Date(value).toLocaleDateString('he-IL', {timeZone: 'UTC'});

// The dates, the subject and the party are those of the ministry's index, where it has them.
function describeTreaty({title: name, year, number, subject, party, signed, in_force: inForce, recognised, missing_text: missing, description}, content) {
  return {
    name,
    type: 'treaty',
    kind: 'כתב אמנה',
    year: year || null,
    number: number || null,
    subject: subject || null,
    party: party || null,
    recognised: Boolean(recognised),
    category: subject || null,
    signedDay: hebrewDay(signed) || null,
    inForceDay: hebrewDay(inForce) || null,
    description: missing ? description : about(name, content, `הנוסח העברי של האמנה${party ? ` עם ${party}` : ''}${subject ? ` בנושא ${subject}` : ''}${signed ? `, נחתמה ב-${hebrewDay(signed)}` : ''}`),
  };
}

function describeLaw(frontMatter, content) {
  // The heading carries the Hebrew and civil year, which the front matter title leaves out.
  const ministry = (frontMatter.ministry_ids || []).map(id => MINISTRY_HE[id]).find(Boolean);
  return {
    name: headingName(frontMatter, content),
    year: year(frontMatter.publication_date),
    category: CATEGORY_HE[frontMatter.category] || 'אחר',
    ministry: ministry || null,
    notYet: starts(frontMatter),
    ended: frontMatter.expired_on
      ? {kind: 'expired', label: 'פקע', on: isoDay(frontMatter.expired_on), note: frontMatter.expired_note || null}
      : null,
    status: frontMatter.law_validity || null,
    force: {'תקף': 'in', 'בטל': 'out', 'פקע': 'out'}[frontMatter.law_validity] ?? null,
    description: VERSION[frontMatter.text_version]
      ? about(headingName(frontMatter, content), content, VERSION[frontMatter.text_version]) : frontMatter.description,
  };
}

// The search of the official gazette. It also finds numbers that contain the one asked for, so 29 finds
// 12529 as well; the years around the publication leave only the right booklet.
const GAZETTE = 'https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0';
const GAZETTE_FILES = 'https://free-justice.openapi.gov.il/free/moj/portal/rest/searchpredefinedapi/v1/SearchPredefinedApi/Documents/';
function gazetteUrl({gazette_booklet: booklet, publication_date: published}) {
  if (!booklet) return GAZETTE;
  const year = new Date(published).getUTCFullYear();
  const [listed, file] = json('data/gazette/booklets.json')[3]?.[booklet] ?? []; // pipeline/israel/gazette.py
  if (Math.abs(listed - year) <= 1) return GAZETTE_FILES + file;
  return `${GAZETTE}&FolderType=3&BookletNum=${booklet}&PublishDate_from=${year - 1}-01-01&PublishDate_to=${year + 1}-12-31`;
}

/** The official files that a page names at its foot, each with its kind; for a text with booklets, the first one it cites. */
function filesOf({source_url: url, source_files: urls, source_name: name, missing_text: missing}, own, content = '', booklet) {
  if (missing) return {files: [], hasFiles: false}; // such a page has its own list of files
  // Only the list of publications: a file that is linked inside the text is that of another law.
  const list = content.slice(Math.max(content.lastIndexOf('\n## פרסומים ותיקונים'), content.lastIndexOf('\n## מקורות רשמיים'), 0));
  const cited = list.match(/^( *)- (?!<small>)([^[\n]{0,40})\[((?:\\.|[^\]\\\n])*)\]\((https:\/\/(?:free-justice\.openapi|fs\.knesset)\.gov\.il\/[^)\s]+)\)/m);
  const what = cited && (cited[1] || /תיק|תיו|תוק|ת["”]ט/.test(cited[2]) ? 'פרסום של תיקון'
    : /פורסם|אומץ/.test(cited[2]) || !cited[2] && list.startsWith('\n## מקורות') ? 'הפרסום המקורי' : 'הפרסום ברשומות');
  const kind = file => (/\.docx?$/i.test(file) ? 'doc' : 'pdf');
  const named = (file, label) => ({url: file, kind: kind(file), label: `${label} (${kind(file) === 'doc' ? 'Word' : 'PDF'})`});
  const files = own ? (urls ?? [url]).map((file, i, {length}) => named(file, length > 1 ? `חלק ${i + 1} מתוך ${length}` : `הקובץ מאתר ${name.split(',')[0]}`))
    : booklet?.url.startsWith(GAZETTE_FILES) ? [named(booklet.url, `חוברת ${booklet.number} של קובץ התקנות, הפרסום המקורי`)]
      : cited && (list.startsWith('\n## ') || /פורסם|תיקו/.test(cited[2])) ? [named(cited[4], `${what}: ${cited[3].replace(/\\/g, '')}`)] : [];
  // The ministry's own file is a Word file that opens only from its list of the subject.
  if (/^https:\/\/mabat-pnim\.moin\.gov\.il\/results\//.test(url)) {
    files.push({url, kind: 'doc', label: 'הקובץ של משרד הפנים (Word), ברשימת הקבצים של הנושא באתר המשרד'});
  }
  if (files.length > 0) return {files, hasFiles: true, hasOriginal: true};
  // No booklet to open: any other file or search that the list of publications names, and where the text itself was taken from.
  const [, label, link] = (list.startsWith('\n## ') && list.match(/^ *- (?!<small>)[^[\n]{0,40}\[((?:\\.|[^\]\\\n])*)\]\((https?:\/\/[^\s)]*(?:\([^\s)]*\)[^\s)]*)*)\)/m)) || [];
  if (link) {
    const plain = label.replace(/\\/g, '');
    files.push(link.startsWith(GAZETTE) ? {url: link, kind: 'web', label: `חיפוש החוברת ברשומות: ${plain}`}
      : /\.(?:pdf|docx?)(?:$|\?)/i.test(link) ? named(link, plain) : {url: link, kind: 'web', label: plain});
  }
  files.push({url, kind: 'web', label: `הנוסח ב${name.replace(', ויקיטקסט', ' (ויקיטקסט)')}, לא רשמי`});
  const hasOriginal = files.some(file => file.kind !== 'web');
  return {files, hasFiles: true, hasOriginal, sourceOnly: !hasOriginal};
}

const OMITTED = /\((?!נוסח |חלק)[א-ת]+(?: [א-ת]+)?(?: -)? הושמט[הו]?\)/;
const FORM = /^\s*- טופס (?:מס' ?)?[\dא-ת][^\s:.]{0,8}(?:\s*[:.]|\s+[-–]|\s*<|\s*$)/;

/** Adds a link to the booklet after each form that the source names and leaves out. */
function linkForms(markdown, data) {
  if (!data.gazette_booklet) return markdown;
  const link = ` <small class="site-note" data-pagefind-ignore>[לחוברת המקורית ברשומות](${gazetteUrl(data)})</small>`;
  const lines = markdown.split('\n');
  const next = i => lines.slice(i + 1).find(line => line.trim()) ?? '';
  return lines.map((line, i) => {
    const bare = FORM.test(line) && !/בוטל|נמחק/.test(line) && (/^(?:---|## |$)/.test(next(i)) || FORM.test(next(i)));
    return bare || OMITTED.test(line) ? line + link : line;
  }).join('\n');
}

// The list that the pipeline puts at the end of a page (pipeline/israel/remarks.py) stands folded in the box below the text.
const REMARKS = '\n## הבדלים מהנוסח המקורי והערות\n';
function takeRemarks(content) {
  const [text, list] = content.split(REMARKS);
  const count = list?.match(/^- /gm)?.length;
  return {text, list, count: count === 1 ? 'הערה אחת' : `${count} הערות`};
}

// Provisions of a law that start on a later day: {day: [{title, anchor}]}
function futureSections(content) {
  const days = {};
  let section = {title: null, anchor: null};
  for (const line of content.split('\n')) {
    const heading = line.match(/^#+ (.*?)\s*<span id="([^"]+)" \/>/);
    if (heading) section = {title: heading[1].replace(/<[^>]*>|\*\*/g, '').replace(/\[(.*?)\]\([^)]*\)/g, '$1').replace(/\\(.)/g, '$1').trim(), anchor: heading[2]};
    for (const [, note] of line.matchAll(/<small>(.*?)<\/small>/g)) {
      const day = futureStart(note.replace(/\[((?:\\.|[^\]\\])*)\]\([^)]*\)/g, '$1'));
      if (!day) continue;
      days[day] ||= [];
      if (!days[day].some(s => s.anchor === section.anchor)) days[day].push(section);
    }
  }
  return days;
}

// ─── For the pages of the laws ──────────────────────────────────────────────

const ROOT = path.resolve(__dirname, '../../..');
const files = {};
const json = file => (files[file] ||= JSON.parse(fs.readFileSync(path.join(ROOT, file), 'utf8')));

/** How the law compared with its official publications, the words that find it in the gazette, and the regulations under it. */
function lawPage(id) {
  const {unpack} = require('../../src/entries');
  files.regulations ||= unpack(json('site/src/generated/israel/regulations.json'));
  const made = files.regulations.filter(r => r.enabling?.includes(id));
  return {
    crosscheck: json('data/crosscheck/israel.json')[id] ?? null, // pipeline/israel/crosscheck.py
    ...(json('data/crosscheck/israel-rebuilt.json')[id] && {rebuilt: json('data/crosscheck/israel-rebuilt.json')[id]}),
    gazette: json('data/gazette/israel.json')[id] ?? null, // pipeline/israel/gazette_search.js
    // Only what the list shows: this goes into the script of the page.
    ...(made.length && {regulations: made.map(({id: regulation, name, ended, temporary, missing}) =>
      ({id: regulation, name, ...(ended && {ended}), ...(temporary && {temporary}), ...(missing && {missing})}))}),
  };
}

/** How a regulation compared with its booklets (pipeline/israel/crosscheck_regulations.py): its publications, those without a text, the open places. */
function compared(id) {
  const [publications, unread, open] = json('data/crosscheck/israel-regulations.json')[id] ?? [];
  return {
    publications, unread, open,
    notCompared: publications === undefined, compared: publications !== undefined,
    matched: unread === 0 && open === 0, partlyCompared: Boolean(unread || open), onePlace: open === 1, places: open > 1,
  };
}

// ─── The collections ────────────────────────────────────────────────────────

const byName = (a, b) => a.name.localeCompare(b.name, 'he', {numeric: true});

module.exports = {
  laws: {describe: describeLaw, page: lawPage, futureSections},
  regulations: {
    describe: describeRegulation,
    // What tells apart the titles of two texts of the same name; see scripts/titles.js.
    apart: [({law}) => law.year, ({data}) => data.gazette_booklet && `קובץ התקנות ${data.gazette_booklet}`, ({id}) => `מסמך ${id}`],
    apartFromLaw: 'אוסף התקנות',
    sort: (a, b) => a.name.localeCompare(b.name, 'he'),
    editText: linkForms,
    takeRemarks,
    values: (data, id, content) => ({
      ...filesOf(data, Boolean(data.warning), content, data.gazette_booklet && {number: data.gazette_booklet, url: gazetteUrl(data)}),
      ...compared(id),
      warning: data.warning ?? null, warningNote: data.warning_note ?? null,
      booklet: data.gazette_booklet ?? null, gazetteUrl: gazetteUrl(data),
    }),
  },
  municipal: {
    describe: describeBylaw,
    apart: [({law}) => law.authority, ({law}) => law.year, ({id}) => `מסמך ${id}`],
    sort: (a, b) => a.name.localeCompare(b.name, 'he'),
    takeRemarks,
    values: (data, id, content) => ({
      ...filesOf(data, Boolean(data.text_version), content),
      asEnacted: data.text_version === 'as_enacted', fromMinistry: !data.text_version, fromCouncil: data.text_version === 'council', later: Boolean(data.changed_later), replacedBy: Boolean(data.replaced_by),
    }),
  },
  'extension-orders': {
    apart: [({law}) => law.year, ({id}) => `מסמך ${id}`],
    values: data => filesOf(data, true),
    describe: describeExtensionOrder,
    sort: (a, b) => (b.year ?? 0) - (a.year ?? 0) || a.name.localeCompare(b.name, 'he'),
  },
  treaties: {
    apart: [({law}) => law.year, ({law}) => law.signedDay, ({law}) => law.number && `כתב אמנה ${law.number}`, ({id}) => `מסמך ${id}`],
    // The ministry lists these files twice. Search engines are led to one of the two pages.
    sameAs: Object.fromEntries([[31, 18], [207, 204], [47, 46], [24, 23]].map(pair => pair.map(n => `translation-of-international-treaties-db${n}`))),
    values: data => filesOf(data, true),
    describe: describeTreaty,
    sort: (a, b) => (b.number ?? 0) - (a.number ?? 0) || byName(a, b),
  },
};
