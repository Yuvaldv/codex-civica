import React, {useEffect, useRef, useState} from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {PageMetadata} from '@docusaurus/theme-common';
import {useLocation} from '@docusaurus/router';
import DocBreadcrumbs from '@theme/DocBreadcrumbs';
import NotFoundContent from '@theme/NotFound/Content';
import {countryForPath} from '../countryConfig';
import {NotCompared} from './CrossCheck';
import {EndedBadge, EndedNotice, LawBadge, NotYetBadge} from './ForceStatus';
import {Bubble, Bubbles, FileAttribution, OriginalWarning, MinistryAttribution, WikisourceAttribution} from './LawPage';
import {BylawOf, EnabledBy, ExtensionOrder, Treaty} from './Regulations';

// The page of one text in a collection too large to compile text by text. It is rendered once, with
// marks in place of the text, and scripts/text-pages.js writes a copy of it for each text; the marks
// are described there. In the browser everything is read back from the page itself.
const mark = name => `@@${name}@@`;
const If = ({name, children}) => <>{`@@if ${name}@@`}{children}{`@@end ${name}@@`}</>;

const PAGES = {
  regulation: {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('kind')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <Bubble>{mark('category')}</Bubble>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
          <If name="temporaryOnly"><LawBadge law={{temporary: true}} /></If>
          <If name="consolidated"><NotCompared /></If>
        </Bubbles>
        <If name="warning"><OriginalWarning title={mark('warning')} note={mark('warningNote')} /></If>
        <If name="repealed"><EndedNotice label="בוטל" /></If>
        <If name="lapsed"><EndedNotice label="פקע" /></If>
        <If name="endedOn"><EndedNotice label="פקע" on={mark('endedDay')} /></If>
        <EnabledBy kind={mark('kind')} asOf={<If name="consolidated"> הנוסח כפי שהופיע במקור ביום {mark('updatedOn')}.</If>}>
          <If name="enabled">
            {' '}מכוח <ul>{'@@each enabling@@'}<li><Link to={`/laws/israel/${mark('item.id')}`}>{mark('item.name')}</Link></li>{'@@end enabling@@'}</ul>
          </If>
        </EnabledBy>
        {'@@piece notYet@@'}<NotYetBadge from="9999-12-31" />{'@@end notYet@@'}
      </>
    ),
    Bottom: () => <><If name="warning"><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If>
      <If name="consolidated"><WikisourceAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')}
      revision={mark('revision')} revised={mark('updatedOn')}>
      {' '}לא השווינו את הנוסח לחוברות הרשמיות.
      <If name="booklet">
        {' '}הפרסום המקורי, בלי תיקונים מאוחרים:{' '}
        <a href={mark('gazetteUrl')} target="_blank" rel="noopener noreferrer">חוברת {mark('booklet')}</a>.
      </If>
    </WikisourceAttribution></If></>,
  },
  municipal: {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('authority')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <Bubble>{mark('category')}</Bubble>
          <If name="temporary"><LawBadge law={{temporary: true}} /></If>
        </Bubbles>
        <BylawOf authority={mark('authority')} authorityQuery={mark('authorityQuery')} authorityType={mark('authorityType')} district={mark('district')} asOf={mark('updatedOn')} />
      </>
    ),
    Bottom: () => <MinistryAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} />,
  },
};

PAGES['extension-order'] = {
  Top: () => (
    <>
      <Bubbles>
        <Bubble>{mark('kind')}</Bubble>
        <If name="year"><Bubble>{mark('year')}</Bubble></If>
        <Bubble>{mark('category')}</Bubble>
        <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
      </Bubbles>
      <ExtensionOrder />
    </>
  ),
  Bottom: () => <FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} />,
};

PAGES.treaty = {
  Top: () => (
    <>
      <Bubbles>
        <Bubble>{mark('kind')}<If name="number"> {mark('number')}</If></Bubble>
        <If name="year"><Bubble>{mark('year')}</Bubble></If>
        <If name="party"><Bubble>{mark('party')}</Bubble></If>
        <If name="subject"><Bubble>{mark('subject')}</Bubble></If>
      </Bubbles>
      <Treaty
        signed={<If name="signedDay"> נחתם ביום {mark('signedDay')}.</If>}
        inForce={<If name="inForceDay"> נכנס לתוקף לגבי ישראל ביום {mark('inForceDay')}, לפי האינדקס של משרד המשפטים.</If>}
      />
    </>
  ),
  Bottom: () => (
    <FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')}>
      {' '}הנוסח בשפות האחרות, אם פורסם, נמצא בקובץ.
    </FileAttribution>
  ),
};

const PARTS = ['page-top', 'page-text', 'page-bottom'];
const MOULD = {id: mark('id'), name: mark('name'), description: mark('description'), jsonLd: mark('jsonLd')};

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
    jsonLd: [...document.querySelectorAll('script[type="application/ld+json"]')]
      .map(script => script.textContent).find(text => text.includes('"@type":"Legislation"')),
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
export default function TextPage({type}) {
  const {pathname} = useLocation();
  return <Text key={pathname} type={type} pathname={pathname} />;
}

function Text({type, pathname}) {
  const [page] = useState(() => read(pathname));
  const [missing, setMissing] = useState(false);
  const text = useRef(null);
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

  const {Top, Bottom} = PAGES[type];
  const {lang, dir, locale} = countryForPath(pathname);
  return (
    <>
      <PageMetadata title={page.name} description={page.description} />
      <Head>
        <html lang={lang} dir={dir} />
        <meta property="og:locale" content={locale} />
        <meta property="og:type" content="article" />
        <script type="application/ld+json">{page.jsonLd}</script>
      </Head>
      <DocBreadcrumbs metadata={{id: 'text', permalink: pathname, title: page.name}} />
      <Part id="page-top" page={page}><Top /></Part>
      <div className="law-consolidated" data-pagefind-filter={`type:${type}`} data-pagefind-body="" ref={text}>
        <div className="markdown" id="page-text" dangerouslySetInnerHTML={{__html: page.parts?.['page-text'] ?? mark('html')}} />
      </div>
      <Part id="page-bottom" page={page}><Bottom /></Part>
      <script type="application/json" id="page-data"
        dangerouslySetInnerHTML={{__html: page.parts ? JSON.stringify({id: page.id, name: page.name, description: page.description}) : mark('data')}} />
    </>
  );
}
