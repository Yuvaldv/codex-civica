import React from 'react';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import {countryOf} from '../countryConfig';
import styles from './search.module.css';

/** /site-map; see scripts/site-map.js. */
export default function SiteMap({countries}) {
  return (
    <Layout title="Site map" description="All the pages of Codex Civica: the laws, regulations and other texts of each country, and the pages about the site.">
      <main className={styles.page}>
        <h1>Site map</h1>
        <h2>Codex Civica</h2>
        <ul>
          <li><Link to="/">Home</Link></li>
          <li><Link to="/terms">Terms &amp; Conditions</Link></li>
          <li><Link to="/privacy">Privacy Policy</Link></li>
          <li><Link to="/accessibility">Accessibility</Link></li>
        </ul>
        {countries.map(({country: key, collections}) => {
          const country = countryOf(key);
          return (
            <section key={key}>
              <h2>{country.flag} {country.label}</h2>
              <div lang={country.lang} dir={country.dir}>
                {collections.map(({name, count, pages}) => {
                  const {path, indexLabel, menu} = country.collections[name];
                  return (
                    <section key={name}>
                      <h3><Link to={`/${path}`}>{indexLabel}</Link> ({count.toLocaleString('en')})</h3>
                      <nav aria-label={indexLabel} className={styles.pages}>
                        {Array.from({length: pages}, (_, i) => <Link key={i} to={`/site-map/${path}/${i + 1}`}>{i + 1}</Link>)}
                      </nav>
                      <ul>
                        {Object.entries(menu?.links ?? {}).filter(([to]) => to !== `/${path}`)
                          .map(([to, label]) => <li key={to}><Link to={to}>{label}</Link></li>)}
                      </ul>
                    </section>
                  );
                })}
              </div>
            </section>
          );
        })}
      </main>
    </Layout>
  );
}
