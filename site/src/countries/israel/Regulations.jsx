import React from 'react';
import Link from '@docusaurus/Link';
import {LawBadge} from '../../components/ForceStatus';
import styles from '../../components/regulations.module.css';

// On a regulation: what it is and, as children, which laws it was made under.
export function EnabledBy({kind, asOf, children}) {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>{kind}</strong>{children}.{asOf} לא נבדק אם הוא בתוקף היום.
    </div>
  );
}

// On a law: the regulations made under it.
export function RegulationsOfLaw({regulations}) {
  return (
    <details className={styles.ofLaw} dir="rtl">
      <summary>תקנות לפי חוק זה <small>{regulations.length}</small></summary>
      <ul>
        {regulations.map(r => <li key={r.id}><Link to={`/regulations/israel/${r.id}`}>{r.name}</Link> <LawBadge law={r} /></li>)}
      </ul>
      <p>ייתכן שהרשימה אינה מלאה. <Link to="/regulations/israel">על אוסף התקנות</Link></p>
    </details>
  );
}

// On a municipal bylaw: whose it is, and the way to that town's other bylaws.
export function BylawOf({authority, authorityQuery, authorityType, district, asOf}) {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>חוק עזר</strong> של {authority} ({authorityType}, מחוז {district}).{' '}
      <Link to={`/municipal/israel?authority=${authorityQuery}`}>כל חוקי העזר של {authority}</Link>.
      {' '}עודכן במאגר משרד הפנים ביום {asOf}. לא נבדק אם הוא בתוקף היום.
    </div>
  );
}

export function ExtensionOrder() {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>צו הרחבה</strong> מכוח <Link to="/laws/israel/2000459">חוק הסכמים קיבוציים</Link>.
      {' '}הנוסח כפי שפורסם, בלי תיקונים מאוחרים. לא נבדק אם הוא בתוקף היום.
    </div>
  );
}

// The text was read by a machine from a scan.
export function Recognised({sourceUrl}) {
  return (
    <div className={styles.recognised} role="note" dir="rtl">
      <strong>זוהה אוטומטית.</strong> הטקסט נקרא במחשב מתוך סריקה, וייתכנו בו טעויות, בעיקר במספרים, בשמות ובטבלאות.
      {' '}לפני שמסתמכים עליו יש להשוות ל<a href={sourceUrl}>קובץ המקורי</a>.
    </div>
  );
}

export function Treaty({signed, inForce}) {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>כתב אמנה</strong>, הנוסח העברי.{signed}{inForce}
      {' '}לא נבדק אם האמנה בתוקף היום, ואם תוקנה מאז.
    </div>
  );
}
