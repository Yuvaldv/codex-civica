import React from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import Layout from '@theme/Layout';
import {breadcrumbs, collectionPage} from '../../scripts/collection-json-ld';
import {countryOf} from '../countryConfig';
import {say, wordsFor} from '../words';
import {LawBadge} from './ForceStatus';
import styles from './search.module.css';

/** All the texts of one group, such as the bylaws of a town; see scripts/groups.js. */
export default function GroupPage({group: {country: key, collection: name, path, title, texts, byLaw, laws, about, near}}) {
  const {siteConfig: {url, title: site}} = useDocusaurusContext();
  const country = countryOf(key);
  const words = wordsFor(country).groups;
  const {path: folder, indexLabel, one, many, unchecked} = country.collections[name];
  const count = texts.length === 1 ? one : `${texts.length.toLocaleString(country.locale.replace('_', '-'))} ${many}`;

  const parts = new Map();
  for (const text of texts) parts.set(text.part ?? '', [...(parts.get(text.part ?? '') ?? []), text]);
  const label = part => (byLaw ? laws[part] : part);
  // Those that belong nowhere come last.
  const sorted = [...parts].sort(([a], [b]) => (!a) - (!b) || (a && b ? label(a).localeCompare(label(b), country.lang) : 0));
  const named = sorted.filter(([part]) => part);
  const example = (named.length > 1 ? [...named].sort(([, a], [, b]) => b.length - a.length).map(([part]) => label(part)) : texts.map(text => text.name));
  let description = `${title}: ${count}`;
  for (const [i, item] of example.entries()) {
    const longer = `${description}${i ? ', ' : `, ${words.among} `}${item}`;
    if (longer.length > 150) break;
    description = longer;
  }
  description += '.';

  const address = encodeURI(path);
  const trail = [{name: site, path: '/'}, {name: indexLabel, path: `/${folder}`}, {name: title, path: address}];
  return (
    <Layout title={title} description={description}>
      <Head>
        <html lang={country.lang} dir={country.dir} />
        <meta property="og:locale" content={country.locale} />
        <script type="application/ld+json">{JSON.stringify(collectionPage({url: url + address, name: title, description, lang: country.lang, country: country.jsonLdCountryName}))}</script>
        <script type="application/ld+json">{JSON.stringify(breadcrumbs(url, trail))}</script>
      </Head>
      <main className={styles.page}>
        <nav className="law-breadcrumbs" aria-label="Breadcrumbs"><Link to="/">{site}</Link> / <Link to={`/${folder}`}>{indexLabel}</Link></nav>
        <h1>{title}</h1>
        <p>{about.length > 0 && `${about.join(' · ')}. `}{count}. {unchecked}</p>
        {sorted.map(([part, list]) => (
          <section key={part}>
            {(part || named.length > 0) && <h2>{!part ? words.none : byLaw ? <Link to={`/laws/${key}/${part}`}>{laws[part]}</Link> : part}</h2>}
            {/* Plain links: the texts of the large collections are pages of their own. */}
            <ul>{list.map(text => <li key={text.id}><a href={`/${folder}/${text.id}`}>{text.name}</a>{text.year && !text.name.includes(text.year) && ` (${text.year})`} <LawBadge law={text} /></li>)}</ul>
          </section>
        ))}
        {near?.pages.length > 0 && (
          <section>
            <h2>{say(words.near, {name: near.name})}</h2>
            <nav aria-label={say(words.near, {name: near.name})} className={styles.pages}>
              {near.pages.map(other => <Link key={other.path} to={other.path}>{other.name}</Link>)}
            </nav>
          </section>
        )}
        <p><Link to={`/${folder}`}>{say(words.back, {collection: indexLabel})}</Link></p>
      </main>
    </Layout>
  );
}
