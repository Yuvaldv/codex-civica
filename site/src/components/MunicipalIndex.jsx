import React, {useDeferredValue, useEffect, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {LawBadge} from './ForceStatus';
import {findByName, lawPath, loadMunicipal} from '../lawIndex';
import styles from './municipal.module.css';

const PAGE = 50;
const FILTERS = {
  authority: 'רשות מקומית',
  category: 'נושא',
  year: 'שנת פרסום',
  authorityType: 'סוג רשות',
  district: 'מחוז',
};
const EMPTY = Object.fromEntries(['q', ...Object.keys(FILTERS)].map(key => [key, '']));

const matches = (law, chosen, except) =>
  Object.keys(FILTERS).every(key => key === except || !chosen[key] || String(law[key]) === chosen[key]);

// The choices of one filter, given the others, with how many bylaws each leaves.
function choices(laws, chosen, key) {
  const counts = new Map();
  for (const law of laws) {
    if (law[key] && matches(law, chosen, key)) counts.set(String(law[key]), (counts.get(String(law[key])) ?? 0) + 1);
  }
  return [...counts].sort(([a], [b]) => (key === 'year' ? b - a : a.localeCompare(b, 'he')));
}

// All bylaws, narrowed by town, subject, year… The choice is kept in the address, so it can be shared.
export default function MunicipalIndex() {
  const [laws, setLaws] = useState(null);
  const [chosen, setChosen] = useState(EMPTY);
  const [shown, setShown] = useState(PAGE);
  const query = useDeferredValue(chosen.q);

  useEffect(() => {
    loadMunicipal().then(setLaws);
    const params = new URLSearchParams(window.location.search);
    setChosen(Object.fromEntries(Object.keys(EMPTY).map(key => [key, params.get(key) ?? ''])));
  }, []);

  const choose = (key, value) => {
    const next = {...chosen, [key]: value};
    setChosen(next);
    setShown(PAGE);
    const params = new URLSearchParams(Object.entries(next).filter(([, v]) => v));
    window.history.replaceState(window.history.state, '', window.location.pathname + (params.size ? `?${params}` : ''));
  };

  const options = useMemo(
    () => Object.fromEntries(Object.keys(FILTERS).map(key => [key, choices(laws ?? [], chosen, key)])),
    [laws, chosen],
  );
  const found = useMemo(() => {
    const kept = (laws ?? []).filter(law => matches(law, chosen));
    return query.trim() ? findByName(kept, query) : kept;
  }, [laws, chosen, query]);

  return (
    <section aria-label="חיפוש חוקי עזר">
      <div className={styles.filters}>
        <label className={styles.name}>
          מילים מהשם או מהנושא
          <input type="search" value={chosen.q} onChange={e => choose('q', e.target.value)} placeholder="למשל: חניה" />
        </label>
        {Object.entries(FILTERS).map(([key, label]) => (
          <label key={key}>
            {label}
            <select value={chosen[key]} onChange={e => choose(key, e.target.value)}>
              <option value="">הכול</option>
              {chosen[key] && !options[key].some(([v]) => v === chosen[key]) && <option>{chosen[key]}</option>}
              {options[key].map(([value, count]) => <option key={value} value={value}>{value} ({count})</option>)}
            </select>
          </label>
        ))}
      </div>
      <p className={styles.count} aria-live="polite">
        {laws ? <strong>{found.length === 1 ? 'חוק עזר אחד' : `${found.length.toLocaleString('he-IL')} חוקי עזר`}</strong> : 'טוען…'}
        {Object.values(chosen).some(Boolean) && (
          <button type="button" className={styles.clear} onClick={() => {
            setChosen(EMPTY);
            setShown(PAGE);
            window.history.replaceState(window.history.state, '', window.location.pathname);
          }}>ניקוי הסינון</button>
        )}
      </p>
      <ul className={styles.list}>
        {found.slice(0, shown).map(law => (
          <li key={law.id}>
            <Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} />
            <small>{[law.authority, law.category, law.year].filter(Boolean).join(' · ')}</small>
          </li>
        ))}
      </ul>
      {found.length > shown && (
        <button type="button" className="button button--secondary" onClick={() => setShown(n => n + PAGE)}>עוד חוקי עזר</button>
      )}
    </section>
  );
}
