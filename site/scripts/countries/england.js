// What the site knows about the Acts of England beyond their text.
'use strict';

const {shorten} = require('../describe');

function describeLaw(frontMatter) {
  const status = frontMatter.document_status;
  const repealed = /\(repealed\)$/.test(frontMatter.title); // legislation.gov.uk marks it in the title
  return {
    name: frontMatter.title,
    year: frontMatter.year || null,
    category: null,
    ministry: null,
    ended: repealed ? {kind: 'repealed', label: 'Repealed', on: null, note: null} : null,
    status: status ? status[0].toUpperCase() + status.slice(1) : null,
    description: shorten(`${frontMatter.title}: ${frontMatter.long_title || 'full text of the Act'}`),
  };
}

module.exports = {laws: {describe: describeLaw}};
