import React, {useEffect, useRef, useState} from 'react';
import Head from '@docusaurus/Head';
import {PageMetadata} from '@docusaurus/theme-common';
import {useLocation} from '@docusaurus/router';
import DocBreadcrumbs from '@theme/DocBreadcrumbs';
import NotFoundContent from '@theme/NotFound/Content';
import {placeOf, useWords} from '../countryConfig';
import {pageOf} from '../countries/pages';
import {If, mark} from './mould';
import styles from '../theme/DocItem/Content/styles.module.css';

// The page of one text in a collection too large to compile text by text. It is rendered once, with
// marks in place of the text, and scripts/text-pages.js writes a copy of it for each text; the marks
// are described there. In the browser everything is read back from the page itself.
// What stands around the text is in ../countries.

const PARTS = ['page-top', 'page-text', 'page-bottom'];
const MOULD = {id: mark('id'), name: mark('name'), title: mark('title'), description: mark('description'), jsonLd: mark('jsonLd')};

const idIn = pathname => pathname.replace(/\/$/, '').split('/').pop().replace(/\.html$/, '');

/** The text at this address, or null when the document in the browser is not its file. */
function read(pathname) {
  if (typeof document === 'undefined') return MOULD;
  const element = document.getElementById('page-data');
  const data = element && JSON.parse(element.textContent);
  // After a click on a link, the text that was open before may still be in the document.
  if (data?.id !== idIn(pathname)) return null;
  return {
    ...data,
    parts: Object.fromEntries(PARTS.map(id => [id, document.getElementById(id).innerHTML])),
  };
}

// The build writes the children; the browser keeps what it finds.
const Part = ({id, page, children}) => (page.parts
  ? <div id={id} dangerouslySetInnerHTML={{__html: page.parts[id]}} />
  : <div id={id}>{children}</div>);

const LOADING = 'text-page-loading';

/** Loads the page's own file, once: an address that has no file would be loaded for ever. */
function loadFile(pathname) {
  try {
    if (sessionStorage.getItem(LOADING) === pathname) return false;
    sessionStorage.setItem(LOADING, pathname);
  } catch {
    return false;
  }
  window.location.reload();
  return true;
}

// All the texts of a collection share one route, so the key is what makes a new page of each.
export default function TextPage() {
  const {pathname} = useLocation();
  return <Text key={pathname} pathname={pathname} />;
}

function Text({pathname}) {
  const [page] = useState(() => read(pathname));
  const [missing, setMissing] = useState(false);
  const text = useRef(null);
  const {notices} = useWords();
  useEffect(() => {
    if (!page) {
      if (!loadFile(pathname)) setMissing(true);
      return;
    }
    try { sessionStorage.removeItem(LOADING); } catch {}
    // The page was written earlier; a provision may have started since.
    const today = new Date().toISOString().slice(0, 10);
    text.current?.querySelectorAll('[data-from]').forEach(badge => { if (badge.dataset.from <= today) badge.remove(); });
  }, [page, pathname]);
  if (!page) return missing ? <NotFoundContent /> : null;

  const place = placeOf(pathname);
  const {Top, Bottom} = pageOf(place);
  const {ready, noindex, lang, dir, locale} = place.country;
  return (
    <>
      <PageMetadata title={page.title} description={page.description} />
      <Head>
        <html lang={lang} dir={dir} />
        <meta property="og:locale" content={locale} />
        <meta property="og:type" content="article" />
        {page.canonical && <link rel="canonical" href={page.canonical} />}
        {(!ready || noindex) && <meta name="robots" content="noindex" />}
        <script type="application/ld+json">{page.parts ? JSON.stringify(page.jsonLd) : page.jsonLd}</script>
      </Head>
      <DocBreadcrumbs metadata={{id: 'text', permalink: pathname, title: page.name, home: page.home}} />
      {!ready && (
        <div className={styles.originalTextWarning} role="note" dir={dir}>
          <strong>{notices.draftTitle}</strong> {notices.draft}
        </div>
      )}
      <Part id="page-top" page={page}><Top /><If name="restPath"><p>{notices.long} <a href={mark('restPath')}>{notices.rest}</a></p></If></Part>
      <div className="law-consolidated" data-pagefind-filter={`type:${place.collection.type}`} data-pagefind-body={ready ? '' : undefined} ref={text}>
        <div className="markdown" id="page-text" dangerouslySetInnerHTML={{__html: page.parts?.['page-text'] ?? mark('html')}} />
      </div>
      <Part id="page-bottom" page={page}><Bottom /></Part>
      <script type="application/json" id="page-data"
        dangerouslySetInnerHTML={{__html: page.parts ? JSON.stringify({...page, parts: undefined}) : mark('data')}} />
    </>
  );
}
