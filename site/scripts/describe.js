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

module.exports = {year, isoDay, shorten, headingName};
