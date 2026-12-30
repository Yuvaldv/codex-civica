import React from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import {countryOf} from '../countryConfig';
import {say, wordsFor} from '../words';
import styles from './search.module.css';

/** One page of the map of a collection; see scripts/site-map.js. */
export default function SiteMapList({list: {country: key, name, folder, page, pages, texts}}) {
  const country = countryOf(key);
  const words = wordsFor(country).siteMap;
  const {indexLabel} = country.collections[name];
  const title = say(pages > 1 ? words.pageTitle : words.title, {collection: indexLabel, page, pages});
  const groups = [];
  for (const text of texts) {
    if (!groups.length || groups.at(-1).name !== text.group) groups.push({name: text.group, texts: []});
    groups.at(-1).texts.push(text);
  }
  return (
    <Layout title={title} description={say(words.description, {collection: indexLabel, first: texts[0].name, last: texts.at(-1).name})}>
      <Head><html lang={country.lang} dir={country.dir} /><meta property="og:locale" content={country.locale} /></Head>
      <main className={styles.page}>
        <p><Link to="/site-map">{words.all}</Link></p>
        <h1>{title}</h1>
        {groups.map(group => (
          <section key={group.name ?? ''}>
            {group.name && <h2>{group.name}</h2>}
            {/* Plain links: the texts of the large collections are pages of their own. */}
            <ul>{group.texts.map(({id, name: text}) => <li key={id}><a href={`/${folder}/${id}`}>{text}</a></li>)}</ul>
          </section>
        ))}
        {pages > 1 && (
          <nav aria-label={words.all} className={styles.pages}>
            {Array.from({length: pages}, (_, i) => i + 1).map(n => (n === page
              ? <strong key={n} aria-current="page">{n}</strong> : <Link key={n} to={`/site-map/${folder}/${n}`}>{n}</Link>))}
          </nav>
        )}
      </main>
    </Layout>
  );
}
