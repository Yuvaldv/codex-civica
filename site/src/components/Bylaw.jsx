import React, {useEffect, useState} from 'react';
import {PageMetadata} from '@docusaurus/theme-common';
import {useLocation} from '@docusaurus/router';
import DocBreadcrumbs from '@theme/DocBreadcrumbs';
import {LawMetaBubbles, LawSeoHead, MinistryAttribution} from './LawPage';
import {BylawOf} from './Regulations';

// There are thousands of bylaws, too many to compile one by one. This page is rendered once, with
// these marks in place of a bylaw, and scripts/bylaw-pages.js writes a copy of it for each bylaw.
const FIELDS = ['name', 'authority', 'authorityType', 'district', 'category', 'year', 'description', 'sourceUrl', 'sourceName', 'updated', 'updatedOn', 'published'];
const MOULD = {law: Object.fromEntries(FIELDS.map(key => [key, `@@${key}@@`])), html: '@@html@@'};

// In the browser the bylaw is read back from the page itself, so nothing is downloaded twice.
function read() {
  if (typeof document === 'undefined') return MOULD;
  const data = document.getElementById('bylaw-data');
  return data && {law: JSON.parse(data.textContent), html: document.getElementById('bylaw-text').innerHTML};
}

export default function Bylaw() {
  const [page] = useState(read);
  const {pathname} = useLocation();
  // Reached without loading the page's own file: load it.
  useEffect(() => { if (!page) window.location.reload(); }, [page]);
  if (!page) return null;

  const {law, html} = page;
  const frontMatter = {
    law: {...law, type: 'municipal'}, source_url: law.sourceUrl, source_name: law.sourceName,
    source_revised_at: law.updated, publication_date: law.published,
  };
  const doc = {frontMatter, metadata: {id: pathname.split('/').pop(), permalink: pathname, title: law.name}};
  return (
    <>
      <PageMetadata title={law.name} description={law.description} />
      <LawSeoHead {...doc} />
      <DocBreadcrumbs {...doc} />
      <LawMetaBubbles {...doc} />
      <BylawOf {...law} asOf={law.updatedOn} />
      <div className="law-consolidated" data-pagefind-filter="type:municipal" data-pagefind-body="">
        <div className="markdown" id="bylaw-text" dangerouslySetInnerHTML={{__html: html}} />
      </div>
      <MinistryAttribution {...doc} />
      <script type="application/json" id="bylaw-data" dangerouslySetInnerHTML={{__html: typeof document === 'undefined' ? '"@@data@@"' : JSON.stringify(law)}} />
    </>
  );
}
