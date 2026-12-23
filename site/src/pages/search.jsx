import React, {useEffect, useState} from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';
import Layout from '@theme/Layout';
import {LawBadge} from '../components/ForceStatus';
import SearchBox from '../components/SearchBox';
import {findByName, lawPath, loadLaws} from '../lawIndex';
import {searchText} from '../textSearch';
import styles from '../components/search.module.css';

const PAGE = 10;

// "/laws/israel/2000234.html#7-title" -> the route the site uses
const route = url => url.replace(/^.*?(\/laws\/)/, '$1').replace('.html', '');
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

function Results({query}) {
  const baseUrl = useBaseUrl('/');
  const [names, setNames] = useState(null);
  const [text, setText] = useState(null);
  const [failed, setFailed] = useState(false);
  const [namesShown, setNamesShown] = useState(PAGE);
  const [textShown, setTextShown] = useState(PAGE);

  useEffect(() => {
    let live = true;
    loadLaws().then(laws => live && setNames(findByName(laws, query)));
    searchText(baseUrl, query).then(r => live && setText(r), () => live && setFailed(true));
    return () => { live = false; };
  }, [baseUrl, query]);

  return (
    <>
      {names?.length > 0 && (
        <section>
          <h2>לפי שם החוק ({names.length})</h2>
          <ul className={styles.results}>
            {names.slice(0, namesShown).map(law => (
              <li key={law.id} dir="auto"><Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} /></li>
            ))}
          </ul>
          {names.length > namesShown && (
            <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setNamesShown(n => n + 50)}>
              עוד חוקים
            </button>
          )}
        </section>
      )}
      <section aria-live="polite">
        <h2>בתוך החוקים{text ? ` (${text.length})` : ''}</h2>
        {failed && <p>החיפוש בתוך החוקים לא נטען. אפשר לרענן את הדף ולנסות שוב.</p>}
        {!text && !failed && <p>מחפש…</p>}
        {text?.length === 0 && <p>לא נמצאו חוקים שכוללים את כל המילים. אפשר לנסות פחות מילים.</p>}
        <ul className={styles.results}>
          {text?.slice(0, textShown).map(r => <TextResult key={r.id} result={r} />)}
        </ul>
        {text?.length > textShown && (
          <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setTextShown(n => n + PAGE)}>
            עוד תוצאות
          </button>
        )}
      </section>
    </>
  );
}

export default function Search() {
  const {search} = useLocation();
  // The address is only known in the browser, so the first render has no query.
  const [query, setQuery] = useState('');
  useEffect(() => setQuery(new URLSearchParams(search).get('q')?.trim() ?? ''), [search]);

  return (
    <Layout title="חיפוש חוקים · Search laws">
      <Head>
        <html lang="he" dir="rtl" />
        <meta name="robots" content="noindex, follow" />
      </Head>
      <main className={styles.page}>
        <h1>חיפוש חוקים</h1>
        <SearchBox initial={query} />
        <p>לביטוי מדויק, כתבו אותו בין מרכאות: "לשון הרע".</p>
        {query && <Results key={query} query={query} />}
      </main>
    </Layout>
  );
}
