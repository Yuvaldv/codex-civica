import type {ReactNode} from 'react';
import Link from '@docusaurus/Link';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import Head from '@docusaurus/Head';
import Layout from '@theme/Layout';
import SearchBox from '../components/SearchBox';
import styles from './index.module.css';

export default function Home(): ReactNode {
  const {siteConfig} = useDocusaurusContext();
  return (
    <Layout
      title="ספר החוקים – Laws of Israel and England in full text"
      description="כל חוקי מדינת ישראל התקפים בנוסח משולב, עם חיפוש בתוך הסעיפים. The laws of Israel and England, readable, searchable and free.">
      <Head>
        <script type="application/ld+json">
          {JSON.stringify({
            '@context': 'https://schema.org',
            '@type': 'WebSite',
            name: siteConfig.title,
            url: siteConfig.url + siteConfig.baseUrl,
            inLanguage: ['he', 'en'],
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
              <Link className={styles.countryCard} to="/laws/israel">
                <span className={styles.countryFlag}>🇮🇱</span>
                <span className={styles.countryName}>Israel</span>
              </Link>
              <Link className={styles.countryCard} to="/laws/england">
                <span className={styles.countryFlag}>🏴󠁧󠁢󠁥󠁮󠁧󠁿</span>
                <span className={styles.countryName}>England</span>
              </Link>
            </div>
          </div>
        </div>
      </main>
    </Layout>
  );
}
