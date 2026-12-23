import React, {useDeferredValue, useEffect, useId, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {LawBadge} from './ForceStatus';
import {findByName, lawPath, loadMunicipal, matchText} from '../lawIndex';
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

const best = (counts, query) => counts
  .map(([value, n]) => ({value, n, score: matchText(value, query)}))
  .filter(m => m.score)
  .sort((a, b) => b.score - a.score || b.n - a.n);

// A field that suggests while typing. Only a value from the list can be chosen.
function Field({label, example, missing, value, counts, onChoose}) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  useEffect(() => setText(value), [value]);

  const shown = open && text.trim() !== '' && text !== value;
  const options = useMemo(() => (shown ? best(counts, text).slice(0, 8) : []), [shown, counts, text]);

  const take = option => {
    setOpen(false);
    setText(option.value);
    onChoose(option.value);
  };
  const onKeyDown = e => {
    if (!shown) return;
    if (e.key === 'Escape') setOpen(false);
    if (e.key === 'Enter' && options[active]) {
      e.preventDefault();
      take(options[active]);
    }
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step || !options.length) return;
    e.preventDefault();
    setActive(a => Math.max(0, Math.min(options.length - 1, a + step)));
  };

  return (
    <div className={styles.finder}>
      <label htmlFor={`${listId}-input`}>{label}</label>
      <input
        id={`${listId}-input`}
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={options.length ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={example}
        value={text}
        onChange={e => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
          if (!e.target.value && value) onChoose('');
        }}
        onFocus={e => e.target.select()}
        onBlur={() => { setOpen(false); setText(value); }}
        onKeyDown={onKeyDown}
      />
      {shown && (
        <div id={listId} role="listbox" aria-label={label} className={styles.suggestions}>
          {options.map((option, i) => (
            <div key={option.value} id={`${listId}-${i}`} role="option" aria-selected={i === active}
              className={styles.option} onMouseDown={e => e.preventDefault()} onClick={() => take(option)}>
              {option.value} <small>({option.n})</small>
            </div>
          ))}
          {!options.length && <div className={styles.kind}>{missing}</div>}
        </div>
      )}
    </div>
  );
}

// All bylaws, narrowed by town, subject, year… The choice is kept in the address, so it can be shared.
export default function MunicipalIndex() {
  const [laws, setLaws] = useState(null);
  const [chosen, setChosen] = useState(EMPTY);
  const [shown, setShown] = useState(PAGE);
  const location = useLocation();
  const query = useDeferredValue(chosen.q);

  useEffect(() => { loadMunicipal().then(setLaws); }, []);
  // On arrival, and when a link leads here again with another choice.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setChosen(Object.fromEntries(Object.keys(EMPTY).map(key => [key, params.get(key) ?? ''])));
    setShown(PAGE);
  }, [location.key]);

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
        <Field label={FILTERS.authority} example="למשל: חיפה" missing="לא נמצאה רשות מתאימה"
          value={chosen.authority} counts={options.authority} onChoose={value => choose('authority', value)} />
        {Object.entries(FILTERS).filter(([key]) => key !== 'authority').map(([key, label]) => (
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
