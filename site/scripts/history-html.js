// node scripts/history-html.js <file>: turns the markdown in a history file (pipeline/israel/history_build.py) into HTML,
// as it stands in the page of the law: {"md": …} -> {"html": [numbers of lines]}.
'use strict';

const fs = require('fs');
const {markdown, siteLinks} = require('./text-pages');

(async () => {
  const [file] = process.argv.slice(2);
  const history = JSON.parse(fs.readFileSync(file, 'utf8'));
  const {folder, depths} = history;
  delete history.folder;
  delete history.depths;
  const toHtml = await markdown();
  // Two wordings of a section differ in a few lines: each line is written once, and a wording is a list of their numbers.
  const lines = new Map();
  const numberOf = line => lines.get(line) ?? lines.set(line, lines.size).get(line);
  for (const unit of history.units) {
    for (const version of unit.v) {
      if (version.md === undefined) continue;
      version.html = (siteLinks(toHtml(version.md), '/', folder)
        // The levels of the headings, as remark-single-h1.js sets them in the page.
        .replace(/<(\/?)h([1-6])>/g, (_, slash, level) => `<${slash}h${depths.indexOf(Number(level)) + 2}>`)
        .replace(/<a href="(https?:[^"]*)"/g, '<a href="$1" target="_blank" rel="noopener noreferrer"')).split('\n').map(numberOf);
      delete version.md;
    }
  }
  history.lines = [...lines.keys()];
  fs.writeFileSync(file, JSON.stringify(history));
})();
