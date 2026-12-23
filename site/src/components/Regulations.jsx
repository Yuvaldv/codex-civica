import React from 'react';
import Link from '@docusaurus/Link';
import {LawBadge} from './ForceStatus';
import {lawPath} from '../lawIndex';
import styles from './regulations.module.css';

// On a regulation: what it is and which laws it was made under.
export function EnabledBy({kind, laws, asOf}) {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>{kind}</strong>
      {laws.length > 0 && (
        <> מכוח {laws.map((law, i) => (
          <React.Fragment key={law.id}>{i > 0 && (i === laws.length - 1 ? ' ו־' : ', ')}<Link to={`/laws/israel/${law.id}`}>{law.name}</Link></React.Fragment>
        ))}</>
      )}
      . הנוסח כפי שהופיע במקור ביום {asOf}. לא נבדק אם הוא בתוקף היום.
    </div>
  );
}

// On a law: the regulations made under it.
export function RegulationsOfLaw({regulations}) {
  return (
    <details className={styles.ofLaw} dir="rtl">
      <summary>תקנות לפי חוק זה <small>{regulations.length}</small></summary>
      <ul>
        {regulations.map(r => <li key={r.id}><Link to={lawPath(r)}>{r.name}</Link> <LawBadge law={r} /></li>)}
      </ul>
      <p>הרשימה חלקית. <Link to="/regulations/israel">על אוסף התקנות</Link></p>
    </details>
  );
}

// On a municipal bylaw: whose it is, and the way to that town's other bylaws.
export function BylawOf({authority, authorityType, district, asOf}) {
  return (
    <div className={styles.enabledBy} role="note" dir="rtl">
      <strong>חוק עזר</strong> של {authority} ({authorityType}, מחוז {district}).{' '}
      <Link to={`/municipal/israel?authority=${encodeURIComponent(authority)}`}>כל חוקי העזר של {authority}</Link>.
      {' '}עודכן במאגר משרד הפנים ביום {asOf}. לא נבדק אם הוא בתוקף היום.
    </div>
  );
}
