import React, {useEffect, useState} from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';
import Layout from '@theme/Layout';
import {LawBadge} from '../components/ForceStatus';
import SearchBox from '../components/SearchBox';
import {COUNTRIES, READY} from '../countryConfig';
import {findByName, loadCollection} from '../lawIndex';
import {searchText} from '../textSearch';
import {say, wordsFor} from '../words';
import styles from '../components/search.module.css';

const PAGE = 10;

// "/laws/israel/2000234.html#7-title" -> the route the site uses
const PATHS = COUNTRIES.flatMap(country => Object.values(country.collections).map(({path}) => path)).join('|');
const route = url => url.replace(new RegExp(`^.*?(/(?:${PATHS})/)`), '$1').replace('.html', '');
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

function ByName({query, country, name}) {
  const {many} = country.collections[name];
  const words = wordsFor(country);
  const [names, setNames] = useState([]);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    let live = true;
    loadCollection(country.key, name).then(laws => live && setNames(findByName(laws, query)));
    return () => { live = false; };
  }, [country, name, query]);
  if (!names.length) return null;

  return (
    <section>
      <h2>{say(words.search.byName, {many})} ({names.length})</h2>
      <ul className={styles.results}>
        {names.slice(0, shown).map(law => (
          <li key={law.id} dir="auto"><Link to={law.path}>{law.name}</Link> <LawBadge law={law} /></li>
        ))}
      </ul>
      {names.length > shown && (
        <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setShown(n => n + 50)}>
          {say(words.list.more, {many})}
        </button>
      )}
    </section>
  );
}

function InText({query, country, name}) {
  const {type, inText} = country.collections[name];
  const {search: words} = wordsFor(country);
  const baseUrl = useBaseUrl('/');
  const [text, setText] = useState(null);
  const [failed, setFailed] = useState(false);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    let live = true;
    searchText(baseUrl, country, query, type).then(r => live && setText(r), () => live && setFailed(true));
    return () => { live = false; };
  }, [baseUrl, country, query, type]);

  return (
    <section aria-live="polite">
      <h2>{inText}{text ? ` (${text.length})` : ''}</h2>
      {failed && <p>{words.failed}</p>}
      {!text && !failed && <p>{words.searching}</p>}
      {text?.length === 0 && <p>{words.nothing}</p>}
      <ul className={styles.results}>
        {text?.slice(0, shown).map(r => <TextResult key={r.id} result={r} />)}
      </ul>
      {text?.length > shown && (
        <button type="button" className={`button button--secondary ${styles.more}`} onClick={() => setShown(n => n + PAGE)}>
          {words.moreResults}
        </button>
      )}
    </section>
  );
}

export default function Search() {
  const {search} = useLocation();
  // The address is only known in the browser, so the first render has no query and the first country.
  const [query, setQuery] = useState('');
  const [country, setCountry] = useState(READY[0]);
  const [shown, setShown] = useState('all');
  useEffect(() => {
    const params = new URLSearchParams(search);
    setQuery(params.get('q')?.trim() ?? '');
    setCountry(READY.find(({key}) => key === params.get('country')) ?? READY[0]);
    setShown('all');
  }, [search]);

  const {search: words, list} = wordsFor(country);
  const names = Object.keys(country.collections).filter(name => !country.collections[name].soon);
  const kept = names.filter(name => shown === 'all' || shown === name);
  const choose = ([key, label]) => (
    <button key={key} type="button" aria-pressed={shown === key} onClick={() => setShown(key)}>{label}</button>
  );
  return (
    <Layout title={words.pageTitle}>
      <Head>
        <html lang={country.lang} dir={country.dir} />
        <meta name="robots" content="noindex, follow" />
      </Head>
      <main className={styles.page}>
        <h1>{words.title}</h1>
        <SearchBox country={country} initial={query} />
        <p>{words.hint}</p>
        {READY.length > 1 && (
          <nav className={styles.types} aria-label={words.country}>
            {READY.map(({key, flag, label}) => (
              <Link key={key} to={`/search?${new URLSearchParams({q: query, country: key})}`}
                aria-current={key === country.key ? 'page' : undefined}>{flag} {label}</Link>
            ))}
          </nav>
        )}
        <div className={styles.types} role="group" aria-label={words.kinds}>
          {[['all', list.all], ...names.map(name => [name, country.collections[name].many])].map(choose)}
        </div>
        {query && kept.map(name => <ByName key={country.key + name + query} query={query} country={country} name={name} />)}
        {query && kept.map(name => <InText key={country.key + name + query} query={query} country={country} name={name} />)}
      </main>
    </Layout>
  );
}
