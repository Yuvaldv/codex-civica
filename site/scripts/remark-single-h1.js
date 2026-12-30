// A page needs one H1, its title. Laws whose own parts are written as H1 move down a level.
'use strict';

module.exports = function singleH1() {
  return tree => {
    const headings = tree.children.filter(n => n.type === 'heading');
    const title = tree.children.find(n => n.type !== 'mdxjsEsm' && n.type !== 'yaml');
    const rest = headings.filter(h => h !== title);
    if (rest.some(h => h.depth === 1)) for (const h of rest) h.depth = Math.min(h.depth + 1, 6);
    // No gap between the levels: a text without parts, whose sections are written as H3, has them as H2.
    const used = [...new Set(rest.map(h => h.depth))].sort();
    for (const h of rest) h.depth = used.indexOf(h.depth) + 2;
  };
};
