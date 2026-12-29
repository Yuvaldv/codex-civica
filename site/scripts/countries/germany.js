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

function describe(data) {
  const from = data.text_from && iso(data.text_from);
  return {
    name: data.title,
    kind: data.kind,
    year: data.publication_date ? new Date(data.publication_date).getUTCFullYear() : null,
    category: null,
    abbreviations: [data.abbreviation, ...data.abbreviations].filter(Boolean).join(' '),
    ended: endOf(data),
    notYet: from && from > iso(Date.now()) ? {from, partly: false} : null,
    description: shorten(`${data.title}: Volltext mit Angaben zum Stand und Link zur Quelle.`),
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
    notShown: data.not_shown ?? null,
  };
  return {
    ...marks,
    noState: !data.amended,
    anyRemarks: marks.remarksOfSource.length > 0,
    anyNotIncluded: marks.notIncluded.length > 0,
    anyEnding: marks.ending.length > 0,
  };
}

const collection = {describe, values, sort: (a, b) => a.name.localeCompare(b.name, 'de')};

module.exports = {laws: collection, regulations: collection, notices: collection};
