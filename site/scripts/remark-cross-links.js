// Regulations link to laws by file, so the links also work on GitHub:
// ../../laws/israel/2000237.md#section-37 -> /laws/israel/2000237#section-37
'use strict';

module.exports = function crossLinks() {
  const visit = node => {
    if (node.type === 'link') node.url = node.url.replace(/^\.\.\/\.\.\/(laws\/israel\/\d+)\.md/, '/$1');
    node.children?.forEach(visit);
  };
  return visit;
};
