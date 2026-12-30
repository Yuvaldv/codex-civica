import type {ReactNode} from 'react';
import Link from '@docusaurus/Link';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import Head from '@docusaurus/Head';
import Layout from '@theme/Layout';
import SearchBox from '../components/SearchBox';
import {READY} from '../countryConfig';
import styles from './index.module.css';

export default function Home(): ReactNode {
  const {siteConfig} = useDocusaurusContext();
  return (
    <Layout
      title="Laws of the world in full text – ספר החוקים"
      description="The laws of the world, readable, searchable and free, each in its original language. Starting with Israel: חוקי מדינת ישראל, תקנות וחוקי עזר עירוניים, עם חיפוש בתוך הסעיפים.">
      <Head>
        <script type="application/ld+json">
          {JSON.stringify({
            '@context': 'https://schema.org',
            '@type': 'WebSite',
            name: siteConfig.title,
            url: siteConfig.url + siteConfig.baseUrl,
            description: siteConfig.tagline,
            publisher: {'@type': 'Organization', name: 'JustSocial', url: 'https://www.justsocial.io'},
            inLanguage: [...new Set([...READY.map(({lang}) => lang), 'en'])],
          })}
        </script>
      </Head>
      <main className={styles.hero}>
        <div className={styles.heroInner}>
          <h1 className={styles.heroTitle}>{siteConfig.title}</h1>
          <p className={styles.heroTagline}>{siteConfig.tagline}</p>
          <SearchBox className={styles.search} />

          <div className={styles.pickSection}>
            <h2 className={styles.pickTitle}>Pick a country</h2>
            <div className={styles.countryGrid}>
              {READY.map(({key, collections, flag, label}) => (
                <Link key={key} className={styles.countryCard} to={`/${collections.laws.path}`}>
                  <span className={styles.countryFlag}>{flag}</span>
                  <span className={styles.countryName}>{label}</span>
                </Link>
              ))}
            </div>
            <p className={styles.more}>We start with Israel. More countries are on the way, until the whole world is here.</p>
          </div>
        </div>
      </main>
    </Layout>
  );
}
