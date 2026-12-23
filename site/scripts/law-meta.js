// What the site knows about a law beyond its text: labels, the full name and the year.
// Used by docusaurus.config.ts (per page) and generate-law-index.js (search and lists).
'use strict';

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

const year = date => (date ? new Date(date).getFullYear() : null);

const isoDay = date => new Date(date).toISOString().slice(0, 10);

// A law that was passed but has not started: {from, partly}, or null.
function starts({in_force_from: from, in_force_partly: partly}) {
  return from ? {from: isoDay(from), partly: Boolean(partly)} : null;
}

// Search results cut long descriptions; cut at a word instead.
function shorten(text, max = 160) {
  return text.length <= max ? text : text.slice(0, max).replace(/\s+\S*$/, '') + '…';
}

const headingName = (frontMatter, content) => {
  const heading = content.match(/^\s*# (.+)$/m);
  return heading ? heading[1].replace(/\s*<[^>]*>/g, '').replace(/\\(.)/g, '$1').trim() : frontMatter.title;
};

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
      ? {label: 'בוטל', on: null, note: null}
      : frontMatter.expired
        ? {label: 'פקע', on: frontMatter.expired_on ? isoDay(frontMatter.expired_on) : null, note: null}
        : null,
    description: shorten(frontMatter.description),
  };
}

// The ministry marks repealed bylaws, which are not on the site; nothing says the others are in force.
function describeBylaw(frontMatter) {
  const inName = frontMatter.title.match(/(\d{4})$/);
  const {title: name, authority, authority_type: authorityType, district, subject: category} = frontMatter;
  return {
    name,
    type: 'municipal',
    year: year(frontMatter.publication_date) || (inName ? Number(inName[1]) : null),
    category, authority, authorityType, district,
    temporary: Boolean(frontMatter.temporary),
    description: shorten(`${name}: נוסח משולב של חוק העזר של ${authority} בנושא ${category}, לקריאה חינם ב-Codex Civica.`),
  };
}

// The ministry's list names no force either, but it marks the orders that were cancelled.
function describeExtensionOrder({title: name, year: signed, subjects, repealed}) {
  return {
    name,
    type: 'extension-order',
    kind: 'צו הרחבה',
    year: signed || null,
    category: subjects.join(' · '),
    subjects,
    ended: repealed ? {label: 'בוטל', on: null, note: null} : null,
    description: shorten(`${name}: הטקסט המלא של צו ההרחבה לפי חוק הסכמים קיבוציים, לקריאה חינם ב-Codex Civica.`),
  };
}

const hebrewDay = value => value && new Date(value).toLocaleDateString('he-IL', {timeZone: 'UTC'});

// The dates, the subject and the party are those of the ministry's index, where it has them.
function describeTreaty({title: name, year, number, subject, party, signed, in_force: inForce}) {
  return {
    name,
    type: 'treaty',
    kind: 'כתב אמנה',
    year: year || null,
    number: number || null,
    subject: subject || null,
    party: party || null,
    category: subject || null,
    signedDay: hebrewDay(signed) || null,
    inForceDay: hebrewDay(inForce) || null,
    description: shorten(`${name}: הנוסח העברי המלא של האמנה, לקריאה חינם ב-Codex Civica.`),
  };
}

function describeLaw(country, frontMatter, content) {
  if (country === 'israel') {
    // The heading carries the Hebrew and civil year, which the front matter title leaves out.
    const ministry = (frontMatter.ministry_ids || []).map(id => MINISTRY_HE[id]).find(Boolean);
    return {
      name: headingName(frontMatter, content),
      year: year(frontMatter.publication_date),
      category: CATEGORY_HE[frontMatter.category] || 'אחר',
      ministry: ministry || null,
      notYet: starts(frontMatter),
      ended: frontMatter.expired_on
        ? {label: 'פקע', on: isoDay(frontMatter.expired_on), note: frontMatter.expired_note || null}
        : null,
      status: frontMatter.law_validity || null,
      description: frontMatter.description,
    };
  }
  const status = frontMatter.document_status;
  const repealed = /\(repealed\)$/.test(frontMatter.title); // legislation.gov.uk marks it in the title
  return {
    name: frontMatter.title,
    year: frontMatter.year || null,
    category: null,
    ministry: null,
    ended: repealed ? {label: 'Repealed', on: null, note: null} : null,
    status: status ? status[0].toUpperCase() + status.slice(1) : null,
    description: shorten(`${frontMatter.title}: ${frontMatter.long_title || 'full text of the Act'}`),
  };
}

module.exports = {describeLaw, describeRegulation, describeBylaw, describeExtensionOrder, describeTreaty};
