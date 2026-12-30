// Small tools for scripts/countries/*.js.
'use strict';

const year = date => (date ? new Date(date).getFullYear() : null);

const isoDay = date => new Date(date).toISOString().slice(0, 10);

// Search results cut long descriptions; cut at a word instead.
function shorten(text, max = 160) {
  return text.length <= max ? text : text.slice(0, max).replace(/\s+\S*$/, '') + '…';
}

const headingName = (frontMatter, content) => {
  const heading = content.match(/^\s*# (.+)$/m);
  return heading ? heading[1].replace(/\s*<[^>]*>/g, '').replace(/\\(.)/g, '$1').trim() : frontMatter.title;
};

const plain = text => text.replace(/\s*<[^>]*>/g, '').replace(/\[((?:\\.|[^\]\\])*)\]\([^)]*\)/g, '$1').replace(/\*\*/g, '').replace(/\\(.)/g, '$1').trim();

/** The headings of the numbered sections: ["הגדרות", "איסור חניה"]; '' for a section without a heading. */
const sectionsOf = content => [...content.matchAll(/^#{2,6} (.*)<span id="section-[^"]*" \/>/gm)]
  .map(([, heading]) => plain(heading).replace(/^[^\s.]+\.\s*/, ''));

/**
 * What a search engine shows under the title: the name, what the text is, and as many headings of its sections as there
 * is place for. say: {kind, count: n => '23 סעיפים', among: 'בהם', end}; skip: headings that nearly every text has.
 */
function summary(name, content, {kind, count, among, end, skip}, max = 160) {
  const sections = sectionsOf(content);
  let text = `${name}: ${kind}`;
  if (sections.length > 1) text += `, ${count(sections.length)}`;
  let first = true;
  for (const heading of new Set(sections)) {
    if (sections.length < 2 || !heading || heading.length > 60 || skip.test(heading)) continue;
    const longer = `${text}${first ? `, ${among} ` : ', '}${heading}`;
    if (longer.length > max - 1) break;
    text = longer;
    first = false;
  }
  return text.length + end.length + 2 <= max ? `${text}. ${end}` : `${text}.`;
}

module.exports = {year, isoDay, shorten, headingName, summary};
