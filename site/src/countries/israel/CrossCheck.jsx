import React from 'react';
import {If, mark} from '../../components/mould';
import styles from './crosscheck.module.css';

// How the text of a law compared, word for word, with the files of its official publications
// (pipeline/israel/crosscheck.py). Nothing is corrected by it: a difference waits for a person to look at it.

function verdict(result, rebuilt) {
  if (!result?.files) return {label: 'לא הוצלב', tone: styles.none};
  if (result.findings.length) return {label: 'נמצא הבדל', tone: styles.differs};
  if (result.without_file) return {label: 'הוצלב חלקית', tone: styles.none};
  return {label: rebuilt ? 'נבדק במלואו מול מקור רשמי' : 'הוצלב מול מקור רשמי', tone: styles.same};
}

export function CrossCheckBubble({result, rebuilt}) {
  const {label, tone} = verdict(result, rebuilt);
  return <a className={`${styles.bubble} ${tone}`} href="#crosscheck">{label}</a>;
}

const COMPARED = {matched: 'הוצלב מול מקור רשמי', partlyCompared: 'הוצלב חלקית', notCompared: 'לא הוצלב'};

/** The same for a regulation; its page is filled from a mould (site/scripts/text-pages.js). */
export const RegulationBubble = () => Object.entries(COMPARED).map(([name, label]) => (
  <If key={name} name={name}><a className={`${styles.bubble} ${name === 'matched' ? styles.same : styles.none}`} href="#crosscheck">{label}</a></If>
));

export const RegulationRemarks = () => (
  <SourceRemarks label={Object.entries(COMPARED).map(([name, label]) => <If key={name} name={name}>{label}</If>)}>
    <If name="notCompared">לא נמצא טקסט קריא של החוברות הרשמיות של תקנות אלה, ולכן הנוסח לא הושווה אליהן. ייתכן שיש בו טעויות או תיקונים חסרים.</If>
    <If name="compared">
      השווינו כל מילה בנוסח שבדף לטקסט של החוברות הרשמיות שבהן פורסם.
      <If name="matched"> כל המילים נמצאו בהן.</If>
      <If name="onePlace"> מקום אחד עדיין לא תואם ולא נבדק. ייתכן שהטעות בנוסח שבדף, וייתכן שהיא בזיהוי האוטומטי של הטקסט בחוברת הסרוקה.</If>
      <If name="places"> {mark('open')} מקומות עדיין לא תואמים ולא נבדקו. ייתכן שהטעות בנוסח שבדף, וייתכן שהיא בזיהוי האוטומטי של הטקסט בחוברת הסרוקה.</If>
      <If name="unread"> ל־{mark('unread')} מתוך {mark('publications')} הפרסומים אין טקסט קריא, ולכן מה שנקבע בהם לא נבדק.</If>
      {' '}הבדיקה אינה מוכיחה שכל תיקון שולב בנוסח.
    </If>
  </SourceRemarks>
);

/** …words [the words that differ] words… */
function Quote({text}) {
  const [, before, ours, after] = text.match(/^([^[]*)\[([^\]]*)\](.*)$/s) ?? [null, text, '', ''];
  return <>…{before}<mark>{ours || '—'}</mark>{after}…</>;
}

// rebuilt: the day on which the law was put together anew from its official files, original and every amendment,
// and compared with this page (data/crosscheck/israel-rebuilt.json).
export function CrossCheck({result, rebuilt}) {
  const {label} = verdict(result, rebuilt);
  const found = result?.findings ?? [];
  return (
    <section className={styles.box} id="crosscheck" dir="rtl">
      <strong>{label}</strong>{' '}
      {!result?.files ? 'לא נמצאו קבצים של הפרסומים הרשמיים של חוק זה, ולכן הנוסח לא הושווה אליהם.' : <>
        השווינו כל מילה בנוסח שבדף לקבצים הרשמיים של החוק ותיקוניו באתר הכנסת.
        {found.length ? null : result.without_file ? ' לא נמצאו הבדלים במה שניתן היה להשוות.' : ' כל המילים נמצאו בהם.'}
        {result.without_file > 0 && ` ל־${result.without_file} מתוך ${result.publications} הפרסומים אין קובץ, ולכן מה שנקבע בהם לא נבדק.`}
        {' '}{rebuilt
          ? `בנוסף, ב־${rebuilt.split('-').reverse().join('.')} הרכבנו את החוק מחדש מהפרסום המקורי ומכל תיקוניו, והשווינו אותו לנוסח שבדף. טעויות שנמצאו תוקנו לפי הקובץ הרשמי.`
          : 'הבדיקה אינה מוכיחה שכל תיקון שולב בנוסח.'}
      </>}
      {found.length > 0 && (
        <details>
          <summary>{found.length === 1 ? 'הבדל אחד' : `${found.length} הבדלים`} שטרם נבדקו</summary>
          <p>הבדל יכול להיות טעות בנוסח שבדף, טעות בסריקה של הקובץ הרשמי, או שינוי שנעשה בחוק אחר. לא תיקנו דבר על פיו.</p>
          <ul>
            {found.map((f, i) => (
              <li key={i}>
                {f.section && <b>סעיף {f.section.replace(/\.$/, '')}: </b>}
                <Quote text={f.ours} /><br />
                {f.number ? 'המספר לא נמצא במקום זה בפרסום הרשמי' : f.official ? <>בפרסום הרשמי: <mark>{f.official}</mark></> : 'לא נמצא בפרסומים הרשמיים'}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** The same box where there is no comparison. children: why. Folded in it, the remarks that the source has on its wording. */
export const SourceRemarks = ({children, label = COMPARED.notCompared}) => (
  <section className={styles.box} id="crosscheck" dir="rtl">
    <strong>{label}</strong>{' '}{children}
    <If name="remarks">
      <details>
        <summary>{mark('remarksCount')} על הנוסח</summary>
        <p>כך ציינו עורכי המקור: היכן המילים שונות מאלה שפורסמו, והיכן כנראה נפלה טעות בפרסום.</p>
        <div dangerouslySetInnerHTML={{__html: mark('remarks')}} />
      </details>
    </If>
  </section>
);
