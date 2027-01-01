// What the site knows about the texts of Germany beyond their words; see pipeline/germany/convert.py.
'use strict';

const {shorten} = require('../describe');

const day = date => new Date(date).toLocaleDateString('de-DE', {timeZone: 'UTC'});
const iso = date => new Date(date).toISOString().slice(0, 10);
const dayAfter = date => iso(new Date(date).getTime() + 86400000);

/** The label says from which day the source counts the text out, so it stays true whenever the page is read. */
function endOf(data) {
  if (!data.last_day) return null;
  return {kind: data.ending_kind, label: `Außer Kraft ab ${day(dayAfter(data.last_day))}`, on: null, note: null,
    later: iso(data.last_day) >= iso(Date.now())}; // still counted in on the day of the build
}

/** Where the official site lists a text: by the first letter of its abbreviation. */
function letterOf({abbreviation, abbreviations = [], title}) {
  const first = (abbreviation ?? abbreviations[0] ?? title).normalize('NFD').match(/[\p{L}\p{N}]/u)?.[0] ?? '';
  return /\p{N}/u.test(first) ? '0–9' : first.toUpperCase();
}

/** The laws that the opening words of a regulation name. Only those that the pipeline could link for certain. */
function lawsInOpening(content) {
  const opening = content.match(/^#+ [^\n]*<span id="eingangsformel" \/>\n([\s\S]*?)(?=^#|(?![\s\S]))/m)?.[1] ?? '';
  return [...new Set([...opening.matchAll(/\]\(\.\.\/\.\.\/laws\/germany\/([\w-]+)\.md/g)].map(m => m[1]))];
}

let byLaw;
/** The other way round: the regulations whose opening words name this law. */
function regulationsNaming(id) {
  if (!byLaw) {
    byLaw = new Map();
    const {lists} = require('../generate-law-index');
    for (const {id: regulation, name, enabling = []} of lists(require('../../src/countries/germany.json')).regulations) {
      for (const law of enabling) byLaw.set(law, [...(byLaw.get(law) ?? []), {id: regulation, name}]);
    }
  }
  return byLaw.get(id) ?? [];
}

function describe(data) {
  const from = data.text_from && iso(data.text_from);
  return {
    name: data.title,
    kind: data.kind,
    year: data.year ?? (data.publication_date ? new Date(data.publication_date).getUTCFullYear() : null),
    category: data.category ?? null,
    letter: letterOf(data),
    abbreviations: [data.abbreviation, ...(data.abbreviations ?? [])].filter(Boolean).join(' '),
    ended: endOf(data),
    notYet: from && from > iso(Date.now()) ? {from, partly: false} : null,
    description: shorten(data.missing_text
      ? `${data.title}: Der Text fehlt hier noch. Warum er fehlt, wo das Original steht und wer Auskunft gibt.`
      : `${data.title}: Volltext mit Angaben zum Stand und Link zur Quelle.`),
  };
}

const items = list => (list ?? []).map(text => ({text}));

/** The notes of the source, word for word. */
function values(data) {
  const marks = {
    issued: data.publication_date ? day(data.publication_date) : null,
    publishedIn: (data.published_in ?? []).join('; '),
    amended: items(data.amended),
    remarksOfSource: items(data.remarks),
    notIncluded: items(data.not_included),
    ending: items(data.ending),
    retrieved: day(data.source_retrieved_at),
    notShown: data.missing_text ? null : data.not_shown ?? null,
    // The gazette whose wording fills a text of which the source has only the heading.
    wordingFrom: data.wording_from ?? null,
    wordingAsOf: data.wording_as_of ?? null,
    wordingName: data.wording_source_name ?? null,
    ...recognised(data),
    originalUrl: data.wording_source_url ?? data.source_url,
    originalName: data.wording_source_name ?? 'Gesetze im Internet',
  };
  return {
    ...marks,
    noState: !data.amended,
    hasState: Boolean(data.amended) || !data.missing_text,
    anyRemarks: marks.remarksOfSource.length > 0,
    anyNotIncluded: marks.notIncluded.length > 0,
    anyEnding: marks.ending.length > 0,
  };
}

/** Read by a machine from a scan, and the places where that is uncertain. */
const recognised = data => ({
  recognised: Boolean(data.recognised),
  uncertain: items(data.uncertain),
  anyUncertain: Boolean(data.uncertain?.length),
  uncertainCount: data.uncertain?.length ?? 0,
});

/** Guidelines, agreement orders and treaties: each from its own source. */
const count = (n, one, many) => (n ? `${n} ${n === 1 ? one : many}` : null);
const languages = list => (list ?? []).map(name => (/^andere/.test(name) ? 'eine weitere Sprache' : name));
const listed = list => (list.length > 1 ? `${list.slice(0, -1).join(', ')} und ${list.at(-1)}` : list[0] ?? null);

const valuesOfOther = data => ({
  issued: data.publication_date ? day(data.publication_date) : null,
  published: data.published_on ? day(data.published_on) : null,
  publishedIn: (data.published_in ?? []).join('; '),
  issuer: data.issuer ?? null,
  branch: data.category ?? null,
  listedOn: data.listed_on ?? null,
  annexes: count(data.annex_files, 'Anlage', 'Anlagen'),
  pictures: count(data.pictures_missing ?? data.pictures_left_out, 'Abbildung', 'Abbildungen'),
  languages: listed(languages(data.other_languages)),
  retrieved: day(data.source_retrieved_at),
  originalUrl: data.source_url,
  ...recognised(data),
});

const collection = {describe, values, sort: (a, b) => a.name.localeCompare(b.name, 'de')};

// The law of the states; see pipeline/germany/states_convert.py.
const ofState = {
  describe: data => ({...describe(data), state: data.state}),
  values: data => ({
    state: data.state,
    issued: data.publication_date ? day(data.publication_date) : null,
    thisVersion: data.this_version_from ? day(data.this_version_from) : null,
    statement: data.status ?? null,
    classification: data.classification ?? null,
    onlyThere: Boolean(data.annex_files || data.pictures_missing),
    retrieved: day(data.source_retrieved_at),
    originalUrl: data.source_url,
    originalName: data.source_name,
  }),
  // The same name in two states, or twice in one.
  apart: [text => text.law.state, text => text.law.year && `${text.law.state}, ${text.law.year}`, text => text.data.classification],
  apartFromLaw: 'Landesrecht',
  sort: collection.sort,
};

// A page about a state, not a text: where its law stands and who can help. See pipeline/germany/states.py.
const states = {
  describe: data => ({
    name: data.title,
    kind: data.kind,
    description: `${data.title}: Link zum offiziellen Portal und zum Verkündungsblatt, dazu die Stelle, die weiterhilft.`,
  }),
  values: data => ({checked: day(data.source_retrieved_at)}),
  jsonLd: ({law, country, url}) => ({
    '@context': 'https://schema.org', '@type': 'WebPage', name: law.name, description: law.description, url,
    inLanguage: country.lang, isAccessibleForFree: true,
  }),
  sort: (a, b) => a.name.localeCompare(b.name, 'de'),
};

// A page about a municipality: its own website, and who can help. See pipeline/germany/municipalities.py.
const municipal = {
  ...states,
  describe: data => ({
    name: data.name, state: data.state, district: data.district, kind: data.kind, key: data.key,
    description: `${data.name}: Links zu Ortsrecht, Satzungen und Bekanntmachungen, soweit wir sie gefunden haben, dazu Anschrift und Kontakt der Verwaltung.`,
  }),
  values: data => ({...states.values(data), website: Boolean(data.website)}),
  inTitle: name => `Ortsrecht ${name}`,
  apart: [text => text.law.state, text => text.law.district, text => `${text.law.district}, ${text.law.state}`, text => text.law.key],
  sort: (a, b) => a.name.localeCompare(b.name, 'de'),
};

module.exports = {
  laws: {
    ...collection,
    values: data => {
      const named = regulationsNaming(new URL(data.source_url).pathname.split('/')[1]);
      return {...values(data), regulations: named, regulationsCount: named.length, anyRegulations: named.length > 0};
    },
  },
  regulations: {...collection, describe: (data, content) => ({...describe(data), enabling: lawsInOpening(content)})},
  notices: collection,
  guidelines: {...collection, values: valuesOfOther, describe: data => ({...describe(data), category: data.issuer ?? 'Ohne Angabe'})},
  'extension-orders': {...collection, values: valuesOfOther},
  treaties: {...collection, values: valuesOfOther},
  states,
  'state-laws': ofState,
  'state-regulations': ofState,
  'state-guidelines': ofState,
  'state-treaties': ofState,
  municipal,
};
