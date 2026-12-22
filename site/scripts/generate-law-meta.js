#!/usr/bin/env node
// Reads laws/israel/*.md frontmatter and writes site/src/generatedLawMeta.js
// Run via prebuild / predeploy npm hooks.
'use strict';

const fs = require('fs');
const path = require('path');

const LAWS_DIR = path.resolve(__dirname, '../../laws/israel');
const ENGLAND_LAWS_DIR = path.resolve(__dirname, '../../laws/uk/england');
const OUT_FILE = path.resolve(__dirname, '../src/generatedLawMeta.js');

// Category slug -> English label
const CATEGORY_EN = {
  'administrative-law': 'Administrative Law', 'agriculture': 'Agriculture',
  'asset-management': 'Asset Management', 'aviation': 'Aviation',
  'basic-laws': 'Basic Laws', 'budget': 'Budget',
  'citizenship': 'Citizenship', 'civil-law': 'Civil Law',
  'commerce-industry': 'Commerce & Industry', 'communications': 'Communications',
  'consumer-protection': 'Consumer Protection', 'criminal-law': 'Criminal Law',
  'defense': 'Defense', 'economic-arrangements': 'Economic Arrangements',
  'education': 'Education', 'employment': 'Employment',
  'environment': 'Environment', 'evidence-procedure': 'Evidence & Procedure',
  'foreign-affairs': 'Foreign Affairs', 'heads-of-state': 'Heads of State',
  'health': 'Health', 'holidays': 'Holidays',
  'housing-construction': 'Housing', 'immigration': 'Immigration',
  'infrastructure': 'Infrastructure', 'judiciary': 'Judiciary',
  'knesset': 'Knesset', 'labor': 'Labor',
  'local-authorities': 'Local Government', 'maritime': 'Maritime',
  'personal-status': 'Personal Status', 'public-security': 'Security',
  'real-estate': 'Real Estate', 'religion': 'Religion',
  'sports': 'Sports', 'taxation': 'Taxation',
  'tourism': 'Tourism', 'transportation': 'Transportation',
  'welfare': 'Welfare',
  'elections': 'Elections',
  'banking-finance': 'Banking & Finance',
  'science': 'Science',
  'health-professions': 'Health Professions',
  'development': 'Development & Investment',
  'insurance-pensions': 'Insurance & Pensions',
  'public-service': 'Public Service',
  'corporations': 'Corporations',
  'planning': 'Planning & Construction',
  'culture': 'Culture',
  'state-loans': 'State Loans',
  'technology': 'Technology & Cyber',
  'emergency': 'State of Emergency',
};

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
const MINISTRY_EN = {
  5: "Public Security",
  6: "Environmental Protection",
  13: "Religious Services",
  15: "Knesset",
  16: "Finance",
  17: "Energy",
  19: "Defense",
  20: "Housing",
  21: "Health",
  26: "Science",
  27: "Foreign Affairs",
  28: "Education",
  29: "Agriculture",
  31: "Economy",
  35: "Justice",
  37: "Labor",
  38: "Immigration",
  40: "Interior",
  42: "Welfare",
  43: "Transport",
  44: "Tourism",
  46: "Communications",
  47: "Culture & Sport",
  50: "Prime Minister's Office",
};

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

function getField(fm, key) {
  const m = fm.match(new RegExp('^' + key + ':\\s*(.+)', 'm'));
  if (!m) return null;
  return m[1].trim().replace(/^["']|["']$/g, '');
}

function getTags(text) {
  // Block sequence: law_tags:\n  - "x"\n  - "y"
  const block = text.match(/^law_tags:\n((?:[ \t]+-[^\n]+\n?)+)/m);
  if (block) {
    return block[1]
      .split('\n')
      .map(l => l.replace(/^[ \t]+-\s*/, '').replace(/^["']|["']$/g, '').trim())
      .filter(Boolean);
  }
  // Inline: law_tags: ["x", "y"]
  const inline = text.match(/^law_tags:\s*\[([^\]]+)\]/m);
  if (inline) {
    return inline[1].split(',').map(s => s.replace(/["']/g, '').trim()).filter(Boolean);
  }
  return [];
}

function getMinistryIds(text) {
  const m = text.match(/^ministry_ids:\s*\[([^\]]*)\]/m);
  if (!m || !m[1].trim()) return [];
  return m[1].split(',').map(s => parseInt(s.trim(), 10)).filter(n => !isNaN(n));
}

const meta = {};
let count = 0;

for (const fname of fs.readdirSync(LAWS_DIR).sort()) {
  if (!fname.endsWith('.md') || fname === '_index.md') continue;
  const text = fs.readFileSync(path.join(LAWS_DIR, fname), 'utf8');

  // Extract frontmatter block
  const fmMatch = text.match(/^---\n([\s\S]*?)\n---/);
  if (!fmMatch) continue;
  const fm = fmMatch[1];

  const lawId = getField(fm, 'law_id') || getField(fm, 'bill_id');
  if (!lawId) continue;

  const pubDate = getField(fm, 'publication_date') || '';
  const year = pubDate ? parseInt(pubDate.slice(0, 4), 10) : null;

  const slug = getField(fm, 'category') || '';
  const categoryLabel = CATEGORY_EN[slug] || slug || 'Other';
  const categoryLabelHe = CATEGORY_HE[slug] || slug || 'אחר';

  const ministryIds = getMinistryIds(text);
  const minister = ministryIds.map(id => MINISTRY_EN[id]).filter(Boolean)[0] || 'Unknown';
  const ministerHe = ministryIds.map(id => MINISTRY_HE[id]).filter(Boolean)[0] || null;
  const ministerGroupHe = ministerHe || 'ללא שיוך';

  const validity = (getField(fm, 'law_validity') || '').trim();
  const status = validity === 'תקף' ? 'In Effect'
               : validity === 'בטל' ? 'Cancelled'
               : validity === 'פקע' ? 'Expired'
               : validity || 'Unknown';
  const statusHe = validity || 'לא ידוע';

  const tags = getTags(text);

  meta[String(lawId)] = { country: 'israel', year, categoryLabel, categoryLabelHe, minister, ministerHe, ministerGroupHe, status, statusHe, tags };
  count++;
}

// England — no numeric law_id; keyed by filename slug (the Docusaurus doc id).
// No category/ministry data in the UK frontmatter, so only year + status apply.
for (const fname of fs.existsSync(ENGLAND_LAWS_DIR) ? fs.readdirSync(ENGLAND_LAWS_DIR).sort() : []) {
  if (!fname.endsWith('.md')) continue;
  const text = fs.readFileSync(path.join(ENGLAND_LAWS_DIR, fname), 'utf8');

  const fmMatch = text.match(/^---\n([\s\S]*?)\n---/);
  if (!fmMatch) continue;
  const fm = fmMatch[1];

  const slug = fname.replace(/\.md$/, '');
  const year = parseInt(getField(fm, 'year') || '', 10) || null;
  const rawStatus = (getField(fm, 'document_status') || '').trim();
  const status = rawStatus ? rawStatus[0].toUpperCase() + rawStatus.slice(1) : null;

  meta[slug] = { country: 'england', year, status };
  count++;
}

const out = [
  '// AUTO-GENERATED by site/scripts/generate-law-meta.js — do not edit manually',
  'export const GENERATED_LAW_META = ' + JSON.stringify(meta, null, 2) + ';',
].join('\n') + '\n';

fs.writeFileSync(OUT_FILE, out, 'utf8');
console.log('[generate-law-meta] wrote ' + count + ' entries to ' + path.basename(OUT_FILE));
