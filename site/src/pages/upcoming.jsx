import React, {useEffect, useState} from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import {countryOf} from '../countryConfig';
import upcoming from '../generated/israel/upcoming.json';
import {formatDay} from '../words';
import styles from '../components/search.module.css';

// A page of Israel only, linked from its menu: its sources say which provisions start later.
const israel = countryOf('israel');
const days = [...new Set(upcoming.map(u => u.day))];

export default function Upcoming() {
  const [today, setToday] = useState('');
  useEffect(() => setToday(new Date().toISOString().slice(0, 10)), []);

  return (
    <Layout
      title="מה צפוי להיכנס לתוקף"
      description="חוקים וסעיפים בישראל שכבר התקבלו וטרם נכנסו לתוקף, לפי יום התחילה, עם קישור לכל סעיף.">
      <Head><html lang="he" dir="rtl" /><meta property="og:locale" content="he_IL" /></Head>
      <main className={styles.page}>
        <h1>מה צפוי להיכנס לתוקף</h1>
        <p>
          חוקים וסעיפים שכבר התקבלו, ויום התחילה שלהם עוד לא הגיע. הרשימה מבוססת על מרשם הכנסת ועל הערות
          ספר החוקים הפתוח. היא אינה כוללת הצעות חוק, וייתכן שחסרות בה הוראות שמועד תחילתן תלוי באירוע או בצו.
        </p>
        {days.filter(day => day > today).map(day => (
          <section key={day}>
            <h2>{formatDay(day, israel)}</h2>
            <ul className={styles.results}>
              {upcoming.filter(u => u.day === day).map(({id, name, sections, partly}) => (
                <li key={id + Boolean(sections)}>
                  <Link to={`/laws/israel/${id}`}>{name}</Link>
                  {sections ? (
                    <ul className={styles.sections}>
                      {sections.map(s => (
                        <li key={s.anchor ?? ''}>
                          <Link to={`/laws/israel/${id}${s.anchor ? `#${s.anchor}` : ''}`}>{s.title ?? 'פתיחת החוק'}</Link>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className={styles.excerpt}>{partly ? 'החוק כולו, למעט סעיפים שנכנסים לתוקף במועד אחר' : 'החוק כולו'}</p>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </main>
    </Layout>
  );
}
