// Finds the source's editorial notes that say a provision starts on a later day,
// e.g. "(החל מיום 27.1.2028):". Notes on a provision that will end are not of this kind:
// it is still in force.
'use strict';

const DAY = /(\d{1,2})\.(\d{1,2})\.(\d{4})/;
const ABOUT_A_START = /^[^\p{L}]*(?:צ"ל:\s*\()?(?:החל |תחילת|הוראת שעה|.{0,40}כהוראת שעה)/u;

/** The first day of the provision the note is about ("2028-01-27"), if that day is still ahead. */
function futureStart(note, today = new Date().toISOString().slice(0, 10)) {
  const m = note.match(DAY);
  if (!m || !ABOUT_A_START.test(note) || !/[מב]יום $/.test(note.slice(0, m.index))) return null;
  const day = `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`;
  return day > today ? day : null;
}

const text = node => (node.value ?? '') + (node.children ?? []).map(text).join('');

/** Remark plugin: turns such <small> notes into <FutureNote from="…">. */
function remarkFutureNotes() {
  const visit = node => {
    for (const child of node.children ?? []) {
      if (/^mdxJsx/.test(child.type) && child.name === 'small') {
        const from = futureStart(text(child));
        if (from) {
          child.name = 'FutureNote';
          child.attributes = [{type: 'mdxJsxAttribute', name: 'from', value: from}];
        }
      }
      visit(child);
    }
  };
  return visit;
}

module.exports = {futureStart, remarkFutureNotes};
