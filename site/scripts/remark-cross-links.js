// Laws and regulations link to each other by file, so the links also work on GitHub:
// ../../regulations/israel/2371.md -> /regulations/israel/2371
'use strict';

module.exports = function crossLinks() {
  const visit = node => {
    if (node.type === 'link') node.url = node.url.replace(/^\.\.\/\.\.\/((?:laws|regulations)\/[a-z-]+\/[\w-]+)\.md/, '/$1');
    node.children?.forEach(visit);
  };
  return visit;
};
