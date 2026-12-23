import React, {useEffect, useState} from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';
import Layout from '@theme/Layout';
import {LawBadge} from '../components/ForceStatus';
import SearchBox from '../components/SearchBox';
import {findByName, lawPath, loadExtensionOrders, loadReadyLaws, loadMunicipal, loadRegulations, loadTreaties} from '../lawIndex';
import {searchText} from '../textSearch';
import styles from '../components/search.module.css';

const PAGE = 10;

// "/laws/israel/2000234.html#7-title" -> the route the site uses
const route = url => url.replace(/^.*?(\/(?:laws|regulations|municipal|extension-orders|treaties)\/)/, '$1').replace('.html', '');
const clean = title => title.replace(/\u200b/g, '').trim();

function TextResult({result}) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let live = true;
    result.data().then(d => live && setData(d));
    return () => { live = false; };
  }, [result]);
  if (!data) return <li aria-busy="true">…</li>;

  const sections = data.sub_results.filter(s => s.url.includes('#')).slice(0, 4);
  return (
    <li dir="auto">
      <Link to={route(data.url)}>{clean(data.meta.title)}</Link>
      {/* Pagefind escapes the text; <mark> is the only markup in it. */}
      <p className={styles.excerpt} dangerouslySetInnerHTML={{__html: data.excerpt}} />
      {sections.length > 0 && (
        <ul className={styles.sections}>
          {sections.map(s => (
            <li key={s.url}><Link to={route(s.url)}>{clean(s.title)}</Link></li>
          ))}
        </ul>
      )}
    </li>
  );
}

const TYPES = {
  law: {label: 'חוקים', load: loadReadyLaws, byName: 'חוקים לפי שם', inText: 'בתוך החוקים', more: 'עוד חוקים'},
  regulation: {label: 'תקנות', load: loadRegulations, byName: 'תקנות לפי שם', inText: 'בתוך התקנות', more: 'עוד תקנות'},
  'extension-order': {
    label: 'צווי הרחבה', load: loadExtensionOrders, byName: 'צווי הרחבה לפי שם', inText: 'בתוך צווי ההרחבה', more: 'עוד צווי הרחבה',
  },
  treaty: {label: 'אמנות', load: loadTreaties, byName: 'אמנות לפי שם', inText: 'בתוך האמנות', more: 'עוד אמנות'},
  municipal: {label: 'חוקי עזר', load: loadMunicipal, byName: 'חוקי עזר לפי שם', inText: 'בתוך חוקי העזר', more: 'עוד חוקי עזר'},
};

function ByName({query, type}) {
  const {load, byName, more} = TYPES[type];
  const [names, setNames] = useState([]);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    let live = true;
    load().then(laws => live && setNames(findByName(laws, query)));
    return () => { live = false; };
  }, [load, query]);
  if (!names.length) return null;

  return (
    <section>
      <h2>{byName} ({names.length})</h2>
      <ul className={styles.results}>
        {names.slice(0, shown).map(law => (
          <li key={law.id} dir="auto"><Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} /></li>
        ))}
      </ul>
      {names.length > shown && (
        <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setShown(n => n + 50)}>
          {more}
        </button>
      )}
    </section>
  );
}

function InText({query, type}) {
  const baseUrl = useBaseUrl('/');
  const [text, setText] = useState(null);
  const [failed, setFailed] = useState(false);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    let live = true;
    searchText(baseUrl, query, type).then(r => live && setText(r), () => live && setFailed(true));
    return () => { live = false; };
  }, [baseUrl, query, type]);

  return (
    <section aria-live="polite">
      <h2>{TYPES[type].inText}{text ? ` (${text.length})` : ''}</h2>
      {failed && <p>החיפוש בתוך הטקסט לא נטען. אפשר לרענן את הדף ולנסות שוב.</p>}
      {!text && !failed && <p>מחפש…</p>}
      {text?.length === 0 && <p>לא נמצא טקסט שכולל את כל המילים. אפשר לנסות פחות מילים.</p>}
      <ul className={styles.results}>
        {text?.slice(0, shown).map(r => <TextResult key={r.id} result={r} />)}
      </ul>
      {text?.length > shown && (
        <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setShown(n => n + PAGE)}>
          עוד תוצאות
        </button>
      )}
    </section>
  );
}

export default function Search() {
  const {search} = useLocation();
  // The address is only known in the browser, so the first render has no query.
  const [query, setQuery] = useState('');
  const [shown, setShown] = useState('all');
  const types = Object.keys(TYPES).filter(t => shown === 'all' || shown === t);
  useEffect(() => setQuery(new URLSearchParams(search).get('q')?.trim() ?? ''), [search]);

  return (
    <Layout title="חיפוש חוקים ותקנות · Search laws">
      <Head>
        <html lang="he" dir="rtl" />
        <meta name="robots" content="noindex, follow" />
      </Head>
      <main className={styles.page}>
        <h1>חיפוש חוקים ותקנות</h1>
        <SearchBox initial={query} />
        <p>לביטוי מדויק, כתבו אותו בין מרכאות: "לשון הרע".</p>
        <div className={styles.types} role="group" aria-label="סוג המסמכים">
          {Object.entries({all: {label: 'הכול'}, ...TYPES}).map(([key, {label}]) => (
            <button key={key} type="button" aria-pressed={shown === key} onClick={() => setShown(key)}>{label}</button>
          ))}
        </div>
        {query && types.map(t => <ByName key={t + query} query={query} type={t} />)}
        {query && types.map(t => <InText key={t + query} query={query} type={t} />)}
      </main>
    </Layout>
  );
}
